"""The Praetor's panel plan as numbers: frames, spars, ribs, hatches and tones, and the pictures' line strength at any point of the skin."""
import math, types
import numpy as np
from model import *

LS = layout.Sheet
RAD = math.pi / 180
PROD, JOINT, FINE, ROW = 0.085, 0.060, 0.046, 0.05  # drawn widths, metres: joints where the aircraft comes apart, skin joints, hatches, rivet rows
ROUND = 0.2  # a hatch's corner radius against its shorter side: it is a hole in the skin, and a square corner would crack
SCALE = [1.0]  # what those widths are multiplied by

# ---------- where the raised back comes up through the wing's top, measured on the mesh: station, half width ----------
# It opens from a point on the centreline, as the fairing over a C-17's wing joint does, and is the one line there: straight joints stop at it.
EDGE = np.array(((30.6, 0), (30.75, .043), (31, .127), (31.25, .277), (31.5, .42), (31.75, .55), (32, .667), (32.5, .883), (33, 1.067), (33.5, 1.233), (34, 1.39), (34.5, 1.537), (35, 1.68),
                 (35.5, 1.83), (36, 1.98), (36.5, 2.13), (37, 2.277), (37.5, 2.41), (38, 2.527), (38.5, 2.633), (39, 2.737), (39.5, 2.823), (40, 2.91), (40.6, 3.01))).T
# ---------- body frames: station, drawn width, why ----------
FRAMES = {
    "nose_joint": (10.83, PROD), "bay_1_front": (15.50, JOINT), "bay_1_middle": (21.40, JOINT), "bay_2_front": (26.06, JOINT), "wing_middle_spar": (31.34, JOINT),
    "bay_2_back": (36.62, PROD), "bay_3_front": (39.00, PROD), "gear_door_front": (44.16, JOINT), "gear_door_back": (49.84, JOINT), "fin_front": (56.30, JOINT),
    "tail_cone": (60.12, PROD), "tail_middle": (64.30, JOINT), "tail_end": (68.50, PROD), "power_unit": (72.30, JOINT)}
WING_FROM, WING_TO = 26.06, 39.00
# ---------- the wing ----------
ROOT, SPLIT, FLAP_END, MOUTH = 4.88, 16.5, 24.98, 35.62
FRONT, REAR, HINGE = 0.125, 0.53, 0.74
c_root = m.chord(ROOT)
at_rib = lambda s: (s - m.le_at(1, ROOT).y) / (c_root * m.CDIR.y)
MIDDLE = at_rib(31.34)
RIBS = (10.6, 22.6, 27.45, 32.3)
PYLONS = (10.6, 16.6, 22.6)
FRONT_PANELS = ((6.2, 10.0), (11.2, 16.0), (17.2, 22.0))  # leading edge panels between the pylons, painted like the rest of the wing
FLAP_ROWS = 1.45  # metres between a flap's rivet rows
SPAR_FRAMES = [m.le_at(1, ROOT).y + t * c_root * m.CDIR.y for t in (FRONT, REAR)]
# ---------- the tail ----------
TAIL_ROOT = 0.40  # metres off the body where a fin's root joint runs, all the way round it
FIN_ROOT, FIN_LOW, FIN_HIGH, FIN_TIP = 1.05, 6.18, 8.90, 10.365  # lines along a fin start under its root joint, and show from there on
STAB_ROOT, STAB_MID, STAB_END = ((3.25, 0.0), (1.68, 0.70)), 4.52, 6.86
# ---------- long lines: degrees from the crown, from station, to station ----------
LONG = {"crown": (17.0, ((10.83, 26.06), (39.0, 72.3))), "shoulder": (58.0, ((10.83, 26.06), (39.0, 56.3))), "waist": (80.0, ((10.83, 26.06),)), "aft_waist": (92.0, ((39.0, 56.3),)),
        "tail_side": (84.0, ((60.12, 72.3),))}
