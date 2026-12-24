"""The six engines and what holds them: the Centurion's fan, core and nozzle in this aircraft's own cowls (cowl.py) on this
wing's pylons, and the truss that runs from the body through the nacelles to the wing, turned into every skin it meets
along a fillet."""
import math
from types import SimpleNamespace

import numpy as np
from mathutils import Vector

from m4 import engines
from m4 import surface as sf

from . import cowl, kit, wing
from .body import Hull
from .kit import patched

AFT, UP = Vector((0, 1, 0)), Vector((0, 0, 1))
SLOTS = ("skin", "dark", "glass", "metal")
TAGS = {"lip": ("skin", 0), "cowl": ("skin", 0), "sleeve": ("skin", 0), "liner": ("skin", 0), "matte": ("dark", 0),
        "mech": ("metal", 0), "core": ("skin", 0)}


# ---------- nacelle and pylon ----------
def build_engine(m, e, shell, index, sheets):
    """Built on the left and mirrored to the right. shell is its cowl, index its place out from the body."""
    origin = shell.o
    parts = {n: kit.shell(f"{n}_{e['num']}") for n in ("nacelle", "pylon", "nozzle", "fan")}
    cowl.build(m, parts["nacelle"], shell, TAGS, SLOTS)
    engines.nozzle(m.CENT_SPEC, parts["nozzle"], origin, TAGS, SLOTS)
    engines.fan(parts["fan"], origin + AFT * engines.FAN_A, "metal")
    pylon(m, parts["pylon"], shell)
    side = e["side"]
    if side < 0:
        for part in parts.values():
            engines.mirror_x(part)
    seat = Vector((side * origin.x, origin.y, origin.z))
    sheets["nacelle"].at = (seat, side, index)
    sheets["truss"].at = (seat,)
    kit.finish(m, parts["nacelle"], sheets["nacelle"], f"nacelle_{e['num']}", sharp=32)
    kit.finish(m, parts["pylon"], sheets["truss"], f"pylon_{e['num']}", sharp=32)
    kit.finish(m, parts["nozzle"], sheets["nacelle"], f"nozzle_{e['num']}", sharp=32)
    kit.finish(m, parts["fan"], sheets["nacelle"], f"fan_{e['num']}", sharp=40)


PYLON_HALF = cowl.curve([(w, s) for s, w in engines.PYLON_HALF])


def pylon(m, part, shell):
    """The Centurion's pylon, its stations slid so its crest meets this wing's leading edge and its tail closes ahead of
    the flap behind it."""
    donor = m.CENT_SPEC
    origin = shell.o
    front, X = donor.NACELLES[0][3], origin.x
    panel = wing.fixed_panel(m, 1)
    bl = SimpleNamespace(**vars(donor))
    bl.NACELLE_Z, bl.Y0 = origin.z, front - origin.y
    bl.st = lambda s: s - bl.Y0
    bl.CDIR, bl.TDIR, bl.WING_CAMBER = m.CDIR, m.TDIR, m.WG["camber"]
    bl.wing_le = lambda side, x: (m.le_at(side, x), m.chord(x), m.thick(x))
    bl.wing_lower = lambda side, x, s: Vector((x, bl.st(s), wing.lower_z(m, panel, x, bl.st(s))))
    late = m.le_at(1, X).y + bl.Y0 - (donor.wing_le(1, donor.NACELLES[0][2])[0].y + donor.Y0)
    hinge = next((h for n, (a, b, h) in ((n, m.SPEC["surfaces"][n]) for n in wing.SWING) if a < X < b), None)
    end = engines.PYLON_TAIL
    if hinge:
        end = min(end, m.le_at(1, X).y + bl.Y0 + (hinge - 0.055) * m.chord(X))
    knee, tail = 21.8, engines.PYLON_TAIL

    def move(s):
        if 17.0 < s <= 18.5:
            return s + late
        return s if s <= knee else knee + (s - knee) * (end - knee) / (tail - knee)
    stations = sorted(engines.PYLON_STATIONS + (15.32, 15.42, 15.61, 15.89, 16.22, 16.60, 16.80, 19.15, 19.85, 22.0))
    half = tuple((move(s) if s > knee else s, PYLON_HALF(s)) for s in np.linspace(engines.PYLON_NOSE, engines.PYLON_TAIL, 240))
    with patched(engines, PYLON_STATIONS=tuple(sorted(move(s) for s in stations)), PYLON_HALF=half, outer_r=lambda a: shell.radius(a, 0.0),
                 PYLON_TAIL=end, CANOE_LIFT=tuple(move(s) for s in engines.CANOE_LIFT),
                 CORE_FILLET_FADE=tuple(move(s) for s in engines.CORE_FILLET_FADE)):
        engines.pylon(bl, part, origin, front, SLOTS)
    for f in part.bm.faces:  # the donor's sealed faces lie inside the wing and the cowl
        f.smooth = True


