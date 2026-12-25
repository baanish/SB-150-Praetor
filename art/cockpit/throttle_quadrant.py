"""The Praetor's throttle quadrant: a curved housing over the Centurion's two-lever one, with a lever for each engine.

Axes are the prefab's, in metres (x right, y up, z forward), about the axis every lever turns on. The levers stand as the
engines do and are numbered 1 to 6 from the left; ENGINES is the prefab's engine behind each. Writes
art/export/throttles.json, painted from the Centurion's trim sheet; the captions sit on the band tools/letter_cockpit.py
letters. Fails if a lever in its travel leaves its slot or comes near what stands round it.

  python art/cockpit/throttle_quadrant.py
"""
import json
from pathlib import Path

import numpy as np

EXPORT = Path(__file__).resolve().parents[2] / "art/export/throttles.json"
ENGINES = (5, 3, 1, 2, 4, 6)
LEVERS_X = [-0.095, -0.059, -0.023, 0.023, 0.059, 0.095]  # each wing's three together
TRAVEL = 36.0  # degrees from idle to full, half each side of upright

# The Centurion's quadrant is 0.238 m wide, 0.305 m long and 0.0425 m tall, its base BASE_Y under the axis.
AXIS_FROM_CENTURION = (0.0, 0.0254, -0.0125)  # from midway between the Centurion's two throttle pivots
RADIUS, HALF_WIDTH, HALF_LENGTH = 0.300, 0.122, 0.1545
BASE_Y = 4.380 - 4.1674
END = np.degrees(np.arcsin(HALF_LENGTH / RADIUS))
CHAMFER = 0.002
SLOT_HALF, SLOT_DEPTH, SLOT_END = 0.004, 0.014, 20.0
ARM_THICK, ARM_FOOT = 0.005, RADIUS - 0.012
BOLT_R, BOLT_PROUD = 0.0045, 0.001
GRIP_R, GRIP_WIDTH, FLANGE_R, WAIST_R = RADIUS + 0.050, 0.030, 0.0165, 0.0115
GATES_X = 0.135  # the wing and flap levers' gates start here, their knobs at 0.156

# The Centurion's trim sheet, 2048 px square: a bare card of its hammered paint at 1,050 px/m, strips and plain cells.
SHEET = 2048
CARD, CARD_PXM = (20, 1056, 345, 1470), 1050
CELLS = {"plated": (1264, 992, 1296, 1024), "grey": (1104, 960, 1168, 1024), "black": (640, 960, 1024, 1024),
         "steel": (1232, 992, 1264, 1024), "white": (1296, 960, 1328, 992), "rim": (1232, 960, 1264, 992), "screw": (0, 960, 64, 1024)}
STRIPS = {"side": (424, 448), "edge": (400, 424), "dark": (288, 352)}
# The captions on the lettering sheet: the engines' numbers, then IDLE and MAX. tools/letter_cockpit.py draws them here.
CAPTION_PXM = 3500
CAPTIONS_X = 0.1095  # IDLE and MAX, outside the outer slots
NUMBERS, IDLE, MAX = (668, 1998, 1494, 2042), (1510, 2006, 1570, 2034), (1586, 2006, 1646, 2034)


class Mesh:
    def __init__(self):
        self.vertices, self.normals, self.uvs, self.trim, self.ink = [], [], [], [], []

    def face(self, points, uvs, normals, ink=False):
        """A convex polygon facing its normals, one for all its corners or one each."""
        points, normals = np.asarray(points, float), np.asarray(normals, float)
        normals = np.broadcast_to(normals, points.shape)
        first = len(self.vertices)
        self.vertices += points.tolist()
        self.normals += (normals / np.linalg.norm(normals, axis=1)[:, None]).tolist()
        self.uvs += [(u / SHEET, 1 - v / SHEET) for u, v in uvs]
        turn = np.cross(points[1] - points[0], points[2] - points[0]) @ normals.mean(0)
        for k in range(1, len(points) - 1):  # Unity draws a clockwise face, whose cross product points along its normal
            (self.ink if ink else self.trim).extend((first, first + k, first + k + 1) if turn > 0 else (first, first + k + 1, first + k))

    def plain(self, points, normals, cell):
        x0, y0, x1, y1 = CELLS[cell]
        self.face(points, [((x0 + x1) / 2, (y0 + y1) / 2)] * len(points), normals)

    def strip(self, points, normals, strip, along, across):
        """Along the strip in metres at 900 px/m, across it from 0 to 1."""
        top, bottom = STRIPS[strip]
        self.face(points, [(200 + a * 900, top + 2 + c * (bottom - top - 4)) for a, c in zip(along, across)], normals)

    def record(self):
        return {"vertices": np.round(self.vertices, 5).ravel().tolist(), "normals": np.round(self.normals, 4).ravel().tolist(),
                "uvs": np.round(self.uvs, 6).ravel().tolist(), "trim": self.trim, "ink": self.ink}


