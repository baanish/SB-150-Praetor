"""The MRB-150's panel layout: every joint, access panel, hatch and fastener row, drawn in metres on flat sheets that
follow the structure under the skin. The clay pictures take their relief from the sheets, and the livery's normal and
colour maps are drawn from the same lines.

A sheet's red channel is height (0.5 is the skin, 1.0 is REACH proud, 0.0 is REACH deep); green is how dark a line reads."""
import math

import numpy as np

from .cowl import SLEEVE

REACH = 0.025
GAP, DEEP = 0.016, 0.012  # a skin joint: width and depth, metres


class Sheet:
    """A width x height metre canvas. project(point, normal, centre) gives a skin point's
    place on it; at is what the part being laid on it adds (which stage, which engine)."""

    def __init__(self, name, width, height, px, project):
        self.name, self.w, self.h, self.px, self.project, self.at = name, width, height, px, project, None
        self.H = np.full((math.ceil(height * px), math.ceil(width * px)), 0.5, np.float32)
        self.T = np.zeros_like(self.H)

    def uv(self, point, normal, centre):
        u, v = self.project(point, normal, centre)
        return u / self.w, v / self.h

    def window(self, u0, v0, u1, v1):
        rows, cols = self.H.shape
        c0, c1 = max(0, int(u0 * self.px)), min(cols, int(u1 * self.px) + 2)
        r0, r1 = max(0, int(v0 * self.px)), min(rows, int(v1 * self.px) + 2)
        if c0 >= c1 or r0 >= r1:
            return None
        u = (np.arange(c0, c1, dtype=np.float32) + 0.5) / self.px
        v = (np.arange(r0, r1, dtype=np.float32) + 0.5) / self.px
        return (slice(r0, r1), slice(c0, c1)), u[None, :], v[:, None]

    def stamp(self, where, cover, height, tone):
        H, T = self.H[where], self.T[where]
        target = 0.5 + 0.5 * height / REACH
        H += (target - H) * cover
        np.maximum(T, cover * tone, out=T)

    def groove(self, path, width=GAP, depth=DEEP, tone=0.75, closed=False):
        pts = list(path) + ([path[0]] if closed else [])
        for (au, av), (bu, bv) in zip(pts, pts[1:]):
            m = width / 2 + 2 / self.px
            got = self.window(min(au, bu) - m, min(av, bv) - m, max(au, bu) + m, max(av, bv) + m)
            if not got:
                continue
            where, u, v = got
            du, dv = bu - au, bv - av
            t = np.clip(((u - au) * du + (v - av) * dv) / max(du * du + dv * dv, 1e-9), 0, 1)
            d = np.hypot(u - au - du * t, v - av - dv * t)
            self.stamp(where, np.clip((width / 2 - d) * self.px + 0.5, 0, 1), -depth, tone)

    def box(self, u0, v0, u1, v1, r, inside=None, width=GAP, depth=DEEP, tone=0.75, fill=0.0):
        """A rounded panel outline; inside sets the panel itself this far proud (or sunk), fill its tone."""
        u0, u1, v0, v1 = min(u0, u1), max(u0, u1), min(v0, v1), max(v0, v1)
        r = min(r, (u1 - u0) / 2, (v1 - v0) / 2)
        got = self.window(u0 - 0.05, v0 - 0.05, u1 + 0.05, v1 + 0.05)
        if not got:
            return
        where, u, v = got
        qu, qv = np.abs(u - (u0 + u1) / 2) - (u1 - u0) / 2 + r, np.abs(v - (v0 + v1) / 2) - (v1 - v0) / 2 + r
        d = np.hypot(np.maximum(qu, 0), np.maximum(qv, 0)) + np.minimum(np.maximum(qu, qv), 0) - r
        if inside is not None:
            self.stamp(where, np.clip(-d * self.px + 0.5, 0, 1), inside, fill)
        self.stamp(where, np.clip((width / 2 - np.abs(d)) * self.px + 0.5, 0, 1), -depth, tone)

    def dots(self, path, pitch, r=0.009, height=-0.0035, tone=0.35):
        carry = 0.0
        for (au, av), (bu, bv) in zip(path, path[1:]):
            length = math.hypot(bu - au, bv - av)
            s = carry
            while s <= length:
                self.dot(au + (bu - au) * s / length, av + (bv - av) * s / length, r, height, tone)
                s += pitch
            carry = s - length

    def dot(self, cu, cv, r, height, tone):
        m = r + 1.5 / self.px
        got = self.window(cu - m, cv - m, cu + m, cv + m)
        if got:
            where, u, v = got
            self.stamp(where, np.clip((r - np.hypot(u - cu, v - cv)) * self.px + 0.5, 0, 1), height, tone)

    def panel(self, u0, v0, u1, v1, r=0.06, pitch=0.11, **kw):
        """An access panel: its gap and the fasteners round it."""
        self.box(u0, v0, u1, v1, r, **kw)
        e = 0.035
        a, b, c, d = min(u0, u1) + e, min(v0, v1) + e, max(u0, u1) - e, max(v0, v1) - e
        self.dots([(a, b), (c, b), (c, d), (a, d), (a, b)], pitch)

    def joint(self, path, rows=0.045, pitch=0.085, sides=(1, -1), **kw):
        """A skin joint with a fastener row each side."""
        self.groove(path, **kw)
        for side in sides:
            off = []
            for i, (u, v) in enumerate(path):
                (a, b), (c, d) = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
                l = math.hypot(c - a, d - b) or 1.0
                off.append((u - (d - b) / l * rows * side, v + (c - a) / l * rows * side))
            self.dots(off, pitch)

    def image(self):
        import bpy
        rows, cols = self.H.shape
        px = np.ones((rows, cols, 4), np.float32)
        px[..., 0], px[..., 1], px[..., 2] = self.H, self.T, 0.0
        old = bpy.data.images.get(self.name)
        if old:
            bpy.data.images.remove(old)
        img = bpy.data.images.new(self.name, cols, rows, alpha=False)
        img.colorspace_settings.name = "Non-Color"
        img.pixels.foreach_set(px.ravel())
        img.pack()
        img.use_fake_user = True
        return img


