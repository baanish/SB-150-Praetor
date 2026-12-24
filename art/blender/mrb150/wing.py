"""The wing: the fixed panel with its coves, flaps, ailerons and spoilers, their track fairings, the telescoping stages in
their sleeves, and the Centurion's raked tip at this wing's proportions."""
import math
from functools import partial
from types import SimpleNamespace

import numpy as np
from mathutils import Matrix, Vector

from m4 import surface as sf
from m4 import wing as donor

from . import kit
from .kit import patched, smooth

SHARED = (0.0, 0.003, 0.012, 0.028, 0.055, 0.095, 0.15, 0.22, 0.30, 0.39, 0.48, 0.57, 0.65)
STAGE_SHARED = (0.0, 0.004, 0.016, 0.04, 0.08, 0.14, 0.22, 0.34, 0.48, 0.62)
AFT = Vector((0, 1, 0))
GAP = 0.02  # a surface's ends to the wing
SWING = {"flap_1": (4, 38), "flap_2": (4, 38), "aileron": (24, 24)}  # degrees toward up and down the coves leave room for
SLEEVE, WALL = 0.7, 0.012  # a sleeve's depth, and its clearance round the stage inside
TRACK_SIZE = {"flap_1": 1.45, "flap_2": 1.2, "aileron": 0.8}
TRACKS = {"flap_1": (6.4, 8.6, 13.6), "flap_2": (18.4, 20.6, 24.4), "aileron": (27.6, 30.4)}


def fixed_panel(m, side):
    frame = lambda x: (m.le_at(side, x), m.chord(x), m.interp(m.WG["thick"], x), m.CDIR, m.TDIR, m.WG["camber"])
    return kit.Panel(frame, SHARED)


def lower_z(m, panel, x, y):
    """The fixed wing's lower skin at semi-span x, station y."""
    le, c = m.le_at(1, x), m.chord(x)
    t = min(1.0, max(0.0, (y - le.y) / (c * m.CDIR.y)))
    for _ in range(3):
        t += (y - panel.point(x, t, False).y) / (c * m.CDIR.y)
        t = min(1.0, max(0.0, t))
    return panel.point(x, t, False).z


def stage_panel(m, side, k, grow=0.0):
    """Stage k's section along its slide, from its inner end."""
    a, _, d = m.stage_geom(side, k, 0.0)
    c, t = m.STG["chord"][k - 1] + 2 * grow, m.STG["thick"][k - 1] + 2 * grow
    frame = lambda xi: (a + d * xi - m.CDIR * (0.25 * c), c, t / c, m.CDIR, m.TDIR, m.WG["camber"])
    return kit.Panel(frame, SHARED if grow < 0 else STAGE_SHARED)


def sleeve(m, side, k, out, shared):
    """Rings from a mouth at the point out on the slide back over stage k: the wall round the stage inside."""
    c, t = m.STG["chord"][k - 1] + 2 * WALL, m.STG["thick"][k - 1] + 2 * WALL
    d = Vector((side * m.SPAN_D.x, m.SPAN_D.y, m.SPAN_D.z))
    panel = kit.Panel(lambda u: (out - d * u - m.CDIR * (0.25 * c), c, t / c, m.CDIR, m.TDIR, m.WG["camber"]), shared)
    return [panel.ring(u) for u in (0.0, 0.03, SLEEVE)]


