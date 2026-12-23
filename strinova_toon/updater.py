# SPDX-License-Identifier: GPL-3.0-or-later
"""Updates from the GitHub releases: checks the latest release (once a day when Blender starts, if allowed, or with
a button), and installs its strinova_toon-vX.Y.Z.zip over the add-on; Blender must then be restarted. Only when
Blender may go online (Preferences > System > Network). A development copy (the add-on folder linked to a git
repository) is never overwritten."""
import json, os, shutil, sys, tempfile, threading, time, urllib.request, zipfile
import bpy
from .common import rpt_, iface_

REPO = "Juanca-48/Stinova_Importer"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DAY = 24 * 3600
STATE = {"checking": False, "latest": None, "url": None, "page": None, "error": None, "installed": None}


def current():
    return tuple(sys.modules[__package__].bl_info["version"])


def _parse(tag):
    try:
        return tuple(int(x) for x in tag.lstrip("vV").split("-")[0].split("."))
    except ValueError:
        return None


def available():
    """(version, zip url) of a newer release, or None."""
    v = STATE["latest"]
    return (v, STATE["url"]) if v and STATE["url"] and v > current() else None


def addon_dir():
    return os.path.dirname(os.path.abspath(__file__))


def is_dev_copy():
    """The add-on folder is a link to (or sits in) a git repository: an update would overwrite the source."""
    here = addon_dir()
    real = os.path.realpath(here)
    return os.path.normcase(real) != os.path.normcase(here) or os.path.isdir(os.path.join(os.path.dirname(real), ".git"))


def online():
    return getattr(bpy.app, "online_access", True)


def _get(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "strinova_toon-updater", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _check():
    try:
        data = json.loads(_get(API))
        STATE["latest"] = _parse(data.get("tag_name", ""))
        STATE["page"] = data.get("html_url")
        STATE["url"] = next((a["browser_download_url"] for a in data.get("assets", [])
                             if a["name"].startswith("strinova_toon") and a["name"].endswith(".zip")), None)
        STATE["error"] = None
    except Exception as e:  # no network, rate limit...: just say so in the preferences
        STATE["error"] = str(e)[:200]
    finally:
        STATE["checking"] = False
        bpy.app.timers.register(_redraw, first_interval=0.0)


def _redraw():
    for w in getattr(bpy.context.window_manager, "windows", []):
        for a in w.screen.areas:
            if a.type in ("PREFERENCES", "VIEW_3D"):
                a.tag_redraw()
    return None


def check_async():
    if STATE["checking"] or not online():
        return
    STATE["checking"] = True
    threading.Thread(target=_check, daemon=True).start()


def install(url):
    """Download the release zip and copy its strinova_toon folder over this one. Returns an error message or None."""
    if is_dev_copy():
        return rpt_("This is a development copy (linked to a git repository): update it with git")
    tmp = tempfile.mkdtemp(prefix="strinova_update_")
    try:
        path = os.path.join(tmp, "update.zip")
        with open(path, "wb") as f:
            f.write(_get(url, timeout=120))
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if "strinova_toon/__init__.py" not in names or any(n.startswith("/") or ".." in n.split("/") for n in names):
                return rpt_("The downloaded file isn't a Strinova Toon Setup release")
            z.extractall(tmp)
        # the copy goes file by file into the live folder: if it stops halfway (disk full, a file locked by an
        # antivirus) the previous version is put back, not left mixed with the new one
        backup = os.path.join(tmp, "previous")
        shutil.copytree(addon_dir(), backup, ignore=shutil.ignore_patterns("__pycache__"))
        try:
            shutil.copytree(os.path.join(tmp, "strinova_toon"), addon_dir(), dirs_exist_ok=True)
        except Exception as e:
            try:
                shutil.copytree(backup, addon_dir(), dirs_exist_ok=True)
            except shutil.Error:  # the files it can't write back are the ones the update couldn't write either
                pass
            why = e.args[0][0][2] if isinstance(e, shutil.Error) and e.args and e.args[0] else str(e)  # (src, dst, why) per file
            return rpt_("The update failed and the previous version was kept: {}").format(str(why)[:150])
        return None
    except Exception as e:
        return str(e)[:200]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def startup(prefs):
    """At most once a day, when Blender starts, if the user allows it."""
    if prefs and prefs.auto_check_updates and online() and time.time() - prefs.last_update_check > DAY:
        prefs.last_update_check = time.time()
        check_async()
    return None


class STRINOVA_OT_check_update(bpy.types.Operator):
    bl_idname = "strinova.check_update"
    bl_label = "Check for updates"
    bl_description = "Looks for a newer release of the add-on on GitHub"

    def execute(self, context):
        if not online():
            self.report({"WARNING"}, rpt_("Blender isn't allowed to go online (Preferences > System > Network)"))
            return {"CANCELLED"}
        check_async()
        return {"FINISHED"}


class STRINOVA_OT_install_update(bpy.types.Operator):
    bl_idname = "strinova.install_update"
    bl_label = "Install update"
    bl_description = "Downloads the latest release and installs it over this version. Restart Blender afterwards"

    def execute(self, context):
        new = available()
        if not new:
            return {"CANCELLED"}
        err = install(new[1])
        if err:
            self.report({"ERROR"}, err)
            return {"CANCELLED"}
        STATE["installed"] = new[0]
        self.report({"INFO"}, rpt_("Updated to {}: restart Blender").format(".".join(map(str, new[0]))))
        return {"FINISHED"}


def draw(layout, prefs):
    box = layout.box().column()
    box.label(text="Updates", icon="URL")
    box.prop(prefs, "auto_check_updates")
    v = ".".join(map(str, current()))
    if STATE["installed"]:
        box.label(text=iface_("Updated to {}: restart Blender").format(".".join(map(str, STATE["installed"]))), icon="CHECKMARK")
        return
    row = box.row()
    if STATE["checking"]:
        row.label(text="Checking...", icon="SORTTIME")
    elif available():
        new = ".".join(map(str, available()[0]))
        row.label(text=iface_("Version {} available (you have {})").format(new, v), icon="ERROR")
        if is_dev_copy():
            box.label(text="Development copy: update it with git", icon="INFO")
        else:
            box.operator(STRINOVA_OT_install_update.bl_idname, icon="IMPORT")
    elif STATE["error"]:
        row.label(text=iface_("Couldn't check: {}").format(STATE["error"]), icon="CANCEL")
    elif STATE["latest"]:
        row.label(text=iface_("Up to date ({})").format(v), icon="CHECKMARK")
    else:
        row.label(text=iface_("Version {}").format(v))
    box.operator(STRINOVA_OT_check_update.bl_idname, icon="FILE_REFRESH")
    if not online():
        box.label(text="Blender isn't allowed to go online (Preferences > System > Network)", icon="INFO")


def notice(layout):
    """A line in the sidebar panel when a newer version is out."""
    new = available()
    if new and not STATE["installed"]:
        row = layout.row()
        row.alert = True
        row.label(text=iface_("Update {} available: see the add-on's preferences").format(".".join(map(str, new[0]))), icon="ERROR")


classes = (STRINOVA_OT_check_update, STRINOVA_OT_install_update)
