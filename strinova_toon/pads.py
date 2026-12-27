# SPDX-License-Identifier: GPL-3.0-or-later
"""Face controls for rigs made with Gacha Setup 3.9+. Gacha's own face panel is built for Neverness to Everness' key
names: on Strinova characters it drove 14-19 of their ~90 shape keys, with labels cut to 5 letters. It is replaced by
one named slider per key the character has, in labelled sections like Gacha Setup 3.8's: seen from the front, Eyes,
Pupils and Brows (each in Both / Right / Left) on the left of the face, Mouth (with the phonemes), Lips and
Head & Other (cheeks, nose, jaw, head...) on its right, clear of the lighting panel further right; plus the Blink
slider."""
import re
import bpy
import numpy as np
from . import face, common

SLIDER_LABEL, SLIDER_LABEL_DZ = 0.0052, 0.0065  # slider names: largest size, below the bar
LABEL_W = face.DX * 0.85  # their widest, leaving a gap to the next one
LABEL_ROOM = 0.012  # their two lines, below the bars' frame
BLINK = face.BLINK
ROOT = "FacePanel-Root"  # Gacha 3.9's panel, replaced
TEXT_WIRE = 2.0  # labels drawn thicker than the bars
COLORS = {"Eyes": (0.35, 0.75, 1.0), "Brows": (1.0, 0.75, 0.3), "Pupils": (0.55, 1.0, 0.6),
          "Mouth": (1.0, 0.45, 0.6), "Face": (0.8, 0.55, 1.0)}

# short English names for the pinyin and abbreviated ones (see face.SECTIONS for what each moves)
NAMES = {
    "biyan": "Close", "biyanb": "Close B", "dengyan": "Wide", "pingyan": "Flat", "pinyan": "Flat", "miyan": "Squint",
    "miyan2": "Squint 2", "xiaoyan": "Smile", "muyan": "Blank", "xiayanpi": "Lower lid", "neiyanjiao": "Inner corner",
    "waiyanjiao_up": "Outer up", "waiyanjiao_down": "Outer down", "yanjiao_up": "Corner up",
    "yanjiao_down": "Corner down", "=": "=_=", "eyeopen": "Open",
    "yamei": "Lower", "numei": "Angry", "tiaomei": "Raise", "bamei": "Sad", "cumei": "Frown", "meimaoup": "Up",
    "meimaodown": "Down", "mei_down": "Down",
    "tongkongbig": "Pupil big", "eyes_tk_big": "Pupil big", "eyes_tk_small": "Pupil small", "xitong": "Slit",
    "eyedouji": "Cross-eyed", "eye_up": "Up", "eye_down": "Down", "eye_l": "Left", "eye_r": "Right", "eye_left": "Left",
    "eye_right": "Right", "lightmove": "Light move", "lightbig": "Light big", "lightno": "No light",
    "eye_hl_down": "Light down", "eye_hl_shock": "Light shock",
    "smile": "Smile", "nosmile": "No smile", "nosmile2": "No smile 2", "nosmile3": "No smile 3", "sanjiao": "Triangle",
    "ganga": "Awkward", "tushetou1": "Tongue out", "tongue": "Tongue", "miaozui": "Cat", "mouthcat": "Cat",
    "zuijiao_up": "Corner up", "zuijiao_down": "Corner down", "zuijiao_out": "Corner out", "zuijiao_in": "Corner in",
    "zuozuijiaoup": "L corner up", "zuozuijiaodown": "L corner down", "youzuijiaoup": "R corner up",
    "youzuijiaodown": "R corner down", "mouth_up": "Up", "mouth_down": "Down", "mouth_big": "Big", "mouth_small": "Small",
    "mouthup": "Up", "mouthdown": "Down", "mouthbig": "Big", "uptooth": "Upper teeth", "downtooth": "Lower teeth",
    "jawdown": "Jaw down", "lipliner": "Lip line", "lipliner_big": "Lip line big",
    "gulian": "Puff", "bizi": "Nose", "nose": "Nose", "tou_up": "Head up", "tou_dwon": "Head down", "tou": "Head",
    "jaw": "Jaw", "mouth": "Mouth",
}


def _clean(key):
    return re.sub(r"^(el_|eb_|mth_)?(mph\d+_)?", "", key, flags=re.I)


def _base(key):
    """The key without its side: biyanL, mph48_biyan_L -> biyan."""
    return re.sub(r"_?[LR]$", "", _clean(key))


def label(key, sided=False):
    k = _base(key) if sided else _clean(key)
    name = NAMES.get(k.lower())
    if not name and not sided and face.side_of(key):  # gulianL -> Puff L, yi_L -> yi L
        name = f"{NAMES.get(_base(key).lower(), _base(key))} {key[-1]}"
    return name or k