def build_fixed(m, side, sheet, fairing):
    s = "L" if side > 0 else "R"
    S, end = m.SPEC["surfaces"], m.X_FIXED_END
    panel = fixed_panel(m, side)
    part = kit.shell(f"wing_{s}")
    cuts = [(S[n][0] - GAP, S[n][1] + GAP, S[n][2], SWING[n]) for n in SWING]
    # any further in than 1.2 m, the wing is thicker than the body over it and would come out through the crown
    xs = [1.2, 2.0, 3.4, 4.4, 7.0, 9.0, 11.0, 13.0, 14.8, 16.5, 18.8, 20.8, 22.8, 27.5, 29.5, 31.5, 33.5, 35.95, end - 0.03]
    mouth = m.qc(side, end)
    rim = kit.Panel(lambda x: tuple(v if i else v + m.CDIR * 0.002 for i, v in enumerate(panel.frame(end))), SHARED)
    ring = kit.inset_ring(rim.ring(end), m.CDIR, m.TDIR, 0.004)
    tracks = [track(panel, side, x, S[n], TRACK_SIZE[n]) for n in SWING for x in TRACKS[n]]
    slots = [(t.x - t.half - 0.03, t.x + t.half + 0.03, t.radius) for t in tracks]
    kit.wing_shell(part, panel, xs, cuts, tail=[ring] + sleeve(m, side, 1, mouth, SHARED), end=False, tracks=slots)

    def radius(j):
        t = abs(j - panel.half + 1) / (panel.half - 1)  # 0 at the leading edge, 1 at the trailing edge
        r = 0.34 + 0.36 * math.sin(math.pi * min(1.0, t / 0.8)) if t < 0.8 else 0.34 - 0.9 * (t - 0.8)
        return r, r * 1.25
    kit.root_fillet(part, lambda j, d: panel.at(j, d), panel.fine(rest=3), fairing.distance, (0.6, 4.85), radius, arc=7, onto=kit.skin_tree([m.OBJ["wing_fairing"]]), halved=True)
    surfaces = {}
    for name in SWING:
        x0, x1, h = S[name]
        moving = kit.shell(f"{name}_{s}")
        n = max(2, round((x1 - x0) / 3))
        kit.hinged_panel(moving, panel, x0, x1, h, rings=n, swing=SWING[name])
        for t in tracks:
            if t.x in TRACKS[name]:
                canoe(part, moving, t)
        surfaces[name] = moving
    for name, xs_ in (("flap_1", (7.5, 11.5, 15.2)), ("flap_2", (19.5, 22.9)), ("aileron", (26.4, 29.0, 31.6, 34.2, 35.3))):
        for x in xs_:
            kit.discharger(surfaces[name], panel.point(x, 0.995, True), m.CDIR, m.TDIR)
    lights(m, part, panel, side)
    # the fuel jettison pipe runs out between the flaps and the aileron
    q = panel.point(25.25, 0.99, False)
    sf.tube(part, [q - m.CDIR * 0.9 + m.TDIR * 0.04, q - m.TDIR * 0.05, q + m.CDIR * 0.42 - m.TDIR * 0.09], 0.055, 10, "metal")
    objs = [kit.finish(m, part, sheet, lambda c: ("wing_root_" if abs(c.x) < 16.5 else "wing_outer_") + s, sharp=50)]
    for i, (name, moving) in enumerate(surfaces.items()):
        x0, x1, h = S[name]
        a, b = (m.le_at(side, x) + m.CDIR * (h * m.chord(x)) for x in (x0, x1))
        objs.append(kit.finish(m, moving, sheet, ("flap_%s1", "flap_%s2", "aileron_%s")[i] % s, sharp=50, hinge_a=a, hinge_b=b))
    return objs + [spoiler(m, side, sheet, panel)]


def spoiler(m, side, sheet, panel):
    s = "L" if side > 0 else "R"
    x0, x1, f0, f1 = m.SPEC["surfaces"]["spoiler"]
    part = kit.shell(f"spoiler_{s}")
    cuts = np.linspace(x0, x1, 4)
    for a, b in zip(cuts, cuts[1:]):  # three panels on one shaft
        rows, cols = np.linspace(a + 0.03, b - 0.03, 4), (f0 + 0.002, f0 + 0.01, 0.62, 0.67, f1 - 0.03, f1 - 0.022)
        kit.patch(part, lambda x, t: panel.point(x, t, True), lambda x, t: panel.normal(x, t, True), rows, cols,
                  lambda r, c: 0.004 if c in (0, 5) else 0.014, -0.03, "skin")
        for x in (a + 0.5, b - 0.5):
            q = panel.point(x, f0, True)
            kit.barrel(part, q + m.TDIR * 0.004, (panel.point(x + 0.1, f0, True) - q) * side, 0.028, 0.34)
    a, b = (m.le_at(side, x) + m.CDIR * (f0 * m.chord(x)) for x in (x0, x1))
    return kit.finish(m, part, sheet, f"spoiler_{s}", sharp=30, hinge_a=a, hinge_b=b)


def lights(m, part, panel, side):
    """Landing lights behind glass in the leading edge, an ice detector and stall strips."""
    around = lambda u: (u * u, u < 0)  # through the nose from the upper side to the lower
    for x0, x1 in ((6.55, 7.35), (13.1, 13.7)):
        point = lambda x, u: panel.point(x, *around(u))

        def normal(x, u):
            n = panel.normal(x, *around(u if abs(u) > 0.03 else math.copysign(0.03, u or 1)))
            return n if abs(u) > 0.06 else (n - m.CDIR).normalized()
        us = np.linspace(-0.13, 0.17, 10)
        kit.patch(part, point, normal, np.linspace(x0, x1, 3), us, 0.004, -0.03, "glass", "metal")
        for a, b in ((x0 - 0.05, x0 + 0.01), (x1 - 0.01, x1 + 0.05)):
            kit.patch(part, point, normal, (a, b), np.linspace(-0.15, 0.19, 10), 0.012, -0.03, "metal")
    q = panel.point(4.75, 0.03, False)
    sf.blade(part, q, -m.TDIR, -AFT, 0.14, 0.08, 0.05, 0.03, 0.2, "metal")
    for x in np.arange(18.0, 24.5, 0.9):  # vortex generators ahead of the outer flaps' shoulder
        q, n = panel.point(x, 0.20, True), panel.normal(x, 0.20, True)
        toe = Matrix.Rotation(math.radians(18 * side), 3, n) @ -AFT
        sf.blade(part, q, n, toe, 0.055, 0.13, 0.06, 0.05, 0.05, "skin", bury=0.02, npts=4)