def line(f, a, b, n=24):
    return [f(a + (b - a) * k / n) for k in range(n + 1)]


# ---------- body: station by girth, the keel at both edges ----------
RIM = 4.0  # girth is the ring angle at this radius
JOINTS = (15.44, 21.6, 26.06, 31.34, 36.65, 38.96, 44.28, 49.56, 54.84, 60.16, 64.3, 68.5, 72.3)  # frames that butt skins
LAPS = (20.0, 56.0, 97.0, 126.0)  # longerons the skins lap on, degrees from the crown


def girth(deg):
    return (deg + 180.0) * math.pi / 180.0 * RIM


def body_uv(m):
    def project(p, n, c):
        w, crown, belly, mid = m.body_profile(min(max(p.y, 0.01), m.L))
        h = (crown - mid) if p.z >= mid else (mid - belly)
        deg = math.degrees(math.atan2(p.x / w, (p.z - mid) / h))
        if abs(deg) > 120 and deg * c.x < 0:  # a face beside the keel keeps to its own side
            deg += 360 if c.x > 0 else -360
        return p.y, girth(max(-180.0, min(180.0, deg)))
    return project


# (stations, degrees): each inside one skin, on both sides, as the right side wears most of the left's texels
BODY_PANELS = (
    (11.5, 12.6, 103, 122), (12.9, 14.0, 103, 122),  # avionics bays under the flight deck
    (11.6, 12.3, 62, 78), (16.4, 17.3, 104, 118),
    (22.6, 23.5, 104, 120),
    (32.3, 33.4, 104, 120),
    (34.6, 35.2, 74, 86), (36.85, 37.6, 104, 118), (37.2, 38.4, 140, 160),
    (45.6, 46.3, 66, 78), (50.6, 51.7, 64, 84),
    (58.0, 59.0, 104, 118), (61.0, 62.2, 128, 150),
    (62.9, 63.7, 132, 146), (65.4, 66.8, 132, 156), (69.4, 70.6, 104, 140),
    (65.0, 66.2, 5, 15), (69.4, 70.4, 6, 22),
)
BODY_DOORS = ((13.1, 14.2, 58, 84), (39.9, 41.0, 65, 91))  # service doors in both sides, and the wing's escape hatches