# ---------- truss ----------
SHARED = (0.0, 0.004, 0.016, 0.04, 0.08, 0.14, 0.22, 0.32, 0.44, 0.58, 0.72)
CHORDS = ((3.27, 3.05), (2.95, 2.75), (2.65, 2.45), (2.10, 1.45))  # each span's ends
RATIO = 0.18
SKIRT = (2.75, 7.0)  # the cowl between the guide vanes and the nozzle's lip, metres aft of the intake
FOOT = (2.6, 0.42)  # the last run steepens into the wing over this length by this much


class Truss:
    """The strut's four spans on the left, each straight between the skins it joins."""

    def __init__(self, m):
        self.m = m
        root, _, node = m.strut_line(1)
        self.axis = (node - root).normalized()
        self.root, self.flow = root, m.FLOW
        self.along = (self.flow - self.axis * self.axis.dot(self.flow)).normalized()
        self.seats = [Vector((abs(e["fan"].x), e["fan"].y - engines.FAN_A, e["fan"].z)) for e in m.ENGINES if e["side"] > 0]
        on = lambda x: root + (node - root) * ((x - root.x) / (node.x - root.x))
        ends = [root] + [on(o.x + f * 1.95) for o in self.seats for f in (-1, 1)] + [node]
        self.spans = []
        for i, (ca, cb) in enumerate(CHORDS):
            a, b = ends[2 * i].copy(), ends[2 * i + 1].copy()
            for q, c, o in ((a, ca, self.seats[i - 1] if i else None), (b, cb, self.seats[i] if i < 3 else None)):
                if o:  # slid along the flow onto the skirt
                    q.y = o.y + min(max(q.y - o.y, SKIRT[0] + 0.4 * c), SKIRT[1] - 0.6 * c)
            self.spans.append((a, b, ca, cb))

    def panel(self, i):
        a, b, ca, cb = self.spans[i]
        length, axis = (b - a).length, (b - a).normalized()
        cd = (self.flow - axis * axis.dot(self.flow)).normalized()
        td = axis.cross(cd).normalized()

        def frame(d):
            c = ca + (cb - ca) * d / length
            if i == 0:
                c *= 1 + 0.16 * max(0.0, 1 - d / 2.4) ** 2
            q = a + axis * d
            if i == 3:
                q = q + UP * (FOOT[1] * max(0.0, (d - length + FOOT[0]) / FOOT[0]) ** 2)
            return q - cd * (0.4 * c), c, RATIO, cd, td, 0.0
        return kit.Panel(frame, SHARED), length

    def breaks(self):
        out = []
        flow = self.along
        for a, b, ca, cb in self.spans:
            pa, pb = a - self.root, b - self.root
            out.append((pa.dot(self.axis), pb.dot(self.axis), pa.dot(flow), pb.dot(flow), ca, cb))
        return out


    def cowls(self):
        """The left side's three cowls, each with its shoulders where the spans run in and out."""
        out = []
        for i, o in enumerate(self.seats):
            joints = []
            for q, c in ((self.spans[i][1], self.spans[i][3]), (self.spans[i + 1][0], self.spans[i + 1][2])):
                joints.append((q.y - o.y + 0.1 * c, math.degrees(math.atan2(q.x - o.x, q.z - o.z))))
            out.append(cowl.Cowl(o, joints))
        return out


