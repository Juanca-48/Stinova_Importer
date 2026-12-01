# SPDX-License-Identifier: GPL-3.0-or-later
"""Toon lights: Blender lights (point, spot, area, sun) added from the panel that light only their character, with
the toon cut, and optionally only some of its parts (hair, face, skin, clothes) or as a shadow (darkening). They
light nothing else: the set is lit with ordinary lights. A slit of light on the cheek, a passing flame, the bars
of a shadow across the face.

How: drivers copy each light's place (world location, rotation as a quaternion, scale), colour, power, reach and
shape into the character mesh's custom properties (st_x<n>_*), which the shader reads as object attributes and
works out per pixel from the surface's position. Nothing per vertex: EEVEE allows a material only a few mesh
attributes, and three per light went over it. Each slot is a small shader group chained after the toon colour.
The paper version and a weapon in the character's hand follow its toon lights (follow), as they follow its panel.
shortcut: no cast shadows (nothing blocks a light) and SLOTS lights per character. Revisit if wanted."""
from math import cos, sin, tau
import bpy
from mathutils import Vector
from . import shading
from .shading import node, sock, math, vmath, mix_rgb, soft_step, packed
from .common import rpt_

SLOTS = 4
KINDS = {"POINT": 0, "SUN": 1, "SPOT": 2, "AREA": 3}  # = the numbers a driver reads from Light.type
PARTS = (("ALL", "All", "The whole character", 0), ("HAIR", "Hair", "Only the hair", 1),
         ("FACE", "Face", "Only the face", 2), ("SKIN", "Skin", "Only the skin", 3),
         ("CLOTHES", "Clothes", "Only the clothes and the rest", 4))
BONE = "ST Toon Light {}"  # its control in the rig ("Lighting" bone collection): the light follows it
BONE_LENGTH = 0.12
PLACE = (0.0, -1.0, 1.5)  # where a new light appears, in the rig's rest space under its root: 1 m in front, 1.5 m up
TINT = 0.6  # how much a light's hue tints what it lights, over the brightening (1: fully its colour)
SLOT_KEY = "st_toon_light_{}"  # on the character's mesh: the light in each slot
CHANNELS = ("a", "b", "c", "col", "p", "q", "s")  # st_x<n>_<channel>: what the shader reads of each light


def part_of(name, is_face):
    """A material's part for the toon lights' filter (the numbers of PARTS)."""
    n = name.lower()
    if is_face or any(k in n for k in ("face", "eye", "brow", "mouth", "teeth", "tongue")):
        return 2
    if "hair" in n:
        return 1
    return 3 if "skin" in n else 4


# ---------- shader ----------
def _fade(nt, value, start, end, x, y):
    """1 up to `start`, 0 from `end`, smoothly."""
    mr = node(nt, "ShaderNodeMapRange", x, y, clamp=True, interpolation_type="SMOOTHSTEP")
    nt.links.new(value, mr.inputs["Value"])
    for sock_name, v in (("From Min", start), ("From Max", end)):
        if isinstance(v, (int, float)):
            mr.inputs[sock_name].default_value = v
        else:
            nt.links.new(v, mr.inputs[sock_name])
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = 1.0, 0.0
    return mr.outputs["Result"]


def _is(nt, value, k, x, y):
    n = node(nt, "ShaderNodeMath", x, y, operation="COMPARE")
    nt.links.new(value, n.inputs[0])
    n.inputs[1].default_value, n.inputs[2].default_value = float(k), 0.1
    return n.outputs[0]


