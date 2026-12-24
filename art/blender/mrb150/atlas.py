"""The MRB-150's own texture atlas: seams along real breaks in the skin (panel frames, leading and trailing edges, sharp
corners), one angle based unwrap at one density, and a concave pack with a six pixel gutter, as the Centurion's
exterior pass lays its skin out. The right side wears the left's texels, but for the boxes where writing or a
roundel has to read the right way round."""
import math
from collections import defaultdict

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

SIZE, MARGIN = 4096, 3 / 2048
GRID = 1024  # the packer's cells across the picture
CELL = SIZE // GRID
SHARP = 40.0  # degrees between two faces that always part
LEAST = 0.4  # square metres: a smaller scrap joins the skin it runs on into
BURIED, NEAR = 0.35, 0.5  # density of skin nothing can see, and how close everything round it must stand
SPLITS = {"layout_body": (1, (15.44, 26.06, 36.65, 49.56, 60.16, 68.5)), "layout_wing": (0, (16.5, 26.8)),
          "layout_fairing": (1, (24.6, 36.6)), "layout_stage": (0, ()), "layout_tail": (0, ())}
SPANWISE = ("wing", "flap", "aileron", "spoiler", "strut", "stab", "elevator")
SWATCHES = ("MRB150_dark", "MRB150_metal", "MRB150_structure")
FIXED = ("fuselage", "wing_fairing", "wing_L", "wing_R", "fin", "stab", "strut", "sponson", "nacelle", "pylon", "bay_door")
OUT = ("fan_", "nozzle_", "gear_", "wheel_", "bay_liner")  # not skinned here


class Face:
    __slots__ = ("obj", "index", "co", "n", "c", "area", "sheet", "uv", "verts", "source", "apart", "buried")


def skin_faces(objs):
    out = []
    for name, o in objs.items():
        if name.startswith(OUT):
            continue
        me, mw = o.data, o.matrix_world
        rot = mw.to_3x3()
        kinds = [m.name.split(".")[0] if m else "" for m in me.materials]
        laid = me.uv_layers.get("layout") or me.uv_layers.get("UVMap")
        lining = inward_copies(me, mw) if name.startswith("nose_") else ()
        for p in me.polygons:
            kind = kinds[p.material_index]
            if not kind.startswith(("MRB150_skin_", "MRB150_nose")) or p.index in lining:
                continue
            f = Face()
            f.obj, f.index, f.verts = name, p.index, [(name, i) for i in p.vertices]
            f.co, f.n = [mw @ me.vertices[i].co for i in p.vertices], (rot @ p.normal).normalized()
            f.c, f.area = sum(f.co, Vector()) / len(f.co), p.area
            f.sheet = kind.replace("MRB150_skin_", "") if kind != "MRB150_nose" else "nose"
            w, h = bpy.data.images[f.sheet].size if f.sheet != "nose" else (4096, 4096)
            f.uv = [Vector((laid.data[li].uv.x * w, laid.data[li].uv.y * h)) for li in p.loop_indices]
            f.source, f.apart, f.buried = None, False, False
            out.append(f)
    return out


def inward_copies(me, mw):
    """The Centurion's nose carries a copy of its skin facing in, seen only through a hole: those faces wear a swatch."""
    tree = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
    out = set()
    for p in me.polygons:
        if any(me.polygons[i].normal.dot(p.normal) < -0.99 for _, _, i, _ in tree.find_nearest_range(p.center, 1e-3)):
            out.add(p.index)
    if not out:
        return out
    rows = {}
    for p in me.polygons:
        rows.setdefault(round(p.center.y * 2), []).append(p.center.z)
    middle = {k: (min(v) + max(v)) / 2 for k, v in rows.items()}
    return {i for i in out if me.polygons[i].normal.dot(me.polygons[i].center - Vector((0, me.polygons[i].center.y, middle[round(me.polygons[i].center.y * 2)]))) < 0}