SPAN_PITCH = 3.25  # the stages' ribs, from each mouth in
RAIL = (0.42, 0.64)  # the slide rail, metres aft of the quarter chord
STAGE_SPARS = (-0.55, 1.62)
COLLARS = ((1.45, 0.75), (0.70, 1.10), (0.90, 1.10), (0.62, 1.60))  # metres from each strut's ends to its fittings' joints, clear of the cowls and the wing it runs into
STRUT_SPARS = (0.17, 0.66)


def sheet_like(s, px):
    return LS(s.name, s.w, s.h, px, s.project)


def strokes(px=40, kind="joints"):
    """The plan's own sheets: its joints and hatches, its rivet "rows", or the "gaps" round its moving surfaces, which the mesh has as edges. Body frames and long lines are not on them: they are cut
    straight through the skin (frames_at). A rib is a rivet row, not a joint: a real wing's skins run along the span and are cut across only
    at its root, its slide joint and its moving surfaces."""
    out = {k: sheet_like(SH[k], px) for k in SHEETS[1:]}
    def run(s, path, w=JOINT):
        if kind == "joints": s.groove(path, width=w * SCALE[0], tone=1.0)
    def row(s, path):
        if kind == "rows": s.groove(path, width=ROW * SCALE[0], tone=1.0)
    def gap(s, *path):
        if kind == "gaps": s.groove(path, width=JOINT * SCALE[0], tone=1.0)
    def flap(s, place, a, b, hinge):  # its outline, from its hinge to its trailing edge
        gap(s, place(a, hinge), place(b, hinge)); gap(s, place(a, 1), place(b, 1)); gap(s, place(a, hinge), place(a, 1)); gap(s, place(b, hinge), place(b, 1))
    def box(s, a, b, c, d, r=ROUND, w=FINE):
        if kind == "joints": s.box(a, b, c, d, r * min(abs(c - a), abs(d - b)), width=w * SCALE[0], tone=1.0)
    # body hatches: (from, to station, degrees from, to)
    s, g = out["body"], layout.girth
    hatches = []
    for a, b, d0, d1, name, note in BODY_HATCHES:
        for side in (1, -1):
            box(s, a, g(side * d0), b, g(side * d1))
        hatches.append((name, note))
    # wing
    s = out["wing"]
    def at(x, t, upper):
        q = m.le_at(1, x) + m.CDIR * (t * m.chord(x))
        return x, q.y - layout.WING_Y0 + (0 if upper else layout.WING_BAND)
    for up in (True, False):
        span = lambda t, a, b, w=JOINT: run(s, layout.line(lambda x: at(x, t, up), a, b, 30), w)
        chordwise = lambda x, a, b: layout.line(lambda t: at(x, t, up), a, b, 6)
        rib = lambda x, a, b, w=JOINT: run(s, chordwise(x, a, b), w)
        rivets = lambda x, a, b: row(s, chordwise(x, a, b))
        span(FRONT, ROOT, MOUTH); span(REAR, ROOT, MOUTH); span(MIDDLE, ROOT, MOUTH)
        if not up: rib(ROOT, 0, HINGE, PROD)  # none on top: the raised back's edge is the joint there
        rib(MOUTH, 0, m.SPEC["surfaces"]["aileron"][2], PROD)  # from there on the gap beside the aileron is the joint
        for x in np.ravel(FRONT_PANELS): rib(x, 0, FRONT)
        for x in RIBS + (SPLIT,): rivets(x, FRONT, REAR if up else HINGE)
        for a, b, h in (m.SPEC["surfaces"][k] for k in ("flap_1", "flap_2", "aileron")):
            span(0.955, a + 0.02, b - 0.02); flap(s, lambda x, t: at(x, t, up), a, b, h)
            for x in np.arange(a + FLAP_ROWS / 2, b - 0.4, FLAP_ROWS): rivets(x, h, 0.955)
    x0, x1, f0, f1 = m.SPEC["surfaces"]["spoiler"]
    for x in np.linspace(x0, x1, 4): gap(s, at(x, f0, True), at(x, f1, True))
    for t in (f0, f1): gap(s, at(x0, t, True), at(x1, t, True))
    for x0, x1, t, up, name in WING_HATCHES:
        u, v = at((x0 + x1) / 2, t, up)
        r = (x1 - x0) / 2
        box(s, u - r, v - r, u + r, v + r, 0.5 if name == "tank" else ROUND)
    # stages
    s = out["stage"]
    for k in (1, 2, 3):
        c, length = m.STG["chord"][k - 1], m.STG["length"][k - 1]
        for band in (0, 1):
            v = lambda off: 0.3 + 0.25 * c + off + layout.STAGE_BAND * (2 * (k - 1) + band)
            lo, hi, end = v(-0.25 * c), v(0.75 * c), length + 0.3
            mouth = end - (0.60 if k < 3 else 0.06)
            slant = m.CDIR.dot(m.SPAN_D)
            along = lambda xi, off: (xi + slant * off, v(off * (1 - slant * slant)))  # a rib lies along the flight, as the mouths do
            for off in STAGE_SPARS: run(s, [(0.0, v(off)), along(mouth, off)])
            for off in RAIL: run(s, [(0.0, v(off)), along(mouth, off)], FINE)
            for f in np.arange(SPAN_PITCH, SPAN_PITCH * 5.5, SPAN_PITCH):
                row(s, [along(end - f, -0.27 * c), along(end - f, RAIL[0])]); row(s, [along(end - f, RAIL[1]), along(end - f, 0.77 * c)])
            run(s, [along(mouth, -0.27 * c), along(mouth, 0.77 * c)], PROD)
            if band:  # the slide's lock, by the mouth, from below
                box(s, end - 2.3, v(0.84), end - 1.6, v(1.36))
            if k == 3:  # the tip carries the front spar's line on to the navigation light
                pass
    # nacelles
    s = out["nacelle"]
    for band, shell in enumerate(cowls):
        v = lambda d: (d + 180) * RAD * layout.NAC_RIM + band * layout.NAC_BAND + 0.1
        u = lambda a: a + 0.4
        for a, w in ((0.47, JOINT), (1.55, JOINT), (3.603, PROD), (6.62, JOINT)): run(s, [(u(a), v(-180)), (u(a), v(180))], w)
        for d in (-18.5, 18.5, 180, -180): run(s, [(u(1.55), v(d)), (u(6.62), v(d))])
        for a, b, d0, d1 in ENGINE_HATCHES: box(s, u(a), v(d0), u(b), v(d1))
    # truss and pylons
    s = out["truss"]
    for (a, b, sa, sb, ca, cb), (e0, e1) in zip(breaks, COLLARS):
        for band in (0, layout.TRUSS_BAND):
            def pt(d, t):
                f = (d - a) / (b - a)
                return 1.0 + d, 1.7 + band + sa + (sb - sa) * f + (t - 0.4) * (ca + (cb - ca) * f)
            for t in STRUT_SPARS: run(s, [pt(a + e0, t), pt(b - e1, t)])
            for d in (a + e0, b - e1): run(s, [pt(d, -0.3), pt(d, 1.3)])
            if b - a > 5: row(s, [pt((a + e0 + b - e1) / 2, t) for t in STRUT_SPARS])
    p = lambda a, z: (a + 0.3, z + 2 * layout.TRUSS_BAND + 0.3)
    for a in (3.603, 6.62): run(s, [p(a, -0.3), p(a, 3.6)])
    # tail
    s = out["tail"]
    def fin(d, t, band):  # a rib lies along the fin's own chord, which leans in toward the body
        cd, c = m.fin_cdir(1, d), m.fin_chord(d)
        return d + 1.0 + t * c * cd.x / cd.y * m.fin_out(1).x, m.fin_le(1, d).y + t * c - 56.5 + band * layout.TAIL_BAND
    def stab(x, t, band):
        cd, c = m.stab_cdir(1, x), m.stab_chord(x)
        return x + 0.3 + t * c * cd.x / cd.y, m.stab_le(1, x).y + t * c - 56.5 + (2 + band) * layout.TAIL_BAND
    (rx0, rt0), (rx1, rt1) = STAB_ROOT
    root_x = lambda t: rx0 + (rx1 - rx0) * min(1, t / rt1)
    for band in (0, 1):
        F = lambda path, w=JOINT: run(s, [fin(d, t, band) for d, t in path], w)
        S = lambda path, w=JOINT: run(s, [stab(x, t, band) for x, t in path], w)
        for t in (0.13, 0.60):
            F([(FIN_ROOT, t), (FIN_TIP, t)]); S([(root_x(t), t), (STAB_END, t)])
        for d_ in (FIN_LOW, FIN_HIGH): row(s, [fin(d_, t, band) for t in (0, 0.60)])
        F([(FIN_TIP, -0.02), (FIN_TIP, m.SPEC["fin"]["hinge"] - 0.03)], PROD)
        row(s, [fin(FIN_HIGH, t, band) for t in (m.SPEC["fin"]["hinge"], 1)])
        for a, b in ((0, 0.60), (m.SPEC["stab"]["hinge"], 1)): row(s, [stab(STAB_MID, t, band) for t in (a, b)])
        S([(STAB_END, 0), (STAB_END, m.SPEC["stab"]["hinge"])])
        flap(s, lambda d, t: fin(d, t, band), 6.2, 10.35, m.SPEC["fin"]["hinge"]); flap(s, lambda x, t: stab(x, t, band), 2.2, 6.84, m.SPEC["stab"]["hinge"])
    u, v = fin(9.62, 0.50, 1); box(s, u - 0.32, v - 0.35, u + 0.32, v + 0.35)
    u, v = stab(5.7, 0.50, 1); box(s, u - 0.32, v - 0.35, u + 0.32, v + 0.35)
    # gear pods
    s = out["sponson"]
    v = lambda d: d * RAD * 1.5
    for a, b, d0, d1, *_ in POD_HATCHES: box(s, a - 38.0, v(d0), b - 38.0, v(d1))
    return out


