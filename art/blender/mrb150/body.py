"""The body: its skin with the weapon bays cut out, their doors and liners, the wing root fairing, and the antennas,
lights, vents and drains that stand on it."""
import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from m4 import engines
from m4 import surface as sf

from . import kit, layout
from .kit import smooth

N = 96
EDGE = 37  # the ring column on the left doors' hinge line; its mirror is N - EDGE
DOOR_T, LIP = 0.09, 0.10
FWD, AFT, UP = Vector((0, -1, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))


class Hull:
    """The body as a surface point(station, degrees from the crown, offset), the left side positive."""

    def __init__(self, m):
        self.m = m

    def point(self, s, deg, off=0.0):
        p, n = self.m.skin_point(s, deg)
        return p + n * off if off else p

    def normal(self, s, deg):
        a = self.m.skin_point(s + 0.02, deg)[0] - self.m.skin_point(s - 0.02, deg)[0]
        b = self.m.skin_point(s, deg + 0.3)[0] - self.m.skin_point(s, deg - 0.3)[0]
        n = a.cross(b).normalized()
        return n if n.dot(self.m.skin_point(s, deg)[1]) > 0 else -n

    def hinge(self, s):
        """The door hinge line's angle on the left."""
        return 180.35 - math.degrees(math.asin(min(0.78, self.m.SPEC["bays"]["door_half"] / self.m.body_profile(s)[0])))

    def distance(self, p):
        """Metres outside the skin, measured across the section."""
        w, crown, belly, mid = self.m.body_profile(min(max(p.y, 0.05), self.m.L))
        h = (crown - mid) if p.z >= mid else (mid - belly)
        q = math.hypot(p.x / w, (p.z - mid) / h)
        r = math.hypot(p.x, p.z - mid)
        return r - r / q if q > 1e-6 else -min(w, h)


def crossed(f, a, b):
    """Where f, positive at a, falls through zero on the way to b; a hair short of it."""
    for _ in range(40):
        c = (a + b) / 2
        a, b = (c, b) if f(c) > 0 else (a, c)
    return a


class RootFairing:
    """The body's back over the wing box: one line that leaves the crown behind the cockpit, tops out over the wing and
    runs down to meet the crown again at the tail, turning into the body's flanks below the wing's lower skin."""

    SPREAD, FLAT = 66.0, 17.0
    START, END = 14.0, 62.0  # stations where it leaves the body's own crown and meets it again
    NARROW = 0.55  # its spread at the tail, a share of SPREAD, so that it passes between the stabilisers

    def __init__(self, m):
        self.m, self.hull = m, Hull(m)
        le, c = m.le_at(1, 0.0).y, m.chord(0.0)
        self.s0, self.full0, self.full1, self.s1 = self.START, le + 2.6, le + 0.40 * c, self.END
        self.top = m.ROOT_CHORD_Z + 0.5 * m.thick(0.0) + 0.12

    def line(self, s):
        """The height of the back: a curve each way from the wing that ends on the crown at the crown's own slope."""
        for end, full in ((self.s0, self.full0), (self.s1, self.full1)):
            if min(end, full) <= s <= max(end, full):
                u, run = (s - full) / (end - full), end - full
                slope = (self.m.crown_z(end + 0.05) - self.m.crown_z(end - 0.05)) / 0.1
                return self.top + (self.m.crown_z(end) - self.top) * u * u * (3 - 2 * u) + slope * run * u * u * (u - 1)
        return self.top if self.full0 < s < self.full1 else self.m.crown_z(s)

    def spread(self, s):
        return self.SPREAD * (1 - (1 - self.NARROW) * smooth(self.full1 + 8, self.s1, s))

    def bump(self, s, deg):
        return (self.line(s) - self.m.crown_z(s)) * (1 - smooth(self.FLAT, self.spread(s), abs(deg))) - 0.012

    def reach(self, s):
        """How far round from the crown the swelling stands out of the body at s."""
        return crossed(lambda d: self.bump(s, d), self.FLAT, self.SPREAD)

    def ends(self):
        """The stations where it comes out of the body's crown and goes back in."""
        return crossed(lambda s: self.bump(s, 0), self.full0, self.s0), crossed(lambda s: self.bump(s, 0), self.full1, self.s1)

    def point(self, s, deg, off=0.0):
        p = self.hull.point(s, deg)
        a = math.radians(deg)
        return p + Vector((math.sin(a), 0, math.cos(a))) * (self.bump(s, deg) + off)

    def normal(self, s, deg):
        a = self.point(s + 0.02, deg) - self.point(s - 0.02, deg)
        b = self.point(s, deg + 0.3) - self.point(s, deg - 0.3)
        n = a.cross(b).normalized()
        return n if n.dot(self.hull.normal(s, deg)) > 0 else -n

    def distance(self, p):
        d = self.hull.distance(p)
        if self.s0 < p.y < self.s1:
            mid = self.m.body_profile(p.y)[3]
            d -= max(0.0, self.bump(p.y, math.degrees(math.atan2(p.x, p.z - mid))))
        return d