def share(faces, apart):
    """Right side faces take the left's texels: f.source is the face they follow."""
    left = [f for f in faces if f.c.x > -1e-4]
    tree = KDTree(len(left))
    for i, f in enumerate(left):
        tree.insert(f.c, i)
    tree.balance()
    for f in faces:
        if f.c.x > -1e-4:
            continue
        if apart(f):
            f.apart = True
            continue
        here, n = Vector((-f.c.x, f.c.y, f.c.z)), Vector((-f.n.x, f.n.y, f.n.z))
        for _, i, _ in tree.find_n(here, 4):
            g = left[i]
            if (g.c - here).length < 0.004 and len(g.co) == len(f.co) and abs(g.area - f.area) < 0.03 * g.area + 1e-5 and n.dot(g.n) > 0.95:
                if f.sheet == "nose" and max(min((a - b).length for b in g.uv) for a in f.uv) > 1.5:
                    f.apart = True  # the Centurion gives this side of its nose its own texels, for its stencils
                    break
                f.source = g
                break
    return [f for f in faces if f.source is None]


def hidden(owners, objs):
    """Marks skin with something solid close over it on every side: what lies inside a fairing or a joint."""
    co, tris = [], []
    for name, o in objs.items():
        if name.startswith(("gear_", "wheel_", "wing_tele", "bay_")):
            continue
        base = len(co)
        co += [o.matrix_world @ v.co for v in o.data.vertices]
        tris += [[base + i for i in p.vertices] for p in o.data.polygons]
    tree = BVHTree.FromPolygons(co, tris)
    rays = []
    for k in range(14):
        z = 1 - (k + 0.5) / 14 * 0.92
        a = k * 2.39996
        rays.append(Vector((math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z)))
    for f in owners:
        if f.obj.startswith(FIXED):
            turn = f.n.to_track_quat("Z", "Y")
            f.buried = all(tree.ray_cast(f.c + f.n * 0.008, turn @ r, NEAR)[0] is not None for r in rays)


def cell(f):
    axis, stops = SPLITS.get(f.sheet, (0, ()))
    return int(np.searchsorted(stops, abs(f.c[axis])))