BODY_HATCHES = (
    (11.35, 12.35, 104, 124, "avionics", "radios and computers"),
    (13.35, 14.45, 60.5, 77.5, "crew door", "crew way out"),
    (16.35, 17.15, 110, 124, "ground power", "ground power plug"),
    (29.60, 30.90, 105, 119, "flares", "flare dispenser"),
    (32.15, 33.05, 107, 122, "air conditioning", "air conditioning pack"),
    (39.95, 41.05, 63, 86, "aft door", "way into the body behind the wing"),
    (61.10, 62.20, 146, 164, "hydraulics", "tail hydraulics"),
    (69.35, 71.45, 146, 172, "power unit doors", "auxiliary power unit"),
    (70.55, 71.55, 62, 80, "aft flares", "flare dispenser"))
WING_HATCHES = ((7.95, 8.45, 0.25, True, "filler"), (13.2, 13.5, 0.22, False, "tank"), (13.9, 14.2, 0.40, False, "tank"), (19.5, 19.8, 0.22, False, "tank"),
                (24.6, 24.9, 0.42, False, "tank"), (29.5, 29.8, 0.22, False, "tank"))  # small round covers here and there, as under a real transport's wing: no rows
ENGINE_HATCHES = ((2.10, 2.75, 60, 78), (2.05, 2.85, -152, -132))
POD_HATCHES = ((42.2, 43.2, 88, 114, "refuelling"), (50.6, 51.6, 92, 114, "gear hydraulics"))


