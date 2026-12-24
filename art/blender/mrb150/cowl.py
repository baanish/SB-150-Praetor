"""The MRB-150's own nacelle shell. Inside it is the Centurion's engine, untouched: intake throat, fan case, duct, core and fan
nozzle. Outside, one skin is drawn from its lip to the nozzle's edge and carries the aircraft's joints: a crest that rises
into the pylon, a shoulder either side where the truss runs in, and a keel under the gearbox with its own cooling scoop."""
import math

import numpy as np
from mathutils import Vector

from m4 import engines
from m4 import surface as sf

from . import kit
from .kit import smooth

AROUND = 80
# (radius, metres aft of the intake) of the plain skin, before what the joints raise on it
LIP = ((1.975, -0.021), (2.006, -0.005), (2.038, 0.024), (2.068, 0.075), (2.096, 0.160), (2.122, 0.290), (2.145, 0.470))
SKIN = LIP + ((2.163, 0.72), (2.177, 1.10), (2.185, 1.55), (2.186, 2.10), (2.175, 2.80), (2.150, 3.60), (2.108, 4.30), (2.052, 5.00),
              (1.990, 5.70), (1.922, 6.35), (1.856, 6.95), (1.806, 7.30), (1.750, engines.FAN_NOZZLE_TE))
STATIONS = (0.72, 1.12, 1.55, 1.95, 2.40, 2.95, 3.603, 4.10, 4.65, 5.20, 5.70, 6.20, 6.65, 7.00, 7.30)
SLEEVE = 3.603  # where the fan doors meet the reverser's sleeve
RAKE = 0.20  # the intake's crown leads its keel by this much
FLAT = 0.026  # the keel side drawn in, a fraction of the radius
# height, stations over which it rises and falls, degrees from its middle that stay level and where it has died away
CREST = (0.10, (0.55, 2.30, 6.00, 7.50), (14.0, 36.0))
KEEL = (0.17, (1.20, 2.30, 4.30, 6.40), (8.0, 27.0))
SHOULDER = (0.13, (-2.70, -1.00, 0.80, 2.80), (10.0, 33.0))


def curve(rows):
    """A monotone cubic through ((value, station), ...)."""
    y, x = (np.array(c, float) for c in zip(*rows))
    h, d = np.diff(x), np.diff(y) / np.diff(x)
    s = np.concatenate(([d[0]], np.where(d[:-1] * d[1:] > 0, 2 * d[:-1] * d[1:] / np.where(d[:-1] + d[1:] == 0, 1, d[:-1] + d[1:]), 0.0), [d[-1]]))

    def at(v):
        v = min(max(v, x[0]), x[-1])
        k = min(int(np.searchsorted(x, v, "right")) - 1, len(h) - 1)
        t = (v - x[k]) / h[k]
        return float(y[k] * (1 + 2 * t) * (1 - t) ** 2 + s[k] * h[k] * t * (1 - t) ** 2 + y[k + 1] * t * t * (3 - 2 * t) + s[k + 1] * h[k] * t * t * (t - 1))
    return at


PLAIN = curve(SKIN)


class Cowl:
    """The outer skin of one nacelle by (a, deg): metres aft of the intake, degrees from the crown toward outboard. joints
    are the truss's, inboard and outboard, as (a, deg) of the middle of its section."""

    def __init__(self, seat, joints):
        self.o, self.joints = seat, joints

    def rise(self, a, deg):
        parts = [(CREST, 0.0, 0.0), (KEEL, 0.0, 180.0)] + [(SHOULDER, ja, jd) for ja, jd in self.joints]
        total = 0.0
        for (height, (a0, a1, a2, a3), (flat, end)), at, middle in parts:
            off = abs((deg - middle + 180.0) % 360.0 - 180.0)
            if off < end:
                a3 = min(at + a3, 7.5)
                h = height * smooth(at + a0, at + a1, a) * (1 - smooth(min(at + a2, a3 - 1.4), a3, a)) * (1 - smooth(flat, end, off))
                total += h ** 4
        return total ** 0.25

    def radius(self, a, deg):
        low = abs((deg + 180.0) % 360.0 - 180.0)
        r = PLAIN(a) * (1 - FLAT * smooth(95, 180, low) * smooth(0.0, 1.0, a) * (1 - smooth(4.5, 7.4, a)))
        return r + self.rise(a, deg)

    def rake(self, a, deg):
        """How far the intake's slant carries a point of the wall forward."""
        return RAKE * (0.5 + 0.5 * math.cos(math.radians(deg))) * (1 - smooth(0.05, 1.0, a))

    def point(self, a, deg, off=0.0):
        p = engines.axis_point(self.o, self.radius(a, deg), a - self.rake(a, deg), deg)
        return p + self.normal(a, deg) * off if off else p

    def normal(self, a, deg):
        u = self.point(min(a + 0.02, 7.6), deg) - self.point(a - 0.02, deg)
        v = self.point(a, deg + 0.5) - self.point(a, deg - 0.5)
        n = u.cross(v).normalized()
        return n if n.dot(engines.radial(deg)) > 0 else -n

    def distance(self, p):
        x, z = p.x - self.o.x, p.z - self.o.z
        return math.hypot(x, z) - self.radius(min(max(p.y - self.o.y, 0.3), 7.5), math.degrees(math.atan2(x, z)))


class Underside:
    """The keel's crown as the donor's hoods read a surface: (a, phi), phi 90 along the middle."""

    def __init__(self, cowl):
        self.cowl = cowl

    def point(self, a, phi, off=0.0):
        return self.cowl.point(a, 270.0 - phi, off)

    def normal(self, a, phi):
        return self.cowl.normal(a, 270.0 - phi)


