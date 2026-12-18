# SPDX-License-Identifier: GPL-3.0-or-later
"""Face controls for rigs made with Gacha Setup 3.9+. Gacha's own face panel is built for Neverness to Everness' key
names: on Strinova characters it drove 14-19 of their ~90 shape keys, with labels cut to 5 letters. It is replaced by
controls built from the keys each character has. Seen from the front, the eyes' on the left of the face, the mouth's
on its right (clear of the lighting panel further right):
- Eyes, Mouth (with the phonemes) and Lips: one named slider per key in labelled sections, like Gacha Setup 3.8's
  (the eyes' in Both / Right / Left), plus the Blink slider.
- Brows pad: one column per expression; the middle row moves both sides, the top row only the character's left,
  the bottom row only its right. The first column is the rest (nothing).
- Pupils and Face (cheeks, nose, jaw, head...) pads: the knob rests in a neutral centre. Pupils: up / down / left /
  right where they look. Face: each key sits towards where it moves the face (seen from the front: the jaw below, a
  cheek on its side).
A key is 1 at its cell and fades over one cell into its neighbours (Gacha's pads work the same way). Each pad has a
strength bar (resting at the top: full) to dose whatever its knob picks.
shortcut: one key at a time per pad (two neighbours while between cells); combining two expressions of the same pad
needs keyframes or the Blender shape key list."""
import re
import bpy
import numpy as np
from math import ceil, pi
from mathutils import Matrix, Vector
from . import face, common

CELL = 0.028  # pad cell (m)
TEXT = 0.0062  # largest cell label (long ones wrap onto two lines, then shrink to fit)
TITLE_SIZE, TITLE_H = 0.013, 0.022  # pad title and the band it takes above the grid
ROW_W = 0.03  # left band of the Brows pad with its row names
STRENGTH_DX, STRENGTH_TRAVEL = 0.018, 2 * CELL  # strength bar right of the pad: from 1 (top, rest) to 0
GAP = 0.025  # between pads
FACE_PAD_DX = 0.06  # the Face pad, right of the mouth sliders' left edge
KNOB_SIZE = 0.007
SLIDER_LABEL, SLIDER_LABEL_DZ = 0.0052, 0.0065  # eye slider names: largest size, below the bar
LABEL_W = face.DX * 0.85  # their widest, leaving a gap to the next one
LABEL_ROOM = 0.012  # their two lines, below the bars' frame
BLINK = face.BLINK
ROOT = "FacePanel-Root"  # Gacha 3.9's panel, replaced
TEXT_WIRE = 2.0  # labels drawn thicker than the grid
COLORS = {"Eyes": (0.35, 0.75, 1.0), "Brows": (1.0, 0.75, 0.3), "Pupils": (0.55, 1.0, 0.6),
          "Mouth": (1.0, 0.45, 0.6), "Face": (0.8, 0.55, 1.0)}
SIDED = ("Brows",)
SLIDERS = ("Eyes", "Mouth")  # sliders, not pads
ROWS = ((1, "Left"), (0, "Both"), (-1, "Right"))  # the character's sides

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
PUPIL_DIRS = {r"^eye_up$": (0, 1), r"^eye_down$": (0, -1)}  # left / right: measured, see _pupil_cells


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


def sort_pads(keys):
    pads = {n: [] for n in COLORS}
    for k in keys:
        s = face.section_of(k)
        if s in ("Mouth", "Lips", "Phonemes"):  # Eyes and Mouth: sliders, see build
            pads["Mouth"].append(k)
        elif s in ("Eyes", "Brows", "Pupils"):
            pads[s].append(k)
        else:
            pads["Face"].append(k)
    return pads


def _spatial_cells(rig, mesh, keys, rank):
    """{cell: [key]}: each key in the free cell nearest to where it moves the face, seen from the front (its mean shift,
    the 75th percentile reaching the grid's edge); keys placed in `rank` order, so the common ones get their spot."""
    r = 1
    while (2 * r + 1) ** 2 - 1 < len(keys):
        r += 1
    shift = {k: _shift(rig, mesh, k) or (0.0, 0.0) for k in keys}
    reach = np.percentile([np.hypot(*v) for v in shift.values()], 75) or 1.0
    free = [(gx, gz) for gx in range(-r, r + 1) for gz in range(-r, r + 1) if (gx, gz) != (0, 0)]
    cells = {}
    for k in sorted(keys, key=rank):
        tx, tz = (float(np.clip(v / reach * r, -r, r)) for v in shift[k])
        c = min(free, key=lambda c: ((c[0] - tx) ** 2 + (c[1] - tz) ** 2, max(abs(c[0]), abs(c[1]))))
        free.remove(c)
        cells[c] = [k]
    return cells