# ---------- the skin's own numbers at many points ----------
S_ = np.linspace(0.02, 74.9, 4000)
PROFILE = np.array([m.body_profile(s) for s in S_])
def section(s):
    return [np.interp(s, S_, PROFILE[:, i]) for i in range(4)]
B_S = np.linspace(14.0, 62.0, 961)
RISE = np.array([fairing.line(s) - m.crown_z(s) for s in B_S]); SPREAD = np.array([fairing.spread(s) for s in B_S])


def off_body(pos):
    """Metres each point stands off the body and its raised back."""
    w, crown, belly, mid = section(pos[:, 1])
    x, z = pos[:, 0], pos[:, 2] - mid
    h = np.where(z >= 0, crown - mid, mid - belly)
    r = np.hypot(x, z); q = np.hypot(x / w, z / h)
    d = r - r / np.maximum(q, 1e-6)
    deg = np.abs(np.degrees(np.arctan2(x, z)))
    s = pos[:, 1]; on = (s > 14) & (s < 62)
    rise, spread = np.interp(s, B_S, RISE), np.interp(s, B_S, SPREAD)
    t = np.clip((deg - 17) / (spread - 17), 0, 1)
    bump = rise * (1 - t * t * (3 - 2 * t)) - 0.012
    return d - np.where(on, np.maximum(bump, 0), 0)


