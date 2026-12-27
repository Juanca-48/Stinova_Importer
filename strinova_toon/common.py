"""Helpers shared by several modules."""
# UI text is written in English; i18n.py translates it (Blender > Preferences > Interface > Language)
import contextlib, os, sys
import bpy
from bpy.app.translations import pgettext_iface as iface_, pgettext_tip as tip_, pgettext_rpt as rpt_


@contextlib.contextmanager
def tolerant_ueformat():
    """Some UEFormat forks (hiragara's 2.1.1) look up a texture for each new material in a debug step that crashes
    on the paper version's materials (a dict where it expects a path) and aborts the whole import. Our shading
    replaces those materials anyway, so while we import, a failure there only skips that step."""
    saved = [(m, m.debug_material_json) for n, m in list(sys.modules.items())
             if n.endswith("io_scene_ueformat.importer.logic") and hasattr(m, "debug_material_json")]
    for m, f in saved:
        def safe(*a, _f=f, **k):
            try:
                return _f(*a, **k)
            except Exception as e:
                print(f"[Strinova] UEFormat material lookup skipped: {e!r}")
        m.debug_material_json = safe
    try:
        yield
    finally:
        for m, f in saved:
            m.debug_material_json = f


def ueformat_ready(at_startup=False):
    """True if UEFormat's importer is there, enabling an installed but disabled UEFormat (official
    extension or legacy add-on) on the way: .uemodel imports need it. One that failed to enable (a broken
    install) is remembered in the preferences and not retried at startup, only on import."""
    if hasattr(bpy.types, "UF_OT_import_uemodel"):  # hasattr(bpy.ops.uf, ...) is always True
        return True
    import addon_utils
    entry = bpy.context.preferences.addons.get(__package__)
    prefs = entry.preferences if entry else None
    failed = set(filter(None, prefs.ueformat_failed.split(";"))) if prefs else set()
    ok = False
    for m in addon_utils.modules():
        name = m.__name__
        if name.split(".")[-1] != "io_scene_ueformat" or (at_startup and name in failed):
            continue
        addon_utils.enable(name, default_set=True)  # default_set: it stays enabled in the preferences
        if hasattr(bpy.types, "UF_OT_import_uemodel"):
            print(f"[Strinova] UEFormat enabled: {name}")
            failed.discard(name)
            ok = True
            break
        failed.add(name)
    if prefs and prefs.ueformat_failed != ";".join(sorted(failed)):
        prefs.ueformat_failed = ";".join(sorted(failed))
    return ok


def _gacha_lights():
    for name in ("setup_wizard.utilities.new_lights", "setup_wizard.utilites.new_lights"):  # Gacha 4.0, 3.9
        m = sys.modules.get(name)
        if m and hasattr(m, "is_kythera_character"):
            return m


def _is_strinova(lights, owner):
    try:
        objs = lights.character_objects(owner)
    except Exception:
        objs = {owner}
    return any(o.get("st_source") or o.get("st_paper") or o.get("st_weapon") or o.get("st_weapon_rig")
               or "ST Outline" in getattr(o, "modifiers", ()) for o in objs if o)


def hide_from_lights_plus():
    """Gacha Setup's Lights+ (Blender 5.3) rewires every material of a character, and its NPR mode washes our toon
    shading out. Gacha hides it (box, operator, NPR panel) only for Kythera's ZZZ shader and has no per-game switch,
    so our characters answer its Kythera check too. Our shader is emission-based: scene lights, NPR_Sun
    included, don't touch it."""
    m = _gacha_lights()
    if not m or getattr(m.is_kythera_character, "strinova_orig", None):
        return
    orig = m.is_kythera_character

    def is_kythera_character(owner):
        return orig(owner) or (owner is not None and _is_strinova(m, owner))
    is_kythera_character.strinova_orig = orig
    m.is_kythera_character = is_kythera_character


def restore_lights_plus():
    m = _gacha_lights()
    orig = m and getattr(m.is_kythera_character, "strinova_orig", None)
    if orig:
        m.is_kythera_character = orig


GACHA_GAME = "STRINOVA"