def ring_angles(hull, s):
    """N columns, one on each hinge line."""
    h = hull.hinge(s)
    flat, even = 360 / N * 26, 360 / N
    half = []
    for k in range(N // 2 + 1):
        a = even * k
        if k > 26:
            a = flat + (h - flat) * (k - 26) / (EDGE - 26) if k <= EDGE else h + (180 - h) * (k - EDGE) / (N // 2 - EDGE)
        half.append(a)
    return half + [-a for a in reversed(half[1:-1])]


def stations(m, openings):
    out = [m.GRAFT - 0.05, m.GRAFT + 0.5] + list(np.arange(m.GRAFT + 1.1, m.B["full_from"], 0.62)) + [m.B["full_from"]]
    out += list(np.arange(24.0, 60.0, 2.4)) + list(np.arange(m.B["tail_from"] + 0.7, m.L - 1.2, 0.75))
    out += [m.L - 0.75, m.L - 0.4, m.L - 0.15, m.L - 0.04, m.L]
    must = [x for pair in openings for x in pair] + [37.45, 68.5]
    return sf.merge_stations(out, must, 0.2)


def target(m):
    """The exported part a body face belongs to: the hull breaks at the bays' ends and in the tail cone."""
    bays = m.SPEC["bays"]["stations"]

    def owner(c):
        for name, end in (("fuselage_F", bays[1][1]), ("Centurion", bays[2][0]), ("fuselage_R", bays[3][1]), ("tailcone", 68.5)):
            if c.y < end:
                return name
        return "tail_end"
    return owner


class Outside:
    """The body with its raised back, for what stands on either."""

    def __init__(self, fairing):
        self.fairing, self.hull = fairing, fairing.hull

    def under(self, s, deg):
        raised = self.fairing.s0 < s < self.fairing.s1 and self.fairing.bump(s, deg) > 0
        return self.fairing if raised else self.hull

    def point(self, s, deg, off=0.0):
        return self.under(s, deg).point(s, deg, off)

    def normal(self, s, deg):
        return self.under(s, deg).normal(s, deg)


def build_skin(m, sheet, fairing):
    hull = Hull(m)
    bays = m.SPEC["bays"]["stations"]
    openings = ((bays[0][0], bays[1][1]), (bays[2][0], bays[3][1]))
    ss = stations(m, openings)
    part = kit.shell("fuselage")
    rings = [[hull.point(s, a) for a in ring_angles(hull, s)] for s in ss]
    g = sf.Grid(part.bm, rings)
    part.tag(g.faces(), "skin")
    bm = part.bm
    for a, b in openings:
        r0, r1 = (min(range(len(ss)), key=lambda i, x=x: abs(ss[i] - x)) for x in (a, b))
        for r in range(r0, r1):
            for k in range(EDGE, N - EDGE):
                bm.faces.remove(g.F.pop((r, k)))
        for r in range(r0 + 1, r1):
            for k in range(EDGE + 1, N - EDGE):
                bm.verts.remove(g.V[r][k])
        rim = ([(r, EDGE) for r in range(r0, r1)] + [(r1, k) for k in range(EDGE, N - EDGE)]
               + [(r, N - EDGE) for r in range(r1, r0, -1)] + [(r0, k) for k in range(N - EDGE, EDGE, -1)])
        inner = []
        for r, k in rim:
            q = g.V[r][k].co
            deg = ring_angles(hull, ss[r])[k]
            inner.append(bm.verts.new(q - hull.normal(ss[r], deg) * LIP))
        n = len(rim)
        faces = [bm.faces.new((g.V[rim[i][0]][rim[i][1]], g.V[rim[(i + 1) % n][0]][rim[(i + 1) % n][1]], inner[(i + 1) % n], inner[i]))
                 for i in range(n)]
        part.tag(faces, "dark")
    # the auxiliary power unit's exhaust closes the tail
    centre = sum((v.co for v in g.V[-1]), Vector()) / N
    last = [v.co.copy() for v in g.V[-1]]
    scaled = lambda f, dy: [centre + (q - centre) * f + AFT * dy for q in last]
    tail = sf.Grid(bm, [last, scaled(0.90, 0.0), scaled(0.80, -0.05), scaled(0.74, -0.7)])
    part.tag(tail.faces(), "metal")
    part.tag([tail.F[2, k] for k in range(N)] + sf.cap(bm, tail.V[-1]), "dark")
    bm.verts.ensure_lookup_table()
    import bmesh
    bmesh.ops.remove_doubles(bm, verts=g.V[-1] + tail.V[0], dist=1e-5)
    m.BARE_BODY = BVHTree.FromBMesh(bm)
    angles = [ring_angles(hull, s) for s in ss]
    for (r, k), f in list(g.F.items()):  # what lies well under the raised back
        if all(fairing.s0 < ss[i] < fairing.s1 and fairing.bump(ss[i], angles[i][j % N]) > 0.25 for i in (r, r + 1) for j in (k, k + 1)):
            bm.faces.remove(f)
    fittings(m, part, hull, Outside(fairing))
    return kit.finish(m, part, sheet, target(m), sharp=32)


def on(hull, s, deg):
    return hull.point(s, deg), hull.normal(s, deg)


def blade(part, hull, s, deg, height, root, tip, sweep, thick=0.12):
    p, n = on(hull, s, deg)
    sf.blade(part, p, n, FWD, height, root, tip, sweep, thick, "skin", npts=7)


class Crown:
    """A strip of a surface as (station, phi 0..180) with phi 90 on its middle line, as engines.ram_hood reads one."""

    def __init__(self, hull, deg, width=16.0):
        self.hull, self.deg, self.k = hull, deg, width / 180

    def point(self, s, phi):
        return self.hull.point(s, self.deg + (phi - 90) * self.k)

    def normal(self, s, phi):
        return self.hull.normal(s, self.deg + (phi - 90) * self.k)


def louvres(part, hull, s0, count, pitch, d0, d1, rise=0.05):
    """Vents: slats rising out of the skin, each open aft."""
    for i in range(count):
        a = s0 + i * pitch
        rows, cols = (a, a + pitch * 0.35, a + pitch * 0.82), np.linspace(d0, d1, 7)
        kit.patch(part, hull.point, hull.normal, rows, cols,
                  lambda r, c: (0.002, rise * 0.7, rise)[r] * (0.25 if c in (0, 6) else 1.0), -0.02, "skin", "dark")


def strip(part, hull, s, deg, length, slot="light_formation", lean=0.35, width=0.10):
    """A formation light strip, leaning back as it rises."""
    d = math.degrees(length / 2 / 4.0)
    lay = lambda v, u: (s + u * width + lean * (v if deg > 0 else -v) * length / 2, deg + v * d)
    kit.patch(part, lambda v, u: hull.point(*lay(v, u)), lambda v, u: hull.normal(*lay(v, u)),
              np.linspace(-1, 1, 7), (0, 0.5, 1), 0.012, -0.02, slot, "metal")


def fittings(m, part, hull, top):
    """What stands on the body. top: the skin seen from above, raised back and all."""
    # radio, navigation and transponder blades
    for s, deg, size in ((13.4, 0, 0.62), (52.8, 0, 0.62), (12.2, 180, 0.40), (14.4, 176, 0.36), (37.3, 180, 0.52), (38.4, 173, 0.36),
                         (61.4, 180, 0.52), (63.0, 0, 0.42)):
        blade(part, top, s, deg, size, size * 0.95, size * 0.45, size * 0.55)
    for side in (1, -1):
        blade(part, top, 16.6, side * 21, 0.30, 0.34, 0.18, 0.2)
        blade(part, hull, 11.9, side * 132, 0.24, 0.30, 0.16, 0.16)
        blade(part, hull, 66.2, side * 158, 0.34, 0.42, 0.2, 0.24)
        for s in (37.0, 61.0, 62.6):  # drains
            blade(part, hull, s, side * 166, 0.22, 0.16, 0.10, 0.10, 0.22)
        strip(part, hull, 12.75, side * 92, 1.3)
        strip(part, hull, 42.2, side * 77, 1.5)
        strip(part, hull, 58.6, side * 92, 1.3)
        strip(part, hull, 71.3, side * 112, 0.9)
        # cooling air for the avionics and the air conditioning packs
        engines.ram_hood(part, Crown(hull, side * 112), 18.2, 1.5, 0.30, 0.20, "skin", "dark")
        engines.ram_hood(part, Crown(hull, side * 100, 14), 34.3, 1.7, 0.34, 0.22, "skin", "dark")
        louvres(part, hull, 19.95, 6, 0.21, side * 106, side * 118)
        louvres(part, hull, 46.95, 9, 0.24, side * 65, side * 79)
        louvres(part, hull, 65.0, 6, 0.22, side * 96, side * 112)
        louvres(part, hull, 72.6, 5, 0.20, side * 70, side * 104, 0.04)
    # the satellite dome ahead of the wing, and the cable run down the spine from the fairing to the tail
    foot = [(math.cos(a), math.sin(a)) for a in np.linspace(0, 2 * math.pi, 32, endpoint=False)]
    dome = lambda r, high: [top.point(s, d) + top.normal(s, d) * high for s, d in ((15.1 + x * r * (2.2 if x > 0 else 1.1), 9.5 * y * r) for x, y in foot)]
    rings = [dome(1.0, -0.05)] + [dome(r, 0.002 + 0.23 * (1 - r * r) ** 1.5) for r in (1.0, 0.94, 0.86, 0.74, 0.58, 0.38, 0.16)]
    grid = sf.Grid(part.bm, rings)
    part.tag(grid.faces() + sf.cap(part.bm, grid.V[-1]), "skin")
    part.fair += [(p, top.normal(p.y, math.degrees(math.atan2(p.x, p.z - m.body_profile(p.y)[3])))) for p in rings[1]]
    part.blends.append(rings[1:3])
    rows, cols = np.concatenate([np.linspace(44.0, 62.0, 8), np.linspace(63.2, 67.0, 6)]), (-4.6, -3.6, -1.6, 1.6, 3.6, 4.6)
    high = lambda s: 1 - smooth(63.2, 67.0, s)
    kit.patch(part, top.point, top.normal, rows, cols,
              lambda r, c: -0.012 + (0, 0.10, 0.125, 0.125, 0.10, 0)[c] * high(rows[r]), -0.05, "skin")
    for s in np.arange(50.6, 63.0, 1.55):  # its clamps
        kit.patch(part, top.point, top.normal, (s, s + 0.12), (-5.0, -3.7, -1.6, 1.6, 3.7, 5.0),
                  lambda r, c: (0.004, 0.106, 0.133, 0.133, 0.106, 0.004)[c], -0.03, "skin")
    # the power unit's intake, the tail light and the belly beacon
    engines.ram_hood(part, Crown(hull, 36, 18), 69.4, 1.1, 0.26, 0.18, "skin", "dark")
    p, n = on(hull, m.L - 0.55, 0)
    kit.lens(part, p, n, 0.09, "light_white")
    p, n = on(hull, 38.0, 180)
    kit.lens(part, p, n, 0.13, "light_red")
    for side in (1, -1):  # landing gear floodlights aft of the pods and wing inspection lights ahead of the root
        p, n = on(hull, 18.9, side * 68)
        kit.lens(part, p, (n + AFT * 0.7).normalized(), 0.09, "light_white")


def clear_body(m, fairing, skin, ss, cols, lift=0.002):
    """Lift the skin's corners until each of its flat faces lies over the body's own flat faces, or the body shows through it."""
    onto, rise = m.BARE_BODY, np.zeros((len(ss), len(cols[0])))
    for r in range(len(ss) - 1):
        for c in range(len(cols[0]) - 1):
            corners = (r, c), (r, c + 1), (r + 1, c), (r + 1, c + 1)
            if min(fairing.bump(ss[i], cols[i][j]) for i, j in corners) > 0.05:
                continue
            n = fairing.hull.normal((ss[r] + ss[r + 1]) / 2, (cols[r][c] + cols[r + 1][c + 1]) / 2)
            for u in np.linspace(0, 1, 7):
                for v in np.linspace(0, 1, 7):
                    q = skin[r][c].lerp(skin[r][c + 1], v).lerp(skin[r + 1][c].lerp(skin[r + 1][c + 1], v), u)
                    hit = onto.ray_cast(q + n * 0.15, -n, 0.3)[0]
                    over = (hit - q).dot(n) + lift if hit else 0.0
                    for i, j in corners:
                        rise[i, j] = max(rise[i, j], over)
    for r, s in enumerate(ss):
        for c, d in enumerate(cols[r]):
            skin[r][c] = skin[r][c] + fairing.hull.normal(s, d) * rise[r, c]


def build_fairing(m, sheet, fairing):
    part = kit.shell("wing_fairing")
    first, last = fairing.ends()
    ss = np.concatenate([first + (fairing.full0 - first) * np.linspace(0, 1, 32) ** 2, np.linspace(fairing.full0, fairing.full1, 14)[1:],
                         last - (last - fairing.full1) * np.linspace(1, 0, 26)[1:] ** 2])
    for st in m.SPEC["bays"]["stations"][1][1], m.SPEC["bays"]["stations"][2][0], m.SPEC["bays"]["stations"][3][1]:  # where the body comes apart
        ss[np.argmin(abs(ss - st))] = st
    # its edge follows the line where it comes out of the body, 2 mm proud, and turns under
    cols = [np.linspace(-1, 1, 57) * fairing.reach(s) for s in ss]
    skin = [[fairing.point(s, d, 0.002) for d in c] for s, c in zip(ss, cols)]
    clear_body(m, fairing, skin, ss, cols)
    under = [[p - fairing.normal(s, d) * 0.12 for p, d in zip(row, c)] for row, s, c in zip(skin, ss, cols)]
    rows = [[u[0], *row, u[-1]] for row, u in zip([under[0], *skin, under[-1]], [under[0], *under, under[-1]])]
    part.tag(sf.Grid(part.bm, rows, loop=False).faces(), "skin")
    round_ = [(0, c) for c in range(57)] + [(r, 56) for r in range(1, len(ss) - 1)] + [(-1, c) for c in range(56, -1, -1)] + [(r, 0) for r in range(len(ss) - 2, 0, -1)]
    edge = [skin[r][c] for r, c in round_]
    part.fair += [(p, fairing.hull.normal(ss[r], cols[r][c])) for p, (r, c) in zip(edge, round_)]
    part.blends.append([edge, edge])
    for side in (1, -1):
        louvres(part, fairing, 21.6, 6, 0.24, side * 40, side * 54, 0.05)
        engines.ram_hood(part, Crown(fairing, side * 27, 12), 22.9, 1.5, 0.28, 0.18, "skin", "dark")
    blade(part, fairing, 33.6, 0, 0.6, 0.58, 0.28, 0.34)
    for s, deg, slot, r in ((30.2, 0, "light_red", 0.14),):
        p, n = on(fairing, s, deg)
        kit.lens(part, p, n, r, slot)
    return kit.finish(m, part, sheet, target(m), sharp=32)


# ---------- the weapon bays ----------
BAY_PARTS = ("bayDoor_F{}", "bayDoor_F{}_aft", "bayDoor_R{}", "bayDoor_R{}_aft")
OPEN_DEG = 70.0  # as far as the aft pairs swing beside the gear fairings, still clear of the stores' way out


def build_doors(m, sheet, open_deg):
    hull = Hull(m)
    for i, (a, b) in enumerate(m.SPEC["bays"]["stations"]):
        for sfx, side in (("L", 1), ("R", -1)):
            part = kit.shell(f"bay_door_{i + 1}{sfx}")
            s0, s1 = a + 0.02, b - 0.02
            rows = np.linspace(s0, s1, 9)
            edge = 0.18
            cols = lambda s: [hull.hinge(s) + 0.45 + (180 - edge - hull.hinge(s) - 0.45) * k / 8 for k in range(9)]
            pt = lambda s, k: hull.point(s, side * cols(s)[k])
            nm = lambda s, k: hull.normal(s, side * cols(s)[k])
            top, bottom, sides = kit.patch(part, pt, nm, rows, range(9), 0.0, -DOOR_T, "skin", "dark")
            part.tag(bottom, "structure")
            inner = -DOOR_T + 0.01
            for s in np.linspace(s0 + 0.35, s1 - 0.35, 9):  # frames, beams and the hinges' arms on the inner face
                kit.patch(part, pt, nm, (s - 0.04, s + 0.04), range(1, 9), inner, -DOOR_T - 0.09, "structure")
            for k in (3, 6):
                lay = lambda s, u, k=k: hull.point(s, side * (cols(s)[k] + u))
                nrm = lambda s, u, k=k: hull.normal(s, side * (cols(s)[k] + u))
                kit.patch(part, lay, nrm, np.linspace(s0 + 0.1, s1 - 0.1, 9), (-0.6, 0.6), inner, -DOOR_T - 0.06, "structure")
            pivot = m.ring(a)[48 - side * 11]
            axis = Vector((0, 1, 0))
            for f in (0.07, 0.36, 0.64, 0.93):
                s = a + (b - a) * f
                q = hull.point(s, side * hull.hinge(s), -0.05)
                sf.box(part, q - Vector((side * 0.06, 0, -0.03)), (Vector((1, 0, 0)), AFT, UP), (0.12, 0.34, 0.07), "metal")
                kit.barrel(part, q + UP * 0.03, AFT, 0.035, 0.42)
            kit.finish(m, part, sheet, BAY_PARTS[i].format(sfx), sharp=32, moves="bays", hinge_a=pivot, hinge_b=pivot + axis * (b - a),
                       open_deg=-side * open_deg)


def build_liner(m, sheet):
    """Two bays, each split in two by a bulkhead: skins behind frames whose flanges stand on the clear box."""
    B = m.SPEC["bays"]
    half, top = B["w"] / 2, m.bay_floor(None) + B["h"]
    floor = m.bay_floor(None)
    back = 0.075  # the frames' depth
    hull = Hull(m)
    for label, i in (("F", 0), ("A", 2)):
        part = kit.shell(f"bay_liner_{label}")
        a, b = B["stations"][i][0], B["stations"][i + 1][1]
        w, h = half + back, top + back
        section = [(-w, floor + 0.02), (-w, h - 0.25), (-w + 0.25, h), (0, h), (w - 0.25, h), (w, h - 0.25), (w, floor + 0.02)]
        ss = np.linspace(a, b, 5)
        g = sf.Grid(part.bm, [[Vector((x, s, z)) for x, z in section] for s in ss], loop=False)
        part.tag(g.faces(), "structure")
        part.outward.append((g.V[0][3].co.copy(), -UP))
        mid = B["stations"][i][1]
        for s0, s1 in ((a, a + 0.004), (mid - 0.05, mid - 0.01), (b - 0.004, b)):  # bulkheads
            sf.box(part, Vector((0, (s0 + s1) / 2, (floor + h) / 2 + 0.01)), (Vector((1, 0, 0)), AFT, UP), (2 * w, s1 - s0, h - floor - 0.02), "structure")
        for s, face in ((a, AFT), (b, FWD)):  # under the end bulkheads, down to the belly's skin
            low = [hull.point(s, d, -0.002) for d in np.linspace(hull.hinge(s), 360 - hull.hinge(s), 13)]
            end = sf.Grid(part.bm, [low, [Vector((p.x, s, max(floor, p.z) + 0.05)) for p in low]], loop=False)
            part.tag(end.faces(), "structure")
            part.outward.append((end.V[0][6].co.copy(), face))
        flange = half + 0.004
        for s in np.arange(a + 0.55, b - 0.3, 0.88):  # frames
            if abs(s - mid) < 0.25:
                continue
            for side in (1, -1):
                sf.box(part, Vector((side * (flange + w) / 2, s, (floor + h) / 2)), (Vector((1, 0, 0)), AFT, UP), (w - flange, 0.10, h - floor - 0.3), "structure")
            sf.box(part, Vector((0, s, (top + h) / 2 + 0.002)), (Vector((1, 0, 0)), AFT, UP), (2 * w - 0.5, 0.10, h - top - 0.004), "structure")
        for side in (1, -1):  # longerons, and the pipes and cable runs along them
            for z in (floor + 1.1, floor + 2.3, floor + 3.4):
                sf.box(part, Vector((side * (w - 0.02), (a + b) / 2, z)), (Vector((1, 0, 0)), AFT, UP), (0.05, b - a, 0.09), "structure")
            for z, r in ((floor + 1.55, 0.022), (floor + 1.63, 0.014), (floor + 2.7, 0.03), (floor + 2.8, 0.014)):
                sf.tube(part, [Vector((side * (w - 0.04), y, z)) for y in (a + 0.05, b - 0.05)], r, 6, "metal")
            sf.box(part, Vector((side * 0.9, (a + b) / 2, h - 0.03)), (Vector((1, 0, 0)), AFT, UP), (0.10, b - a, 0.05), "metal")
        kit.finish(m, part, sheet, f"bay_{label}", sharp=30)