def slot_group(i):
    """One light slot: the colour in, plus this light's toon light (or times its shadow colour)."""
    ng, built = shading.shared_group(f"ST Toon Light {i + 1}", "ShaderNodeTree")
    if built:
        return ng
    sock(ng, "Color", "OUTPUT", "NodeSocketColor")
    sock(ng, "Color", "INPUT", "NodeSocketColor", (1, 1, 1, 1))
    sock(ng, "Base Color", "INPUT", "NodeSocketColor", (1, 1, 1, 1))
    sock(ng, "Normal", "INPUT", "NodeSocketVector").hide_value = True
    sock(ng, "Part", "INPUT", "NodeSocketFloat", 0.0)
    nt = ng
    gi, go = node(nt, "NodeGroupInput", -1600, 0), node(nt, "NodeGroupOutput", 1600, 0)

    def xyz(v, x, y):
        s = node(nt, "ShaderNodeSeparateXYZ", x, y)
        nt.links.new(v, s.inputs[0])
        return s.outputs

    def turn(q, w, v, x, y):
        """v rotated by the quaternion (q, w): v + 2w (q x v) + 2 q x (q x v)."""
        t = node(nt, "ShaderNodeVectorMath", x, y, operation="SCALE")
        nt.links.new(vmath(nt, "CROSS_PRODUCT", q, v, x - 150, y).outputs[0], t.inputs[0])
        t.inputs["Scale"].default_value = 2.0
        wt = node(nt, "ShaderNodeVectorMath", x + 150, y, operation="SCALE")
        nt.links.new(t.outputs[0], wt.inputs[0])
        nt.links.new(w, wt.inputs["Scale"])
        return vmath(nt, "ADD", vmath(nt, "ADD", v, wt.outputs[0], x + 300, y).outputs[0],
                     vmath(nt, "CROSS_PRODUCT", q, t.outputs[0], x + 150, y - 150).outputs[0], x + 450, y).outputs[0]

    here = node(nt, "ShaderNodeNewGeometry", -1800, 400).outputs["Position"]
    at = packed(nt, f"st_x{i}_p", -1800, 250)[0]
    q, w = packed(nt, f"st_x{i}_q", -1800, 100)
    size = packed(nt, f"st_x{i}_s", -1800, -50)[0]
    back = node(nt, "ShaderNodeVectorMath", -1600, 100, operation="SCALE")  # the inverse rotation: -q
    nt.links.new(q, back.inputs[0])
    back.inputs["Scale"].default_value = -1.0
    rel = vmath(nt, "SUBTRACT", here, at, -1600, 400).outputs[0]
    local = vmath(nt, "DIVIDE", turn(back.outputs[0], w, rel, -1400, 400), size, -900, 400).outputs[0]
    way = vmath(nt, "SUBTRACT", at, here, -1600, 250).outputs[0]
    up = node(nt, "ShaderNodeCombineXYZ", -1600, -200)
    up.inputs[2].default_value = 1.0
    axis = turn(q, w, up.outputs[0], -1400, -200)
    kind, strength, reach = xyz(packed(nt, f"st_x{i}_a", -1400, -200)[0], -1200, -200)
    edge, p1, p2 = xyz(packed(nt, f"st_x{i}_b", -1400, -400)[0], -1200, -400)
    part, mode, spread = xyz(packed(nt, f"st_x{i}_c", -1400, -600)[0], -1200, -600)
    colour = packed(nt, f"st_x{i}_col", -1400, -800)[0]
    edge = math(nt, "MAXIMUM", edge, 0.001, -1000, -400)
    is_sun = _is(nt, kind, 1, -1000, -200)
    # facing the light: the toon cut (a sun shines along its axis, the others from where they are)
    to_light = vmath(nt, "NORMALIZE", node(nt, "ShaderNodeMix", -1000, 100, data_type="VECTOR").outputs[1], None, -800, 100)
    mixer = to_light.inputs[0].links[0].from_node
    nt.links.new(is_sun, mixer.inputs["Factor"])
    nt.links.new(way, mixer.inputs[4])
    nt.links.new(axis, mixer.inputs[5])
    ndl = vmath(nt, "DOT_PRODUCT", vmath(nt, "NORMALIZE", gi.outputs["Normal"], None, -800, 300).outputs[0], to_light.outputs[0], -600, 200).outputs["Value"]
    facing = soft_step(nt, ndl, 0.0, 0.03, -400, 200)
    # where it reaches: up to its distance; a spot's cone, an area's beam (its size, opening with the spread)
    lx, ly, lz = xyz(local, -1200, 400)
    depth = math(nt, "MULTIPLY", lz, -1.0, -1000, 500)  # lights shine along their -Z
    dist = vmath(nt, "LENGTH", local, None, -1000, 650).outputs["Value"]
    in_reach = _fade(nt, dist, math(nt, "SUBTRACT", reach, edge, -800, 700), reach, -600, 650)
    side = math(nt, "SQRT", math(nt, "ADD", math(nt, "MULTIPLY", lx, lx, -1000, 850), math(nt, "MULTIPLY", ly, ly, -1000, 950), -800, 900), None, -600, 900)
    angle = math(nt, "ARCTAN2", side, depth, -400, 900)
    half = math(nt, "MULTIPLY", p1, 0.5, -600, 1050)
    inner = math(nt, "MULTIPLY", half, math(nt, "SUBTRACT", 1.0, math(nt, "MAXIMUM", p2, 0.01, -600, 1200), -400, 1200), -200, 1100)
    cone = _fade(nt, angle, inner, half, 0, 950)
    grow = math(nt, "MULTIPLY", math(nt, "MAXIMUM", depth, 0.0, -400, 1350), math(nt, "TANGENT", math(nt, "MULTIPLY", spread, 0.5, -600, 1450), None, -400, 1450), -200, 1400)
    hx = math(nt, "ADD", math(nt, "MULTIPLY", p1, 0.5, -200, 1550), grow, 0, 1500)
    hy = math(nt, "ADD", math(nt, "MULTIPLY", p2, 0.5, -200, 1700), grow, 0, 1650)
    bx = _fade(nt, math(nt, "ABSOLUTE", lx, None, 0, 1800), math(nt, "SUBTRACT", hx, edge, 200, 1550), hx, 400, 1550)
    by = _fade(nt, math(nt, "ABSOLUTE", ly, None, 0, 1950), math(nt, "SUBTRACT", hy, edge, 200, 1700), hy, 400, 1700)
    beam = math(nt, "MULTIPLY", math(nt, "MULTIPLY", bx, by, 600, 1600), math(nt, "GREATER_THAN", depth, 0.0, 400, 1850), 800, 1600)
    where = math(nt, "ADD", math(nt, "ADD", math(nt, "MULTIPLY", _is(nt, kind, 0, -200, 600), in_reach, 200, 600),
                                 math(nt, "MULTIPLY", math(nt, "MULTIPLY", _is(nt, kind, 2, -200, 800), in_reach, 200, 800), cone, 400, 800), 600, 700),
                 math(nt, "ADD", math(nt, "MULTIPLY", math(nt, "MULTIPLY", _is(nt, kind, 3, 600, 1000), in_reach, 800, 1000), beam, 1000, 1000),
                      is_sun, 1100, 900), 1200, 700)
    # only the chosen part (All: everything)
    ok = math(nt, "MAXIMUM", _is(nt, part, 0, -400, -600), node(nt, "ShaderNodeMath", -400, -750, operation="COMPARE").outputs[0], -200, -650)
    cmp = ok.node.inputs[1].links[0].from_node
    nt.links.new(part, cmp.inputs[0])
    nt.links.new(gi.outputs["Part"], cmp.inputs[1])
    cmp.inputs[2].default_value = 0.1
    reach_it = math(nt, "MULTIPLY", math(nt, "MULTIPLY", where, facing, 1300, 500), ok, 1400, 400)  # 0..1
    # light: the base colour tinted by it, screened over: brightens the lit side too without burning, flat, with a
    # clean edge like the character's own sun (adding it burnt to white). Shadow: tinted by its colour (dark darkens)
    target = mix_rgb(nt, "MULTIPLY", 1.0, gi.outputs["Base Color"], colour, 1300, 0, clamp=False)
    target = mix_rgb(nt, "MULTIPLY", 1.0, target, strength, 1400, 0)
    on = math(nt, "MULTIPLY", reach_it, mode, 1500, 200)
    lit = mix_rgb(nt, "SCREEN", on, gi.outputs["Color"], target, 1500, 0, clamp=False)
    # then its hue (its colour with the strongest channel at 1): a screen can't tint what is already near white, and an
    # orange light on white hair left it white
    rgb = node(nt, "ShaderNodeSeparateColor", 1300, -500)
    nt.links.new(colour, rgb.inputs[0])
    top = math(nt, "MAXIMUM", math(nt, "MAXIMUM", math(nt, "MAXIMUM", rgb.outputs[0], rgb.outputs[1], 1450, -500), rgb.outputs[2], 1600, -500), 0.001, 1750, -500)
    hue = mix_rgb(nt, "DIVIDE", 1.0, colour, top, 1900, -500, clamp=False)
    lit = mix_rgb(nt, "MULTIPLY", math(nt, "MULTIPLY", on, TINT, 1900, -350), lit, hue, 2050, 0, clamp=False)
    shade = math(nt, "MULTIPLY", math(nt, "MINIMUM", math(nt, "MULTIPLY", reach_it, strength, 1300, -200), 1.0, 1400, -200),
                 math(nt, "SUBTRACT", 1.0, mode, 1300, -350), 1450, -250)
    nt.links.new(mix_rgb(nt, "MULTIPLY", shade, lit, colour, 1550, -100, clamp=False), go.inputs["Color"])
    return ng