# ---------- flap tracks ----------
def track(panel, side, x, surface, k):
    """A track fairing under the wing: its section by distance from the hinge, and the cylinder about the hinge line its
    halves meet on, so the aft half turns with the surface and never enters the fixed half."""
    x0, x1, h = surface
    _, c, cd, td, _, _ = panel.hinge(x, h)
    H = panel.hinge(x0, h)[0]
    axis, te, across = (panel.hinge(x1, h)[0] - H).normalized(), (1 - h) * c, Vector((side, 0, 0))
    nose, tail = -2.15 * k, te + 0.62 * k

    def section(off):
        q = (off - nose) / (tail - nose)
        grow = math.sqrt(max(0.0, 1 - (1 - min(1.0, q / 0.42)) ** 2.2)) * (1 - max(0.0, (q - 0.45) / 0.55) ** 1.9)
        half, deep = 0.175 * k * max(grow, 0.02), 0.40 * k * max(grow, 0.02)
        t = h + off / c
        base = panel.point(x, min(t, 1.0), False) + cd * (max(0.0, t - 1.0) * c)
        lift = td * (0.04 if t < 0.97 else 0.02)
        pts = [base + across * half + lift, base + across * half]
        for i in range(1, 12):
            a = math.pi * i / 12
            e = lambda v: math.copysign(abs(v) ** 0.82, v)
            pts.append(base + across * (half * e(math.cos(a))) - td * (deep * e(math.sin(a))))
        return pts + [base - across * half, base - across * half + lift]

    mid = section(-0.12 * k)
    a = 1 - cd.dot(axis) ** 2
    solve = []
    for q in mid:
        d = q - H
        solve.append((2 * (d.dot(cd) - d.dot(axis) * cd.dot(axis)), d.length_squared - d.dot(axis) ** 2))
    R2 = max(c0 - b * b / (4 * a) for b, c0 in solve) * 1.10
    slide = [(-b - math.sqrt(max(0.0, b * b - 4 * a * (c0 - R2)))) / (2 * a) for b, c0 in solve]
    return SimpleNamespace(x=x, k=k, half=0.175 * k, radius=math.sqrt(R2), section=section, mid=mid, slide=slide, nose=nose, te=te, cd=cd)


def canoe(fixed, moving, t):
    k, nose, te, cd, section, mid, slide = t.k, t.nose, t.te, t.cd, t.section, t.mid, t.slide
    fore = [section(nose + (-0.75 * k - nose) * f) for f in (0.0, 0.03, 0.1, 0.22, 0.4, 0.62, 0.85)]
    kit.loft(fixed, fore + [[q + cd * (u - 0.02) for q, u in zip(mid, slide)]], cap="dark")
    aft = [section(o) for o in [0.2 * te, 0.5 * te, 0.8 * te] + [te + 0.62 * k * f for f in (0.1, 0.4, 0.7, 0.9, 0.985)]]
    kit.loft(moving, [[q + cd * (u + 0.02) for q, u in zip(mid, slide)]] + aft, cap="skin")


# ---------- stages ----------
def build_stage(m, side, k, sheet):
    s = "L" if side > 0 else "R"
    a, b, d = m.stage_geom(side, k, 0.0)
    part = kit.shell(f"wing_tele{k}_{s}")
    panel, length = stage_panel(m, side, k), m.STG["length"][k - 1]
    xs = list(np.linspace(0.0, length - (0.02 if k < 3 else 0.0), 7))
    if k < 3:
        rim = kit.inset_ring(panel.ring(length), m.CDIR, m.TDIR, 0.006)
        kit.wing_shell(part, panel, xs, (), tail=[rim] + sleeve(m, side, k + 1, b, STAGE_SHARED), end=False)
    else:
        kit.wing_shell(part, panel, xs, ())
        tip(m, part, side, d)
    # rollers' tracks end in stops at the root
    for t in (0.18, 0.60):
        for upper in (True, False):
            q, n = panel.point(0.5, t, upper), panel.normal(0.5, t, upper)
            sf.box(part, q, (d, n.cross(d).normalized(), n), (0.5, 0.12, 0.02), "metal")
    sheet.at = k
    return kit.finish(m, part, sheet, part.name, sharp=50, travel=d * (m.STG["travel"] * k), slide=d * m.STG["travel"], inner=a, outer=b)