def moving_keys(mesh):
    sk = mesh.data.shape_keys
    if not sk:
        return []
    n = len(mesh.data.vertices)
    base = np.empty(n * 3)
    sk.key_blocks[0].data.foreach_get("co", base)
    out = []
    for k in sk.key_blocks[1:]:
        a = np.empty(n * 3)
        k.data.foreach_get("co", a)
        if np.abs(a - base).max() > 0.0002:
            out.append(k.name)
    return out


def sort_keys(keys):
    """{block: keys}, one colour each: Eyes, Pupils, Brows, Mouth (mouth, lips, phonemes) and Face (the rest)."""
    out = {n: [] for n in COLORS}
    for k in keys:
        s = face.section_of(k)
        out["Mouth" if s in ("Mouth", "Lips", "Phonemes") else s if s in out else "Face"].append(k)
    return out


def wrap(s):
    """Two lines, split at the space nearest the middle."""
    i = min((i for i, c in enumerate(s) if c == " "), key=lambda i: abs(i - len(s) / 2))
    return s[:i] + "\n" + s[i + 1:]


# ---------- Gacha's panel out ----------
def remove_gacha_panel(context, rig, mesh):
    """Delete Gacha 3.9's face panel (bones, their drivers and widgets). Returns (top-left, parent) to build in its
    place, or None without one."""
    root = rig.data.bones.get(ROOT)
    if not root:
        return None
    names = {root.name} | {b.name for b in root.children_recursive}
    where, parent = root.head_local.copy(), root.parent.name if root.parent else None
    shapes = {rig.pose.bones[n].custom_shape for n in names} - {None}
    for idb in (mesh.data.shape_keys, mesh, rig):
        ad = idb and idb.animation_data
        for d in list(ad.drivers if ad else []):
            if any(t.id == rig and t.bone_target in names for v in d.driver.variables for t in v.targets):
                ad.drivers.remove(d)
    for k in mesh.data.shape_keys.key_blocks[1:]:
        k.value = 0.0  # a removed driver leaves its last value
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for n in names:
        rig.data.edit_bones.remove(rig.data.edit_bones[n])
    bpy.ops.object.mode_set(mode="OBJECT")
    used = {pb.custom_shape for o in bpy.data.objects if o.type == "ARMATURE" for pb in o.pose.bones}
    for s in shapes - used:
        bpy.data.objects.remove(s)
    for c in list(rig.data.collections_all):
        if c.name == "Face (Secondary)" and not c.bones and not c.children:
            rig.data.collections.remove(c)
    return where, parent


# ---------- build ----------
def build(context, rig, mesh):
    """Replace Gacha 3.9's face panel by our sliders. Returns the number of keys they drive."""
    placed = remove_gacha_panel(context, rig, mesh)
    ad = mesh.data.shape_keys and mesh.data.shape_keys.animation_data
    others = {d.data_path for d in ad.drivers} if ad else set()  # driven by something else (Gacha's eye tracking): left alone
    keys = [k for k in moving_keys(mesh) if f'key_blocks["{k}"].value' not in others]
    if not keys or not placed:
        return 0
    (_, _, oz), parent = placed
    return add_sliders(context, rig, mesh, sort_keys(keys), oz, parent)