def chain(nt, col, base, normal, part, x, y):
    """The toon colour `col` through every light slot."""
    for i in range(SLOTS):
        g = node(nt, "ShaderNodeGroup", x + 200 * i, y, node_tree=slot_group(i))
        nt.links.new(col, g.inputs["Color"])
        nt.links.new(base, g.inputs["Base Color"])
        nt.links.new(normal, g.inputs["Normal"])
        nt.links.new(part, g.inputs["Part"])
        col = g.outputs["Color"]
    return col


# ---------- lights ----------
def lights(mesh):
    """The toon light in each slot of `mesh` (None: free)."""
    out = []
    for i in range(SLOTS):
        ob = mesh.get(SLOT_KEY.format(i))
        out.append(ob if isinstance(ob, bpy.types.Object) and ob.name in bpy.data.objects else None)
    return out


def _upgrade(mesh):
    """A character, its paper version or a weapon set up before the toon lights: its materials take the current
    groups (with the light slots). Only from the previous version, whose sockets are the same."""
    groups = {"ST Toon": (shading.build_toon_group(), shading.GROUP_VERSION),
              "ST Face": (shading.build_face_group(), shading.GROUP_VERSION),
              "ST Weapon": (shading.build_weapon_group(), shading.WEAPON_VERSION)}
    for slot in mesh.material_slots:
        if not slot.material or not slot.material.node_tree:
            continue
        for n in slot.material.node_tree.nodes:
            if n.type != "GROUP" or not n.node_tree:
                continue
            base = n.node_tree.name.split(" (v")[0]
            new, version = groups.get(base, (None, 0))
            if new and n.node_tree != new and n.node_tree.get("st_version") == version - 1:
                n.node_tree = new
            if new and n.node_tree == new and base != "ST Weapon" and not mesh.get("st_light_host"):  # paper: all
                n.inputs["Part"].default_value = part_of(slot.material.name, base == "ST Face")
    return True