def _ring_cells(n):
    """Cells around (0, 0), nearest ring first; in a ring: up, right, down, left, then the rest clockwise."""
    cells, r = [], 1
    while len(cells) < n:
        ring = [(gx, gz) for gx in range(-r, r + 1) for gz in range(-r, r + 1) if max(abs(gx), abs(gz)) == r]
        ring.sort(key=lambda c: ((abs(c[0]) + abs(c[1])) != r, (np.arctan2(c[0], c[1]) + 2 * pi) % (2 * pi)))
        cells += ring
        r += 1
    return cells[:n]


def layout(rig, mesh, name, keys):
    """{(gx, gz): [keys]} and the row names (sided pads) of one pad."""
    cells = {}
    if name in SIDED:
        side = face.slider_sides(rig, mesh, {k: (0, k) for k in keys})
        pairs, single = {}, []
        for k in keys:
            if side[k]:
                pairs.setdefault(_base(k), {})[side[k]] = k
            else:
                single.append(k)
        cols = sorted((b for b, p in pairs.items() if len(p) == 2), key=str.lower)
        single += [k for b, p in pairs.items() if len(p) != 2 for k in p.values()]  # a side without its pair
        for x, b in enumerate(cols, 1):
            cells[(x, 1)], cells[(x, 0)], cells[(x, -1)] = [pairs[b]["L"]], [pairs[b]["L"], pairs[b]["R"]], [pairs[b]["R"]]
        for x, k in enumerate(sorted(single, key=str.lower), len(cols) + 1):
            cells[(x, 0)] = [k]
        return cells, {c: label(ks[0], sided=len(ks) == 2) for c, ks in cells.items() if c[1] == 0}  # rows: named once
    if name == "Pupils":
        fixed = {}
        for k in keys:
            c = _clean(k).lower()
            d = next((v for p, v in PUPIL_DIRS.items() if re.match(p, c)), None)
            if d is None and re.match(r"^eye_(l|r|left|right)$", c):  # where the pupils go, seen from the front
                v = _shift(rig, mesh, k)
                d = (1 if v[0] > 0 else -1, 0) if v else None
            if d and d not in fixed:
                fixed[d] = k
        rest = sorted((k for k in keys if k not in fixed.values()), key=lambda k: _clean(k).lower())
        free = [c for c in _ring_cells(len(rest) + len(fixed) + 4) if c not in fixed]
        cells = {c: [k] for c, k in fixed.items()} | {c: [k] for c, k in zip(free, rest)}
    else:
        cells = _spatial_cells(rig, mesh, keys, lambda k: _clean(k).lower())
    return cells, {c: label(ks[0]) for c, ks in cells.items()}


def _shift(rig, mesh, key):
    """(x, z): where `key` moves the mesh on average, seen from the front (+x = the character's left = the viewer's
    right, +z up), or None if it moves nothing."""
    sk = mesh.data.shape_keys
    n = len(mesh.data.vertices)
    a, b = np.empty(n * 3), np.empty(n * 3)
    sk.key_blocks[key].data.foreach_get("co", a)
    sk.key_blocks[key].relative_key.data.foreach_get("co", b)
    d = (a - b).reshape(-1, 3)
    w = np.linalg.norm(d, axis=1)
    if w.max() < 0.0002:
        return None
    m = np.array(rig.matrix_world.inverted() @ mesh.matrix_world)[:3, :3]
    v = np.average(d @ m.T, axis=0, weights=w)  # the key's own shift, not where it is on the face
    return float(v[0]), float(v[2])


# ---------- widgets ----------
_TEXTS = {}


def _text(text):
    """Outline of `text`, centred, 1 unit tall-ish, in the XZ plane: (verts, edges, width)."""
    if text not in _TEXTS:
        cu = bpy.data.curves.new("ST pad text", "FONT")
        cu.body, cu.align_x, cu.align_y, cu.fill_mode = text, "CENTER", "CENTER", "NONE"
        tmp = bpy.data.objects.new("ST pad text", cu)
        bpy.context.scene.collection.objects.link(tmp)
        me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        bpy.data.objects.remove(tmp)
        bpy.data.curves.remove(cu)
        v = [(c.x, 0.0, c.y) for c in (x.co for x in me.vertices)]
        e = [tuple(x.vertices) for x in me.edges]
        bpy.data.meshes.remove(me)
        xs = [p[0] for p in v] or [0.0]
        _TEXTS[text] = (v, e, max(xs) - min(xs))
    return _TEXTS[text]


