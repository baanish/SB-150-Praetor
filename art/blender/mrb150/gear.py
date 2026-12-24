"""The main gear fairings and the gear itself. The gear is the Centurion's at SCALE, so its fairing is the Centurion's too:
the same pod, wells, leg slots and doors round the same retraction, at that scale about the gear's hinge, turned into
this rounder body along wider fillets and run out over a longer nose and tail."""
import math
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from m4 import gear as donor_gear
from m4 import struts
from m4 import surface as sf

from . import kit
from .body import Hull
from .kit import patched

SCALE = 1.2
HINGE = (3.49066, 25.5, 2.1)  # the donor's main gear hinge: half width, station, height
DOOR_HINGE = (2.05, 25.5, 1.41132)
WHEEL = (3.655, 25.5, 0.6)
AFT = Vector((0, 1, 0))
ENDS = ((0.0, 0.008, 0.02, 0.04, 0.07, 0.11, 0.16, 0.22, 0.29, 0.37, 0.46, 0.55, 0.65, 0.75, 0.85, 0.94),  # rings along its nose
        (0.02, 0.08, 0.15, 0.22, 0.29, 0.36, 0.43, 0.50, 0.57, 0.64, 0.71, 0.78, 0.84, 0.89, 0.93, 0.96, 0.98, 1.0))  # and its tail
# This body stands higher over its nose wheels than the donor's at SCALE, so the shock strut is this much longer between
# these heights to bring its hinge back inside the well, and folds this far to lie under the well's roof.
NOSE_LEG = {"longer": 0.68, "between": (0.98, 1.24), "fold": 118.0}
MAIN_CLOSES = 0.64  # metres the main strut shortens as it folds, so the wheels stop short of the well's inner wall


def main_frame(m):
    """The left main gear's hinge and bogie centre."""
    G = m.SPEC["gear"]
    wheel = Vector((G["track"] / 2, G["main_station"], G["wheel_r"]))
    return wheel + (Vector(HINGE) - Vector(WHEEL)) * SCALE, wheel


class Pod:
    """The donor's frame laid over this aircraft: x and height divided by SCALE, stations about the gear's."""

    def __init__(self, m):
        self.m = m
        hinge, _ = main_frame(m)
        self.station = m.SPEC["gear"]["main_station"]
        self.shift = hinge.x / SCALE - HINGE[0]  # the pod stands this much further out than the donor's
        self.lift = hinge.z / SCALE - HINGE[2]
        self.nose = (2.58, 3.21)  # where its nose runs out under the skin: half width, height
        self.tail = 3.55  # the height its tail draws out to a point at, on the skin

    def world(self):
        return Matrix.Translation((0, self.station - HINGE[1] * SCALE, 0)) @ Matrix.Scale(SCALE, 4)

    def y(self, s):
        return self.station + (s - HINGE[1]) * SCALE

    def section(self, s):
        """Centre, half width out and in, and half height at the donor's station s."""
        p = struts_spec(self)
        cx, cz = p["cx"], p["cz"]
        f = 1.0
        if s < p["full"]:
            f = max(0.0, 1 - ((p["full"] - s) / (p["full"] - p["nose"])) ** 2) ** 0.85
            cx, cz = self.nose[0] + (cx - self.nose[0]) * f, self.nose[1] + (cz - self.nose[1]) * f
        elif s > p["aft"]:
            q = (s - p["aft"]) / (p["tail"] - p["aft"])
            k = kit.smooth(0, 1, q)
            w, crown, belly = self.body(s)
            mid, h = (crown + belly) / 2, (crown - belly) / 2
            on = w * math.sqrt(max(0.0, 1 - ((self.tail - mid) / h) ** 2)) - 0.03
            cx, cz, f = cx + (on - cx) * k, cz + (self.tail - cz) * k, max(0.0, 1 - q ** p["tail_power"]) ** 1.3
        return cx, cz, p["half_w"] * f, p["half_w_in"] * f, p["half_h"] * f

    def body(self, s):
        w, crown, belly, mid = self.m.body_profile(self.y(s))
        return w / SCALE, crown / SCALE, belly / SCALE


def struts_spec(pod):
    p = dict(pod.m.CENT_SPEC.S61_SPONSON)
    p.update(nose=18.2, tail=34.4, tail_power=1.6, cx=pod.m.CENT_SPEC.FUS_HALF_W - p["inset"] + pod.shift)
    return p