def body_sheet(m, px=90):
    s = Sheet("layout_body", m.L + 0.1, 2 * math.pi * RIM, px, body_uv(m))
    hinge = lambda st: 180 - math.degrees(math.asin(min(1.0, m.SPEC["bays"]["door_half"] / m.body_profile(st)[0])))
    bays = m.SPEC["bays"]["stations"]
    opened = lambda st: any(a - 0.01 < st < b + 0.01 for a, b in bays)
    for st in (m.GRAFT + 0.03,) + JOINTS:
        end = 180.0 if not opened(st) else hinge(st) - 0.6
        s.joint([(st, girth(a)) for a in np.linspace(-end, end, 90)])
    stops = (m.GRAFT + 0.03,) + JOINTS + (m.L - 0.5,)
    for i, (a, b) in enumerate(zip(stops, stops[1:])):
        for lap in LAPS:
            lap = lap + (3.0 if i % 2 else -3.0)
            if a > 64 and lap > 100:
                continue
            for side in (1, -1):
                s.joint([(a, girth(side * lap)), (b, girth(side * lap))], width=0.012, depth=0.008, sides=(1,))
    for a, b in (bays[0][0], bays[1][1]), (bays[2][0], bays[3][1]):  # the doors' sill: a doubler along the hinges
        for side in (1, -1):
            s.joint([(x, girth(side * (hinge(x) - 5.5))) for x in np.linspace(a, b, 30)], width=0.012, sides=(1, -1))
    for s0, s1, d0, d1 in BODY_PANELS:
        for side in (1, -1):
            s.panel(s0, girth(side * d0), s1, girth(side * d1))
            s.box(s0 + 0.14, girth(side * d0) + side * 0.1, s0 + 0.24, girth(side * d0) + side * 0.16, 0.01, width=0.008)
    for s0, s1, d0, d1 in BODY_DOORS:
        for side in (1, -1):
            s.box(s0, girth(side * d0), s1, girth(side * d1), 0.18, width=0.024, depth=0.02)
            s.box(s0 - 0.09, girth(side * d0) - side * 0.09, s1 + 0.09, girth(side * d1) + side * 0.09, 0.26, width=0.01, depth=0.006)
            mid = girth(side * (d0 + d1) / 2)
            s.box(s0 + 0.1, mid - 0.05, s0 + 0.32, mid + 0.05, 0.03, inside=-0.012, fill=0.4)
            s.box(s0 + 0.42, girth(side * d0) + side * 0.35, s1 - 0.32, girth(side * d0) + side * 0.72, 0.1, width=0.012)
    for side in (1, -1):  # static ports and their plate
        s.box(12.0, girth(side * 90) - 0.2, 12.5, girth(side * 90) + 0.2, 0.05, width=0.01)
        for k in (0.14, 0.25, 0.36):
            s.dot(12.0 + k, girth(side * 90), 0.018, -0.02, 1.0)
    for a, b in bays:  # the doors: skins, stiffener lines and latches
        for side in (1, -1):
            for f in (0.25, 0.5, 0.75):
                st = a + (b - a) * f
                s.dots([(st, girth(side * d)) for d in np.linspace(hinge(st) + 1.5, 178.5, 12)], 0.10)
            mid = [(x, girth(side * (hinge(x) + 180) / 2)) for x in np.linspace(a + 0.1, b - 0.1, 16)]
            s.joint(mid, width=0.01, depth=0.006, sides=(1,))
            for f in (0.08, 0.3, 0.7, 0.92):
                s.box(a + (b - a) * f - 0.14, girth(side * 178.8), a + (b - a) * f + 0.14, girth(side * 176.6), 0.02, inside=-0.006, fill=0.25)
    # flare dispensers, a plate each side under the wing and on the tail
    for s0, s1, d0, d1 in ((29.6, 30.9, 105, 119), (70.9, 71.9, 60, 88)):
        for side in (1, -1):
            v0, v1 = sorted((girth(side * d0), girth(side * d1)))
            s.panel(s0, v0, s1, v1, r=0.04)
            nu, nv = 8, 5
            for i in range(nu):
                for j in range(nv):
                    u, v = s0 + 0.09 + (s1 - s0 - 0.18) * i / nu, v0 + 0.09 + (v1 - v0 - 0.18) * j / nv
                    s.box(u + 0.012, v + 0.012, u + (s1 - s0 - 0.18) / nu - 0.012, v + (v1 - v0 - 0.18) / nv - 0.012, 0.01,
                          inside=-0.008, fill=0.45, width=0.008)
    return s


