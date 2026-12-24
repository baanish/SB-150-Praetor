"""Split the measured airframe at moving joints and write it in Unity prefab coordinates."""
import json
import math
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def skin_sources(model):
    """Every object whose faces go into an exported part, in export order."""
    names = ["fuselage", "wing_fairing"]
    for e in sorted(model.ENGINES, key=lambda e: e["num"]):
        names.extend((f"pylon_{e['num']}", f"nacelle_{e['num']}"))
    for side in ("L", "R"):
        names += [f"wing_{side}", *(f"wing_tele{k}_{side}" for k in (1, 2, 3)),
                  *(f"strut_{s}_{side}" for s in ("inner", "middle1", "middle2", "outer")), f"sponson_{side}",
                  *(f"{s}_{side}" for s in ("flap_1", "flap_2", "aileron", "spoiler", "elevator", "rudder")),
                  *(f"{p}_{s}_{side}" for p in ("stab", "fin") for s in ("base", "mid", "cap"))]
    return names


def unwrap(model, names):
    """One shared atlas for every exported skin: a smart projection of all of them together, islands scaled to one
    texel density and packed into the unit square."""
    objs = [model.OBJ[n] for n in names]
    for o in bpy.context.view_layer.objects:
        o.select_set(o in objs)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.0, area_weight=0.0, correct_aspect=True,
                             scale_to_bounds=False)
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bpy.ops.object.mode_set(mode="OBJECT")


BAY_UV = (0.999, 0.999)


