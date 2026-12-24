"""Shell builders the MRB-150's parts share: lifting surfaces with real coves behind their hinged panels, the fillets that
blend one member into another, and the step from a finished shell to a scene object with its layout coordinates."""
import math
from contextlib import contextmanager

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from m4 import surface as sf

TE = 0.0016  # half the trailing edge's thickness, a fraction of the chord
CLEAR = 0.03  # a hinged surface to its cove, metres
LIP = 0.015  # least skin thickness at a cove's lip


def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def table(rows, x):
    """Linear interpolation in ((x, y), ...)."""
    if x <= rows[0][0]:
        return rows[0][1]
    for (x0, y0), (x1, y1) in zip(rows, rows[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return rows[-1][1]


@contextmanager
def patched(module, **values):
    """A donor module's constants or functions swapped for the length of a build."""
    held = {k: getattr(module, k) for k in values}
    for k, v in values.items():
        setattr(module, k, v)
    try:
        yield
    finally:
        for k, v in held.items():
            setattr(module, k, v)


def shell(name):
    part = sf.Part(name, ("skin",))
    part.fair = []  # (point, normal): where a blend lands on another skin and must shade as that skin does
    part.outward = []  # (point, normal): which way an open sheet faces
    part.blends = []  # its blends, each as rings of points from one member to the other
    return part


# ---------- lifting surfaces ----------
class Panel:
    """A lifting surface: frame(x) gives (leading edge, chord, thickness fraction, chord direction, thickness direction,
    camber) at span coordinate x. Every ring has the same columns: the upper trailing edge, the shared chord fractions
    down to the leading edge, back along the lower side. Behind a hinged surface the last AFT columns a side turn into
    the cove, so a cut-out costs no topology."""

    AFT = 7

    def __init__(self, frame, shared):
        self.frame, self.shared = frame, tuple(shared)
        end = self.shared[-1]
        self.aft = tuple(end + (1 - end) * k / self.AFT for k in range(1, self.AFT + 1))
        self.half = len(self.shared) + self.AFT  # columns from the trailing edge to the leading edge's column
        self.count = 2 * self.half - 1

    def point(self, x, t, upper):
        le, c, tc, cd, td, cam = self.frame(x)
        y = 5 * tc * (0.2969 * math.sqrt(max(t, 0.0)) - 0.1260 * t - 0.3516 * t ** 2 + 0.2843 * t ** 3 - 0.1036 * t ** 4)
        y += TE * t
        return le + cd * (t * c) + td * (c * (cam * 4 * t * (1 - t) + (y if upper else -y)))

    def normal(self, x, t, upper):
        e = 0.004
        a = self.point(x, min(t + e, 1.0), upper) - self.point(x, max(t - e, 0.0), upper)
        b = self.point(x + 0.02, t, upper) - self.point(x - 0.02, t, upper)
        n = a.cross(b).normalized()
        return n if (n.dot(self.frame(x)[4]) > 0) == upper else -n

    def ring(self, x):
        ts = self.shared + self.aft
        return [self.point(x, t, True) for t in reversed(ts)] + [self.point(x, t, False) for t in ts[1:]]

    def column(self, t, upper=True):
        """The column of a shared chord fraction."""
        k = min(range(len(self.shared)), key=lambda i: abs(self.shared[i] - t))
        return self.half - 1 - k if upper else self.half - 1 + k

    def at(self, j, x):
        """Point j of the uncut ring at x, on its own; j may fall between two columns."""
        ts, k = self.shared + self.aft, int(j)
        u = [(-1 if i < self.half else 1) * math.sqrt(ts[abs(i - self.half + 1)]) for i in (k, min(k + 1, self.count - 1))]
        u = u[0] + (u[1] - u[0]) * (j - k)
        return self.point(x, u * u, u < 0)

    def fine(self, split=5, near=0.24, rest=1):
        """Its columns with the leading edge's split finer, for a blend that has to turn round it. rest: how the others are split, for a
        blend whose edge runs round a body."""
        out = []
        for k in range(self.count - 1):
            n = split if max(abs(k - self.half + 1), abs(k + 1 - self.half + 1)) <= sum(1 for t in self.shared if t < near * near) else rest
            out += [k + i / n for i in range(n)]
        return out + [self.count - 1]

    # A hinged surface turns about a line on the chord plane at chord fraction h. Angles run from straight up (0)
    # through forward (90) to straight down (180); swing is how far its points turn, (toward up, toward down), degrees.
    def hinge(self, x, h):
        le, c, _, cd, td, _ = self.frame(x)
        H = le + cd * (h * c)
        return H, c, cd, td, (self.point(x, h, True) - H).dot(td), (H - self.point(x, h, False)).dot(td)

    @staticmethod
    def nose(up, down, a):
        """The moving surface's radius at angle a, its flat skins carried on past straight up and down."""
        if a < 0:
            return up / math.cos(math.radians(min(-a, 80)))
        if a > 180:
            return down / math.cos(math.radians(min(a - 180, 80)))
        return up + (down - up) * smooth(0, 180, a)

    def cove(self, x, h, swing, track=0.0):
        """The cut ring: skin to the lips, then the cove round everything the moving surface sweeps. track: the radius
        a track fairing turns in about the hinge, where one hangs under the surface."""
        H, c, cd, td, up, down = self.hinge(x, h)
        reach = [swing[1] * -1 + (swing[0] + swing[1]) * k / 12 for k in range(13)]
        turned = 180 - math.degrees(math.acos(min(0.95, down / track))) - swing[1] - 18 if track else 0.0
        R = lambda a: max(max(self.nose(up, down, a + d) for d in reach) + CLEAR, track + 0.015 if track and a > turned else 0.0)
        at = lambda a, r: H - cd * (r * math.sin(math.radians(a))) + td * (r * math.cos(math.radians(a)))
        rings = []
        for upper in (True, False):
            sign, start = (1, 0.0) if upper else (-1, 180.0)
            a = start
            for _ in range(140):
                q = at(a, R(a))
                t = h + (q - H).dot(cd) / c
                skin = self.point(x, t, upper)
                if (skin - q).dot(td) * sign >= LIP:
                    break
                a += 0.5 * sign
            mid = 90 - 2 * sign
            fold = [at(a + (mid - a) * k / 4, R(a + (mid - a) * k / 4)) for k in range(5)]
            half_way = self.point(x, (self.shared[-1] + t) / 2, upper)
            rings.append([half_way, skin] + fold)
        shared = [self.point(x, t, True) for t in reversed(self.shared)] + [self.point(x, t, False) for t in self.shared[1:]]
        return list(reversed(rings[0])) + shared + rings[1]

    COVE = 5  # columns a side that are cove in a cut ring

    def moving(self, x, h, inset=0.0):
        """The hinged surface's own ring at x."""
        H, c, cd, td, up, down = self.hinge(x, h)
        ts = [h + (1 - h) * k / 4 for k in range(1, 5)]
        arc = [H - cd * (r * math.sin(math.radians(a))) + td * (r * math.cos(math.radians(a)))
               for a in (0, 14, 30, 48, 68, 90, 112, 132, 150, 166, 180) for r in (self.nose(up, down, a),)]
        ring = [self.point(x, t, True) for t in reversed(ts)] + arc + [self.point(x, t, False) for t in ts]
        if inset:
            ring = inset_ring(ring, cd, td, inset)
        return ring


def inset_ring(pts, cd, td, d):
    q = [((p - pts[0]).dot(cd), (p - pts[0]).dot(td)) for p in pts]
    n = len(q)
    area = sum(q[i][0] * q[(i + 1) % n][1] - q[(i + 1) % n][0] * q[i][1] for i in range(n))
    s = d if area > 0 else -d
    out = []
    for i in range(n):
        tx, ty = q[(i + 1) % n][0] - q[i - 1][0], q[(i + 1) % n][1] - q[i - 1][1]
        l = math.hypot(tx, ty) or 1.0
        out.append(pts[i] + cd * (-ty / l * s) + td * (tx / l * s))
    return out


def loft(part, rings, slot="skin", tag=None, start=True, end=True, cap="skin"):
    """Rings into a closed shell; tag(r, k) may name another slot for a face."""
    g = sf.Grid(part.bm, rings, loop=True)
    part.tag(g.faces(), slot)
    if tag:
        for (r, k), f in g.F.items():
            other = tag(r, k)
            if other:
                part.tag([f], other)
    if start:
        part.tag(sf.cap(part.bm, g.V[0][::-1]), cap)
    if end:
        part.tag(sf.cap(part.bm, g.V[-1]), cap)
    return g


def hinged_panel(part, panel, x0, x1, h, bevel=0.02, slot="skin", rings=2, swing=None):
    """A flap, aileron, rudder or elevator from x0 to x1, its ends turned over a small bevel. With swing (degrees up,
    down) an end the skewed hinge carries toward the wing's end wall is cut back until it stays off it all the way."""
    s = 1 if x1 > x0 else -1
    xs = [x0 + (x1 - x0) * k / rings for k in range(1, rings)]
    R = [panel.moving(x0, h, bevel), panel.moving(x0 + s * bevel, h)] + [panel.moving(x, h) for x in xs]
    R += [panel.moving(x1 - s * bevel, h), panel.moving(x1, h, bevel)]
    if swing:
        a, b = panel.hinge(x0, h)[0], panel.hinge(x1, h)[0]
        axis = (b - a).normalized()
        tail = panel.point(x0, 1.0, True)
        down = 1 if (about(a, axis, 5) @ tail).z < tail.z else -1
        turns = [about(a, axis, down * (-swing[0] + (swing[0] + swing[1]) * k / 10)) for k in range(11)]
        for near, far, x, way in ((0, 1, x0, s), (-1, -2, x1, -s)):
            wall = abs(R[near][len(R[near]) // 2].x)
            back = [0.0] * len(R[near])
            for _ in range(3):
                for i, p in enumerate(R[near]):
                    over = max((wall - abs((t @ p).x)) * way for t in turns)
                    back[i] += max(0.0, over)
                R[near] = [panel.moving(x + way * d, h, bevel)[i] for i, d in enumerate(back)]
            R[far] = [panel.moving(x + way * (bevel + d), h)[i] for i, d in enumerate(back)]
    return loft(part, R, slot)


def wing_shell(part, panel, xs, cuts, tail=None, start=True, end=True, slot="skin", tracks=()):
    """The fixed surface through span stations xs with its cut-outs, cuts = ((x0, x1, hinge, swing), ...). Each cut's
    ends get two rings a millimetre apart, the full section and the cut one, so the end rib is a flat wall. tail: rings
    to run on into after the last station. tracks: ((x0, x1, radius), ...) where a cove opens wider for a flap's track
    fairing. Returns the grid and its stations."""
    eps = 0.001
    marks = sorted(set(xs))
    rows = []
    for x in marks:
        inside = next((c for c in cuts if c[0] < x < c[1]), None)
        if any(abs(x - e) < 1e-6 for c in cuts for e in c[:2]):
            continue
        rows.append((x, inside))
    for c in cuts:
        rows += [(c[0], None), (c[0] + eps, c), (c[1] - eps, c), (c[1], None)]
    wide = {}
    for a, b, radius in tracks:
        c = next(c for c in cuts if c[0] < a < c[1])
        rows = [r for r in rows if not a - eps <= r[0] <= b + eps] + [(x, c) for x in (a - eps, a, b, b + eps)]
        wide.update({a: radius, b: radius})
    rows.sort(key=lambda r: r[0])
    rings = [panel.cove(x, c[2], c[3], wide.get(x, 0.0)) if c else panel.ring(x) for x, c in rows]
    n, m = len(rows), panel.count

    def tag(r, k):
        if r >= n - 1:
            return "dark"
        if r < n - 1 and (rows[r][1] or rows[r + 1][1]) and (k < panel.COVE or k >= m - panel.COVE - 1):
            return "dark"

    g = loft(part, rings + list(tail or ()), slot, tag, start, end)
    g.stations = [x for x, _ in rows]
    return g


# ---------- fillets ----------
def skin_tree(objs):
    """The finished skins a blend lands on, as one tree in the aircraft's frame."""
    co, faces = [], []
    for o in objs:
        base = len(co)
        co += [o.matrix_world @ v.co for v in o.data.vertices]
        faces += [[base + i for i in p.vertices] for p in o.data.polygons]
    return BVHTree.FromPolygons(co, faces)


def gradient(f, p, e=0.004):
    return Vector([f(p + d) - f(p - d) for d in (Vector((e, 0, 0)), Vector((0, e, 0)), Vector((0, 0, e)))]) / (2 * e)


def project(f, p, steps=8):
    for _ in range(steps):
        g = gradient(f, p)
        l2 = g.length_squared
        if l2 < 1e-9:
            break
        p = p - g * (f(p) / l2)
    return p


def crossing(column, f, lo, hi):
    """The distance along a column at which it leaves the body (f < 0 inside)."""
    step, d = (hi - lo) / 160, hi
    while d > lo and f(column(d)) > 0:
        d -= step
    a, b = d, d + step
    for _ in range(40):
        m = (a + b) / 2
        a, b = (m, b) if f(column(m)) < 0 else (a, m)
    return (a + b) / 2


def root_fillet(part, column, js, f, span, radius, arc=6, lift=0.002, sink=0.03, slot="skin", tension=0.6, wake=None, onto=None, halved=False):
    """The blend where a member meets a body: a closed band round the member's section. column(j, d) is point j, one of
    js, of the section d metres along the member, away from the body; f the body's distance (negative inside); radius(j) gives how
    far the blend reaches along the member and over the body. Both edges land on the faces they join, lift proud, and
    turn under them. wake(j) gives (share, length) where the blend turns to run off along the flow behind the member's
    trailing edge, that far. onto: the body's own mesh (skin_tree), whose flat faces lie a little inside f. halved: a blend
    that would cross the aircraft's middle ends on it, where the other side's meets it. Returns how far along the member each point meets the body."""
    count = len(js)
    D = [crossing(lambda d, j=j: column(j, d), f, *span) for j in js]
    P = [column(j, d) for j, d in zip(js, D)]
    rows, landed = [], []
    for j in range(count):
        rm, rb = radius(js[j])
        out = (column(js[j], D[j] + rm) - P[j]).normalized()
        ring_t = (column(js[(j + 1) % count], D[j]) - column(js[j - 1], D[j]))
        n = ring_t.cross(out).normalized()
        inner = sum((column(i, D[j]) for i in js[::max(1, count // 8)]), Vector()) / len(js[::max(1, count // 8)])
        if n.dot(P[j] - inner) < 0:
            n = -n
        g = gradient(f, P[j]).normalized()
        along = (P[(j + 1) % count] - P[j - 1]).normalized()
        t = g.cross(along).normalized()
        want = n * (1 - abs(n.dot(g))) - out * 0.25
        if t.dot(want) < 0:
            t = -t
        if wake:
            share, length = wake(js[j])
            aft = Vector((0, 1, 0)) - g * g.y
            t, rb = (t * (1 - share) + aft.normalized() * share).normalized(), rb + (length - rb) * share
        W = column(js[j], D[j] + rm) + n * lift
        B = project(f, P[j] + t * rb)
        gb = gradient(f, B).normalized()
        if halved and B.x * P[j].x < 0:
            B = project(f, P[j] + t * (rb * P[j].x / (P[j].x - B.x)))
            B.x = 0.0
            gb = gradient(f, B)
            gb = Vector((0, gb.y, gb.z)).normalized()
        found = onto.ray_cast(B + gb * 0.15, -gb, 0.4)[0] if onto else None
        landed.append((W, n, t, (found or B) + gb * lift, gb))
    if onto:  # between two columns the edge is straight, so it goes over whatever corner of the body's mesh stands under it
        proud = [0.0] * count
        for j in range(count):
            (_, _, _, A, ga), (_, _, _, B, gb) = landed[j], landed[(j + 1) % count]
            for k in range(1, 8):
                q, g = A.lerp(B, k / 8), ga.lerp(gb, k / 8).normalized()
                hit = onto.ray_cast(q + g * 0.15, -g, 0.3)[0]
                if hit:
                    over = (hit - q).dot(g) + lift
                    for i in (j, (j + 1) % count):
                        proud[i] = max(proud[i], over if over < 0.012 else 0.0)  # any higher is a fitting on the body
        landed = [(W, n, t, B + gb * rise, gb) for (W, n, t, B, gb), rise in zip(landed, proud)]
    for j, (W, n, t, B, gb) in enumerate(landed):
        rm = radius(js[j])[0]
        back = P[j] - B
        c1, c2 = W.lerp(P[j], tension), B + (back - gb * back.dot(gb)).normalized() * (back.length * tension)
        inside = column(js[j], D[j] + rm + 0.03)
        thick = (inside - column(js[count - 1 - j], D[j] + rm + 0.03)).length  # a trailing edge is thinner than the edge is sunk
        row = [inside - n * min(sink, 0.4 * thick)]
        for k in range(arc + 1):
            u = k / arc
            row.append(W * (1 - u) ** 3 + c1 * (3 * u * (1 - u) ** 2) + c2 * (3 * u * u * (1 - u)) + B * u ** 3)
        row.append(B + t * 0.03 - gb * sink)
        side = (column(js[j], D[j] + rm + 0.05) - W).cross(column(js[(j + 1) % count], D[j] + rm) - column(js[j - 1], D[j] + rm)).normalized()
        part.fair += [(B, gb), (W, side if side.dot(n) > 0 else -side)]
        rows.append(row)
    rings = [[rows[j][i] for j in range(count)] for i in range(len(rows[0]))]
    grid = sf.Grid(part.bm, rings)  # open underneath: a closing face would lie across the hollow of the blend
    part.tag(grid.faces(), slot)
    part.blends.append([[p.copy() for p in ring] for ring in rings[1:-1]])
    return dict(zip(js, D))


# ---------- small shells ----------
def lens(part, centre, axis, r, slot, seg=12, height=0.45, bezel="metal"):
    """A light: a low bezel with a domed lens."""
    sf.revolve_axis(part, ((r * 1.25, -0.04), (r * 1.25, 0.008), (r * 1.02, 0.016), (0, 0.016)), centre, axis, seg, bezel)
    sf.revolve_axis(part, ((r, 0.0), (r, 0.012), (r * 0.8, r * height * 0.75), (r * 0.42, r * height), (0, r * height * 1.08)),
                    centre, axis, seg, slot)


def discharger(part, base, aft, up, length=0.32):
    sf.revolve_axis(part, ((0.016, -0.04), (0.013, 0.03), (0.007, length - 0.01), (0, length)), base, aft, 5, "metal", ref=up)


def barrel(part, centre, axis, r, length, slot="metal", seg=8):
    sf.revolve_axis(part, ((r, -length / 2), (r, length / 2)), centre, axis, seg, slot)


def patch(part, point, normal, rows, cols, top, bottom, slot="skin", rest=None):
    """A thin closed shell on a surface: rows and cols are its two coordinates' values."""
    P = [[point(a, b) for b in cols] for a in rows]
    N = [[normal(a, b) for b in cols] for a in rows]
    return sf.slab(part, P, N, top, bottom, slot, rest)


# ---------- into the scene ----------
MATERIALS = {"dark": "MRB150_dark", "metal": "MRB150_metal", "glass": "MRB150_glass", "structure": "MRB150_structure"}
RGBA = {"MRB150_metal": (0.40, 0.41, 0.43, 1), "MRB150_structure": (0.55, 0.56, 0.52, 1), "light_red": (1, 0, 0, 1), "light_green": (0, 1, 0, 1),
        "light_white": (1, 1, 1, 1), "light_formation": (0.55, 0.8, 0.45, 1)}


def finish(m, part, sheet, target, sharp=38, **props):
    """The shell as a scene object: one material a slot, smooth shading broken at real edges, and on its skin the layout
    coordinates sheet(point, normal) gives (metres on that sheet, scaled to its picture). target is the exported part the
    object belongs to, or a function of a face's centre that names it."""
    bm = part.bm
    bmesh.ops.dissolve_degenerate(bm, dist=2e-4, edges=bm.edges[:])
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    face_out(bm, part.fair + part.outward)
    me = bpy.data.meshes.new(part.name)
    bm.to_mesh(me)
    bm.free()
    for slot in part.slots:
        if slot == "skin":
            name = "MRB150_skin_" + sheet.name
            material = m.mat(name, (0.66, 0.67, 0.69, 1))
            material["sheet"] = sheet.name
        else:
            name = MATERIALS.get(slot, slot)
            material = m.mat(name, RGBA.get(name, (0.16, 0.16, 0.17, 1)))
        me.materials.append(material)
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp))
    if part.fair:
        fair_edges(me, part.fair)
    uv = me.uv_layers.new(name="layout").data
    for p in me.polygons:
        if p.material_index == 0:
            for li in p.loop_indices:
                uv[li].uv = sheet.uv(me.vertices[me.loops[li].vertex_index].co, p.normal, p.center)
    obj = bpy.data.objects.new(part.name, me)
    m.coll("MRB150").objects.link(obj)
    m.OBJ[part.name] = obj
    m.BLENDS += part.blends
    if callable(target):
        obj["part"] = "by_face"
        m.TARGETS[part.name] = target
    else:
        obj["part"] = target
    for key, value in props.items():
        obj[key] = tuple(value) if isinstance(value, Vector) else value
    return obj


def face_out(bm, fair):
    """Turn each open sheet the way its marked points face, since its outside cannot be told from its shape."""
    tree = KDTree(len(bm.verts))
    bm.verts.ensure_lookup_table()
    for i, v in enumerate(bm.verts):
        tree.insert(v.co, i)
    tree.balance()
    votes = {}
    for p, n in fair:
        for _, i, _ in tree.find_range(p, 1e-4):
            for f in bm.verts[i].link_faces:
                votes[f] = votes.get(f, 0.0) + f.normal.dot(n)
    while votes:
        island, edge = set(), [next(iter(votes))]
        while edge:
            f = edge.pop()
            if f not in island:
                island.add(f)
                edge += [g for e in f.edges for g in e.link_faces]
        if sum(votes.pop(f, 0.0) for f in island) < 0:
            bmesh.ops.reverse_faces(bm, faces=list(island))


def fair_edges(me, fair):
    """Shade a blend's edges by the skins they land on, so it runs into them without a line."""
    tree = KDTree(len(me.vertices))
    for v in me.vertices:
        tree.insert(v.co, v.index)
    tree.balance()
    want = {}
    for p, n in fair:
        for _, i, _ in tree.find_range(p, 1e-4):
            want[i] = n
    normals = [n.vector.copy() for n in me.corner_normals]
    for p in me.polygons:
        for li, i in zip(p.loop_indices, p.vertices):
            if i in want and want[i].dot(p.normal) > 0.85:
                normals[li] = want[i]
        landed = [i for i in p.vertices if i in want]
        if len(landed) > 1:  # the edge turned under the skin: lit as that skin, or it draws a bright line round the blend
            at, n = me.vertices[landed[0]].co, want[landed[0]]
            if abs(n.dot(p.normal)) < 0.85 and min((me.vertices[i].co - at).dot(n) for i in p.vertices) < -0.012:
                for li in p.loop_indices:
                    normals[li] = n
    me.normals_split_custom_set(normals)


def moved(mesh_object, matrix):
    """A copy of an object's mesh in world space, moved by matrix."""
    bm = bmesh.new()
    bm.from_mesh(mesh_object.data)
    bm.transform(matrix @ mesh_object.matrix_world)
    return bm


def about(point, axis, degrees):
    return Matrix.Translation(point) @ Matrix.Rotation(math.radians(degrees), 4, axis) @ Matrix.Translation(-point)