# ---------- the wing root fairing ----------
FAIR_RIM = 4.7


# (stations, degrees), on the raised back
BACK_PANELS = ((16.2, 17.6, 28, 44), (22.0, 23.0, 5, 14), (39.6, 40.6, 27, 37), (45.4, 46.6, 26, 38), (52.0, 53.4, 7, 14), (56.4, 57.6, 7, 14))


def fairing_sheet(m, s0, s1, spread, px=90):
    def project(p, n, c):
        w, crown, belly, mid = m.body_profile(p.y)
        return p.y - s0, (math.degrees(math.atan2(p.x, p.z - mid)) + spread) * math.pi / 180 * FAIR_RIM
    s = Sheet("layout_fairing", s1 - s0, 2 * spread * math.pi / 180 * FAIR_RIM, px, project)
    v = lambda d: (d + spread) * math.pi / 180 * FAIR_RIM
    frames = [st for st in JOINTS if s0 < st < s1]
    for st in frames:  # the body's own, carried over its back
        s.joint([(st - s0, v(d)) for d in (-spread, 0, spread)])
    for i, (a, b) in enumerate(zip(frames, frames[1:])):
        if b < 26.1 or a > 38.0:  # the wing covers it between them
            for side in (1, -1):
                lap = v(side * (LAPS[0] + (3.0 if i % 2 else -3.0)))
                s.joint([(a - s0, lap), (b - s0, lap)], width=0.012, depth=0.008, sides=(1,))
    for a, b, d0, d1 in BACK_PANELS:
        for side in (1, -1):
            s.panel(a - s0, v(side * d0), b - s0, v(side * d1))
    return s


# ---------- the wing: semi-span by station, the upper side below the lower side ----------
WING_Y0, WING_BAND = 24.0, 27.0