def write(model, directory):
    unwrap(model, skin_sources(model))
    parts = {}
    indices = {}
    bays = model.SPEC["bays"]["stations"]
    origin = Vector((0, model.L / 2, model.ZC))

    def unity(p):
        return [round(v, 5) for v in (-p.x, p.z, -p.y)]

    def part(name):
        if name not in parts:
            parts[name] = dict(name=name, vertices=[], normals=[], uvs=[], triangles=[])
            indices[name] = {}
        return parts[name]

    def hinge(name, a, b):
        part(name).update(pivot=unity(a - origin), axis=unity((b - a).normalized()))

    def triangle(name, corners, slot=None):
        mesh = part(name)
        triangles = mesh["triangles"]
        if slot:
            trim = mesh.setdefault("trim", {})
            triangles = trim.setdefault(slot, dict(slot=slot, triangles=[]))["triangles"]
        for v, n, uv in reversed(corners):
            xyz, normal, uv = unity(v - origin), unity(n), [round(c, 6) for c in uv]
            key = (*xyz, *normal, *uv)
            lookup = indices[name]
            if key not in lookup:
                lookup[key] = len(lookup)
                mesh["vertices"].extend(xyz)
                mesh["normals"].extend(normal)
                mesh["uvs"].extend(uv)
            triangles.append(lookup[key])

    def skin(source, owner):
        mesh = model.OBJ[source].data
        mesh.calc_loop_triangles()
        normals = mesh.corner_normals
        uvs = mesh.uv_layers.active.data
        for tri in mesh.loop_triangles:
            target = owner(tri.center) if callable(owner) else owner
            if target:
                slot = None
                if tri.material_index:
                    material = mesh.materials[tri.material_index]
                    slot = "jet_mechanical" if material == model.DARK else material.name.split(".")[0]
                    if slot in ("light_red", "light_green"):
                        target, slot = "navlight_" + source[-1], None
                triangle(target, [(mesh.vertices[i].co, normals[j].vector, uvs[j].uv)
                                  for i, j in zip(tri.vertices, tri.loops)], slot)

    def body(p):
        for i, (a, b) in enumerate(bays):
            if a < p.y < b and p.z < model.ZC and abs(p.x) < model.SPEC["bays"]["door_half"]:
                return door(i, "L" if p.x > 0 else "R")
        if p.y < bays[1][1]:
            return "fuselage_F"
        if p.y < bays[2][0]:
            return "Centurion"
        if p.y < bays[3][1]:
            return "fuselage_R"
        return "tailcone" if p.y < 68.5 else "tail_end"

    def door(i, side):
        return "bayDoor_" + ("F" if i < 2 else "R") + side + ("_aft" if i % 2 else "")

    skin("fuselage", body)
    skin("wing_fairing", "Centurion")
    for i, (a, b) in enumerate(bays):
        for side, sign in (("L", 1), ("R", -1)):
            start = model.ring(a)[48 - sign * 11]
            hinge(door(i, side), start, start + Vector((0, b - a, 0)))
        w = model.SPEC["bays"]["w"] / 2
        z = model.bay_floor(bays)
        top = z + model.SPEC["bays"]["h"]
        front = [Vector((x, a, h)) for x, h in ((-w, z), (-w, top), (w, top), (w, z))]
        rear = [v + Vector((0, b - a, 0)) for v in front]
        for quad in [front, rear[::-1]] + [[front[j], rear[j], rear[j + 1], front[j + 1]] for j in range(3)]:
            normal = (quad[1] - quad[0]).cross(quad[2] - quad[0]).normalized()
            for corners in ((0, 1, 2), (0, 2, 3)):
                triangle("bay_F" if i < 2 else "bay_A", [(quad[j], normal, BAY_UV) for j in corners])

    def tree(name):
        mesh = model.OBJ[name].data
        return BVHTree.FromPolygons([v.co for v in mesh.vertices], [p.vertices[:] for p in mesh.polygons])

    for e in model.ENGINES:
        side = "L" if e["side"] > 0 else "R"
        pylon = tree(f"pylon_{e['num']}")
        nacelle = tree(f"nacelle_{e['num']}")
        if not pylon.overlap(nacelle) or not pylon.overlap(tree("wing_" + side)):
            raise ValueError(f"Disconnected pylon {e['num']}")
        segments = ("inner", "middle1", "middle2", "outer")
        i = model.SPEC["engines"]["x"].index(e["x"])
        if not all(nacelle.overlap(tree(f"strut_{segment}_{side}")) for segment in segments[i:i + 2]):
            raise ValueError(f"Strut misses engine {e['num']}")
        print(f"MRB-150 engine {e['num']}: pylon/nacelle, pylon/wing, truss in/out PASS")
        skin(f"pylon_{e['num']}", f"pylon_{e['num']}")
        skin(f"nacelle_{e['num']}", f"nacelle_{e['num']}")
    for side, sign in (("L", 1), ("R", -1)):
        skin("wing_" + side, lambda p: ("wing_root_" if abs(p.x) < 16.5 else "wing_outer_") + side)
        for k in (1, 2, 3):
            name = f"wing_tele{k}_{side}"
            skin(name, name)
            a, b, d = model.stage_geom(sign, k, 0)
            part(name).update(pivot=unity(a - origin), travel=unity(d * model.STG["travel"]), tip=unity(b - origin))
        for segment in ("inner", "middle1", "middle2", "outer"):
            skin(f"strut_{segment}_{side}", ("strut_inner_" if segment in ("inner", "middle1") else "strut_outer_") + side)
        skin("sponson_" + side, "sponson_" + side)
        for source, target in (("flap_1", "flap_" + side + "1"), ("flap_2", "flap_" + side + "2"),
                               ("aileron", "aileron_" + side), ("spoiler", "spoiler_" + side)):
            a, b, h, *_ = model.SPEC["surfaces"][source]
            skin(source + "_" + side, target)
            hinge(target, *(model.le_at(sign, x) + model.CDIR * (h * model.chord(x)) for x in (a, b)))
        for segment in ("base", "mid", "cap"):
            skin(f"stab_{segment}_{side}", "vtail_" + side)
            skin(f"fin_{segment}_{side}", "vtail_tip_" + side)
        for idx, source in enumerate(("elevator", "rudder"), 1):
            target = f"ruddervator_{side}{idx}"
            skin(source + "_" + side, target)
            span = model.SPEC["fin"]["span"]
            ends = (2.2, model.tail_joint(1).x - 0.6) if idx == 1 else (span / 2 + 0.4, span - 1.25)
            panel = "stab" if idx == 1 else "fin"
            def pivot(x):
                d = getattr(model, panel + "_cdir")(sign, x)
                return getattr(model, panel + "_le")(sign, x) + d * (getattr(model, panel + "_chord")(x) * model.SPEC[panel]["hinge"] / d.y)
            hinge(target, *map(pivot, ends))

    if any(not p["triangles"] for p in parts.values()):
        raise ValueError("Empty airframe part")
    for panel in parts.values():
        if "trim" in panel:
            panel["trim"] = list(panel["trim"].values())
    engines = sorted(model.ENGINES, key=lambda e: e["num"])
    data = dict(parts=list(parts.values()), engines=[v for e in engines for v in unity(e["fan"] - origin)],
                bays=[model.L / 2 - (a + b) / 2 for a, b in bays], floor=model.bay_floor(bays) - model.ZC)
    path = Path(directory) / "airframe.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"MRB-150: exported {len(parts)} meshes to {path}")