def _head(mesh):
    arm = mesh.find_armature()
    for b in ("head", "DEF-spine.006", "Bip001-Head"):
        if arm and b in arm.pose.bones:
            return arm, arm.matrix_world @ arm.pose.bones[b].head
    return arm, mesh.matrix_world.translation + Vector((0, 0, 1.5))


def _bind(mesh, i, ob):
    """Drivers: the light's colour, power, reach and shape into the mesh's st_x<i>_* (by its current type)."""
    ld, kind = ob.data, ob.data.type
    # where it is, in the world: location, rotation (quaternion: x, y, z, w) and scale
    for name, channels, mode in (("p", ("LOC_X", "LOC_Y", "LOC_Z"), "AUTO"), ("q", ("ROT_X", "ROT_Y", "ROT_Z", "ROT_W"), "QUATERNION"),
                                 ("s", ("SCALE_X", "SCALE_Y", "SCALE_Z"), "AUTO")):
        prop = f"st_x{i}_{name}"
        mesh[prop] = [0.0] * len(channels)
        for k, ch in enumerate(channels):
            mesh.driver_remove(f'["{prop}"]', k)
            d = mesh.driver_add(f'["{prop}"]', k).driver
            d.type = "SCRIPTED"
            v = d.variables.new()
            v.name, v.type = "v", "TRANSFORMS"
            t = v.targets[0]
            t.id, t.transform_type, t.transform_space, t.rotation_mode = ob, ch, "WORLD_SPACE", mode
            d.expression = "v"
    mesh[f"st_x{i}_col"] = (1.0, 1.0, 1.0)
    for name in ("a", "b", "c"):
        mesh[f"st_x{i}_{name}"] = (0.0, 0.0, 0.0)
    L = lambda var, path: (var, ld, path)
    O = lambda var, path: (var, ob, path)
    reach = ("c * u + 1000 * (1 - u)", [L("c", "cutoff_distance"), L("u", "use_custom_distance")])
    size_y = ("y * ((s == 1) + (s == 3)) + x * ((s == 0) + (s == 2))", [L("x", "size"), L("y", "size_y"), L("s", "shape")])
    table = {  # (expression, variables) per channel; a number: fixed
        "a": [float(KINDS[kind]), ("e" if kind == "SUN" else "e / 1000", [L("e", "energy")]), 0.0 if kind == "SUN" else reach],
        "b": [("w", [O("w", "st_toon_edge")]),
              ("s", [L("s", "spot_size")]) if kind == "SPOT" else ("x", [L("x", "size")]) if kind == "AREA" else 0.0,
              ("b", [L("b", "spot_blend")]) if kind == "SPOT" else size_y if kind == "AREA" else 0.0],
        "c": [("p", [O("p", "st_toon_part")]), ("1 - h", [O("h", "st_toon_shadow")]),
              ("s", [L("s", "spread")]) if kind == "AREA" else 0.0],
        "col": [(f"c", [L("c", f"color[{k}]")]) for k in range(3)],
    }
    for name, channels in table.items():
        prop = f'["st_x{i}_{name}"]'
        for k, ch in enumerate(channels):
            mesh.driver_remove(prop, k)
            if isinstance(ch, float):
                arr = list(mesh[f"st_x{i}_{name}"])
                arr[k] = ch
                mesh[f"st_x{i}_{name}"] = arr
            else:
                shading._drive(mesh, prop, k, ch[0], ch[1])
    ob["st_toon_kind"] = kind