def on_arc(x, angle, radius=RADIUS):
    a = np.radians(angle)
    return x, radius * np.cos(a), radius * np.sin(a)


def outward(angle):
    return on_arc(0.0, angle, 1.0)


def arc_quads(mesh, x0, x1, angles, radius, draw):
    """Quads between two x over the angles, aft to forward, through draw(points, normals)."""
    for a, b in zip(angles[:-1], angles[1:]):
        draw([on_arc(x0, a, radius), on_arc(x0, b, radius), on_arc(x1, b, radius), on_arc(x1, a, radius)],
             [outward(a), outward(b), outward(b), outward(a)])


def housing():
    mesh = Mesh()
    whole = np.unique(np.round(np.r_[np.linspace(-END, END, 25), -SLOT_END, SLOT_END], 6))
    top = HALF_WIDTH - CHAMFER

    def card(points, normals):
        uvs = [(CARD[0] + 20 + (x + HALF_WIDTH) * CARD_PXM, CARD[1] + 10 + (np.radians(END) - np.arctan2(z, y)) * RADIUS * CARD_PXM)
               for x, y, z in points]
        mesh.face(points, uvs, normals)

    edges = [-top] + [x + s for x in LEVERS_X for s in (-SLOT_HALF, SLOT_HALF)] + [top]
    for k in range(0, len(edges), 2):
        arc_quads(mesh, edges[k], edges[k + 1], whole, RADIUS, card)
    inside = whole[np.abs(whole) <= SLOT_END + 1e-6]
    floor = RADIUS - SLOT_DEPTH
    for x in LEVERS_X:
        left, right = x - SLOT_HALF, x + SLOT_HALF
        for angles in (whole[whole <= -SLOT_END + 1e-6], whole[whole >= SLOT_END - 1e-6]):
            arc_quads(mesh, left, right, angles, RADIUS, card)
        arc_quads(mesh, left, right, inside, floor, lambda p, n: mesh.plain(p, n, "black"))
        for a, b in zip(inside[:-1], inside[1:]):
            for wall, normal in ((left, (1, 0, 0)), (right, (-1, 0, 0))):
                mesh.plain([on_arc(wall, a), on_arc(wall, b), on_arc(wall, b, floor), on_arc(wall, a, floor)], normal, "black")
        for end, sign in ((-SLOT_END, 1), (SLOT_END, -1)):
            mesh.plain([on_arc(left, end), on_arc(right, end), on_arc(right, end, floor), on_arc(left, end, floor)],
                       sign * np.array((0, -np.sin(np.radians(end)), np.cos(np.radians(end)))), "black")
        # A bright line round the slot, as the Centurion's slots have.
        raised, line = RADIUS + 0.0004, 0.0013
        rim = np.degrees(line / RADIUS)
        for x0, x1 in ((left - line, left), (right, right + line)):
            arc_quads(mesh, x0, x1, inside, raised, lambda p, n: mesh.plain(p, n, "rim"))
        for a in (-SLOT_END - rim, SLOT_END):
            arc_quads(mesh, left - line, right + line, (a, a + rim), raised, lambda p, n: mesh.plain(p, n, "rim"))
        for k in range(9):  # ticks on the lever's right, long at the stops and midway
            a = (k / 8 - 0.5) * TRAVEL
            half = np.degrees(0.0006 / RADIUS)
            arc_quads(mesh, right + 0.0035, right + (0.0105 if k % 4 == 0 else 0.0075), (a - half, a + half), raised,
                      lambda p, n: mesh.plain(p, n, "white"))

    for side in (-1, 1):
        for a, b in zip(whole[:-1], whole[1:]):
            inner, outer = [on_arc(side * top, q) for q in (a, b)], [on_arc(side * HALF_WIDTH, q, RADIUS - CHAMFER) for q in (a, b)]
            run = [np.radians(q) * RADIUS for q in (a, b)]
            slope = [np.array(outward(q)) + (side, 0, 0) for q in (a, b)]
            mesh.strip([inner[0], inner[1], outer[1], outer[0]], [slope[0], slope[1], slope[1], slope[0]], "edge",
                       (run[0], run[1], run[1], run[0]), (0, 0, 1, 1))
            foot = [(side * HALF_WIDTH, BASE_Y, p[2]) for p in outer]
            mesh.strip([outer[0], outer[1], foot[1], foot[0]], (side, 0, 0), "side", [p[2] for p in (*outer, *outer[::-1])], (0, 0, 1, 1))
        for z in (-0.135, -0.045, 0.045, 0.135):
            screw(mesh, (side * HALF_WIDTH, BASE_Y + 0.014, z), (side, 0, 0))
    for end in (-1, 1):
        y, z = on_arc(0, end * END)[1:]
        low = [on_arc(side * HALF_WIDTH, end * END, RADIUS - CHAMFER) for side in (-1, 1)]
        mesh.strip([(-top, y, z), (top, y, z), low[1], (HALF_WIDTH, BASE_Y, low[1][2]), (-HALF_WIDTH, BASE_Y, low[0][2]), low[0]],
                   (0, 0, end), "side", (0, 2 * top, 2 * top, 2 * top, 0, 0), (0, 0, 0.1, 1, 1, 0.1))
        for x in (-0.105, -0.035, 0.035, 0.105):
            screw(mesh, (x, BASE_Y + 0.014, low[0][2]), (0, 0, end))

    caption_plate(mesh, NUMBERS, 0.0, -24.4)
    for side in (-1, 1):
        caption_plate(mesh, IDLE, side * CAPTIONS_X, -TRAVEL / 2)
        caption_plate(mesh, MAX, side * CAPTIONS_X, TRAVEL / 2)
    return mesh