def shim(pod):
    m = pod.m
    bl = SimpleNamespace(**vars(m.CENT_SPEC))
    hinge = Vector(HINGE)
    bl.S61_SPONSON, bl.sponson_section, bl.fus_profile = struts_spec(pod), pod.section, pod.body
    bl.st, bl.Y0 = (lambda s: s), 0.0
    bl.FUSELAGE = [("fuselage_R", (0.0, bl.S61_SPONSON["tail"] + 0.1), 0, 0)]  # its blend dies out at the pod's tail
    bl.MAIN_PIVOT_X, bl.MAIN_PIVOT_Z, bl.MAIN_GEAR_STATION = hinge.x + pod.shift, hinge.z + pod.lift, hinge.y
    sill = (m.SPEC["bays"]["door_half"] + 0.05) / SCALE  # the weapon bay beside the pod
    bl.AFT_BAY_ROOF = 1.0
    bl.aft_bay_box = lambda margin=0.0: (Vector((-sill - margin, 0, 0)), Vector((sill + margin, 60, 9)))
    return bl


class Fairing(struts.Sponson):
    """The donor's pod, its columns spread the same way over the whole well so none jump where the hinge's bump begins."""

    def bump_r(self, s):
        r = super().bump_r(s)
        return max(r, 0.001) if struts.WELL_S[0] - 1e-6 <= s <= struts.WELL_S[1] + 1e-6 else r


def junctions(SP, stations, found_only=False):
    """The donor's junction lines, each edge found on its own: beside the weapon bay this pod's lower skin never comes
    back to the body, and the donor's search then gives up the upper edge with it."""
    def outside(s, phi):
        x, z = SP.local(s, phi)
        w, zc, h = SP.body(s)
        return math.hypot(x / w, (z - zc) / h) > 1.0

    def edge(s, a, b):
        for _ in range(30):
            mid = (a + b) / 2
            a, b = (a, mid) if outside(s, mid) else (mid, b)
        return (a + b) / 2
    lo, hi = struts.PHI
    grid = [lo + (hi - lo) * k / 103 for k in range(104)]
    upper, lower = [], []
    for s in stations:
        flags = [outside(s, f) for f in grid]
        ups = [k for k in range(103) if flags[k + 1] and not flags[k]]
        downs = [k for k in range(103) if flags[k] and not flags[k + 1]]
        upper.append(edge(s, grid[ups[0]], grid[ups[0] + 1]) if ups else None)
        lower.append(edge(s, grid[downs[-1] + 1], grid[downs[-1]]) if downs and ups else None)
    if found_only:
        return [(a, b) if a and b else None for a, b in zip(upper, lower)]

    def filled(found):
        known = [i for i, f in enumerate(found) if f]
        return [f or found[min(known, key=lambda j: abs(j - i))] for i, f in enumerate(found)]
    return list(zip(filled(upper), filled(lower)))


def ceiling(bl, pod):
    """The well's roof under whatever skin is over it."""
    SP = struts.Sponson(bl, 1)
    known = {}

    def z(s, x):
        key = (round(s, 3), round(x, 3))
        if key not in known:
            h = 2.4
            while h < 3.62 and SP.sdf_plain(s, x, h) < -0.09:
                h += 0.02
            known[key] = h + 0.06  # the caller takes 8 cm off
        return known[key]
    return z