def build_truss(m, truss, shells_, sheet):
    hull = Hull(m)
    lower = wing.fixed_panel(m, 1)
    names = ("inner", "middle1", "middle2", "outer")
    left = sorted((e for e in m.ENGINES if e["side"] > 0), key=lambda e: abs(e["fan"].x))
    skins = [kit.skin_tree([m.OBJ[n]]) for n in ["fuselage"] + [f"nacelle_{e['num']}" for e in left] + ["wing_L"]]
    for i, name in enumerate(names):
        panel, length = truss.panel(i)
        t = lambda j: abs(j - panel.half + 1) / (panel.half - 1)
        shells = []
        for side in (1, -1):
            shells.append(kit.shell(f"strut_{name}_{'L' if side > 0 else 'R'}"))
        part = shells[0]
        n = panel.count
        thin = lambda j, end: 1 - (1 - end) * kit.smooth(0.55, 1.0, t(j))  # a blend dies away toward the trailing edge
        swell = lambda big, small: (lambda j: ((small + (big - small) * math.sin(math.pi * min(1.0, t(j) + 0.06))) * thin(j, 0.4),) * 2)
        def wake(k):  # the blend's tail behind the trailing edge ends on cowl k, short of the nozzle
            room = 7.3 - shells_[k].joints[0 if k == i else 1][0] - 0.5 * CHORDS[i][1 if k == i else 0]
            return lambda j: (0.85 * kit.smooth(0.62, 1.0, t(j)), min(max(room, 0.14), 0.22))
        inner_f = hull.distance if i == 0 else shells_[i - 1].distance
        near = kit.root_fillet(part, lambda j, d: panel.at(j, d), panel.fine(), inner_f, (-1.6, 2.6),
                               (lambda j: (0.85 * thin(j, 0.35), (0.30 + 0.22 * math.sin(math.pi * min(1.0, t(j)))) * thin(j, 0.4))) if i == 0 else swell(0.42, 0.26),
                               arc=8, tension=0.5 if i == 0 else 0.6, wake=wake(i - 1) if i else None,
                               onto=skins[i])
        if i < 3:
            outer_f, reach = shells_[i].distance, (-1.6, 1.6)
            size = swell(0.42, 0.26)
        else:
            outer_f, reach = (lambda p: wing.lower_z(m, lower, abs(p.x), p.y) - p.z), (-0.9, 2.4)
            size = lambda j: (0.26 - 0.16 * max(0.0, (t(j) - 0.6) / 0.4),) * 2
        far = kit.root_fillet(part, lambda j, d: panel.at(j, length - d), panel.fine(), outer_f, reach, size, arc=8, sink=0.02, wake=wake(i) if i < 3 else None, onto=skins[i + 1])
        sunk = 0.10
        a, b = max(near.values()) + 0.02, length - max(far.values()) - 0.02
        stops = list(np.linspace(a, b, 5 if i else 6)) if i < 3 else list(np.linspace(a, length - FOOT[0], 4)) + list(np.linspace(length - FOOT[0], b, 9))[1:]
        rings = [[panel.at(j, near[j] - sunk) for j in range(n)]] + [panel.ring(d) for d in stops]
        deep = [length - far[j] + (sunk if i < 3 else 0.05) for j in range(n)]
        rings += [[panel.at(j, b + (deep[j] - b) * f) for j in range(n)] for f in ((0.25, 0.5, 0.75) if i == 3 else ())]  # along the foot's curve
        rings.append([panel.at(j, length - far[j] + (sunk if i < 3 else 0.05)) for j in range(n)])
        kit.loft(part, rings, cap="dark")
        twin = shells[1]
        twin.bm.free()
        twin.bm, twin.slots = part.bm.copy(), part.slots
        twin.cls = twin.bm.faces.layers.int["cls"]
        engines.mirror_x(twin)
        twin.blends = [[[Vector((-p.x, p.y, p.z)) for p in ring] for ring in rings] for rings in part.blends]
        twin.fair = [(Vector((-p.x, p.y, p.z)), Vector((-n.x, n.y, n.z))) for p, n in part.fair]
        for shell, side in zip(shells, (1, -1)):
            flip = Vector((side, 1, 1))
            sheet.at = (Vector(a * b for a, b in zip(truss.root, flip)), Vector(a * b for a, b in zip(truss.axis, flip)), Vector(a * b for a, b in zip(truss.along, flip)))
            owner = ("strut_inner_" if i < 2 else "strut_outer_") + shell.name[-1]
            kit.finish(m, shell, sheet, owner, sharp=50)


def build(m, sheets):
    truss = Truss(m)
    cowls = truss.cowls()
    left = sorted(abs(e["fan"].x) for e in m.ENGINES if e["side"] > 0)
    for e in m.ENGINES:
        index = left.index(abs(e["fan"].x))
        build_engine(m, e, cowls[index], index, sheets)
    build_truss(m, truss, cowls, sheets["truss"])