def register_gacha_game():
    """Gacha Setup 4.0+ lists games from add-ons in its game selector; its "Setup Character" opens our import."""
    if "setup_wizard" not in sys.modules:
        return
    try:
        from setup_wizard import api
    except ImportError:  # Gacha 3.x: no extension API
        return
    if GACHA_GAME in api.get_registry_hub().games:
        return
    api.register_game(api.GameDefinition(
        id=GACHA_GAME, display_name="Strinova", short_name="strinova", category="Others",
        wizard_operator="strinova.import_character", model_formats=("uemodel", "fbx")), extension_id=__package__)


def unregister_gacha_game():
    api = sys.modules.get("setup_wizard.api")
    if api:
        api.unregister_extension(__package__)


def _prefs():
    addon = bpy.context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def skin_assets(path):
    """FModel's SkinAssets folder in `path` (a file or folder inside it, or a folder above it), or None."""
    if not path:
        return None
    path = os.path.normpath(bpy.path.abspath(path))
    parts = path.split(os.sep)
    if "SkinAssets" in parts:
        return os.sep.join(parts[: parts.index("SkinAssets") + 1])
    for d, dirs, _ in os.walk(path):  # a folder above it (Output\Exports...): a few levels down at most
        if "SkinAssets" in dirs:
            return os.path.join(d, "SkinAssets")
        if d[len(path):].count(os.sep) >= 5:
            dirs.clear()
    return None


def browse_from_root(op, context):
    """Open an import's file browser in the panel's Root folder (else it opens wherever it was last,
    often the desktop)."""
    root = bpy.path.abspath(context.scene.strinova_char_dir)
    if root and os.path.isdir(root):
        op.filepath = os.path.join(root, "")  # trailing separator: a folder, no file picked


def fmodel_root():
    """SkinAssets of the FModel export in the add-on's preferences, or None."""
    p = _prefs()
    return skin_assets(p.fmodel_dir) if p else None


def remember_fmodel(path):
    """Keep the FModel export a model was imported from in the preferences (once per PC), so models kept
    elsewhere (an .fbx, a weapon) still find the game's textures."""
    p, root = _prefs(), skin_assets(path) if path and "SkinAssets" in os.path.normpath(path).split(os.sep) else None
    if p and root and fmodel_root() != root:
        p.fmodel_dir = root
        bpy.context.preferences.is_dirty = True  # saved with the preferences (auto-save, or Save Preferences)


def target_mesh(context):
    """The character mesh: the active mesh, or the skinned mesh of the active armature."""
    ob = context.active_object
    if ob and ob.type == "ARMATURE":  # allow selecting the skeleton too
        meshes = [c for c in ob.children if c.type == "MESH" and c.find_armature() == ob]
        ob = next((c for c in meshes if not c.get("st_paper")), meshes[0] if meshes else None)  # 3D over paper
    return ob if ob and ob.type == "MESH" else None


def drive_modifier(mod, rig, prop, expr, default, description):
    """Switch `mod` on and off (viewport and render) from the animatable rig[prop]; `expr` reads it
    as `v`. Used to hide meshes or pieces: hide_viewport can't be driven, since Blender stops
    evaluating an object hidden that way and the driver could never show it again."""
    if prop not in rig:
        rig[prop] = default
        rig.id_properties_ui(prop).update(description=description)
        rig.update_tag()  # the evaluated rig must get the new property, or the drivers read nothing and go invalid
    for path in ("show_viewport", "show_render"):
        mod.driver_remove(path)
        d = mod.driver_add(path).driver
        d.type = "SCRIPTED"
        v = d.variables.new()
        v.name, v.type = "v", "SINGLE_PROP"
        v.targets[0].id, v.targets[0].data_path = rig, f'["{prop}"]'
        d.expression = expr  # last: setting it clears the "invalid" flag a too-early evaluation leaves


def paint(rig, name, rgb, select=None):
    """Bone colour in edit and pose mode (the pose colour overrides Gacha's); white when active."""
    for c in (rig.data.bones[name].color, rig.pose.bones[name].color):
        c.palette = "CUSTOM"
        c.custom.normal = rgb
        c.custom.select = select or [min(1.0, v + 0.35) for v in rgb]
        c.custom.active = (1.0, 1.0, 1.0)