def _unbind(mesh, i):
    for name in CHANNELS:
        prop = f'["st_x{i}_{name}"]'
        if f"st_x{i}_{name}" in mesh:
            for k in range(len(mesh[f"st_x{i}_{name}"])):
                mesh.driver_remove(prop, k)
            del mesh[f"st_x{i}_{name}"]  # no property: the shader reads 0, the slot does nothing


def follow(mesh, host):
    """`mesh` (a paper version, a weapon in a hand) lit by `host`'s toon lights too: its st_x<n>_* copy the host's
    (drivers), so lights added, changed or removed later reach it. host None: none."""
    _upgrade(mesh)
    for i in range(SLOTS):
        for name in CHANNELS:
            key = f"st_x{i}_{name}"
            if key in mesh:
                for k in range(len(mesh[key])):
                    mesh.driver_remove(f'["{key}"]', k)
                del mesh[key]
            if host is not None and key in host:
                mesh[key] = list(host[key])
                for k in range(len(host[key])):
                    shading._drive(mesh, f'["{key}"]', k, "v", [("v", host, f'["{key}"][{k}]')])


def _refresh(mesh):
    """Its paper version and held weapons take its toon lights as they are now."""
    for o in bpy.data.objects:
        if o.type == "MESH" and o != mesh and (o.get("st_light_host") == mesh or o.get("st_weapon_host") == mesh):
            follow(o, mesh)


def _widget(kind):
    """The control's shape, in metres, along the bone (= where the light shines): a ring for a point, a cone for a
    spot, a slab for an area, rays for a sun."""
    ring = shading._circle(0.04, 16)
    if kind == "SPOT":
        verts = [(0, 0, 0)] + [(x, 0.12, z) for x, _, z in ring]
        edges = [(1 + k, 1 + (k + 1) % 16) for k in range(16)] + [(0, 1 + k) for k in (0, 4, 8, 12)]
    elif kind == "AREA":
        verts = [(-0.08, 0, -0.02), (0.08, 0, -0.02), (0.08, 0, 0.02), (-0.08, 0, 0.02), (0, 0, 0), (0, 0.12, 0)]
        edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5)]
    elif kind == "SUN":
        rays = [(cos(tau * k / 8), sin(tau * k / 8)) for k in range(8)]
        verts = ring + [(0.06 * c, 0, 0.06 * s) for c, s in rays] + [(0.09 * c, 0, 0.09 * s) for c, s in rays] + [(0, 0, 0), (0, 0.12, 0)]
        edges = [(k, (k + 1) % 16) for k in range(16)] + [(16 + k, 24 + k) for k in range(8)] + [(32, 33)]
    else:  # point: two crossed rings
        verts = ring + [(x, z, 0) for x, _, z in ring]
        edges = [(k, (k + 1) % 16) for k in range(16)] + [(16 + k, 16 + (k + 1) % 16) for k in range(16)]
    return shading._mesh_obj(f"WGT-ST_toon_{kind.lower()}", verts, None, None, None, edges=edges)