def wing_sheet(m, px=90):
    def project(p, n, c):
        return abs(p.x), p.y - WING_Y0 + (0 if n.dot(m.TDIR) > 0 else WING_BAND)
    s = Sheet("layout_wing", 40.0, 2 * WING_BAND, px, project)
    S = m.SPEC["surfaces"]

    def at(x, t, upper):
        q = m.le_at(1, x) + m.CDIR * (t * m.chord(x))
        return x, q.y - WING_Y0 + (0 if upper else WING_BAND)

    end = m.X_FIXED_END
    for upper in (True, False):
        run = lambda t, a, b: line(lambda x: at(x, t, upper), a, b, 30)
        rib = lambda x, a, b: line(lambda t: at(x, t, upper), a, b, 6)
        for t in (0.125, 0.60 if upper else 0.64):  # the spars' caps
            s.joint(run(t, 1.0, 36.0))
        s.joint(run(0.36, 1.0, 16.5), width=0.012, depth=0.008, sides=(1,))
        for x in (5.4, 10.9, 16.5, 21.4, 26.8, 31.5, 36.0):
            s.joint(rib(x, 0.125, 0.60 if upper else 0.64))
        for x in (4.7, 7.9, 11.1, 14.3, 17.5, 20.7, 23.9, 27.1, 30.3, 33.5):  # leading edge sections
            s.groove(rib(x, 0.0, 0.125), width=0.022)
        for x0, x1 in ((4.9, 16.0), (17.0, 25.0), (25.5, 35.6)):  # the shroud ahead of each hinged surface
            s.groove(rib(x0 - 0.02, 0.6, 0.7), width=0.012)
            s.groove(rib(x1 + 0.02, 0.6, 0.7), width=0.012)
    for name in ("spoiler", "spoiler_in"):
        x0, x1, f0, f1 = S[name]
        cuts = np.linspace(x0, x1, 4 if name == "spoiler" else 5)
        for a, b in zip(cuts, cuts[1:]):
            s.groove([at(a + 0.02, f0, 1), at(b - 0.02, f0, 1), at(b - 0.02, f1 - 0.02, 1), at(a + 0.02, f1 - 0.02, 1)], width=0.024, closed=True)
            for f in (0.2, 0.8):
                x = a + (b - a) * f
                u, v = at(x, f0, 1)
                s.box(u - 0.09, v - 0.1, u + 0.09, v + 0.16, 0.03, width=0.01)
    for t, pitch, a, b in ((0.25, 1.15, 5.9, 35.0), (0.50, 1.15, 5.9, 16.0), (0.46, 1.15, 17.2, 35.0)):  # tank access, lower skin
        x = a
        while x < b:
            u, v = at(x, t, False)
            clear = min(abs(x - r) for r in (10.9, 16.5, 21.4, 26.8, 31.5) + tuple(m.SPEC["engines"]["x"])) > 0.62
            if clear and not (t > 0.3 and 30.9 < x < 33.2):  # the truss lands there
                s.box(u - 0.2, v - 0.31, u + 0.2, v + 0.31, 0.2, width=0.014)
                for k in range(16):
                    e = 2 * math.pi * k / 16
                    s.dot(u + 0.155 * math.cos(e), v + (0.11 if math.sin(e) > 0 else -0.11) + 0.155 * math.sin(e), 0.009, -0.004, 0.4)
            x += pitch
    for x, t in ((8.2, 0.24), (13.4, 0.24), (19.2, 0.3), (24.2, 0.3), (29.2, 0.3)):  # fuel caps and dry bay panels, upper skin
        u, v = at(x, t, True)
        s.box(u - 0.09, v - 0.09, u + 0.09, v + 0.09, 0.09, width=0.012)
        s.panel(u + 0.5, v - 0.22, u + 1.1, v + 0.22)
    for x in (6.1, 8.9, 12.2, 15.4, 18.5, 20.0, 21.9, 25.3, 28.6, 31.8, 34.6):  # leading edge service panels, lower skin
        u, v = at(x, 0.075, False)
        s.panel(u - 0.28, v - 0.12, u + 0.28, v + 0.12, r=0.04)
    for a, b, h in (S["flap_1"], S["flap_2"], S["aileron"]):  # the hinged surfaces
        for upper in (True, False):
            for f in ((1 / 3, 2 / 3) if b - a > 9 else (0.5,)):
                x = a + (b - a) * f
                s.joint(line(lambda t: at(x, t, upper), h + 0.02, 0.985, 3), width=0.012, depth=0.008)
            s.joint(line(lambda x: at(x, 0.955, upper), a + 0.05, b - 0.05), width=0.01, depth=0.006, sides=(1,))
    return s


# ---------- telescoping stages: span by chord ----------
STAGE_BAND = 5.4


def stage_sheet(m, px=90):
    def project(p, n, c):
        side = 1 if p.x > 0 else -1
        k = s.at
        a, b, d = m.stage_geom(side, k, 0.0)
        xi = (p - a).dot(d)
        q = a + d * xi
        chord = (p - q).dot(m.CDIR) + 0.25 * m.STG["chord"][k - 1]
        return xi + 0.3, chord + 0.3 + STAGE_BAND * (2 * (k - 1) + (0 if n.dot(m.TDIR) > 0 else 1))
    s = Sheet("layout_stage", 26.5, STAGE_BAND * 6, px, project)
    for k in (1, 2, 3):
        c, length = m.STG["chord"][k - 1], m.STG["length"][k - 1]
        for band in (0, 1):
            v = lambda t: 0.3 + t * c + STAGE_BAND * (2 * (k - 1) + band)
            for t in (0.13, 0.66):
                s.joint([(0.3, v(t)), (length + 0.05, v(t))], width=0.012, depth=0.008)
            for f in np.arange(1.2, length, 3.25):
                s.joint([(length + 0.3 - f, v(0.02)), (length + 0.3 - f, v(0.98))], width=0.014)
            for t in (0.36, 0.44):  # wear strips the sleeve's rollers run on
                s.box(0.6, v(t), length + 0.1, v(t) + 0.09, 0.02, inside=0.003, width=0.008, depth=0.004)
            for f in np.arange(2.8, length - 1, 3.25):
                s.panel(length + 0.3 - f - 0.25, v(0.76), length + 0.3 - f + 0.25, v(0.86), r=0.05)
    return s


