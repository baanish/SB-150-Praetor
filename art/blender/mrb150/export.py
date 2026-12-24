"""The detailed airframe in the form the game's build reads (mrb150_export.py's airframe.json), on its atlas if it has been
laid out and otherwise with every skin corner on the atlas's plain spot, so it flies in one flat shade. The measured
airframe's export gives each part its collider and its distant mesh, so masts and vents add to neither. The nose, which is
the Centurion's with this aircraft's skin, and the gear doors go to dressed.json by the names of the parts they replace."""
import json
import math
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from mrb150_export import BAY_UV

from .body import target

PAINTED = ("MRB150_dark", "MRB150_metal", "MRB150_structure")  # drawn from the skin's atlas, not a slot of their own
SKIPPED = ("fan_", "nozzle_", "gear_", "wheel_")  # the Centurion's own, still in the prefab
DRESSED = ("nose_", "geardoor_")  # its parts too, but wearing this aircraft's skin


def middle(outline):
    """The middle of the box round the collider the game's build makes of an outline: it hangs a part's weight and lift there."""
    P = np.array(outline).reshape(-1, 3)
    i = np.arange(120)
    y = 1 - 2 * (i + 0.5) / 120
    r, a = np.sqrt(1 - y * y), i * 2.399963
    kept = P[(np.stack([r * np.cos(a), y, r * np.sin(a)], 1) @ P.T).argmax(1)]
    return [round(v, 5) for v in ((kept.min(0) + kept.max(0)) / 2).tolist()]


def back_outline(m, fairing, unity, origin):
    """The raised back's own points for the colliders, by the body part they lie on."""
    first, last = fairing.ends()
    owner, out = target(m), {}
    for s in np.arange(first, last, 0.5):
        reach = fairing.reach(s)
        for deg in np.linspace(-reach, reach, 25):
            out.setdefault(owner(Vector((0, s, 0))), []).extend(unity(fairing.point(s, deg) - origin))
    return out


def raised(m, old, unity, origin, fairing):
    """The measured part with its wing fairing laid along the detailed one, as the distant mesh shows it."""
    first, last = fairing.ends()
    rings = [m.PLAIN_FAIRING[i:i + 32] for i in range(0, len(m.PLAIN_FAIRING) - 2, 32)]  # 25 round the outside, 7 back under it
    at = np.array([ring[0].y for ring in rings])
    to = np.interp(at, (at[0], fairing.full0, fairing.full1, at[-1]), (first, fairing.full0, fairing.full1, last))
    where = {}
    for ring, s in zip(rings, to):
        for i, p in enumerate(ring):
            deg = (i - 12) / 12 * fairing.reach(s) if i < 25 else (28 - i) / 4 * 50.0
            q = fairing.point(s, deg, 0.06 if i < 25 else -1.0)  # proud of the body's coarse faces
            where[tuple(unity(p - origin))] = q, fairing.normal(s, deg) if i < 25 else -fairing.hull.normal(s, deg)
    V, N = (np.array(old[k]).reshape(-1, 3).copy() for k in ("vertices", "normals"))
    for i, p in enumerate(V):
        if tuple(p) in where:
            q, n = where[tuple(p)]
            V[i], N[i] = unity(q - origin), unity(n)
    return dict(old, vertices=V.ravel().tolist(), normals=N.ravel().tolist())