def islands(owners):
    """Every owner's island number, and the edges cut between them."""
    edges = defaultdict(list)
    for i, f in enumerate(owners):
        for k, v in enumerate(f.verts):
            w = f.verts[(k + 1) % len(f.verts)]
            edges[(v, w) if v < w else (w, v)].append((i, k))
    smooth, joined = defaultdict(list), []
    limit = math.cos(math.radians(SHARP))
    for sides in edges.values():
        if len(sides) != 2:
            continue
        (i, a), (j, b) = sides
        f, g = owners[i], owners[j]
        if f.sheet != g.sheet or f.apart != g.apart or f.n.dot(g.n) < limit:
            continue
        length = (f.co[a] - f.co[(a + 1) % len(f.co)]).length
        smooth[i].append((j, length))
        smooth[j].append((i, length))
        near = 0.0
        for k in (a, (a + 1) % len(f.verts)):
            other = g.verts.index(f.verts[k])
            near = max(near, (f.uv[k] - g.uv[other]).length)
        if near < (0.6 if f.sheet == "nose" else 14.0) and cell(f) == cell(g):
            joined.append((i, j))
    label = list(range(len(owners)))

    def find(i):
        while label[i] != i:
            label[i] = label[label[i]]
            i = label[i]
        return i
    for i, j in joined:
        label[find(i)] = find(j)
    # what is buried parts from what shows where there is enough of it to matter
    group = [find(i) for i in range(len(owners))]
    dark = defaultdict(float)
    for i, f in enumerate(owners):
        dark[group[i]] += f.area if f.buried else 0.0
    for i, f in enumerate(owners):
        f.buried = f.buried and dark[group[i]] > 2.0
    label = list(range(len(owners)))
    for i, j in joined:
        if owners[i].buried == owners[j].buried:
            label[find(i)] = find(j)
    for _ in range(4):  # scraps
        area, touch = defaultdict(float), defaultdict(lambda: defaultdict(float))
        for i, f in enumerate(owners):
            area[find(i)] += f.area
        for i, around in smooth.items():
            a = find(i)
            for j, length in around:
                b = find(j)
                if a != b:
                    touch[a][b] += length
        moved = False
        for a in sorted(touch, key=lambda a: area[a]):
            if area[a] < LEAST and find(a) == a:
                b = find(max(touch[a], key=touch[a].get))
                if b != a:
                    label[a] = b
                    area[b] += area[a]
                    moved = True
        if not moved:
            break
    group = [find(i) for i in range(len(owners))]
    for i, f in enumerate(owners):
        f.buried = owners[group[i]].buried
    # a tube has to be slit before it lies flat: along its underside
    faces_of = defaultdict(list)
    for i, g in enumerate(group):
        faces_of[g].append(i)
    cut = set()
    for g, members in faces_of.items():
        total = sum(owners[i].area for i in members)
        lean = sum((owners[i].n * owners[i].area for i in members), Vector()) / max(total, 1e-9)
        verts, count, open_edges = set(), set(), 0
        for i in members:
            f = owners[i]
            for k, v in enumerate(f.verts):
                w = f.verts[(k + 1) % len(f.verts)]
                verts.add(v)
                count.add((v, w) if v < w else (w, v))
        if len(verts) - len(count) + len(members) == 1 or lean.length > 0.55:
            continue
        N = np.array([tuple(owners[i].n) for i in members]) * np.sqrt([[owners[i].area] for i in members])
        axis = Vector(np.linalg.svd(N, full_matrices=False)[2][-1])
        mid = sum((owners[i].c * owners[i].area for i in members), Vector()) / total
        down = Vector((0, 0, -1)) if abs(axis.z) < 0.9 else Vector((-1, 0, 0))
        down = (down - axis * down.dot(axis)).normalized()
        across = axis.cross(down)
        inside = set(members)
        for i in members:
            f = owners[i]
            for k, v in enumerate(f.verts):
                w = f.verts[(k + 1) % len(f.verts)]
                key = (v, w) if v < w else (w, v)
                for j, _ in edges[key]:
                    if j != i and j in inside:
                        a, b = (owners[q].c - mid for q in (i, j))
                        if a.dot(across) * b.dot(across) <= 0 and a.dot(down) + b.dot(down) > 0:
                            cut.add(key)
    for key, sides in edges.items():
        if len(sides) != 2 or group[sides[0][0]] != group[sides[1][0]]:
            cut.add(key)
    return group, cut


