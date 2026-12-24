"""The Praetor's line geometry for its boot video, from the scene art/blender/mrb150_airframe.py builds: every visible
part's triangles and feature edges, with the wing folded and extended, as the Centurion's boot_edges.py writes them.

blender --background --factory-startup --python-exit-code 1 --python art/blender/boot_edges.py -- --views none [--edges NPZ]
"""
import math
import os
import runpy
import sys

import bpy
import numpy as np

FEATURE_DEG = 28.0  # as the Centurion's
HIDDEN = ("bay_", "panel_", "line_")

here = os.path.dirname(os.path.abspath(__file__))
argv = sys.argv[sys.argv.index("--") + 1:]
out = argv[argv.index("--edges") + 1] if "--edges" in argv else os.path.join(here, "../../.cache/art/boot/praetor_edges.npz")
scene = runpy.run_path(os.path.join(here, "mrb150_airframe.py"), run_name="airframe")


def points(obj):
    me = obj.data
    flat = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", flat)
    m = np.array(obj.matrix_world)
    return flat.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def lines(obj):
    me = obj.data
    me.calc_loop_triangles()
    faces = {}
    for poly in me.polygons:
        for key in poly.edge_keys:
            faces.setdefault(tuple(sorted(key)), []).append(poly.normal.copy())
    limit = math.cos(math.radians(FEATURE_DEG))
    edges = [k for k, n in faces.items() if len(n) != 2 or n[0].dot(n[1]) < limit]
    return np.array([t.vertices[:] for t in me.loop_triangles], np.int32).reshape(-1, 3), np.array(edges, np.int32).reshape(-1, 2)


def shown():
    bpy.context.view_layer.update()
    return {n: o for n, o in scene["OBJ"].items() if o.type == "MESH" and len(o.data.polygons) and not n.startswith(HIDDEN)}


scene["build_mrb"](0.0)
folded = {n: (points(o), *lines(o)) for n, o in shown().items()}
scene["build_mrb"](1.0)
extended = {n: points(o) for n, o in shown().items()}
data = {"names": np.array(sorted(folded)), "states": np.array(["folded", "extended"])}
for j, name in enumerate(data["names"]):
    verts, tris, edges = folded[name]
    states = np.stack([np.eye(4), np.eye(4)])
    slide = extended[name] - verts
    if np.abs(slide).max() > 1e-4:
        if np.ptp(slide, axis=0).max() > 1e-3:
            raise SystemExit(f"BOOT EDGES FAIL: {name} changes shape as the wing extends")
        states[1][:3, 3] = slide.mean(0)
    data[f"v{j}"], data[f"t{j}"], data[f"e{j}"], data[f"m{j}"] = verts, tris, edges, states
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
np.savez_compressed(out, **data)
print("BOOT EDGES", out, len(folded), "parts", sum(len(p[1]) for p in folded.values()), "triangles", " ".join(sorted(folded)))