# ---------- nacelle: length by girth ----------
NAC_RIM = 2.2
NAC_BAND = 2 * math.pi * NAC_RIM + 0.2


def nacelle_sheet(m, cowls, px=110):
    """One band an engine out from the body, since the truss runs into each at its own height."""
    def project(p, n, c):
        o, flip, band = s.at
        deg = math.degrees(math.atan2((p.x - o.x) * flip, p.z - o.z))
        mid = math.degrees(math.atan2((c.x - o.x) * flip, c.z - o.z))
        if abs(deg) > 120 and deg * mid < 0:
            deg += 360 if mid > 0 else -360
        out = (p.x - o.x) * n.x + (p.z - o.z) * n.z
        if out < -0.3:
            return 8.5, 0.05  # the duct and liner stay plain
        return p.y - o.y + 0.4, (deg + 180) * math.pi / 180 * NAC_RIM + band * NAC_BAND + 0.1
    s = Sheet("layout_nacelle", 8.7, len(cowls) * NAC_BAND, px, project)
    for band, shell in enumerate(cowls):
        nacelle_lines(s, band, shell)
    return s


def nacelle_lines(s, band, shell):
    v = lambda d: (d + 180) * math.pi / 180 * NAC_RIM + band * NAC_BAND + 0.1
    u = lambda a: a + 0.4
    ring = [v(d) for d in (-180, 0, 180)]
    for a, w in ((0.47, 0.016), (1.55, 0.02)):
        s.joint([(u(a), y) for y in ring], width=w)
    s.joint([(u(SLEEVE), y) for y in ring], width=0.03, depth=0.02, sides=())
    s.groove([(u(4.42), y) for y in ring], width=0.018)  # the sleeve that slides back parts here
    s.joint([(u(6.62), y) for y in ring], width=0.012, depth=0.008)
    for side in (1, -1):
        s.groove([(u(1.55), v(side * 18.5)), (u(7.4), v(side * 18.5))], width=0.022)  # the doors' hinge line beside the crest
    for a, b in ((1.55, 1.58), (1.86, 1.96), (3.32, 3.9), (4.2, 5.3), (5.6, 7.4)):  # the doors' split along the keel, between its latches and scoop
        for e in (-180, 180):
            s.groove([(u(a), v(e)), (u(b), v(e))], width=0.022)
    for side in (1, -1):  # the gearbox bay's own doors, either side of the keel
        s.joint([(u(a), v(side * (180 - d))) for a, d in ((1.62, 6), (1.75, 21), (2.0, 25), (3.4, 25), (3.52, 23))], width=0.014, sides=(1,))
        for a in (2.05, 2.75, 3.3):
            s.box(u(a) - 0.09, v(side * 155) - 0.045, u(a) + 0.09, v(side * 155) + 0.045, 0.02, inside=-0.006, fill=0.3)
    for ja, jd in shell.joints:  # the truss's attachment plate
        a0, a1 = max(ja - 1.95, 1.68), min(ja + 1.95, 6.5)
        for e, w in ((0.0, 0.016), (0.10, 0.010)):
            s.box(u(a0 + e), v(jd - 25) + e, u(a1 - e), v(jd + 25) - e, 0.42 - e, width=w)
        s.dots([(u(a0 + 0.4), v(jd - 25) + 0.05), (u(a1 - 0.4), v(jd - 25) + 0.05)], 0.085)
        s.dots([(u(a0 + 0.4), v(jd + 25) - 0.05), (u(a1 - 0.4), v(jd + 25) - 0.05)], 0.085)
    clear = lambda a, b, d0, d1: all(abs((d - jd + 180) % 360 - 180) > 27 or not ja - 2.05 < a_ < ja + 2.05
                                     for ja, jd in shell.joints for a_ in (a, (a + b) / 2, b) for d in (d0, d1))
    for a, b, d0, d1 in ((1.90, 2.45, 68, 86), (1.90, 2.45, -86, -68), (2.05, 2.75, 126, 144), (2.05, 2.75, -144, -126), (2.70, 3.30, 30, 46), (2.70, 3.30, -46, -30),
                         (2.75, 3.15, 98, 110), (2.75, 3.15, -110, -98), (0.75, 1.35, 146, 162), (0.75, 1.35, -162, -146), (0.72, 1.20, 78, 92), (0.72, 1.20, -30, -18),
                         (4.70, 5.45, 28, 44), (4.70, 5.45, -44, -28), (4.65, 5.25, 128, 142), (4.65, 5.25, -142, -128), (5.65, 6.25, 140, 156), (5.65, 6.25, -156, -140)):
        if clear(a, b, d0, d1):
            s.panel(u(a), v(d0), u(b), v(d1), r=0.05)
            s.box(u(a) + 0.09, v((d0 + d1) / 2) - 0.03, u(a) + 0.19, v((d0 + d1) / 2) + 0.03, 0.01, width=0.008)  # its latch
    for a, d in ((2.2, 108), (2.2, -108), (5.0, 100), (5.0, -100)):  # oil and fire access ports
        if clear(a, a, d, d):
            s.box(u(a) - 0.07, v(d) - 0.07, u(a) + 0.07, v(d) + 0.07, 0.07, width=0.012)