def wall(part, cowl, tags):
    """The whole wall as one closed skin, the outer face from the lip back, then the donor's duct, liner and inner lip."""
    te = engines.WALL_TE
    rows = [(engines.WALL[0][0], engines.WALL[0][1], "lip", False)]
    rows += [(None, a, "lip", True) for _, a in LIP]
    rows += [(None, a, "cowl" if a < SLEEVE else "sleeve", True) for a in STATIONS]
    rows += [(r, a, band, False) for r, a, band, _ in engines.WALL[te:]]
    rings = []
    for i, (r, a, band, outer) in enumerate(rows):
        n = AROUND // 2 if band in ("matte", "mech") and a < engines.FAN_NOZZLE_TE and not outer else AROUND
        ring = []
        for k in range(n):
            deg = 360.0 * k / n
            q = cowl.point(a, deg) if outer else engines.axis_point(cowl.o, r, a - cowl.rake(a, deg), deg)
            ring.append(part.bm.verts.new(q))
        rings.append(ring)
    for i, ra in enumerate(rings):
        rb = rings[(i + 1) % len(rings)]
        if len(ra) == len(rb):
            faces = [part.bm.faces.new((ra[k], ra[(k + 1) % len(ra)], rb[(k + 1) % len(rb)], rb[k])) for k in range(len(ra))]
        else:
            fine, coarse = (ra, rb) if len(ra) > len(rb) else (rb, ra)
            faces = []
            for k in range(len(coarse)):
                a, b, c = fine[2 * k], fine[2 * k + 1], fine[(2 * k + 2) % len(fine)]
                d, e = coarse[k], coarse[(k + 1) % len(coarse)]
                faces += [part.bm.faces.new(v if fine is ra else v[::-1]) for v in ((a, b, d), (b, e, d), (b, c, e))]
        part.tag(faces, *tags[rows[i][2]])


def louvres(part, cowl, a0, a1, d0, d1, count):
    """A bank of outlet slats over a dark opening."""
    degs = np.linspace(d0, d1, 5)
    kit.patch(part, cowl.point, cowl.normal, (a0, (a0 + a1) / 2, a1), degs, 0.003, -0.03, "dark")
    pitch = (a1 - a0) / count
    for k in range(count):
        a = a0 + pitch * k
        kit.patch(part, cowl.point, cowl.normal, (a, a + 0.62 * pitch), degs, lambda r, c: 0.006 if r == 0 else 0.03, -0.02)
    for d, e in ((d0, d0 + (d1 - d0) * 0.05), (d1 - (d1 - d0) * 0.05, d1)):
        kit.patch(part, cowl.point, cowl.normal, np.linspace(a0 - 0.02, a1 + 0.02, 4), (d, e), 0.032, -0.02)


def cover(part, cowl, a, deg, length, width, height):
    """A low streamlined cover over a hinge or a latch, lying along the flow."""
    half = math.degrees(width / 2 / cowl.radius(a, deg))
    rows = [a + length * f for f in (-0.5, -0.36, -0.12, 0.2, 0.5)]
    lift = lambda r, c: height * (0.1, 0.8, 1.0, 0.7, 0.08)[r] * (0.25, 1.0, 1.0, 0.25)[c]
    kit.patch(part, cowl.point, cowl.normal, rows, [deg + half * f for f in (-1, -0.45, 0.45, 1)], lift, -0.015)


def fittings(part, cowl, slots):
    engines.ram_hood(part, Underside(cowl), 2.32, 0.95, 0.24, 0.13, slots[0], slots[1])
    for a, deg, h, c0, c1 in ((0.92, -56.0, 0.27, 1.15, 0.42), (0.92, 56.0, 0.19, 0.95, 0.36)):  # chines
        sf.blade(part, cowl.point(a, deg), engines.radial(deg), Vector((0, -1, 0)), h, c0, c1, 0.66, 0.035, slots[0], npts=8)
    for a, deg, h in ((3.42, 180.0, 0.15), (5.75, 171.0, 0.11)):  # drain masts
        sf.blade(part, cowl.point(a, deg), engines.radial(deg), Vector((0, -1, 0)), h, 0.15, 0.07, 0.07, 0.14, slots[0])
    a, deg, h = engines.INLET_PROBE
    sf.blade(part, engines.axis_point(cowl.o, engines.inner_r(a), a - cowl.rake(a, deg), deg), -engines.radial(deg), Vector((0, -1, 0)), h, 0.07, 0.04, 0.03, 0.18, slots[3])
    for side in (1, -1):
        louvres(part, cowl, 4.55, 5.15, 180.0 - side * 9.5, 180.0 - side * 17.5, 6)  # the gearbox bay's outlet, both flanks of the keel
        for a in (1.80, 2.50, 3.20, 4.30, 5.10, 5.90):
            cover(part, cowl, a, side * 18.5, 0.34, 0.09, 0.022)
    louvres(part, cowl, 1.72, 2.12, 40.0, 50.0, 5)  # the precooler's outlet
    for a in (1.72, 2.10, 4.05, 5.45):
        cover(part, cowl, a, 180.0, 0.26, 0.10, 0.02)


def build(m, part, cowl, tags, slots):
    wall(part, cowl, tags)
    engines.revolve(part, cowl.o, engines.CORE_HUB, 32, [(slots[1], 0)] * (len(engines.CORE_HUB) - 1))
    engines.revolve(part, cowl.o, [(r, a) for r, a, _ in engines.SPLITTER], engines.SPLITTER_SEG, [tags[b] for _, _, b in engines.SPLITTER], loop=True)
    engines.ogvs(m.CENT_SPEC, part, cowl.o, slots[3])
    fittings(part, cowl, slots)