def flat_mesh(owners, cut):
    """The owners as one mesh with their seams, and three swatch squares after them."""
    number, co, polys = {}, [], []
    for f in owners:
        ids = []
        for v, q in zip(f.verts, f.co):
            if v not in number:
                number[v] = len(co)
                co.append(q)
            ids.append(number[v])
        polys.append(ids)
    for k in range(len(SWATCHES)):
        base = len(co)
        co += [Vector((k * 2 + x * 0.5, -50 + y * 0.5, 0)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        polys.append([base, base + 1, base + 2, base + 3])
    me = bpy.data.meshes.new("atlas")
    me.from_pydata(co, [], polys)
    me.uv_layers.new(name="atlas")
    seams = {tuple(sorted((number[a], number[b]))) for a, b in cut}
    for e in me.edges:
        e.use_seam = tuple(sorted(e.vertices)) in seams
    o = bpy.data.objects.new("atlas", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def edit(o, *steps):
    for x in bpy.context.view_layer.objects:
        x.select_set(x == o)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    for step in steps:
        step()
    bpy.ops.object.mode_set(mode="OBJECT")


def loops_of(o):
    uv = np.empty(len(o.data.loops) * 2)
    o.data.uv_layers["atlas"].data.foreach_get("uv", uv)
    return uv.reshape(-1, 2)


def settle(o, owners, group):
    """Turns each island until its frames and spars run along the texel grid, and draws buried skin small."""
    uv, me = loops_of(o), o.data
    turn, members = defaultdict(lambda: [0.0, 0.0]), defaultdict(list)
    for p, f, g in zip(me.polygons, owners, group):
        members[g].append(p)
        axis = Vector((1, 0, 0)) if f.obj.startswith(SPANWISE) else Vector((0, 1, 0))
        d = axis - f.n * axis.dot(f.n)
        li = p.loop_start
        e1, e2 = f.co[1] - f.co[0], f.co[2] - f.co[0]
        a, b, c = e1.dot(e1), e1.dot(e2), e2.dot(e2)
        det = a * c - b * b
        if d.length < 0.3 or det < 1e-14:
            continue
        s, t = (d.dot(e1) * c - d.dot(e2) * b) / det, (d.dot(e2) * a - d.dot(e1) * b) / det
        way = (uv[li + 1] - uv[li]) * s + (uv[li + 2] - uv[li]) * t
        angle = math.atan2(way[1], way[0]) * 4
        turn[g][0] += f.area * math.cos(angle)
        turn[g][1] += f.area * math.sin(angle)
    for g, polys in members.items():
        li = np.concatenate([np.arange(p.loop_start, p.loop_start + p.loop_total) for p in polys])
        angle = -math.atan2(turn[g][1], turn[g][0]) / 4
        k = BURIED if owners[polys[0].index].buried else 1.0
        c, s = math.cos(angle) * k, math.sin(angle) * k
        mid = uv[li].mean(0)
        q = uv[li] - mid
        uv[li] = mid + np.column_stack([q[:, 0] * c - q[:, 1] * s, q[:, 0] * s + q[:, 1] * c])
    me.uv_layers["atlas"].data.foreach_set("uv", uv.ravel())


def covered(polys):
    """The grid cells polygons touch, as an array of booleans that starts at their lowest corner."""
    lo = np.min([p.min(0) for p in polys], 0)
    size = np.floor(np.max([p.max(0) for p in polys], 0) - lo).astype(int) + 1
    out = np.zeros(size, bool)
    for p in polys:
        q = p - lo
        for a, b in zip(q, np.roll(q, -1, 0)):
            t = np.linspace(0, 1, int(np.abs(b - a).max() * 3) + 2)[:, None]
            c = np.minimum((a + (b - a) * t).astype(int), size - 1)
            out[c[:, 0], c[:, 1]] = True
        i0, i1 = q.min(0).astype(int), np.minimum(q.max(0).astype(int), size - 1)
        if (i1 - i0).min() > 0:
            x, y = np.meshgrid(np.arange(i0[0], i1[0] + 1) + 0.5, np.arange(i0[1], i1[1] + 1) + 0.5, indexing="ij")
            inside = np.zeros(x.shape, bool)
            for a, b in zip(q, np.roll(q, -1, 0)):
                if a[1] != b[1]:
                    inside ^= ((a[1] > y) != (b[1] > y)) & (x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
            out[i0[0]:i1[0] + 1, i0[1]:i1[1] + 1] |= inside
    return out


def pack(o, group):
    """Lays the islands out in the square by their real outlines, largest first, each as low as it goes in the best of four
    turns, at the largest scale that fits. Small ones are set in rows first and go in as blocks."""
    uv, polys = loops_of(o), defaultdict(list)
    for p, g in zip(o.data.polygons, group):
        polys[g].append(np.arange(p.loop_start, p.loop_start + p.loop_total))
    loops = {g: np.concatenate(v) for g, v in polys.items()}
    area = sum(abs((uv[q, 0] * np.roll(uv[q, 1], -1) - uv[q, 1] * np.roll(uv[q, 0], -1)).sum()) / 2 for v in polys.values() for q in v)
    size = {g: np.ptp(uv[l], axis=0) for g, l in loops.items()}
    for g, (w, h) in size.items():  # long side along v
        if w > h:
            uv[loops[g]] = uv[loops[g]] @ np.array([[0, 1], [-1, 0]])
            size[g] = np.array([h, w])
    gap = math.ceil(SIZE * MARGIN / CELL)
    for fill in np.arange(0.84, 0.4, -0.02):
        scale = math.sqrt(fill / area) * GRID  # cells a unit
        margin, across = SIZE * MARGIN / CELL, GRID / 8
        small = sorted((g for g in loops if size[g][1] * scale < 28), key=lambda g: -size[g][1])
        rows, x, y, tall, block = [], 0.0, 0.0, 0.0, []
        for g in small:
            w, h = size[g] * scale
            if x and x + w > across:
                x, y, tall = 0.0, y + tall + margin, 0.0
                if y > across:
                    rows.append(block)
                    y, block = 0.0, []
            block.append((g, np.array([x, y])))
            x, tall = x + w + margin, max(tall, h)
        rows.append(block)
        pieces = [([q for q in polys[g]], {g: np.zeros(2)}) for g in loops if size[g][1] * scale >= 28]
        pieces += [([q for g, _ in b for q in polys[g]], dict(b)) for b in rows if b]
        laid = uv * scale
        for _, members in pieces:
            for g, at in members.items():
                laid[loops[g]] += at - laid[loops[g]].min(0)
        masks = [covered([laid[q] for q in ps]) for ps, _ in pieces]
        if place(pieces, masks, loops, laid, gap):
            break
    else:
        raise ValueError("The skin does not fit its picture")
    o.data.uv_layers["atlas"].data.foreach_set("uv", (laid / GRID).ravel())


def place(pieces, masks, loops, laid, gap):
    shape = GRID, GRID
    taken = np.zeros((GRID, GRID), np.float32)
    for i in sorted(range(len(pieces)), key=lambda i: -masks[i].sum()):
        sky, best = np.fft.rfft2(taken, shape), None
        for turn in range(4):
            mask = np.rot90(masks[i], turn)
            w, h = mask.shape
            if w + 2 * gap > GRID or h + 2 * gap > GRID:
                continue
            hits = np.fft.irfft2(sky * np.conj(np.fft.rfft2(mask.astype(np.float32), shape)), shape)[gap:GRID - w - gap + 1, gap:GRID - h - gap + 1]
            free = np.argwhere(hits.T < 0.5)
            if len(free):
                y, x = free[0]
                key = (y + h, x)
                if best is None or key < best[0]:
                    best = key, turn, x + gap, y + gap, mask
        if best is None:
            return False
        _, turn, x, y, mask = best
        w, h = mask.shape
        for dx in range(-gap, gap + 1):
            for dy in range(-gap, gap + 1):
                if dx * dx + dy * dy <= (gap + 0.5) ** 2:
                    np.maximum(taken[x + dx:x + dx + w, y + dy:y + dy + h], mask, out=taken[x + dx:x + dx + w, y + dy:y + dy + h])
        lp = np.concatenate([loops[g] for g in pieces[i][1]])
        W, H = masks[i].shape
        a, b = laid[lp, 0].copy(), laid[lp, 1].copy()
        a, b = {0: (a, b), 1: (H - b, a), 2: (W - a, H - b), 3: (b, W - a)}[turn]
        laid[lp] = np.column_stack([a + x, b + y])
    return True


def density(o, owners):
    """Pixels a metre along each triangle's worse axis, by part, and what the pack fills."""
    uv, rows, used = loops_of(o) * SIZE, defaultdict(list), 0.0
    for p, f in zip(o.data.polygons, owners):
        li = p.loop_start
        for k in range(1, len(f.co) - 1):
            e1, e2 = f.co[k] - f.co[0], f.co[k + 1] - f.co[0]
            area = e1.cross(e2).length / 2
            if area < 1e-7:
                continue
            x = e1.normalized()
            y = e1.cross(e2).normalized().cross(x)
            G = np.array([[e1.length, e2.dot(x)], [0.0, e2.dot(y)]])
            T = np.column_stack([uv[li + k] - uv[li], uv[li + k + 1] - uv[li]])
            low = np.linalg.svd(T @ np.linalg.inv(G), compute_uv=False)
            used += abs(np.linalg.det(T)) / 2
            rows[f.obj if not f.buried else "buried"].append((low[1], low[0], area))
    out = {}
    for name, r in sorted(rows.items()):
        r = np.array(r)
        order = np.argsort(r[:, 0])
        share_ = np.cumsum(r[order, 2]) / r[:, 2].sum()
        out[name] = dict(area=round(float(r[:, 2].sum()), 1), mean=round(float(math.sqrt((r[:, 0] * r[:, 1] * r[:, 2]).sum() / r[:, 2].sum())), 1),
                         p5=round(float(r[order, 0][np.searchsorted(share_, 0.05)]), 1), collapsed=int(((r[:, 0] * r[:, 1] < 1e-3) & (r[:, 2] > 0.01)).sum()))
    return out, used / SIZE ** 2


def lay_out(objs, apart):
    """Gives every skinned object a layer named atlas. Returns the owner faces' mesh and the report."""
    faces = skin_faces(objs)
    owners = share(faces, apart)
    hidden(owners, objs)
    group, cut = islands(owners)
    o = flat_mesh(owners, cut)
    whole = owners + [None] * len(SWATCHES)
    edit(o, lambda: bpy.ops.uv.unwrap(method="ANGLE_BASED", margin=0.0), bpy.ops.uv.average_islands_scale)
    settle(o, owners, group)
    pack(o, group + [("swatch", k) for k in range(len(SWATCHES))])
    uv = loops_of(o)
    layers = {}
    for name, obj in objs.items():
        if name.startswith(OUT) or not obj.data.polygons:
            continue
        layers[name] = np.zeros((len(obj.data.loops), 2))
    starts = [p.loop_start for p in o.data.polygons]
    placed = {id(f): starts[i] for i, f in enumerate(owners)}
    middle = {s: uv[starts[len(owners) + k]:starts[len(owners) + k] + 4].mean(0) for k, s in enumerate(SWATCHES)}
    for name, layer in layers.items():
        me = objs[name].data
        kinds = [m.name.split(".")[0] if m else "" for m in me.materials]
        for p in me.polygons:  # a skin face that is not laid out faces inward
            layer[p.loop_start:p.loop_start + p.loop_total] = middle.get(kinds[p.material_index], middle["MRB150_dark"])
    for f in faces:
        g = f.source or f
        at, to = placed[id(g)], objs[f.obj].data.polygons[f.index].loop_start
        for k, q in enumerate(f.co):
            j = k
            if g is not f:
                here = Vector((q.x if f.c.x * g.c.x > 0 else -q.x, q.y, q.z))
                j = min(range(len(g.co)), key=lambda i: (g.co[i] - here).length_squared)
            layers[f.obj][to + k] = uv[at + j]
    mine, seen = {(f.obj, f.index) for f in owners}, {(f.obj, f.index) for f in faces}
    for name, layer in layers.items():
        me = objs[name].data
        own = me.attributes.get("atlas_owner") or me.attributes.new("atlas_owner", "INT", "FACE")
        lining = lambda p: name.startswith("nose_") and kinds[p.material_index] == "MRB150_nose" and (name, p.index) not in seen
        kinds = [m.name.split(".")[0] if m else "" for m in me.materials]
        own.data.foreach_set("value", [-1 if lining(p) else (name, p.index) in mine for p in me.polygons])
        slot = me.uv_layers.get("atlas") or me.uv_layers.new(name="atlas")
        slot.data.foreach_set("uv", layer.ravel())
    parts, filled = density(o, owners)
    report = dict(faces=len(faces), owners=len(owners), islands=len(set(group)), filled=round(filled, 3), parts=parts,
                  unmatched_right=sum(1 for f in owners if f.c.x < -1e-3 and not f.apart), apart_area=round(sum(f.area for f in owners if f.apart), 1),
                  swatches={k: [round(float(c), 6) for c in v] for k, v in middle.items()})
    return o, owners, group, report