# ---------- truss and pylons ----------
TRUSS_BAND = 3.9


def truss_sheet(m, length, breaks, px=100):
    """Distance from the body along the strut by chord: upper side, then lower; the pylons' sides in a third band."""
    def project(p, n, c):
        if len(s.at) == 1:  # a pylon: its engine's intake
            return p.y - s.at[0].y + 0.3, p.z - s.at[0].z + 2 * TRUSS_BAND + 0.3
        root, axis, cd = s.at
        q = p - root
        return q.dot(axis) + 1.0, q.dot(cd) + 1.7 + (0 if n.z > 0 else TRUSS_BAND)
    s = Sheet("layout_truss", length + 2, 2 * TRUSS_BAND + 4.2, px, project)
    for a, b, shift_a, shift_b, ca, cb in breaks:
        for band in (0, TRUSS_BAND):
            at = lambda f, t: (1.0 + a + (b - a) * f, 1.7 + band + shift_a + (shift_b - shift_a) * f + (t - 0.4) * (ca + (cb - ca) * f))
            for t in (0.17, 0.66):
                s.joint([at(0, t), at(1, t)], width=0.012, depth=0.008)
            for f in ((0.33, 0.67) if b - a > 5 else (0.5,)):
                s.joint([at(f, 0.02), at(f, 0.98)], width=0.014)
            u, v = at(0.18, 0.4)
            s.panel(u, v - 0.16, u + 0.55, v + 0.16, r=0.05)
    p = lambda u, v: (u + 0.3, v + 2 * TRUSS_BAND + 0.3)
    for u in (2.9, 5.2, 7.6):
        s.joint([p(u, 0), p(u, 2.6)])
        s.groove([p(u, 2.6), p(u, 3.4)])
    s.joint([p(1.9, 2.66), p(10, 2.66)], width=0.012, depth=0.008, sides=(-1,))  # above it the crest turns level, where a row would smear
    for u0, v0, u1, v1 in ((3.4, 2.18, 4.2, 2.52), (5.7, 2.18, 6.6, 2.52)):
        s.panel(*p(u0, v0), *p(u1, v1), r=0.05)
    return s


# ---------- tail: each panel's span by station, outer side then inner ----------
TAIL_BAND = 21.0


