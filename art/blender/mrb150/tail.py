"""The braced V tail: each fin with its rudder, the stabiliser with its elevator, and the fillets where they leave the body
and where the stabiliser meets the fin."""
import math

import numpy as np
from mathutils import Vector

from . import kit
from .body import Hull

SHARED = (0.0, 0.004, 0.016, 0.04, 0.08, 0.14, 0.22, 0.32, 0.43, 0.53, 0.61)
UP = Vector((0, 0, 1))
SWING = (30, 30)
ROUND = 1.2  # metres of the fin's tip that round off


def fin_panel(m, side):
    F, out = m.SPEC["fin"], m.fin_out(side)

    def frame(d):
        cd = m.fin_cdir(side, d)
        c, k = m.fin_chord(d) / cd.y, m.end_round(d, F["span"], ROUND)
        return m.fin_le(side, d) + cd * (c * 0.75 * (1 - k)), c * k, F["thick"], cd, cd.cross(out).normalized() * -side, 0.0
    return kit.Panel(frame, SHARED)


def stab_panel(m, side):
    S, span = m.SPEC["stab"], Vector((side, 0, 0))

    def frame(x):
        cd = m.stab_cdir(side, x)
        return m.stab_le(side, x), m.stab_chord(x) / cd.y, S["thick"], cd, cd.cross(span).normalized() * -side, 0.0
    return kit.Panel(frame, SHARED)


def fin_distance(m, side):
    panel, out, foot = fin_panel(m, side), m.fin_out(side), m.fin_le(side, 0)

    def f(p):
        le, c, tc, cd, td, _ = panel.frame((p - foot).dot(out))
        q = p - le
        u, w = q.dot(cd) / c, abs(q.dot(td))
        t = min(1.0, max(0.0, u))
        half = (panel.point((p - foot).dot(out), t, True) - (le + cd * (t * c))).dot(td)
        return math.hypot(max(0.0, -u, u - 1) * c, max(0.0, w - half)) if (u < 0 or u > 1 or w > half) else w - half
    return f


def build(m, sheet):
    hull, skin = Hull(m), kit.skin_tree([m.OBJ["fuselage"]])
    F, S = m.SPEC["fin"], m.SPEC["stab"]
    span, half, xj = F["span"], F["span"] / 2, m.tail_joint(1).x
    along = lambda panel, j: abs(j - panel.half + 1) / (panel.half - 1)
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        out = m.fin_out(side)
        fin, stab = fin_panel(m, side), stab_panel(m, side)
        r0, r1 = half + 0.4, span - 1.25
        e0, e1 = 2.2, xj - 0.6
        part = kit.shell(f"fin_{s}")
        ds = list(np.linspace(0, r0 - 0.4, 6)) + [half + 2.0, half + 3.4]
        ds += [span - ROUND * (1 - math.sin(math.atan(math.tan(a) / 2))) for a in np.linspace(0, 1.505, 17)]  # the tight front corner takes most rings
        kit.wing_shell(part, fin, ds, ((r0 - 0.02, r1 + 0.02, F["hinge"], SWING),))
        kit.root_fillet(part, lambda j, d: fin.at(j, d), fin.fine(9, rest=3), hull.distance, (0.0, 3.4),
                        lambda j: (0.30 + 0.32 * math.sin(math.pi * min(1, along(fin, j) + 0.1)),) * 2, arc=6, onto=skin)
        for d, u in ((2.4, 0.06), (half + 1.2, 0.05)):  # formation strips
            for upper in (True, False):
                kit.patch(part, lambda v, t: fin.point(v, t + 0.03 * (v - d), upper), lambda v, t: fin.normal(v, t, upper),
                          np.linspace(d, d + 1.3, 4), (0.20, 0.206, 0.212), 0.012, -0.02, "light_formation", "metal")
        for d in np.linspace(span - 1.1, span - 0.3, 4):
            kit.discharger(part, fin.point(d, 0.995, True), fin.frame(d)[3], fin.frame(d)[4])
        le, c, _, cd, td, _ = fin.frame(span - 0.35)
        kit.lens(part, le + cd * (c * 0.995), (cd + out * 0.3).normalized(), 0.05, "light_white", height=0.7)
        kit.lens(part, fin.point(span - 0.25, 0.4, True), (out + td * 0.4).normalized(), 0.07, "light_red")
        sheet.at = "fin"
        kit.finish(m, part, sheet, f"vtail_tip_{s}", sharp=50)

        rudder = kit.shell(f"rudder_{s}")
        kit.hinged_panel(rudder, fin, r0, r1, F["hinge"], rings=3)
        for d in (half + 1.2, half + 2.6, half + 4.0):
            kit.discharger(rudder, fin.point(d, 0.995, True), fin.frame(d)[3], fin.frame(d)[4])
        a, b = (fin.frame(d)[0] + fin.frame(d)[3] * (F["hinge"] * fin.frame(d)[1]) for d in (r0, r1))
        kit.finish(m, rudder, sheet, f"ruddervator_{s}2", sharp=50, hinge_a=a, hinge_b=b)

        part = kit.shell(f"stab_{s}")
        kit.wing_shell(part, stab, [0.0, 1.4, 2.9, 3.8, 4.8, 5.8, xj - 0.2, xj], ((e0 - 0.02, e1 + 0.02, S["hinge"], SWING),))
        fade = lambda t: 1 - kit.smooth(0.52, 0.68, t)
        kit.root_fillet(part, lambda j, d: stab.at(j, d), stab.fine(9, rest=3), hull.distance, (0.2, 4.4),
                        lambda j: (0.03 + (0.22 + 0.34 * math.sin(math.pi * min(1, along(stab, j) + 0.12))) * fade(along(stab, j)),) * 2, arc=6, onto=skin)
        kit.root_fillet(part, lambda j, d: stab.at(j, xj - d), stab.fine(), fin_distance(m, side), (0.0, 1.5),
                        lambda j: (0.03 + 0.24 * math.sin(math.pi * along(stab, j)) * fade(along(stab, j)),) * 2, arc=5, sink=0.02)
        sheet.at = "stab"
        kit.finish(m, part, sheet, f"vtail_{s}", sharp=50)
        elevator = kit.shell(f"elevator_{s}")
        kit.hinged_panel(elevator, stab, e0, e1, S["hinge"], rings=2)
        for x in (3.4, 4.8, 6.2):
            kit.discharger(elevator, stab.point(x, 0.995, True), stab.frame(x)[3], UP)
        a, b = (stab.frame(x)[0] + stab.frame(x)[3] * (S["hinge"] * stab.frame(x)[1]) for x in (e0, e1))
        kit.finish(m, elevator, sheet, f"ruddervator_{s}1", sharp=50, hinge_a=a, hinge_b=b)