def screw(mesh, at, normal, radius=0.0033, proud=0.0007):
    at, normal, up = np.array(at, float), np.array(normal, float), np.array((0.0, 1.0, 0.0))
    turns = np.radians(np.arange(8) * 45 + 22.5)
    x0, y0, x1, y1 = CELLS["screw"]
    rays = [np.cos(t) * np.cross(up, normal) + np.sin(t) * up for t in turns]
    mesh.face([at + radius * ray + proud * normal for ray in rays],
              [((x0 + x1) / 2 + 30 * np.cos(t), (y0 + y1) / 2 - 30 * np.sin(t)) for t in turns], normal)
    for a, b in zip(rays, rays[1:] + rays[:1]):
        mesh.plain([at + radius * a, at + radius * b, at + radius * b + proud * normal, at + radius * a + proud * normal], a + b, "plated")


def caption_plate(mesh, patch, x, angle, proud=0.0006):
    """A flat plate on the housing, square to it at the plate's middle, wearing a patch of the lettering sheet."""
    x0, y0, x1, y1 = patch
    half_x, half_z = (x1 - x0) / CAPTION_PXM / 2, (y1 - y0) / CAPTION_PXM / 2
    up = np.array(outward(angle))
    fore = np.array((0, -up[2], up[1]))
    middle = np.array((x, 0, 0)) + up * (RADIUS + proud)
    corners = [middle + sx * half_x * np.array((1, 0, 0)) + sz * half_z * fore for sx, sz in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    mesh.face(corners, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], up, ink=True)
    for a, b in zip(corners, corners[1:] + corners[:1]):
        mesh.plain([a, b, b - 0.0015 * up, a - 0.0015 * up], (a + b) / 2 - middle, "black")