def furnish(bl, p, side, slots):
    """The well's frames, longerons, pipes and hinge fittings."""
    X, Y, Z = Vector((side, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
    x_in, x_out = struts.DOOR_X[0] + 0.05, struts.DOOR_X[0] + 1.15
    roof = lambda s, x: bl.fus_bottom_z(s, x) - 0.08
    box = lambda x, s, z, size, slot="structure": sf.box(p, Vector((side * x, s, z)), (X, Y, Z), size, slot)
    for s in (23.75, 24.6, 25.5, 26.4, 27.25):
        for x in (x_in + 0.12, x_in + 0.42, x_in + 0.72):
            box(x, s, roof(s, x) - 0.05, (0.31, 0.05, 0.12))
    s0, s1 = struts.WELL_S[0] + 0.05, struts.WELL_S[1] - 0.05
    for z in (1.75, 2.15, 2.55):
        box(x_in, (s0 + s1) / 2, z, (0.05, s1 - s0, 0.05))
    for s in (23.45, 24.1, 24.75, 26.25, 26.9, 27.55):
        box(x_in, s, 2.1, (0.06, 0.05, 1.2))
    for z, r in ((1.95, 0.014), (2.0, 0.009), (2.35, 0.018)):
        sf.tube(p, [Vector((side * (x_in + 0.05), s, z)) for s in (s0, s1)], r, 6, "metal")
    a, b = Vector((side * (x_in + 0.06), 24.75, 2.0)), Vector((side * (x_in + 0.06), 24.2, 1.62))
    sf.tube(p, [a, a.lerp(b, 0.6)], 0.045, 10, "metal")
    sf.tube(p, [a.lerp(b, 0.55), b], 0.022, 8, "metal")
    hinge = bpy.data.objects["geardoor_LM"].matrix_world.translation
    for s in (23.45, 24.75, 26.25, 27.55):
        box(hinge.x + 0.045, s, hinge.z + 0.055, (0.10, 0.20, 0.12), "metal")


def fair_normals(obj, SP, donor):
    """Shade the pod's skin by the surface it was cut from, so its columns' turn at the well does not show."""
    me = obj.data
    distance = lambda q: SP.sdf(q.y, abs(q.x), q.z)
    true = {}
    for i in {i for p in me.polygons if p.material_index == 0 for i in p.vertices}:
        q = donor @ me.vertices[i].co
        if SP.nose < q.y < SP.tail and abs(distance(q)) < 0.004:
            true[i] = kit.gradient(distance, q, 0.05).normalized()  # wide enough to round the crease beside the hinge
    normals = [n.vector.copy() for n in me.corner_normals]
    for p in me.polygons:
        if p.material_index == 0:
            for li, i in zip(p.loop_indices, p.vertices):
                if i in true and true[i].dot(p.normal) > 0.8:
                    normals[li] = true[i]
    me.normals_split_custom_set(normals)


def line_well(part, m, side):
    """Under the well's roof a strip of the pod's own skin is the wall, and from inside the well it shows its back, which the game does
    not draw: line it with faces that look into the well."""
    bmesh.ops.recalc_face_normals(part.bm, faces=part.bm.faces)
    part.bm.faces.ensure_lookup_table()
    tree, backs, station = BVHTree.FromBMesh(part.bm), set(), m.SPEC["gear"]["main_station"]
    for s in (-2.2, 0.0, 2.2):
        for k in range(4000):
            z = (k + 0.5) / 4000
            r, a = math.sqrt(1 - z * z), k * 2.399963
            way = Vector((r * math.cos(a), r * math.sin(a), z))
            _, n, i, _ = tree.ray_cast(Vector((side * 4.0, station + s, 2.65)), way, 6.0)
            if n and n.dot(way) > 0:
                backs.add(i)
    for f in [part.bm.faces[i] for i in backs]:
        n = f.normal.copy()
        new = part.bm.faces.new([part.bm.verts.new(v.co - n * 0.004) for v in reversed(f.verts)])
        part.tag([new], "structure")
        part.outward.append((new.verts[0].co.copy(), -n))


def build_fairings(m, sheet):
    pod = Pod(m)
    bl = shim(pod)
    bl.fus_bottom_z = ceiling(bl, pod)
    marker = bpy.data.objects.new("geardoor_LM", None)
    marker.matrix_world = Matrix.Translation((DOOR_HINGE[0] + pod.shift, DOOR_HINGE[1], DOOR_HINGE[2] + pod.lift))
    m.coll("MRB150").objects.link(marker)
    bpy.context.view_layer.update()
    world = pod.world()
    slots = ("skin", "structure", "glass", "metal", "light_red", "light_white", "light_formation")
    # a ring close by each end of the well, so its columns change over there and not along the whole nose and tail
    fit = dict(DOOR_X=tuple(x + pod.shift for x in struts.DOOR_X), CHAMFER=(0.0, 0.0), WELL_CEILING=9.0, WELL_ROWS=12,
               SPONSON_NOSE_F=ENDS[0], SPONSON_TAIL_F=ENDS[1],
               junctions=junctions, Sponson=Fairing,
               HINGE_BUMP=dict(struts.HINGE_BUMP, fore=1.6, aft=1.6, end_r=0.0), SPONSON_JOINT_K=(0.02, 0.5), SPONSON_END_K=0.08, well_structure=furnish,
               SPONSON_K_HI=1.05, SPONSON_BODY_IN=0.045, SPONSON_K_LO=((21.0, 0.6), (23.0, 0.42), (28.0, 0.42), (30.0, 0.5), (32.0, 0.6)))
    doors = []
    with patched(struts, **fit):
        for sfx, side in (("L", 1), ("R", -1)):
            part = kit.shell(f"sponson_{sfx}")
            SP, _ = struts.build_sponson(bl, part, side, slots)
            skin, inside = part.slots.index("skin"), part.slots.index("structure") if "structure" in part.slots else 0
            for f in part.bm.faces:
                if f.material_index == skin and f[part.cls] == struts.INTERIOR:
                    f.material_index = inside
            part.bm.transform(world)
            for end in (min(v.co.y for v in part.bm.verts), max(v.co.y for v in part.bm.verts)):
                bmesh.ops.remove_doubles(part.bm, verts=[v for v in part.bm.verts if abs(v.co.y - end) < 0.002], dist=0.004)
            line_well(part, m, side)
            fair_normals(kit.finish(m, part, sheet, f"sponson_{sfx}", sharp=30), SP, world.inverted())
            door = kit.shell(f"geardoor_{sfx}M")
            struts.build_door(bl, door, SP, side, slots)
            hinge = marker.matrix_world.translation.copy()
            hinge.x *= side
            door.bm.transform(kit.about(hinge, "Y", -side * 90))  # shut
            door.bm.transform(world)
            hinge = world @ hinge
            kit.finish(m, door, sheet, f"geardoor_{sfx}M_visible", sharp=32, moves="gear", hinge_a=hinge, hinge_b=hinge + AFT, open_deg=side * 90.0)
    bpy.data.objects.remove(marker)
    return SP


# ---------- the gear, standing and stowed ----------
def stow(m, side):
    """How a main leg folds: its shock strut closes, then it swings inboard and up about its hinge."""
    hinge, wheel = main_frame(m)
    foot = Vector((wheel.x + donor_gear.FOOT_OUT * SCALE, wheel.y, wheel.z + 0.27 * SCALE))
    lift = (hinge - foot).normalized() * MAIN_CLOSES
    hinge.x, lift.x = hinge.x * side, lift.x * side
    swing = kit.about(hinge, "Y", side * donor_gear.MAIN_RETRACT_DEG)
    return swing, swing @ Matrix.Translation(lift)


def turned_normals(me):
    """Shade each wheel as the turned shape it is: every corner takes the mean of its ring's, so the rim's dish reads round."""
    bm = bmesh.new()
    bm.from_mesh(me)
    normals, seen = [n.vector.copy() for n in me.corner_normals], set()
    for start in bm.verts:
        if start.index in seen:
            continue
        piece, stack = set(), [start]
        while stack:
            v = stack.pop()
            if v.index not in piece:
                piece.add(v.index)
                stack += [e.other_vert(v) for e in v.link_edges]
        seen |= piece
        co = [me.vertices[i].co for i in piece]
        lo, hi = (Vector(f(q[i] for q in co) for i in range(3)) for f in (min, max))
        mid, size = (lo + hi) / 2, hi - lo
        if len(piece) < 30 or abs(size.y - size.z) > 0.02 * size.y:
            continue
        rings = {}
        for p in me.polygons:
            if p.vertices[0] in piece:
                for li, i in zip(p.loop_indices, p.vertices):
                    out = me.vertices[i].co - mid
                    r = math.hypot(out.y, out.z)
                    if r > 0.02:
                        out = Vector((0, out.y / r, out.z / r))
                        flat = Vector((p.normal.x, p.normal.dot(out)))
                        rings.setdefault((round(me.vertices[i].co.x, 2), round(r, 2)), []).append((li, out, flat, Vector((normals[li].x, normals[li].dot(out)))))
        for ring in rings.values():
            for li, out, flat, _ in ring:
                near = sum((n for _, _, f, n in ring if f.normalized().dot(flat.normalized()) > 0.75), Vector((0, 0)))
                if near.length > 1e-6:
                    near.normalize()
                    normals[li] = (Vector((near.x, 0, 0)) + out * near.y).normalized()
    bm.free()
    me.normals_split_custom_set(normals)


def build_gear(m):
    """The Centurion's own gear at SCALE, shown down or stowed."""
    donors = {o.name.split(".")[0]: o for o in m.CENT}
    G = m.SPEC["gear"]
    nose_wheel = Vector((0, G["nose_station"], G["nose_wheel_r"] + 0.04))
    places = {"L": Vector((G["track"] / 2, G["main_station"], G["wheel_r"])), "R": Vector((-G["track"] / 2, G["main_station"], G["wheel_r"])), "F": nose_wheel}
    raise_leg = lambda z: NOSE_LEG["longer"] * kit.smooth(*NOSE_LEG["between"], z)
    for foot, at in places.items():
        suffix = foot if foot == "F" else foot + "M"
        wheel, leg = donors["wheel_" + suffix], donors["gear_" + suffix]
        base = Matrix.Translation(at) @ Matrix.Scale(SCALE, 4) @ Matrix.Translation(-wheel.matrix_world.translation)
        if foot == "F":
            hinge = base @ leg.matrix_world.translation
            hinge.z += NOSE_LEG["longer"]
            swing = {leg: kit.about(hinge, "X", -NOSE_LEG["fold"])}
            swing[wheel] = swing[leg]
        else:
            a, b = stow(m, 1 if foot == "L" else -1)
            swing = {leg: a, wheel: b}
        for o in (leg, wheel):
            for state, move in (("down", Matrix()), ("up", swing[o])):
                name = o.name.split(".")[0] + ("" if state == "down" else "_stowed")
                me = o.data.copy()
                if o is wheel:
                    turned_normals(me)
                me.transform(base @ o.matrix_world)
                if foot == "F" and o is leg:
                    for v in me.vertices:
                        v.co.z += raise_leg(v.co.z)
                obj = bpy.data.objects.new("mrb_" + name, me)
                obj.matrix_world = move
                obj["gear_pose"] = state
                m.coll("MRB150").objects.link(obj)
                m.OBJ[name] = obj