class Board:
    """Lines and texts of one pad, in its board bone's space (+Y bone: local X, Z = world X, Z). The texts go in their
    own widget, so they can be drawn brighter and thicker."""

    def __init__(self):
        self.v, self.e, self.tv, self.te = [], [], [], []

    def line(self, *pts):
        i = len(self.v)
        self.v += [(x, 0.0, z) for x, z in pts]
        self.e += [(i + j, i + j + 1) for j in range(len(pts) - 1)]

    def rect(self, x0, z0, x1, z1):
        self.line((x0, z0), (x1, z0), (x1, z1), (x0, z1), (x0, z0))

    def text(self, s, x, z, size, width=None):
        v, e, w = _text(s)
        if width and w * size > width and " " in s:  # Lower teeth -> Lower / teeth, raised to stay in its cell
            v, e, w = _text(wrap(s))
            z += size * 0.6
        if width and w * size > width:
            size = width / w
        i = len(self.tv)
        self.tv += [(x + p[0] * size, 0.0, z + p[2] * size) for p in v]
        self.te += [(a + i, b + i) for a, b in e]

    def widget(self, name, texts=False):
        me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
        me.clear_geometry()
        me.from_pydata(*((self.tv, self.te) if texts else (self.v, self.e)), [])
        return bpy.data.objects.get(name) or bpy.data.objects.new(name, me)


def wrap(s):
    """Two lines, split at the space nearest the middle."""
    i = min((i for i, c in enumerate(s) if c == " "), key=lambda i: abs(i - len(s) / 2))
    return s[:i] + "\n" + s[i + 1:]


def _knob_widget():
    return _square("WGT-ST_pad_knob", 1.0)


def _square(name, s):
    h = s / 2
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata([(-h, 0, -h), (h, 0, -h), (h, 0, h), (-h, 0, h), (0, 0, -h * 0.4), (0, 0, h * 0.4), (-h * 0.4, 0, 0), (h * 0.4, 0, 0)],
                   [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (6, 7)], [])
    return bpy.data.objects.get(name) or bpy.data.objects.new(name, me)