def lever():
    """An arm and a spool grip, upright."""
    mesh = Mesh()
    half = ARM_THICK / 2
    outline = [(ARM_FOOT, 0.007), (RADIUS + 0.012, 0.007), (RADIUS + 0.030, 0.005), (GRIP_R, 0.005)]  # height, half its depth
    for (y0, w0), (y1, w1) in zip(outline[:-1], outline[1:]):
        for side in (-1, 1):
            mesh.plain([(side * half, y0, -w0), (side * half, y1, -w1), (side * half, y1, w1), (side * half, y0, w0)], (side, 0, 0), "steel")
            mesh.plain([(-half, y0, side * w0), (-half, y1, side * w1), (half, y1, side * w1), (half, y0, side * w0)],
                       (0, w0 - w1, side * (y1 - y0)), "steel")
    end = GRIP_WIDTH / 2
    profile = [(-end, FLANGE_R - 0.0015), (0.0015 - end, FLANGE_R), (0.0065 - end, FLANGE_R), (0.0105 - end, WAIST_R)]
    profile += [(-x, r) for x, r in reversed(profile)]
    centre = np.array((0, GRIP_R, 0))
    rays = [np.array((0, np.cos(t), np.sin(t))) for t in np.radians(np.arange(21) * 18)]

    def at(x, r, ray):
        return centre + (x, 0, 0) + r * ray

    for p, q in zip(rays[:-1], rays[1:]):
        for (x0, r0), (x1, r1) in zip(profile[:-1], profile[1:]):
            lean = np.array((r0 - r1, 0, 0))
            mesh.plain([at(x0, r0, p), at(x0, r0, q), at(x1, r1, q), at(x1, r1, p)],
                       [ray * (x1 - x0) + lean for ray in (p, q, q, p)], "grey")
        for side in (-1, 1):  # the bolt through the grip
            mesh.plain([at(side * end, BOLT_R, p), at(side * end, BOLT_R, q), at(side * (end + BOLT_PROUD), BOLT_R, q),
                        at(side * (end + BOLT_PROUD), BOLT_R, p)], p + q, "plated")
    for side in (-1, 1):
        for x, r, cell in ((end, FLANGE_R - 0.0015, "grey"), (end + BOLT_PROUD, BOLT_R, "plated")):
            mesh.plain([at(side * x, r, ray) for ray in rays[:-1]], (side, 0, 0), cell)
    return mesh


def check(arm):
    """The gaps, over the whole travel, between a lever and its slot, the housing, the lever beside it and the gates."""
    points = np.array(arm.vertices)
    height = np.hypot(points[:, 1], points[:, 2])
    low = points[height < RADIUS + 0.003]  # what passes through the housing
    reach = np.degrees(np.arctan2(low[:, 2], low[:, 1])).max() + TRAVEL / 2
    gaps = {"grip to grip": np.diff(LEVERS_X).min() - np.ptp(points[:, 0]), "grip to the gates": GATES_X - LEVERS_X[-1] - points[:, 0].max(),
            "grip to housing": GRIP_R - FLANGE_R - RADIUS, "arm to slot side": SLOT_HALF - np.abs(low[:, 0]).max(),
            "arm to slot end": np.radians(SLOT_END - reach) * RADIUS, "arm to slot floor": height.min() - (RADIUS - SLOT_DEPTH)}
    print("throttle quadrant, mm: " + ", ".join(f"{name} {1000 * gap:.1f}" for name, gap in gaps.items()))
    if min(gaps.values()) < 0.001:
        raise SystemExit("THROTTLE QUADRANT FAIL: a lever comes within 1 mm of something in its travel")


def caption(patch, cap_px, words):
    """What tools/letter_cockpit.py draws on a patch: each word, its middle in pixels from the left, and its height."""
    return {"patch": patch, "height": cap_px, "words": [word for word, _ in words], "at": [round(patch[0] + x, 1) for _, x in words]}


def main():
    plate, arm = housing(), lever()
    check(arm)
    EXPORT.write_text(json.dumps({
        "axis": AXIS_FROM_CENTURION, "travel": TRAVEL, "engines": ENGINES, "x": np.round(LEVERS_X, 5).tolist(),
        "captions": [caption(NUMBERS, 30, [(str(n), (NUMBERS[2] - NUMBERS[0]) / 2 + x * CAPTION_PXM) for n, x in enumerate(LEVERS_X, 1)]),
                     caption(IDLE, 17, [("IDLE", 30)]), caption(MAX, 17, [("MAX", 30)])],
        "housing": plate.record(), "lever": arm.record()}, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    print(f"{EXPORT.name}: housing {(len(plate.trim) + len(plate.ink)) // 3} triangles, each lever {len(arm.trim) // 3}")


if __name__ == "__main__":
    main()