def tail_sheet(m, px=80):
    def project(p, n, c):
        side = 1 if c.x > 0 else -1
        if s.at == "fin":
            d = (p - m.fin_le(side, 0)).dot(m.fin_out(side))
            outer = n.dot(m.fin_out(side).cross((0, 1, 0))) * side > 0
            return d + 1.0, p.y - 56.5 + (0 if outer else TAIL_BAND)
        return abs(p.x) + 0.3, p.y - 56.5 + TAIL_BAND * (2 if n.z > 0 else 3)
    s = Sheet("layout_tail", 14.0, 4 * TAIL_BAND, px, project)
    F, S = m.SPEC["fin"], m.SPEC["stab"]
    span, half, xj = F["span"], F["span"] / 2, m.tail_joint(1).x

    def fin(d, t):
        q = m.fin_le(1, d)
        return d + 1.0, q.y + t * m.fin_chord(d) - 56.5

    def stab(x, t):
        return x + 0.3, m.stab_le(1, x).y + t * m.stab_chord(x) - 56.5

    for band in (0, 1):
        F_, S_ = (lambda d, t: (fin(d, t)[0], fin(d, t)[1] + band * TAIL_BAND)), (lambda x, t: (stab(x, t)[0], stab(x, t)[1] + (2 + band) * TAIL_BAND))
        for t in (0.13, 0.60):
            s.joint([F_(0.4, t), F_(span - 0.1, t)])
            s.joint([S_(1.6, t), S_(xj - 0.2, t)])
        for d in (3.2, half + 0.4, half + 3.1, span - 1.25):
            s.joint([F_(d, 0.13), F_(d, 0.60)])
        for d in (2.2, 4.4, 6.6, 8.8):
            s.groove([F_(d, 0), F_(d, 0.13)], width=0.02)
        for x in (3.9, 5.6):
            s.joint([S_(x, 0.13), S_(x, 0.60)])
            s.groove([S_(x - 0.5, 0), S_(x - 0.5, 0.13)], width=0.02)
        for d, t in ((2.0, 0.36), (4.6, 0.36), (9.6, 0.38)):
            u, v = F_(d, t)
            s.panel(u - 0.25, v - 0.4, u + 0.25, v + 0.4, r=0.06)
        for d, t in ((half + 1.4, 0.635), (half + 3.4, 0.635)):
            u, v = F_(d, t)
            s.panel(u - 0.3, v - 0.12, u + 0.3, v + 0.12, r=0.04)
        for x, t in ((3.1, 0.3), (4.8, 0.3), (4.8, 0.46), (6.4, 0.34)):
            u, v = S_(x, t)
            s.panel(u - 0.25, v - 0.35, u + 0.25, v + 0.35, r=0.06)
        s.joint([F_((half + span) / 2 - 0.4, F["hinge"] + 0.03), F_((half + span) / 2 - 0.4, 0.98)], width=0.012, depth=0.008)
        s.joint([S_((2.2 + xj) / 2, S["hinge"] + 0.03), S_((2.2 + xj) / 2, 0.98)], width=0.012, depth=0.008)
    return s


# ---------- main gear fairing: station by the ray angle round the pod ----------
def sponson_sheet(m, centre, s0, s1, well, px=100):
    """centre is the pod's (x, z); the well's stations carry the doors' lines."""
    rim = 1.5
    def project(p, n, c):
        deg = math.degrees(math.atan2(abs(p.x) - centre[0], p.z - centre[1])) % 360
        return p.y - s0, deg * math.pi / 180 * rim
    s = Sheet("layout_sponson", s1 - s0, 2 * math.pi * rim, px, project)
    v = lambda d: d * math.pi / 180 * rim
    for st in (well[0] - 2.2, well[0] - 0.28, well[1] + 0.28, well[1] + 2.4):
        s.joint([(st - s0, v(d)) for d in (0, 120, 240)])
    for a, b, d0, d1 in ((well[0] - 1.8, well[0] - 0.9, 88, 114), (well[1] + 0.6, well[1] + 1.6, 92, 114),
                         (well[0] + 0.8, well[0] + 1.6, 40, 58)):
        s.panel(a - s0, v(d0), b - s0, v(d1))
    return s