class _Edit:
    """The rig in edit mode for a moment, coming back to where the user was."""
    def __init__(self, context, arm):
        self.context, self.arm = context, arm

    def __enter__(self):
        vl = self.context.view_layer
        self.active = vl.objects.active
        self.mode = self.active.mode if self.active else "OBJECT"
        if self.active and self.active.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        vl.objects.active = self.arm
        bpy.ops.object.mode_set(mode="EDIT")
        return self.arm.data.edit_bones

    def __exit__(self, *exc):
        bpy.ops.object.mode_set(mode="OBJECT")
        vl = self.context.view_layer
        vl.objects.active = self.active
        if self.active and self.mode in ("POSE", "EDIT") and self.active.type == "ARMATURE":
            bpy.ops.object.mode_set(mode=self.mode)
        return False


def _root_space(arm):
    """World matrix of the rig's rest space as the root bone has moved it now: a point at rest under the root goes
    where this takes it (the rig's own matrix if it has no root)."""
    root = arm.pose.bones.get("root")
    if not root:
        return arm.matrix_world.copy()
    return arm.matrix_world @ root.matrix @ root.bone.matrix_local.inverted()


def _rig_bone(context, mesh, i, ob):
    """A control bone in the character's rig for light `ob`, where it is and pointing where it shines; the light
    follows it (Child Of), so it is posed and keyed with the other controls. False if the rig can't be edited."""
    arm = mesh.find_armature()
    if not arm or arm.name not in context.view_layer.objects or not arm.visible_get():
        return False
    name = BONE.format(i + 1)
    context.view_layer.update()  # a light just placed: its world matrix isn't updated yet (it read as the origin)
    mw = ob.matrix_world.copy()
    W = arm.matrix_world
    shine = (mw.to_3x3() @ Vector((0, 0, -1))).normalized()
    up = (mw.to_3x3() @ Vector((0, 1, 0))).normalized()
    # the bone hangs from the root: placed at rest where the root's current pose takes it to the light
    to_rest = _root_space(arm).inverted()
    try:
        with _Edit(context, arm) as eb:
            b = eb.get(name) or eb.new(name)
            b.head = to_rest @ mw.translation
            b.tail = to_rest @ (mw.translation + shine * BONE_LENGTH)
            b.align_roll(to_rest.to_3x3() @ up)
            b.parent, b.use_deform = eb.get("root"), False
    except RuntimeError:
        return False
    pb = arm.pose.bones[name]
    pb.custom_shape = _widget(ob.data.type)
    pb.use_custom_shape_bone_size = False  # the shape in metres
    coll = arm.data.collections_all.get(shading.COLL) or arm.data.collections.new(shading.COLL)
    coll.assign(pb.bone)
    context.view_layer.update()
    # the light: off the rig object, onto its bone (Child Of keeps it where it is)
    for c in [c for c in ob.constraints if c.type == "CHILD_OF"]:
        ob.constraints.remove(c)
    ob.parent = None
    ob.matrix_world = mw
    c = ob.constraints.new("CHILD_OF")
    c.name, c.target, c.subtarget = "ST Toon Light", arm, name
    c.inverse_matrix = (W @ pb.matrix).inverted()
    ob["st_toon_bone"] = name
    return True


def _drop_bone(context, mesh, ob):
    name = ob.get("st_toon_bone") if ob else None
    arm = mesh.find_armature()
    if not name or not arm or name not in arm.data.bones:
        return
    try:
        with _Edit(context, arm) as eb:
            eb.remove(eb[name])
    except RuntimeError:
        pass