def add_sliders(context, rig, mesh, groups, top, parent):
    """One slider per key ({"Eyes": keys, "Pupils": keys...}), laid out like Gacha Setup 3.8's
    (face.arrange_face: eyes left of the face, mouth and lips right), plus the Blink slider. Returns the number of keys
    they drive."""
    keys = [k for ks in groups.values() for k in ks]
    if not keys:
        return 0
    pad_of = {k: n for n, ks in groups.items() for k in ks}
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    bones = {}
    for k in keys:
        b = eb.new(f"CTRL-ST {_clean(k)}"[:63])
        b.head, b.tail, b.roll = (0, 0, top), (0, 0.005, top), 0.0  # +Y: local Z is the world's (arrange_face moves it)
        b.parent, b.use_deform = eb.get(parent) if parent else None, False
        bones[b.name] = k
    bpy.ops.object.mode_set(mode="OBJECT")
    sk = mesh.data.shape_keys
    for n, k in bones.items():
        pb = rig.pose.bones[n]
        pb.lock_location, pb.lock_rotation, pb.lock_scale = (True, True, False), (True,) * 3, (True,) * 3
        _limit(pb, 0, 0, 0, face.SLIDER_TRAVEL)
        old = sk.animation_data and sk.animation_data.drivers.find(f'key_blocks["{k}"].value')
        if old:
            sk.animation_data.drivers.remove(old)
        d = sk.key_blocks[k].driver_add("value").driver
        d.type = "SCRIPTED"
        _var(d, "z", rig, n, "LOC_Z")
        d.expression = f"z / {face.SLIDER_TRAVEL}"
    face.add_blink(context, rig, mesh, only=set(bones))
    face.arrange_face(context, rig, mesh, only=set(bones) | {BLINK})
    # each slider's name under it (Gacha 3.8's come from its panel; these are ours)
    # eye, pupil and brow sections are split by side (Right / Left): there the name drops it; mouth ones keep it (Mouth L)
    names = {n: label(k, sided=pad_of[k] in face.SIDED and bool(face.side_of(k))) for n, k in bones.items()}
    if BLINK in rig.data.bones:
        names[BLINK] = "Blink"
    def fits(t):  # one line if it fits between two sliders, else two
        w = face.text_widget(t)
        width = max(v.co.x for v in w.data.vertices) - min(v.co.x for v in w.data.vertices)
        return w if width * SLIDER_LABEL <= LABEL_W or " " not in t else face.text_widget(wrap(t))
    texts = {n: fits(t) for n, t in names.items()}
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones
    for n in texts:
        e = eb.new(f"LABEL-ST {n}"[:63])  # (arrange_face's own labels: Eyes, Both, Right, Left)
        h = eb[n].head
        e.head, e.tail = (h.x, h.y, h.z - SLIDER_LABEL_DZ), (h.x, h.y - 0.005, h.z - SLIDER_LABEL_DZ)  # -Y: see text_widget
        e.parent, e.use_deform = eb[n].parent, False
        for c in eb[n].collections:
            c.assign(e)
    frames = [e.name for e in eb if e.name.startswith("FRAME-ST ")]
    for n in frames:  # arrange_face frames the bars only: room for the names under the last row
        eb[n].head.z -= LABEL_ROOM / 2
        eb[n].tail.z -= LABEL_ROOM / 2
    bpy.ops.object.mode_set(mode="OBJECT")
    for n in frames:
        s = rig.pose.bones[n].custom_shape_scale_xyz
        rig.pose.bones[n].custom_shape_scale_xyz = (s[0], s[1], s[2] + LABEL_ROOM)
    for n, wgt in texts.items():
        width = max(v.co.x for v in wgt.data.vertices) - min(v.co.x for v in wgt.data.vertices)
        pb = rig.pose.bones[f"LABEL-ST {n}"[:63]]
        pb.custom_shape, pb.use_custom_shape_bone_size = wgt, False
        pb.custom_shape_scale_xyz = (min(SLIDER_LABEL, LABEL_W / max(width, 1e-6)),) * 3  # fits between sliders
        pb.lock_location = pb.lock_rotation = pb.lock_scale = (True, True, True)
        pb.bone.hide_select = True
    # one colour per block (arrange_face paints a colour per section), its texts brighter and thicker
    color = {n: pad_of[k] for n, k in bones.items()} | {BLINK: "Eyes", "izquierda": "Eyes", "derecha": "Mouth",
                                                        "Eyes": "Eyes", "Pupils": "Pupils", "Brows": "Brows",
                                                        "Mouth": "Mouth", "Lips": "Mouth", "Head": "Face"}
    for pb in rig.pose.bones:
        n = pb.name
        kind, _, rest = n.partition("-ST ")
        if kind not in ("CTRL", "GUIDE", "FRAME", "LABEL"):
            continue
        pad = color.get(n) or color.get(rest) or color.get(rest.split(" ")[0])  # slider, its guide / name, a section
        if pad:
            common.paint(rig, n, bright(COLORS[pad]) if kind == "LABEL" else COLORS[pad])
            if kind == "LABEL":
                pb.custom_shape_wire_width = TEXT_WIRE
    return len(bones)


def bright(rgb):
    """The labels' colour: the pad's, towards white."""
    return tuple(0.55 + 0.45 * c for c in rgb)


def _limit(pb, x0, x1, z0, z1):
    for c in list(pb.constraints):
        pb.constraints.remove(c)
    c = pb.constraints.new("LIMIT_LOCATION")
    c.owner_space, c.use_transform_limit = "LOCAL", True
    c.use_min_x = c.use_max_x = c.use_min_z = c.use_max_z = True
    c.min_x, c.max_x, c.min_z, c.max_z = x0, x1, z0, z1


def _var(d, name, rig, bone, axis):
    v = d.variables.new()
    v.name, v.type = name, "TRANSFORMS"
    t = v.targets[0]
    t.id, t.bone_target, t.transform_type, t.transform_space = rig, bone, axis, "LOCAL_SPACE"
