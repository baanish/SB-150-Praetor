"""Apply the bay and well finish to the detailed export, leaving distant meshes and hulls alone."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
import liner_uv
import liners


def unity(v):
    return tuple(round(c, 5) for c in (-v.x, v.z, -v.y))


def mapped_faces():
    origin = Vector((0, 74.9 / 2, 6.05))
    objects = [o for o in bpy.context.scene.objects if o.get("part")]
    inserts = liners.study()
    owners = dict(zip(inserts, ("bay_F", "bay_F", "bay_A", "bay_A", "sponson_L", "sponson_R", "cockpit")))
    material = bpy.data.materials.new("liner")
    list(liner_uv.apply(objects + inserts, material))
    paint, fittings = {}, defaultdict(list)
    for obj in objects + inserts:
        mesh = obj.data
        sheet = mesh.uv_layers.get(liner_uv.CHANNEL)
        if not sheet:
            continue
        mesh.calc_loop_triangles()
        for tri in mesh.loop_triangles:
            if mesh.materials[tri.material_index] != material:
                continue
            positions = tuple(unity(obj.matrix_world @ mesh.vertices[i].co - origin) for i in reversed(tri.vertices))
            uvs = [tuple(round(c, 6) for c in sheet.data[j].uv) for j in reversed(tri.loops)]
            if obj in owners:
                normals = [unity(mesh.corner_normals[j].vector) for j in reversed(tri.loops)]
                fittings[owners[obj]].extend(zip(positions, normals, uvs))
            else:
                paint[positions] = uvs
    return paint, fittings


def finish(part, paint, fittings):
    if part["name"].endswith("_lod1"):
        return
    vertices, normals, uvs = (part[key] for key in ("vertices", "normals", "uvs"))
    trim = part.get("trim", [])
    if any(t["slot"] == "liner" for t in trim):
        raise ValueError("Start with the plain airframe and dressed exports")
    corners = []
    for group in [part] + trim:
        indices = group["triangles"]
        keep = []
        for i in range(0, len(indices), 3):
            face = indices[i:i+3]
            points = tuple(tuple(vertices[3*j:3*j+3]) for j in face)
            if points in paint:
                corners.extend(zip(points, (normals[3*j:3*j+3] for j in face), paint.pop(points)))
            else:
                keep.extend(face)
        group["triangles"] = keep
    corners.extend(fittings.pop(part["name"], []))
    if not corners:
        return
    indices, seen = [], {}
    for v, n, uv in corners:
        key = (*v, *n, *uv)
        if key not in seen:
            seen[key] = len(vertices) // 3
            vertices.extend(v)
            normals.extend(n)
            uvs.extend(uv)
        indices.append(seen[key])
    part.setdefault("trim", []).append(dict(slot="liner", triangles=indices, own_uvs=True))
    print(part["name"], len(indices) // 3)


def write(directory):
    paint, fittings = mapped_faces()
    assert sum(map(len, fittings.values())) == 3674 * 3
    files = {}
    for name in ("airframe", "dressed"):
        path = directory / (name + ".json")
        files[path] = json.loads(path.read_text())
        for part in files[path]["parts"]:
            finish(part, paint, fittings)
    assert not paint and not fittings, (len(paint), list(paint)[:1], fittings.keys())
    for path, data in files.items():
        path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    write(Path(sys.argv[sys.argv.index("--") + 1]))