def add(context, mesh, kind):
    """A new toon light of `kind` for `mesh`, in its first free slot. Returns it, or None if all are taken."""
    _upgrade(mesh)
    slots = lights(mesh)
    if None not in slots:
        return None
    i = slots.index(None)
    arm, head = _head(mesh)
    ld = bpy.data.lights.new(f"ST Toon {kind.title()}", kind)
    ob = bpy.data.objects.new(f"ST Toon {kind.title()} {mesh.name}", ld)
    (mesh.users_collection[0] if mesh.users_collection else context.scene.collection).objects.link(ob)
    # it lights only its character: nothing else in the scene sees it (EEVEE and Cycles)
    for p in ("diffuse_factor", "specular_factor", "volume_factor", "transmission_factor"):
        if hasattr(ld, p):
            setattr(ld, p, 0.0)
    for p in ("visible_diffuse", "visible_glossy", "visible_transmission", "visible_volume_scatter"):
        if hasattr(ob, p):
            setattr(ob, p, False)
    ld.energy = 1.0 if kind == "SUN" else 1000.0
    if kind != "SUN":
        ld.use_custom_distance, ld.cutoff_distance = True, 2.0 if kind == "POINT" else 3.0  # from PLACE, past the head
    if kind == "SPOT":
        ld.spot_size, ld.spot_blend = 0.5, 0.15
    elif kind == "AREA":  # a slit
        ld.shape, ld.size, ld.size_y, ld.spread = "RECTANGLE", 0.4, 0.06, 0.2
    # where it is easy to find: relative to the root, PLACE (1 m in front, 1.5 m up), aimed at the head
    ob.location = _root_space(arm) @ Vector(PLACE) if arm else mesh.matrix_world @ Vector(PLACE)
    ob.rotation_euler = (head - ob.location).to_track_quat("-Z", "Y").to_euler()
    mesh[SLOT_KEY.format(i)] = ob
    ob["st_toon_target"] = mesh
    if arm and not _rig_bone(context, mesh, i, ob):  # a rig that can't be edited now (hidden): follow it anyway
        ob.parent = arm
        ob.matrix_parent_inverse = arm.matrix_world.inverted()
    _bind(mesh, i, ob)
    _refresh(mesh)
    return ob


def remove(mesh, i, context=None):
    ob = lights(mesh)[i]
    _drop_bone(context or bpy.context, mesh, ob)
    _unbind(mesh, i)
    if SLOT_KEY.format(i) in mesh:
        del mesh[SLOT_KEY.format(i)]
    _refresh(mesh)
    if ob:
        ld = ob.data
        bpy.data.objects.remove(ob)
        if ld and not ld.users:
            bpy.data.lights.remove(ld)


# ---------- operators and panel ----------
def _mesh(context):
    from . import common
    mesh = common.target_mesh(context)
    ob = context.active_object
    if ob and ob.get("st_toon_target"):  # the light itself selected
        mesh = ob["st_toon_target"]
    return shading.lighting_source(mesh) if mesh else None


class STRINOVA_OT_add_toon_light(bpy.types.Operator):
    bl_idname = "strinova.add_toon_light"
    bl_label = "Add toon light"
    bl_description = "Adds a light that lights only this character, with the toon cut (the set is lit with ordinary lights)"
    bl_options = {"REGISTER", "UNDO"}
    kind: bpy.props.EnumProperty(items=[(k, k.title(), "") for k in KINDS])

    def execute(self, context):
        mesh = _mesh(context)
        if not mesh or "ST Light Vectors" not in mesh.modifiers:
            self.report({"ERROR"}, rpt_("Select a character with toon shading"))
            return {"CANCELLED"}
        ob = add(context, mesh, self.kind)
        if not ob:
            self.report({"WARNING"}, rpt_("Up to {} toon lights per character").format(SLOTS))
            return {"CANCELLED"}
        return {"FINISHED"}


