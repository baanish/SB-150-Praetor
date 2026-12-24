"""What the detailed airframe must hold: its measured size, its moving parts' clearances and a clean mesh."""
import itertools
import math

import bmesh
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from m4 import struts

from . import body, gear, kit

BUDGET = 260000  # the Centurion's


def exterior(m):
    """The MRB-150's own parts; the gear and the nose come from the Centurion."""
    return [o for o in m.OBJ.values() if o.get("part") and not o.name.startswith("nose_")]


def count(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def triangles(m):
    own = {n: count(o) for n, o in m.OBJ.items() if o.get("part") and not n.startswith("nose_")}
    groups = {}
    for n, k in own.items():
        key = n.replace("_LM", "").replace("_RM", "").rstrip("0123456789LRFA").rstrip("_")
        groups[key] = groups.get(key, 0) + k
    return {"triangles": {"own": sum(own.values()), "nose": sum(count(o) for n, o in m.OBJ.items() if n.startswith("nose_")),
                          "budget": BUDGET, "by_part": dict(sorted(groups.items(), key=lambda t: -t[1]))}}


def mesh_faults(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    out = {"loose": sum(1 for v in bm.verts if not v.link_faces) + sum(1 for e in bm.edges if not e.link_faces),
           "slivers": sum(1 for f in bm.faces if f.calc_area() < 1e-8),
           "shared_by_three": sum(1 for e in bm.edges if len(e.link_faces) > 2)}
    seen, twins = set(), 0
    for f in bm.faces:
        key = tuple(sorted(tuple(round(c, 4) for c in v.co) for v in f.verts))
        twins += key in seen
        seen.add(key)
    out["doubled"] = twins
    bm.free()
    return {k: v for k, v in out.items() if v}


def inside_out(m, step=0.2):
    """Faces the game would not draw: seen from outside along 26 directions, the first thing met is a face's back."""
    objs = [o for n, o in m.OBJ.items() if o.get("part") and not n.endswith("_stowed")]
    whole, co = tree(objs)
    owner = [(o.name, p.index) for o in objs for p in o.data.polygons]
    mid = sum(co, Vector()) / len(co)
    seen = {}
    for d in itertools.product((-1, 0, 1), repeat=3):
        if any(d):
            d = Vector(d).normalized()
            u = d.orthogonal().normalized()
            v = d.cross(u)
            us, vs = [(p - mid).dot(u) for p in co], [(p - mid).dot(v) for p in co]
            for i in range(int(min(us) / step), int(max(us) / step) + 1):
                for j in range(int(min(vs) / step), int(max(vs) / step) + 1):
                    _, n, k, _ = whole.ray_cast(mid + u * (i * step) + v * (j * step) - d * 100, d)
                    if k is not None and n.dot(d) > 0.1:
                        seen.setdefault(owner[k][0], set()).add(owner[k][1])
    return {n: len(f) for n, f in sorted(seen.items()) if not n.startswith("nose_")}  # the Centurion's nose is double sided


def tree(objs, move=Matrix(), keep=lambda p: True):
    co, faces = [], []
    for o in objs:
        base = len(co)
        co += [move @ (o.matrix_world @ v.co) for v in o.data.vertices]
        faces += [[base + i for i in p.vertices] for p in o.data.polygons if keep(p)]
    return BVHTree.FromPolygons(co, faces), co


def gap(points, target):
    """The least distance from the points to a tree, and where."""
    return min((target.find_nearest(p)[3], tuple(round(c, 2) for c in p)) for p in points)


def crossings(a, b):
    return len(tree(a)[0].overlap(b[0]))


def turned(o, degrees):
    a, b = Vector(o["hinge_a"]), Vector(o["hinge_b"])
    return kit.about(a, (b - a).normalized(), degrees)


def stowed_gear(m):
    """Every corner of the folded wheels and legs against the fairing's and the body's skin: how deep the shallowest is.
    The leg's own door and sleeve are skin, so they are left out."""
    hull, (hinge, _) = body.Hull(m), gear.main_frame(m)
    sleeve = struts.HINGE_BUMP["r"] * gear.SCALE  # the strut's head, inside the leg's own round cover
    out = {}
    for s, side in (("L", 1), ("R", -1)):
        skin, _ = tree([m.OBJ[f"sponson_{s}"], m.OBJ[f"geardoor_{s}M"]], keep=lambda p: p.material_index == 0)
        for name in (f"wheel_{s}M_stowed", f"gear_{s}M_stowed"):
            o = m.OBJ[name]
            steel = {i for p in o.data.polygons if o.data.materials[p.material_index].name.startswith("Centurion_gear") for i in p.vertices}
            worst = (9.0, None)
            for i in steel:
                q = o.matrix_world @ o.data.vertices[i].co
                if hull.distance(q) < -0.03 or math.hypot(q.x - side * hinge.x, q.z - hinge.z) < sleeve:
                    continue
                near, normal, _, d = skin.find_nearest(q)
                away = Vector((side * 3.9, q.y, 2.75)) - near  # the pod's middle is inside
                inside = (q - near).dot(away) > 0
                worst = min(worst, (d if inside else -d, tuple(round(c, 2) for c in q)))
            out[name] = {"least_depth_m": round(worst[0], 3), "at": worst[1]}
    return out


def swing_checks(m):
    """Doors and hinged surfaces turned through their travel against what stands beside them."""
    out = {}
    for s in ("L", "R"):
        fixed = [m.OBJ[f"sponson_{s}"], m.OBJ[f"geardoor_{s}M"]]
        for i in (3, 4):
            o = m.OBJ[f"bay_door_{i}{s}"]
            t, _ = tree(fixed)
            for deg in (20, 45, o["open_deg"] if s == "R" else -o["open_deg"]):
                move = turned(o, -deg if s == "L" else deg)
                own, co = tree([o], move)
                out[f"bay_door_{i}{s}_{round(deg)}"] = {"cuts": len(own.overlap(t)), "gap_m": round(gap(co, t)[0], 3)}
        o = m.OBJ[f"bay_door_3{s}"]
        inner = tree([o], turned(o, o["open_deg"]))[1]
        out[f"bay_door_3{s}_clear_half_width_m"] = round(min(abs(p.x) for p in inner), 3)
        wing = tree([m.OBJ[f"wing_{s}"]], keep=lambda p: True)[0]
        for name, degs in (("flap_1", (10, 20, 35)), ("flap_2", (10, 20, 35)), ("aileron", (-20, 20))):
            o = m.OBJ[f"{name}_{s}"]
            a, b = Vector(o["hinge_a"]), Vector(o["hinge_b"])
            for deg in degs:
                down = deg if s == "L" else -deg
                own, co = tree([o], kit.about(a, (b - a).normalized(), down))
                aft = max(o.data.vertices, key=lambda v: (o.matrix_world @ v.co).y).index
                drop = co[aft].z - (o.matrix_world @ o.data.vertices[aft].co).z
                if (drop < 0) != (deg > 0):
                    own, co = tree([o], kit.about(a, (b - a).normalized(), -down))
                out[f"{name}_{s}_{deg}"] = {"cuts_wing": len(own.overlap(wing))}
                if name != "aileron":
                    hung = [m.OBJ[f"{k}_{n}"] for n in ((1, 3, 5) if s == "L" else (2, 4, 6)) for k in ("pylon", "nozzle")]
                    out[f"{name}_{s}_{deg}"]["cuts_pylons"] = len(own.overlap(tree(hung)[0]))
    return out


def fixed_points(m):
    """The numbers the game's build hangs things on, in the aircraft's own frame."""
    hinge, wheel = gear.main_frame(m)
    r = lambda v: [round(c, 4) for c in v]
    fans = {}
    for e in m.ENGINES:
        o = m.OBJ[f"fan_{e['num']}"]
        xs = [v.co.x for v in o.data.vertices]
        fans[e["num"]] = {"planned": r(e["fan"]), "built_x": round((min(xs) + max(xs)) / 2, 3)}
    stages = {n: {"slide": r(m.OBJ[n]["slide"]), "inner": r(m.OBJ[n]["inner"]), "outer": r(m.OBJ[n]["outer"])}
              for n in (f"wing_tele{k}_L" for k in (1, 2, 3))}
    truss = max(abs(v.co.x) for v in m.OBJ["strut_outer_L"].data.vertices)
    return {"main_gear_hinge": r(hinge), "main_wheel": r(wheel), "main_door_hinge": r(m.OBJ["geardoor_LM"]["hinge_a"]),
            "fans": fans, "stages": stages, "truss_ends_at_x": round(truss, 3), "bays": m.SPEC["bays"]["stations"]}


def run(m, measured):
    out = triangles(m)
    lo, hi = m.world_bounds([o for n, o in m.OBJ.items() if not n.startswith("bay_") or n.startswith("bay_door")])
    out["size"] = {"length": round(hi.y - lo.y, 3), "span": round(hi.x - lo.x, 3), "height": round(hi.z, 3),
                   "measured": [round(measured[1][i] - measured[0][i], 3) for i in (1, 0)] + [round(measured[1].z, 3)]}
    faults = {o.name: mesh_faults(o) for o in exterior(m)}
    out["mesh_faults"] = {n: f for n, f in faults.items() if f}
    out["inside_out"] = inside_out(m)
    out["stowed_gear"], out["swings"], out["fixed_points"] = stowed_gear(m), swing_checks(m), fixed_points(m)
    return out
