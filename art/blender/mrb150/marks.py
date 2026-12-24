"""Where the MRB-150's writing and roundels go. Each mark is a flat frame on one skin: writing is painted into the liveries,
roundels are left out of them and listed for the game's build, which prints its own."""
import json
import math
from pathlib import Path

from mathutils import Vector

from .body import Hull

TAIL_CODE, SERIAL = "SB", "1501"
NAME, NAME_AT = "SB-150", (5.3, 88.0)  # the Centurion's station and angle for its own
NOSE_AFT = Vector((0, -1, 0)), Vector((0, 0, 1))  # what reads as up on a level and on a steep skin


def place(m, names, near, out, width, height, up=None, **more):
    """The frame where a line from near back along out meets the first of the named parts. up: which way its top points."""
    best = None
    for name in names:
        o = m.OBJ[name]
        inv = o.matrix_world.inverted()
        hit, loc, n, _ = o.ray_cast(inv @ (near + out * 3.0), inv.to_3x3() @ -out, distance=6.0)
        if hit:
            p = o.matrix_world @ loc
            d = (near + out * 3.0 - p).length
            if best is None or d < best[0]:
                best = (d, name, p, (o.matrix_world.to_3x3() @ n).normalized())
    if best is None:
        raise ValueError(f"No skin of {names} at {tuple(round(c, 2) for c in near)}")
    _, name, p, n = best
    n = n if n.dot(out) > 0 else -n  # the nose carries a copy of its skin facing in
    up = up or NOSE_AFT[0 if abs(n.z) >= 0.5 else 1]
    up = (up - n * up.dot(n)).normalized()
    return dict(part=name, centre=list(p), normal=list(n), up=list(up), width=width, height=height, **more)


def gather(m):
    hull, out = Hull(m), []
    F = m.SPEC["fin"]
    for side, s in ((1, "L"), (-1, "R")):
        wing = lambda x, t: m.le_at(side, x) + m.CDIR * (t * m.chord(x))

        def fin(d, t):
            cd = m.fin_cdir(side, d)
            return m.fin_le(side, d) + cd * (t * m.fin_chord(d) / cd.y), cd.cross(m.fin_out(side)).normalized() * -side
        for x, face, t, size in ((12.5, 1, 0.36, 0.40), (27.0, -1, 0.36, 0.34)):
            w = size * m.chord(x)
            out.append(place(m, [f"wing_{s}"], wing(x, t), Vector((0, 0, face)), w, w, kind="roundel"))
        q, n = fin(0.33 * F["span"], 0.36)
        for face in (1, -1):
            w = 0.32 * m.fin_chord(0.33 * F["span"])
            out.append(place(m, [f"fin_{s}"], q, n * face, w, w, kind="roundel"))
        for text, d, size in ((TAIL_CODE, 7.95, 1.15), (SERIAL, 6.85, 0.5)):  # along the aircraft on both faces, tops toward the tip
            for face in (1, -1):
                out.append(place(m, [f"fin_{s}"], fin(d, 0.43)[0], n * face, size * 0.75 * len(text), size, up=m.fin_out(side), kind="text", text=text, ink="marking"))
        p = hull.point(54.6, side * 76)
        out.append(place(m, ["fuselage"], p, hull.normal(54.6, side * 76), 0.75 * 0.75 * len(SERIAL), 0.75, kind="text", text=SERIAL, ink="marking"))
        for x in (6.4, 9.6, 12.8):
            out.append(place(m, [f"flap_1_{s}"], wing(x, 0.80), Vector((0, 0, 1)), 0.19 * 0.75 * 7, 0.19, kind="text", text="NO STEP", ink="stencil"))
        for deg, st, text in ((112, 33.9, "NO STEP"), (103, 20.6, "CABIN AIR")):
            out.append(place(m, ["fuselage"], hull.point(st, side * deg), hull.normal(st, side * deg), 0.19 * 0.75 * len(text), 0.19, kind="text", text=text, ink="stencil"))
        s = NAME_AT[0] * m.K_NOSE  # the aircraft's name, in place of the one on the Centurion's nose
        w, crown, belly, _ = m.body_profile(s)
        z = (crown + belly) / 2 + (crown - belly) / 2 * math.cos(math.radians(NAME_AT[1])) ** 0.9
        out.append(place(m, ["nose_cockpit"], Vector((side * w, s, z)), Vector((side, 0, 0)), 0.2 * 0.75 * len(NAME) * m.K_NOSE, 0.2 * m.K_NOSE,
                         kind="text", text=NAME, ink="stencil", over=[0.62 * m.K_NOSE, 0.14 * m.K_NOSE]))
    return out


def frame(mark):
    n, up = Vector(mark["normal"]), Vector(mark["up"])
    return Vector(mark["centre"]), up.cross(n), up, n


def apart(marks):
    """Whether a face on the right carries part of a mark, so must not wear the left side's texels."""
    boxes = [(mark["part"], *frame(mark), mark["width"] / 2 + 0.08, mark["height"] / 2 + 0.08) for mark in marks if mark["centre"][0] < 0]

    def test(f):
        for part, c, right, up, n, half, tall in boxes:
            if f.obj == part and f.n.dot(n) > 0.3:
                u, v = [(q - c).dot(right) for q in f.co], [(q - c).dot(up) for q in f.co]
                if min(u) < half and max(u) > -half and min(v) < tall and max(v) > -tall and abs((f.c - c).dot(n)) < 0.8:
                    return True
        return False
    return test


def write_roundels(m, marks, path):
    """The roundels in the game build's frame, by the exported part each is on."""
    origin = Vector((0, m.L / 2, m.ZC))
    unity = lambda p: [round(v, 5) for v in (-p[0], p[2], -p[1])]
    out = []
    for mark in marks:
        if mark["kind"] == "roundel":
            o, c = m.OBJ[mark["part"]], Vector(mark["centre"])
            out.append(dict(part=m.TARGETS[mark["part"]](c) if mark["part"] in m.TARGETS else o["part"],
                            centre=unity(c - origin), normal=unity(Vector(mark["normal"])), width=round(mark["width"], 5)))
    Path(path).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