def _bar_widget():
    name = "WGT-ST_pad_bar"
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    me.clear_geometry()
    me.from_pydata([(-0.5, 0, -0.15), (0.5, 0, -0.15), (0.5, 0, 0.15), (-0.5, 0, 0.15)], [(0, 1), (1, 2), (2, 3), (3, 0)], [])
    return bpy.data.objects.get(name) or bpy.data.objects.new(name, me)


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
    """Replace Gacha 3.9's face panel by eye and mouth sliders and three pads. Returns the number of keys they drive."""
    placed = remove_gacha_panel(context, rig, mesh)
    ad = mesh.data.shape_keys and mesh.data.shape_keys.animation_data
    others = {d.data_path for d in ad.drivers} if ad else set()  # driven by something else (Gacha's eye tracking): left alone
    keys = [k for k in moving_keys(mesh) if f'key_blocks["{k}"].value' not in others]
    if not keys or not placed:
        return 0
    (ox, _, oz), parent = placed
    groups = sort_pads(keys)
    sliders = add_sliders(context, rig, mesh, {n: groups.pop(n) for n in SLIDERS}, oz, parent)
    root = rig.data.bones.get("Face-Root")
    mid = root.head_local.x if root else 0.0

    def below(side):  # under the sliders' outer frame on that side of the face (face.arrange_face)
        f = rig.pose.bones.get(f"FRAME-ST {side}")
        return f.head.z - f.custom_shape_scale_xyz[2] / 2 - GAP if f else oz
    plans = []
    for name, ks in groups.items():
        if ks:
            cells, labels = layout(rig, mesh, name, ks)
            xs, zs = [c[0] for c in cells] + [0], [c[1] for c in cells] + [0]
            if name in SIDED:
                zs += [-1, 1]
            g = (min(xs), max(xs), min(zs), max(zs))
            w = (g[1] - g[0] + 1) * CELL + (ROW_W if name in SIDED else 0) + 2 * STRENGTH_DX
            h = TITLE_H + (g[3] - g[2] + 1) * CELL
            plans.append(dict(name=name, cells=cells, labels=labels, grid=g, w=w, h=h))
    # seen from the front: pupils left of the eye sliders and brows under both; face under the mouth's, a bit right
    pad = {p["name"]: p for p in plans}
    eyes = rig.pose.bones.get("FRAME-ST izquierda")
    left_top = below("izquierda")
    if "Pupils" in pad:
        p = pad["Pupils"]
        right = eyes.head.x - eyes.custom_shape_scale_xyz[0] / 2 - GAP if eyes else mid - face.FACE_HALF
        p["x"], p["z"] = right - p["w"], oz
        left_top = min(left_top, oz - p["h"] - GAP)
    if "Brows" in pad:
        pad["Brows"]["x"], pad["Brows"]["z"] = mid - face.FACE_HALF - pad["Brows"]["w"], left_top
    if "Face" in pad:
        pad["Face"]["x"], pad["Face"]["z"] = mid + face.FACE_HALF + FACE_PAD_DX, below("derecha")

    face_coll = rig.data.collections_all.get("Face") or rig.data.collections.new("Face")
    context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb = rig.data.edit_bones

    def new(n, x, z):
        b = eb.get(n) or eb.new(n)
        b.head, b.tail, b.roll = (x, 0, z), (x, 0.005, z), 0.0  # +Y: local X, Z are the world's
        b.parent, b.use_deform = eb[parent] if parent else None, False
        for c in list(b.collections):
            c.unassign(b)
        face_coll.assign(b)
        return b.name

    for p in plans:
        g = p["grid"]
        gx0 = p["x"] + (ROW_W if p["name"] in SIDED else 0)
        top = p["z"] - TITLE_H
        p["cell"] = lambda gx, gz, gx0=gx0, top=top, g=g: (gx0 + (gx - g[0] + 0.5) * CELL, top - (g[3] - gz + 0.5) * CELL)
        p["board"] = new(f"BOARD-ST Pad {p['name']}", p["x"], p["z"])
        p["texts"] = new(f"LABEL-ST Pad {p['name']}", p["x"], p["z"])
        p["knob"] = new(f"CTRL-ST Pad {p['name']}", *p["cell"](0, 0))
        sx = gx0 + (g[1] - g[0] + 1) * CELL + STRENGTH_DX
        p["strength"] = new(f"CTRL-ST Pad {p['name']} Strength", sx, top - CELL * 0.5)
        p["sx"] = sx
    bpy.ops.object.mode_set(mode="OBJECT")

    knob, bar = _knob_widget(), _bar_widget()
    driven = {}
    for p in plans:
        g, name = p["grid"], p["name"]
        b = Board()
        bx, bz = p["x"], p["z"]  # board bone: drawn relative to it
        rel = lambda x, z: (x - bx, z - bz)
        gx0 = bx + (ROW_W if name in SIDED else 0)
        top = bz - TITLE_H
        x1, z1 = gx0 + (g[1] - g[0] + 1) * CELL, top - (g[3] - g[2] + 1) * CELL
        b.text(name, *rel(gx0 + (x1 - gx0) / 2, bz - TITLE_H / 2), TITLE_SIZE)
        b.rect(*rel(gx0, z1), *rel(x1, top))
        for gx in range(g[0] + 1, g[1] + 1):
            x = gx0 + (gx - g[0]) * CELL
            b.line(rel(x, z1), rel(x, top))
        for gz in range(g[2] + 1, g[3] + 1):
            z = top - (g[3] - gz + 1) * CELL
            b.line(rel(gx0, z), rel(x1, z))
        for c, text in p["labels"].items():
            cx, cz = p["cell"](*c)
            b.text(text, *rel(cx, cz - CELL * 0.26), TEXT, CELL * 0.92)
        if name in SIDED:  # the one-sided cells of each column: marked, the others stay empty
            for (gx, gz), ks in p["cells"].items():
                if gz:
                    cx, cz = p["cell"](gx, gz)
                    b.text("L" if gz > 0 else "R", *rel(cx, cz - CELL * 0.28), TEXT)
        cx, cz = p["cell"](0, 0)
        b.rect(*rel(cx - CELL * 0.12, cz - CELL * 0.12), *rel(cx + CELL * 0.12, cz + CELL * 0.12))  # the rest
        if name in SIDED:
            for gz, text in ROWS:
                b.text(text, *rel(bx + ROW_W / 2, p["cell"](0, gz)[1]), TEXT, ROW_W * 0.9)
        st_top = top - CELL * 0.5
        b.line(rel(p["sx"], st_top), rel(p["sx"], st_top - STRENGTH_TRAVEL))
        b.line(rel(p["sx"] - 0.004, st_top - STRENGTH_TRAVEL), rel(p["sx"] + 0.004, st_top - STRENGTH_TRAVEL))
        b.text("Strength", *rel(p["sx"], st_top + CELL * 0.35), TEXT * 0.8, STRENGTH_DX * 1.8)
        board = rig.pose.bones[p["board"]]
        board.custom_shape = b.widget(f"WGT-ST_pad_{rig.name}_{name}")
        board.use_custom_shape_bone_size = False
        board.lock_location = board.lock_rotation = board.lock_scale = (True, True, True)
        board.bone.hide_select = True  # decoration: clicks go to the knobs
        texts = rig.pose.bones[p["texts"]]
        texts.custom_shape = b.widget(f"WGT-ST_pad_{rig.name}_{name}_text", texts=True)
        texts.use_custom_shape_bone_size, texts.custom_shape_wire_width = False, TEXT_WIRE
        texts.lock_location = texts.lock_rotation = texts.lock_scale = (True, True, True)
        texts.bone.hide_select = True
        common.paint(rig, p["board"], COLORS[name])
        common.paint(rig, p["texts"], bright(COLORS[name]))

        k = rig.pose.bones[p["knob"]]
        k.custom_shape, k.custom_shape_scale_xyz, k.use_custom_shape_bone_size = knob, (KNOB_SIZE,) * 3, False
        k.lock_location, k.lock_rotation, k.lock_scale = (False, True, False), (True,) * 3, (True,) * 3
        _limit(k, g[0] * CELL, g[1] * CELL, g[2] * CELL, g[3] * CELL)
        s = rig.pose.bones[p["strength"]]
        s.custom_shape, s.custom_shape_scale_xyz, s.use_custom_shape_bone_size = bar, (0.012,) * 3, False
        s.lock_location, s.lock_rotation, s.lock_scale = (True, True, False), (True,) * 3, (True,) * 3
        _limit(s, 0, 0, -STRENGTH_TRAVEL, 0)
        for n in (p["knob"], p["strength"]):
            common.paint(rig, n, COLORS[name])
        for c, ks in p["cells"].items():
            for key in ks:
                driven.setdefault(key, []).append((p, c))
    sk = mesh.data.shape_keys
    ad = sk.animation_data or sk.animation_data_create()
    for key, uses in driven.items():
        path = f'key_blocks["{key}"].value'
        old = ad.drivers.find(path)
        if old:
            ad.drivers.remove(old)
        d = sk.key_blocks[key].driver_add("value").driver
        d.type = "SCRIPTED"
        p = uses[0][0]
        for vn, bone, axis in (("x", p["knob"], "LOC_X"), ("z", p["knob"], "LOC_Z"), ("s", p["strength"], "LOC_Z")):
            _var(d, vn, rig, bone, axis)
        terms = " + ".join(f"max(0, 1 - abs(x / {CELL} - {gx})) * max(0, 1 - abs(z / {CELL} - {gz}))" for _, (gx, gz) in uses)
        d.expression = f"({terms}) * (1 + s / {STRENGTH_TRAVEL})"
    return len(driven) + sliders


def add_sliders(context, rig, mesh, groups, top, parent):
    """One slider per eye and mouth key ({"Eyes": keys, "Mouth": keys}), laid out like Gacha Setup 3.8's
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
    # eye sections are split by side (Right / Left): there the name drops it; mouth ones keep it (Mouth L)
    names = {n: label(k, sided=pad_of[k] == "Eyes" and bool(face.side_of(k))) for n, k in bones.items()}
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
    # one colour per block, eyes or mouth (arrange_face paints a colour per section), its texts brighter and thicker
    color = {n: pad_of[k] for n, k in bones.items()} | {BLINK: "Eyes", "izquierda": "Eyes", "derecha": "Mouth",
                                                        "Eyes": "Eyes", "Mouth": "Mouth", "Lips": "Mouth"}
    for pb in rig.pose.bones:
        n = pb.name
        kind, _, rest = n.partition("-ST ")
        if kind not in ("CTRL", "GUIDE", "FRAME", "LABEL") or rest.startswith("Pad "):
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