def tail_root(pos, part):
    """The skin between the body and a fin's root joint: the body's lines run on over it, the fin's own don't start yet."""
    return np.char.startswith(part, "vtail") & (off_body(pos) < TAIL_ROOT)


XS = np.linspace(0, 36.3, 727)
LE = np.array([m.le_at(1, x).y for x in XS]); LEZ = np.array([m.le_at(1, x).z for x in XS]); CH = np.array([m.chord(x) for x in XS]); TH = np.array([m.interp(m.WG["thick"], x) for x in XS])


def wing_place(pos):
    """(semi-span, chord fraction, metres outside the wing's own section)."""
    x = np.abs(pos[:, 0])
    le, lez, c, tc = (np.interp(x, XS, a) for a in (LE, LEZ, CH, TH))
    dy, dz = pos[:, 1] - le, pos[:, 2] - lez
    cy, cz, ty, tz = m.CDIR.y, m.CDIR.z, m.TDIR.y, m.TDIR.z
    t, h = (dy * cy + dz * cz) / c, dy * ty + dz * tz
    tt = np.clip(t, 0, 1)
    y = 5 * tc * (0.2969 * np.sqrt(tt) - 0.1260 * tt - 0.3516 * tt ** 2 + 0.2843 * tt ** 3 - 0.1036 * tt ** 4)
    h = h - c * m.WG["camber"] * 4 * tt * (1 - tt)
    return x, t, np.abs(h) - c * y


def above_wing(pos):
    """Metres each point stands over the wing's camber line, less than none under it."""
    x, t, _ = wing_place(pos); t = np.clip(t, 0, 1)
    return (pos[:, 1] - np.interp(x, XS, LE)) * m.TDIR.y + (pos[:, 2] - np.interp(x, XS, LEZ)) * m.TDIR.z - np.interp(x, XS, CH) * m.WG["camber"] * 4 * t * (1 - t)


def ink(dist, width, px):
    return np.clip((width * SCALE[0] / 2 - dist) * px + 0.5, 0, 1)