TIP_REACH = tuple(np.linspace(0, 0.2, 8)) + tuple(np.linspace(0.25, 0.55, 7)) + tuple(np.sin(np.linspace(math.asin(0.6), math.pi / 2, 16)[:-1]))
TIP_EASE = 0.22  # the rake comes in over this share of the tip's reach, so its leading edge leaves the wing's on one curve


def tip_table(spec, side):
    """The donor's tip rows (m4 wing.tip_table) at close stations, its leading edge turned into the rake along a curve."""
    base = spec.qc_at(side, spec.XI_ROOT_TIP - spec.TELE[1][3] + spec.TIP_NECK)
    chord0, thick0 = spec.interp(spec.CHORD, spec.X_ROOT_TIP), spec.interp(spec.THICK, spec.X_ROOT_TIP)
    w = spec.span_axis(side, spec.TIP_UPSWEEP)
    reach = (spec.RETRACTED_SEMISPAN - 0.02 - abs(base.x)) / abs(w.x)
    f0, back = spec.TIP_ROUND
    rows = []
    for f in TIP_REACH + (1.0,):
        turned = f * f / (2 * TIP_EASE) if f < TIP_EASE else f - TIP_EASE / 2
        raked = turned / (1 - TIP_EASE / 2)
        te = base + w * (f * reach) + spec.CDIR * (0.75 * chord0)
        chord = chord0 - raked * reach * abs(w.x) * math.tan(spec.TIP_RAKE) - 0.35 * f ** 3 * chord0
        le, thick = te - spec.CDIR * chord, thick0 * (1 - 0.55 * f)
        if f > f0:
            e = math.sqrt(max(0.0, 1 - ((f - f0) / (1 - f0)) ** 2))
            le, chord, thick = le + spec.CDIR * ((1 - e) * back * chord), chord * e, thick * e
        rows.append((abs(te.x), le, chord, thick))
    return rows[:-1], rows[-1][1]


def fine_lens(part, surf, corners, nu, nv, outer, inner, slot, *rest, patch=sf.surface_patch, **kw):
    """The donor's leading edge light cut finer, so the line its dome leaves the skin along is a clean oval."""
    if slot not in ("light_red", "light_green"):
        return patch(part, surf, corners, nu, nv, outer, inner, slot, *rest, **kw)
    return patch(part, surf, corners, 32, 26, lambda i, j: outer(i * nu / 32, j * nv / 26), inner, slot, *rest, **kw)


def tip(m, part, side, d):
    """The Centurion's tip on the last stage: a cuff that closes the retracted wing's end, then its rake and upsweep."""
    c, t, end = m.STG["chord"][-1], m.STG["thick"][-1], m.X_FIXED_END
    spec = SimpleNamespace(**vars(m.CENT_SPEC))
    spec.X_ROOT_TIP, spec.XI_ROOT_TIP = end, end * m.XI_PER_X
    spec.CHORD, spec.THICK = m.WG["chord"], [(x, m.thick(x)) for x, _ in m.WG["thick"]]
    spec.TELE = (None, (part.name, c, m.STG["length"][-1], 0.06))
    spec.TELE_THICK_RATIO = math.sqrt(t / m.thick(end))
    spec.TIP_NECK, spec.RETRACTED_SEMISPAN = 0.074, end + m.TIP_SPAN
    spec.qc_at = lambda side, xi: m.qc(side, end) + d * (xi - spec.XI_ROOT_TIP)
    spec.wing_le = lambda side, x: (m.le_at(side, x), m.chord(x), m.thick(x))
    spec.airfoil = partial(m.CENT_SPEC.airfoil, te=0.004)
    spec.airfoil_point = partial(m.CENT_SPEC.airfoil_point, te=0.004)
    with patched(donor, tip_table=tip_table, TIP_N=28, BEVEL=(0.003, donor.BEVEL[1]), NAV_LENS_RISE=0.012), patched(sf, surface_patch=fine_lens):
        donor.build_tip(spec, part, side, ("skin", "skin", None, "metal", "light_red", "light_white", "light_formation"))


def build(m, sheets, fairing):
    for side in (1, -1):
        build_fixed(m, side, sheets["wing"], fairing)
        for k in (1, 2, 3):
            build_stage(m, side, k, sheets["stage"])