class STRINOVA_OT_toon_light(bpy.types.Operator):
    bl_idname = "strinova.toon_light"
    bl_label = "Toon light"
    bl_description = "Selects, updates or deletes this toon light"
    bl_options = {"REGISTER", "UNDO"}
    slot: bpy.props.IntProperty()
    action: bpy.props.EnumProperty(items=[("SELECT", "Select", ""), ("UPDATE", "Update", ""), ("DELETE", "Delete", "")])

    def execute(self, context):
        mesh = _mesh(context)
        ob = lights(mesh)[self.slot] if mesh else None
        if self.action == "DELETE" and mesh:
            remove(mesh, self.slot, context)
        elif ob and self.action == "UPDATE":  # also gives a light from before the rig controls its bone
            if not ob.get("st_toon_bone"):
                _rig_bone(context, mesh, self.slot, ob)
            _bind(mesh, self.slot, ob)
            _refresh(mesh)
        elif ob:
            arm = mesh.find_armature()
            name = ob.get("st_toon_bone")
            if arm and name in arm.data.bones and arm.visible_get():  # its control, in pose mode
                if context.mode != "OBJECT":
                    bpy.ops.object.mode_set(mode="OBJECT")
                for o in context.view_layer.objects:
                    o.select_set(False)
                arm.select_set(True)
                context.view_layer.objects.active = arm
                bpy.ops.object.mode_set(mode="POSE")
                for pb in arm.pose.bones:  # Blender 5: the selection lives on the pose bone
                    pb.select = pb.name == name
                arm.data.bones.active = arm.data.bones[name]
            else:
                for o in context.view_layer.objects:
                    o.select_set(False)
                ob.hide_set(False)
                ob.select_set(True)
                context.view_layer.objects.active = ob
        return {"FINISHED"}


ICONS = {"POINT": "LIGHT_POINT", "SUN": "LIGHT_SUN", "SPOT": "LIGHT_SPOT", "AREA": "LIGHT_AREA"}


def draw(layout, mesh):
    box = layout.box().column()
    box.label(text="Toon Lights", icon="LIGHT")
    row = box.row(align=True)
    for k in ("POINT", "SPOT", "AREA", "SUN"):
        row.operator(STRINOVA_OT_add_toon_light.bl_idname, text=k.title(), icon=ICONS[k]).kind = k
    for i, ob in enumerate(lights(mesh)):
        if not ob:
            continue
        sub = box.box().column(align=True)
        head = sub.row(align=True)
        op = head.operator(STRINOVA_OT_toon_light.bl_idname, text=ob.name, icon=ICONS.get(ob.data.type, "LIGHT"), emboss=False)
        op.slot, op.action = i, "SELECT"
        if ob.get("st_toon_kind") != ob.data.type or not ob.get("st_toon_bone"):  # type changed, or made before the rig control
            op = sub.operator(STRINOVA_OT_toon_light.bl_idname, text="Update", icon="FILE_REFRESH")
            op.slot, op.action = i, "UPDATE"
        line = sub.row(align=True)
        line.prop(ob.data, "color", text="")
        line.prop(ob.data, "energy", text="Strength" if ob.data.type == "SUN" else "Power")
        line = sub.row(align=True)
        line.prop(ob, "st_toon_part", text="")
        line.prop(ob, "st_toon_shadow", text="Shadow", toggle=True, icon="SHADING_SOLID")
        sub.prop(ob, "st_toon_edge", text="Edge", slider=True)
        op = sub.operator(STRINOVA_OT_toon_light.bl_idname, text="Delete light", icon="TRASH")
        op.slot, op.action = i, "DELETE"


classes = (STRINOVA_OT_add_toon_light, STRINOVA_OT_toon_light)


def register_props():
    bpy.types.Object.st_toon_part = bpy.props.EnumProperty(
        name="Parts", items=PARTS, default="ALL", description="Which parts of the character this toon light reaches")
    bpy.types.Object.st_toon_shadow = bpy.props.BoolProperty(
        name="Shadow", default=False, description="Darkens instead of lighting: its colour tints what it reaches")
    bpy.types.Object.st_toon_edge = bpy.props.FloatProperty(
        name="Edge", default=0.03, min=0.0, soft_max=0.5, unit="LENGTH",
        description="How soft the edge where it stops reaching is (its distance, its cone, its beam)")


def unregister_props():
    for p in ("st_toon_part", "st_toon_shadow", "st_toon_edge"):
        if hasattr(bpy.types.Object, p):
            delattr(bpy.types.Object, p)