def write(m, directory, measured, fairing):
    origin = Vector((0, m.L / 2, m.ZC))
    unity = lambda p: [round(v, 5) for v in (-p.x, p.z, -p.y)]
    known = json.loads(Path(measured).read_text(encoding="utf-8"))
    parts, lookup, dressed, skins = {}, {}, set(), {}
    laid_out = any(o.data.uv_layers.get("atlas") for o in m.OBJ.values())

    def add(name, corners, slot):
        part = parts.setdefault(name, dict(name=name, vertices=[], normals=[], uvs=[], triangles=[]))
        faces = part["triangles"]
        if slot:
            faces = part.setdefault("trim", {}).setdefault(slot, dict(slot=slot, triangles=[]))["triangles"]
        seen = lookup.setdefault(name, {})
        for v, n, uv in reversed(corners):
            key = (*unity(v - origin), *unity(n), *uv)
            if key not in seen:
                seen[key] = len(seen)
                part["vertices"] += key[:3]
                part["normals"] += key[3:6]
                part["uvs"] += uv
            faces.append(seen[key])

    for key, obj in m.OBJ.items():
        me = obj.data
        laid = me.uv_layers.get("atlas")
        if "part" not in obj or key.startswith(SKIPPED) or key.startswith(DRESSED) and not laid:
            continue
        if key.startswith(DRESSED):
            dressed.add(obj["part"])
        me.calc_loop_triangles()
        owner = m.TARGETS.get(key) or (lambda c, name=obj["part"]: name)
        normals, world = me.corner_normals, obj.matrix_world
        for tri in me.loop_triangles:
            material = me.materials[tri.material_index].name.split(".")[0]
            slot = None if material.startswith(("MRB150_skin", "MRB150_nose")) or material in PAINTED else material.replace("MRB150_glass", "glass")
            name = owner(me.polygons[tri.polygon_index].center)
            if slot in ("light_red", "light_green") and key.startswith("wing_tele3"):
                name, slot = "navlight_" + key[-1], None
            if not slot:
                skins.setdefault(name, []).append(material.startswith("MRB150_skin"))
            sheet = laid if not slot else me.uv_layers.get("UVMap") if key.startswith(DRESSED) else None  # the Centurion's trim keeps its own
            add(name, [(world @ me.vertices[i].co, normals[j].vector, [round(c, 6) for c in sheet.data[j].uv] if sheet else list(BAY_UV))
                       for i, j in zip(tri.vertices, tri.loops)], slot)
            if slot and sheet:
                parts[name]["trim"][slot]["own_uvs"] = True

    path = Path(directory, "airframe.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    worn = [parts.pop(name) for name in sorted(dressed)]
    for part in worn:
        part["trim"] = list(part.get("trim", {}).values())
    if worn:
        Path(directory, "dressed.json").write_text(json.dumps(dict(parts=worn), separators=(",", ":"), allow_nan=False), encoding="utf-8")

    back = back_outline(m, fairing, unity, origin)
    for old in known["parts"]:
        name = old["name"]
        part = parts[name]
        part.update({k: old[k] for k in ("pivot", "axis", "travel", "tip") if old.get(k)})
        if "trim" in part:
            part["trim"] = list(part["trim"].values())
        if not name.startswith(("navlight_", "bay")):
            part["hull"] = old["vertices"] + back.get(name, [])
            if middle(part["hull"]) != middle(old["vertices"]):  # the back is a cover: weight and lift stay where the plain body has them
                part["centre"] = middle(old["vertices"])
            if name == "Centurion":
                old = raised(m, old, unity, origin, fairing)
            parts[name + "_lod1"] = dict(distant(old, part, skins[name]) if laid_out else dict({k: old[k] for k in ("vertices", "normals", "triangles")}, uvs=list(BAY_UV) * (len(old["vertices"]) // 3)),
                                         name=name + "_lod1", trim=old.get("trim", []))
    strangers = set(parts) - {p["name"] for p in known["parts"]} - {p["name"] + "_lod1" for p in known["parts"]}
    if strangers:
        raise ValueError(f"No such exported parts: {sorted(strangers)}")
    check_hinges(m, parts, unity, origin)
    data = dict(parts=list(parts.values()), engines=known["engines"], bays=known["bays"], floor=known["floor"])
    fans = [v for e in sorted(m.ENGINES, key=lambda e: e["num"]) for v in unity(e["fan"] - origin)]
    if max(abs(a - b) for a, b in zip(fans, known["engines"])) > 1e-3:
        raise ValueError("The engines have moved")
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    full = [p for n, p in parts.items() if not n.endswith("_lod1")]
    count = lambda p: (len(p["triangles"]) + sum(len(t["triangles"]) for t in p.get("trim", ()))) // 3
    print(f"exported {len(full)} parts, {sum(map(count, full))} triangles, to {path}")


def distant(old, part, skin):
    """The measured part as the distant mesh, each face wearing the piece of the atlas the detailed skin nearest it wears. skin says which
    triangles are skin: only a nacelle, which is seen into, wears the dark of the gaps and ducts under it."""
    V, N, T = (np.array(old[k]).reshape(-1, 3) for k in ("vertices", "normals", "triangles"))
    v, n, uv, t = (np.array(part[k]).reshape(-1, w) for k, w in (("vertices", 3), ("normals", 3), ("uvs", 2), ("triangles", 3)))
    if not old["name"].startswith("nacelle"):
        t = t[skin]
    ids = {}
    spot = [ids.setdefault((*np.round(p, 4), *np.round(q, 5)), len(ids)) for p, q in zip(v, uv)]
    label = list(range(len(ids)))

    def find(i):
        while label[i] != i:
            label[i] = label[label[i]]
            i = label[i]
        return i
    for a, b, c in t:
        a, b, c = find(spot[a]), find(spot[b]), find(spot[c])
        label[b] = a
        label[find(c)] = a
    pieces = {}
    for i, tri in enumerate(t):
        pieces.setdefault(find(spot[tri[0]]), []).append(i)
    home = {i: k for k, members in pieces.items() for i in members}
    points = [Vector(p) for p in v]
    whole, trees = BVHTree.FromPolygons(points, t.tolist()), {}
    out, seen, faces, sheet = [], {}, [], []
    for tri in T:
        centre, way = Vector(V[tri].mean(0)), N[tri].mean(0)
        near = [(d, i) for _, _, i, d in whole.find_nearest_range(centre, 0.6) if n[t[i]].mean(0) @ way > 0.3]
        k = home[min(near)[1] if near else whole.find_nearest(centre)[2]]
        if k not in trees:
            trees[k] = BVHTree.FromPolygons(points, t[pieces[k]].tolist())
        for j in tri:
            q, _, i, _ = trees[k].find_nearest(Vector(V[j]))
            a, b, c = t[pieces[k][i]]
            share = np.linalg.lstsq(np.column_stack([v[b] - v[a], v[c] - v[a]]), np.array(q) - v[a], rcond=None)[0]
            w = np.clip(uv[a] + (uv[b] - uv[a]) * share[0] + (uv[c] - uv[a]) * share[1], 0, 1).round(5)
            key = (int(j), *w)
            if key not in seen:
                seen[key] = len(seen) + len(V)
                out.append(int(j))
                sheet += w.tolist()
            faces.append(seen[key])
    # the trims' corners stay where they were, on the plain spot
    return dict(vertices=old["vertices"] + V[out].ravel().tolist(), normals=old["normals"] + N[out].ravel().tolist(), triangles=faces, uvs=list(BAY_UV) * len(V) + sheet)


def check_hinges(m, parts, unity, origin):
    """The detailed parts turn and slide about the measured airframe's own lines."""
    for obj in m.OBJ.values():
        part = parts.get(obj.get("part"))
        if not part or "pivot" not in part:
            continue
        if "hinge_a" in obj:
            a, b = (Vector(unity(Vector(obj[k]) - origin)) for k in ("hinge_a", "hinge_b"))
            pivot, axis = Vector(part["pivot"]), Vector(part["axis"])
            away = ((a - pivot) - axis * (a - pivot).dot(axis)).length
            turn = math.degrees((b - a).normalized().cross(axis).length)
            if away > 2e-3 or turn > 0.05:
                raise ValueError(f"{part['name']}: hinge {away:.4f} m and {turn:.3f} degrees off")
        elif (Vector(unity(Vector(obj["slide"]))) - Vector(part["travel"])).length > 2e-3:
            raise ValueError(f"{part['name']}: slides {tuple(obj['slide'])}")