def frames_at(pos, nrm, sheet, at, part, px):
    """Line strength of the frames, long lines and sills at each point: the same plane cut through every skin it meets, so none stops where one skin
    runs into the next. part: the part's name at each point. px: pixels a metre, one number or one a point."""
    out = np.zeros(len(pos), np.float32)
    s, x, z = pos[:, 1], pos[:, 0], pos[:, 2]
    k = {n: SHEETS.index(n) for n in SHEETS}
    w, crown, belly, mid = section(s)
    deg = np.degrees(np.arctan2(x, z - mid)); a = np.abs(deg)
    r = np.hypot(x, z - mid)
    body = np.isin(sheet, (k["body"], k["fairing"]))
    door = np.char.startswith(part, "bayDoor")
    wx, wt, _ = wing_place(pos)
    fix = np.char.startswith(part, "wing_root")
    wing = (sheet == k["wing"]) & fix & (wx < ROOT)
    tail = np.char.startswith(part, "vtail")
    off = off_body(pos)
    strut = np.char.startswith(part, "strut_inner") & (at[:, 0] - 1.0 < COLLARS[0][0])
    pod = sheet == k["sponson"]
    pylon = np.char.startswith(part, "pylon")
    fitting = body & (off > 0.03)
    main = (body & ~door & ~fitting) | wing | tail_root(pos, part) | strut
    lean = np.sqrt(np.maximum(1 - nrm[:, 1] ** 2, 0.02))
    half = np.interp(s, *EDGE, left=0, right=0)
    back = body & (np.abs(x) < half + 0.05) & (z > mid) & (s > EDGE[0][0]) & (s < 38.9)
    main &= ~back
    along = np.arange(EDGE[0][0], EDGE[0][-1], 0.01); line = np.stack([np.interp(along, *EDGE), along], 1)
    near = np.flatnonzero((body | fix) & (s < 39.0) & (z > mid) & (nrm[:, 2] > 0.05) & (np.abs(np.abs(x) - half) < 0.8) & (s > EDGE[0][0] - 0.2) & (wt < 1))
    for c in np.array_split(near, len(near) // 5000 + 1):
        gap = np.abs(np.stack([np.abs(x[c]), s[c]], 1)[:, None] - line[None])
        out[c] = ink(np.sqrt((gap ** 2).sum(2)).min(1), JOINT, px if np.ndim(px) == 0 else px[c])
    for name, (at_s, width) in FRAMES.items():
        dist = np.abs(s - at_s) / lean
        out = np.maximum(out, ink(dist, width, px) * (main | pod))  # never on a bay door: it opens in one piece
    top = body & ~back & ~door & ~fitting & (z > 9.2) | wing & (nrm[:, 2] > 0.05) & (above_wing(pos) > 0)
    for at_s in SPAR_FRAMES:
        out = np.maximum(out, ink(np.abs(s - at_s) / lean, JOINT, px) * top)
    for name, (d, runs) in LONG.items():
        lo = np.zeros(len(pos), bool)
        for a0, a1 in runs: lo |= (s >= a0 - .02) & (s <= a1 + .02)
        out = np.maximum(out, ink(np.abs(a - d) * RAD * r, JOINT, px) * (lo & main))
    # the sill beside the bay doors, carried on along the body as the keel's edges
    hinge = 180.35 - np.degrees(np.arcsin(np.minimum(0.78, 2.65 / w)))
    bays = ((s > 15.5) & (s < 36.62)) | ((s > 39.0) & (s < 60.12))
    front, back = 180.35 - math.degrees(math.asin(2.65 / m.body_profile(15.5)[0])), 138.7
    keel = np.where(s < 15.5, front, np.where(s > 60.12, back, hinge))
    side = body & ~door & ~fitting
    out = np.maximum(out, ink(np.abs(a - (hinge - 5.5)) * RAD * r, FINE, px) * (side & bays))
    out = np.maximum(out, ink(np.abs(a - keel) * RAD * r, JOINT, px) * (side & ~bays & (s > 10.83) & (s < 72.3)))
    # the tail's root joints: the same height off the body all round, so each closes on itself however the fin leans
    outward = (nrm[:, 0] * x + nrm[:, 2] * (z - mid)) / np.maximum(r, 1e-6)
    out = np.maximum(out, ink(np.abs(off - TAIL_ROOT) / np.sqrt(np.maximum(1 - outward ** 2, 0.02)), PROD, px) * tail)
    walk = side & (np.abs(np.abs(x) - 0.95) < 0.2) & (nrm[:, 2] > .8) & (s > 44.16) & (s < 64.3)
    return out, ink(np.abs(np.abs(x) - 0.95), 0.08, px) * walk


# From far away the skin is one grey. What stands out is what is really there: gaps, bare metal engine lips, exhausts and dirt.
TONES = {"base": (1.00, "everywhere else"), "control": (0.96, "surfaces that move"), "slide": (0.97, "sliding wing stages"), "walk": (0.95, "walkway on the back"),
         "metal": (1.13, "bare metal engine lips"), "rail": (0.80, "slide rails, bare metal"), "hot": (0.68, "engine and power unit exhausts")}


def dirt(pos, nrm, part):
    """How much of the paint's brightness dirt takes: streaks run back over the flaps and ailerons, heaviest behind the engines and from below."""
    x, t, _ = wing_place(pos)
    on = np.char.startswith(part, "flap") | np.char.startswith(part, "aileron")
    engines = np.exp(-((x[:, None] - np.array(PYLONS)) / 1.5) ** 2).max(1)
    rng = np.random.RandomState(5)
    comb = sum(a * np.interp(x, np.arange(0, 38, step), rng.rand(len(np.arange(0, 38, step)))) for a, step in ((0.5, 0.9), (0.3, 0.33), (0.2, 0.12)))
    run_out = np.clip((t - HINGE) / 0.05, 0, 1) * (1 - 0.55 * np.clip((t - HINGE) / (1 - HINGE), 0, 1))
    return on * run_out * np.clip((comb - 0.42) * 3.2, 0, 1) * (0.05 + 0.13 * engines) * np.where(nrm[:, 2] < 0, 1.5, 1.0)


def bare_parts(pos, at, sheet, part, px):
    """How much of each point is each bare part, soft over one pixel: (metal of the engine lips, exhausts, slide rails, bands at the wing's sliding joints)."""
    k = {n: SHEETS.index(n) for n in SHEETS}
    soft = lambda inside: np.clip(inside * px + 0.5, 0, 1)
    nac, pylon, body = sheet == k["nacelle"], np.char.startswith(part, "pylon"), np.isin(sheet, (k["body"], k["fairing"]))
    metal = soft(0.87 - at[:, 0]) * nac
    band = soft(wing_place(pos)[0] - MOUTH) * (np.char.startswith(part, "wing_root") | np.char.startswith(part, "wing_outer"))
    slant = m.CDIR.dot(m.SPAN_D)
    for i in (1, 2):  # the third stage carries the tip, and nothing slides in it
        off = ((at[:, 1] % layout.STAGE_BAND) - 0.3 - 0.25 * m.STG["chord"][i - 1]) / (1 - slant * slant)
        band = np.maximum(band, soft(at[:, 0] - slant * off - (m.STG["length"][i - 1] + 0.3 - 0.60)) * np.char.startswith(part, "wing_tele%d" % i))
    rail = (zones(pos, np.zeros_like(pos), sheet, at, part) == "rail") * (1 - band)
    return metal, np.max([soft(at[:, 0] - 7.02) * nac, soft(at[:, 0] - 6.92) * pylon, soft(pos[:, 1] - 72.3) * body], 0), rail.astype(np.float32), band.astype(np.float32)


def zones(pos, nrm, sheet, at, part):
    z = np.full(len(pos), "base", "<U8")
    k = {n: SHEETS.index(n) for n in SHEETS}
    has = lambda *p: np.any([np.char.startswith(part, q) for q in p], 0)
    z[has("flap", "aileron", "spoiler", "ruddervator")] = "control"
    stage = sheet == k["stage"]
    z[stage] = "slide"
    for i in (1, 2, 3):
        on = has("wing_tele%d" % i); c = m.STG["chord"][i - 1]
        end = m.STG["length"][i - 1] + 0.3; mouth = end - (0.60 if i < 3 else 0.06); slant = m.CDIR.dot(m.SPAN_D)
        off = ((at[:, 1] % layout.STAGE_BAND) - 0.3 - 0.25 * c) / (1 - slant * slant * at[:, 0] / mouth)  # between the rail's two lines, up to the mouth's
        z[on & (off > RAIL[0]) & (off < RAIL[1]) & (at[:, 0] < mouth + slant * off)] = "rail"
        if i == 3: z[on & (at[:, 0] > end)] = "base"
    nac = sheet == k["nacelle"]
    z[nac & (at[:, 0] - 0.4 < 0.47)] = "metal"
    z[nac & (at[:, 0] - 0.4 > 6.62)] = "hot"
    z[has("pylon") & (at[:, 0] - 0.3 > 6.62)] = "hot"
    body = np.isin(sheet, (k["body"], k["fairing"]))
    z[body & (pos[:, 1] > 72.3)] = "hot"
    z[body & (np.abs(pos[:, 0]) < 0.95) & (nrm[:, 2] > .8) & (pos[:, 1] > 44.16) & (pos[:, 1] < 64.3)] = "walk"
    return z
