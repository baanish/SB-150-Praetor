"""MRB-150 airframe, designed for its own size: a round body around the four in-line bays, the Centurion's own nose and
cockpit scaled up to it, a new truss-braced high wing with one fixed and three telescoping stages ending in a raked
wingtip, six engines, sponson main gear and a braced twin-fin V tail. It builds the measured blockout from SPEC,
checks it, and renders the comparison sheets with the Centurion's export beside it at the same scale. The Centurion's
shape scripts and export come from its own checkout ("centurion" in tools/local-paths.json, BUILD.md).

From the repository root:
blender --background --factory-startup --python-exit-code 1 --python art/blender/mrb150_airframe.py --
    [--out DIR] [--res 2400] [--views top,side,front,quarter,top_ext|none]
Output defaults to .cache/art/mrb150_airframe: the sheets' renders, metrics.json and mrb150_airframe.blend.

Frame: Blender, nose toward -Y, up +Z, the left wing (_L) on +X, ground at Z = 0, Y = station (metres aft of the
radome tip). The Centurion is moved into the same frame (its radome tip on Y = 0, its wheels on the ground).
"""
import bpy, bmesh, glob, json, math, os, sys, time
from functools import partial
from types import SimpleNamespace
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
def arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).replace('\\', '/')
PATHS = json.load(open(REPO + "/tools/local-paths.json"))
CENTURION = PATHS["centurion"].replace('\\', '/')
sys.path[:0] = [os.path.dirname(__file__), CENTURION + "/art/blender"]
from m4 import blockout, engines, surface, wing

CENT_SPEC = blockout.load_blockout()
OUT = arg('--out', REPO + '/.cache/art/mrb150_airframe')
RES = int(arg('--res', '2400'))
VIEWS = [v for v in arg('--views', 'top,side,side_bays,side_rotation,front,quarter,top_ext,quarter_rear,nose').split(',') if v and v != 'none']
os.makedirs(OUT, exist_ok=True)

# ---------- the design ----------
SPEC = {
    "length": 74.9,
    # The body: round, 8.0 m across. Each bay's clear box (5.09 x 4.08 m) sits with its floor on the door line, where
    # the round section is 5.3 m wide, and its lower corners keep 7 cm of skin.
    "body": {"radius": 4.0, "bottom": 2.05, "full_from": 13.5, "tail_from": 60.1},
    # The front pair starts at 15.5, where the Centurion's nose (below) has grown enough for the front box's corners.
    "bays": {"stations": ((15.5, 26.06), (26.06, 36.62), (39.0, 49.56), (49.56, 60.12)), "w": 5.09, "h": 4.08,
             "door_half": 2.65},
    # The nose: the Centurion's own, scaled uniformly by this body's diameter over the Centurion's (8.0 / 5.5), so its
    # full section is this body's. Its shipped cockpit mesh (glazing included) is grafted ahead of its aft end; behind
    # that the skin follows the Centurion's nose law (build_centurion.py, fus_profile_s6) at the same scale: half width,
    # crown and belly each ease from the radome tip ("tip_z") over their own run with their own exponent. "eye" is the
    # Centurion's pilot eye (flightdeck_layout.py).
    "nose": {"d": 5.5, "bottom": 1.2, "tip_z": 2.95, "width": (12.705, 1.6), "crown": (14.85, 1.5), "belly": (7.425, 1.7),
             "eye": (6.55, 5.0)},
    "tail": {"end": (7.3, 0.62), "crown_from": 60.1, "crown_p": 1.6, "belly_p": 1.25, "width_p": 1.7},
    # The wing: truss-braced and high like the Centurion's, sized for this aircraft. Quarter-chord sweep and anhedral
    # follow the Centurion. The incidence is the Centurion's 1.5 degrees and 2 more, so the body flies closer to level at
    # high altitude; the truss's chords turn with it. Chords and thicknesses are the wing's own: two straight-tapered
    # panels, the kink at 16.5 m of semi-span. "root_le_frac" puts the root leading edge at the Centurion's share of its
    # length (0.329, measured on its export by metrics()), with the wing at "hung_at".
    "wing": {"sweep": 15.0, "anhedral": 2.5, "incidence": 3.5, "root_lower_below_crown": 1.1, "root_le_frac": 0.329,
             "chord": ((0.0, 15.6), (16.5, 9.2), (36.3, 6.3)), "thick": ((0.0, 0.13), (16.5, 0.115), (36.3, 0.105)),
             "camber": 0.015},
    # Three stages, each a constant section inside its parent, sliding 19.5 m along the swept span axis (v2's travel);
    # every stage end is an open sleeve and stage 3 closes in the wingtip cap, so retracted it caps the fixed wing.
    "stages": {"chord": (4.7, 4.4, 4.1), "thick": (0.60, 0.555, 0.51), "length": (24.0, 23.4, 22.8), "travel": 19.5},
    # They hang where a wing at "hung_at" degrees puts them, so turning the wing ("incidence") leaves them in place.
    "engines": {"x": (10.6, 16.6, 22.6), "od": 4.25, "cowl": 6.8, "ahead_of_le": 3.4, "crown_gap": 0.35, "hung_at": 1.5},
    # The truss, as the Centurion's: one straight lifting strut from the body side through the inboard engine to the
    # wing's lower skin near the retracted tip, passing through the outboard nacelle too; each nacelle is a node, the
    # line split at each engine's semi-span into four segments. The node sits at "node_frac" of the fixed half-span
    # (the Centurion's 19.4 of 21.8 m) at "node_chord"; the section is the Centurion's 2.25 x 0.405 m grown with the body (8.0 / 5.5), narrowing over its
    # last 2.5 m to "fit_chord" so the fitting stays ahead of the aileron, its foot pressed onto the skin because the
    # retracted stages fill the wing behind it. It crosses the inboard engine at "through_u" of the cowl, aft of the
    # fan, "through_dz" off its axis (under the core), so it leaves the body low, as the Centurion's does.
    "strut": {"node_frac": 0.89, "node_chord": 0.62, "chord": 3.27, "thick": 0.59, "fit_chord": 1.45, "through_u": 0.70,
              "through_dz": -1.2},
    # The sponsons wrap the main gear bogie (wheels from 44.5 to 49.5) closely, as the Centurion's gear fairings do, and
    # deep and wide enough that the retracted wheels (1.2x Centurion gear, outer tyre face 5.4 m out) stay inside.
    "sponson": {"from": 42.5, "to": 53.5, "x": 4.30, "z": 2.48, "half_w": 1.70, "half_h": 1.98},
    "gear": {"main_station": 47.0, "axles": (-1.75, 0.0, 1.75), "wheel_r": 0.72, "wheel_w": 0.55, "track": 10.2,
             "nose_station": 8.7, "nose_wheel_r": 0.62},
    # The tail: twin fins in a V, rooted low on the tail cone's sides and canting "cant" deg out from the vertical, braced
    # halfway up by a horizontal stabiliser from the body, so fin, stabiliser and body make a triangle like the wing's
    # truss. The upper half of each fin carries a rudder, the stabiliser its elevators; the lower half is a fixed strut.
    # The fin's root rib runs from "root_station" to "root_station" + "root_chord" at "root_z", buried "bury" in the skin
    # as the tail cone narrows. The tips reach "top_z", a third of the body's height above its crown.
    # The chords are 25 percent over the first sizing, with both root trailing edges buried at the same stations.
    "fin": {"root_station": 57.25, "root_z": 4.5, "root_chord": 11.25, "tip_chord": 6.75, "top_z": 12.7, "cant": 45.0,
            "le_sweep": 35.0, "thick": 0.09, "hinge": 0.68, "bury": 0.35},
    "stab": {"root_station": 58.25, "root_chord": 12.75, "thick": 0.10, "hinge": 0.70},
    "surfaces": {"flap_1": (4.9, 16.0, 0.74), "flap_2": (17.0, 25.0, 0.74), "aileron": (25.5, 35.6, 0.78),
                 "spoiler": (17.4, 24.6, 0.56, 0.72), "spoiler_in": (6.0, 15.6, 0.58, 0.72)},
    "hangar": {"door": 80.0, "depth": 78.8, "beam": 19.95},
}
B, NOSE, TAIL, WG, STG = SPEC["body"], SPEC["nose"], SPEC["tail"], SPEC["wing"], SPEC["stages"]
L = SPEC["length"]
R = B["radius"]
ZC = B["bottom"] + R
CROWN = ZC + R
K_NOSE = 2 * R / NOSE["d"]
DZ_NOSE = B["bottom"] - NOSE["bottom"] * K_NOSE
B["full_from"] = NOSE["crown"][0] * K_NOSE
SPEC["fin"]["span"] = (SPEC["fin"]["top_z"] - SPEC["fin"]["root_z"]) / math.cos(math.radians(SPEC["fin"]["cant"]))

# ---------- profiles ----------
def ell(u, e):
    u = min(max(u, 0.0), 1.0)
    return (1 - (1 - u) ** e) ** (1 / e)

def nose_law(s, key, full):
    """The Centurion's nose law at this scale: from the tip's value to "full" over the key's run."""
    run, e = NOSE[key]
    tip = 0.0 if key == "width" else NOSE["tip_z"] * K_NOSE + DZ_NOSE
    return tip + (full - tip) * ell(s / (run * K_NOSE), e)

def crown_z(s):
    if s <= B["full_from"]:
        return nose_law(s, "crown", CROWN)
    vc = max(0.0, (s - TAIL["crown_from"]) / (L - TAIL["crown_from"]))
    ez, er = TAIL["end"]
    return CROWN - (CROWN - (ez + er)) * min(vc, 1.0) ** TAIL["crown_p"]

def body_profile(s):
    """(half width, crown z, belly z, z of the widest line) at station s."""
    crown = crown_z(s)
    if s <= B["full_from"]:
        belly = nose_law(s, "belly", B["bottom"])
        return max(nose_law(s, "width", R), 1e-3), crown, belly, (crown + belly) / 2
    if s <= B["tail_from"]:
        return R, crown, B["bottom"], ZC
    v = min((s - B["tail_from"]) / (L - B["tail_from"]), 1.0)
    ez, er = TAIL["end"]
    belly = B["bottom"] + ((ez - er) - B["bottom"]) * v ** TAIL["belly_p"]
    w = R - (R - er) * v ** TAIL["width_p"]
    mid = ZC + (ez - ZC) * v ** 1.3
    return w, crown, belly, min(max(mid, belly + 0.01), crown - 0.01)

def bay_floor(stations):
    """The bay's floor: the door line, where the round section is 2 x door_half wide (in the full body)."""
    return ZC - math.sqrt(R * R - SPEC["bays"]["door_half"] ** 2)

N_RING = 96
def ring(s, n=N_RING, grow=0.0):
    w, crown, belly, mid = body_profile(s)
    pts = []
    for i in range(n):
        phi = 2 * math.pi * i / n
        c, sn = math.cos(phi), math.sin(phi)
        h = (crown - mid) if c >= 0 else (mid - belly)
        x, z = (w + grow) * sn, mid + (h + grow) * c
        pts.append(Vector((x, s, z)))
    return pts

def inside_body(p, margin=0.0):
    if not 0.0 < p.y < L:
        return False
    w, crown, belly, mid = body_profile(p.y)
    h = (crown - mid) if p.z >= mid else (mid - belly)
    return (p.x / (w - margin)) ** 2 + ((p.z - mid) / (h - margin)) ** 2 <= 1.0

# ---------- mesh helpers ----------
COLL = {}
def coll(name):
    if name not in COLL:
        c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c); COLL[name] = c
    return COLL[name]

MATS = {}
def mat(name, rgba):
    if name not in MATS:
        m = bpy.data.materials.new(name); m.diffuse_color = rgba; MATS[name] = m
    return MATS[name]

OBJ = {}
def add(name, bm, material, collection="MRB150", smooth=True, sharp=True):
    me = bpy.data.meshes.new(name)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    if smooth:
        me.shade_smooth()
        try:
            if sharp: me.set_sharp_from_angle(angle=math.radians(40))
        except Exception: pass
    o = bpy.data.objects.new(name, me); coll(collection).objects.link(o)
    me.materials.append(material)
    OBJ[name] = o
    return o

def loft(bm, rings, close_start=True, close_end=True, loop=False):
    vr = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vr[0])
    pairs = list(zip(vr, vr[1:])) + ([(vr[-1], vr[0])] if loop else [])
    for a, b in pairs:
        for j in range(n):
            k = (j + 1) % n
            bm.faces.new((a[j], a[k], b[k], b[j]))
    for r, on in ((vr[0], close_start), (vr[-1], close_end)):
        if not on or loop:
            continue
        c = bm.verts.new(sum((v.co for v in r), Vector()) / n)
        for j in range(n):
            bm.faces.new((r[j], r[(j + 1) % n], c))

def revolve(bm, profile, axis_p, axis_d, seg=40):
    """Spin (radius, distance along axis_d) about the axis through axis_p; radius 0 at an end closes it."""
    d = axis_d.normalized()
    e1 = Vector((0, 0, 1)) - d * d.z
    e1 = e1.normalized() if e1.length > 1e-6 else Vector((1, 0, 0))
    e2 = d.cross(e1)
    rings = [[axis_p + d * a + (e1 * math.cos(2 * math.pi * i / seg) + e2 * math.sin(2 * math.pi * i / seg)) * max(r, 1e-4)
              for i in range(seg)] for r, a in profile]
    loft(bm, rings)

def naca(t_frac, t, upper):
    yt = 5 * t_frac * (0.2969 * math.sqrt(t) - 0.1260 * t - 0.3516 * t ** 2 + 0.2843 * t ** 3 - 0.1036 * t ** 4) + 0.004 * t
    return yt if upper else -yt

AF_T = [0.5 * (1 - math.cos(math.pi * k / 16)) for k in range(17)]
def section(le, chord, tc, cdir, tdir, camber=0.0, t0=0.0, t1=1.0):
    """A closed airfoil section from chord fraction t0 to t1 (a cut face at either end when not 0 or 1)."""
    ts = [t0 + (t1 - t0) * t for t in AF_T]
    up = [le + cdir * (t * chord) + tdir * (chord * (camber * 4 * t * (1 - t) + naca(tc, t, True))) for t in ts]
    lo = [le + cdir * (t * chord) + tdir * (chord * (camber * 4 * t * (1 - t) + naca(tc, t, False))) for t in ts]
    return list(reversed(up)) + lo[1:-1] if t0 == 0.0 else list(reversed(up)) + lo

def interp(table, x):
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1 or (x1, y1) == table[-1]:
            return y0 + (min(max(x, x0), x1) - x0) / (x1 - x0) * (y1 - y0) if x >= x0 or (x0, y0) == table[0] else y0
    return table[-1][1]

# ---------- wing geometry ----------
SW, AN, INC = (math.radians(WG[k]) for k in ("sweep", "anhedral", "incidence"))
def chord_axes(a):
    """Along the chord and up through the thickness of a wing set at a radians."""
    return Vector((0, math.cos(a), -math.sin(a))), Vector((0, math.sin(a), math.cos(a)))

CDIR, TDIR = chord_axes(INC)
HUNG_AXES = chord_axes(math.radians(SPEC["engines"]["hung_at"]))
FLOW = chord_axes(INC - math.radians(SPEC["engines"]["hung_at"]))[0]  # the truss's chords turn with the wing
SPAN_D = Vector((1, math.tan(SW), -math.tan(AN))).normalized()  # the swept span axis, left wing

def chord(x): return interp(WG["chord"], x)
def thick(x): return interp(WG["thick"], x) * chord(x)

def wing_mac():
    xs = np.linspace(0, WG["chord"][-1][0], 400)
    c = np.array([chord(x) for x in xs])
    mac = np.trapezoid(c * c, xs) / np.trapezoid(c, xs)
    xm = np.trapezoid(c * xs, xs) / np.trapezoid(c, xs)
    return float(mac), float(xm)

MAC, X_MAC = wing_mac()
ROOT_QC_Y = WG["root_le_frac"] * L + 0.25 * chord(0.0) * HUNG_AXES[0].y
ROOT_CHORD_Z = CROWN - WG["root_lower_below_crown"] + 0.55 * thick(0.0)

def qc(side, x):
    return Vector((side * x, ROOT_QC_Y + x * math.tan(SW), ROOT_CHORD_Z - x * math.tan(AN)))

def le_at(side, x, cdir=CDIR):
    return qc(side, x) - cdir * (0.25 * chord(x))

def wing_section(side, x, t0=0.0, t1=1.0):
    return section(le_at(side, x), chord(x), interp(WG["thick"], x), CDIR, TDIR, WG["camber"], t0, t1)

def lower_surface_z(side, x, y, axes=(CDIR, TDIR)):
    """The wing's lower skin height at (x, station y)."""
    cdir, tdir = axes
    le, c = le_at(side, x, cdir), chord(x)
    t = (y - le.y) / (c * cdir.y)
    if not 0 <= t <= 1:
        return None
    p = le + cdir * (t * c) + tdir * (c * (WG["camber"] * 4 * t * (1 - t) + naca(interp(WG["thick"], x), t, False)))
    return p.z

X_FIXED_END = WG["chord"][-1][0]
XI_PER_X = 1 / SPAN_D.x
TIP_SPAN = CENT_SPEC.WINGTIP_LATERAL * STG["chord"][-1] / CENT_SPEC.TELE[-1][1]

# ---------- builders ----------
SKIN = mat("MRB150_skin", (0.66, 0.67, 0.69, 1))
SURF = mat("MRB150_surface", (0.52, 0.55, 0.60, 1))
STRUT = mat("MRB150_strut", (0.66, 0.56, 0.44, 1))  # tinted on the sheets so the truss reads against the wing
DARK = mat("MRB150_dark", (0.16, 0.16, 0.17, 1))
GLASS = mat("MRB150_glass", (0.05, 0.07, 0.10, 1))
LINE = mat("MRB150_panel_line", (0.42, 0.43, 0.45, 1))
STAGE = [mat(f"MRB150_stage{k}", c) for k, c in enumerate(((0.62, 0.66, 0.62, 1), (0.60, 0.64, 0.68, 1), (0.66, 0.63, 0.58, 1)), 1)]
BAYMATS = (mat("MRB150_bay_fwd", (1.0, 0.45, 0.05, 1)), mat("MRB150_bay_aft", (0.1, 0.4, 1.0, 1)))

def fuselage_stations():
    s = [0.0, 0.02, 0.06, 0.12, 0.2, 0.32, 0.48, 0.7, 0.95, 1.25]
    s += list(np.arange(1.6, B["full_from"], 0.3)) + [B["full_from"]]
    s += list(np.arange(B["full_from"] + 1.0, B["tail_from"], 1.0)) + [B["tail_from"]]
    s += list(np.arange(B["tail_from"] + 0.7, L - 0.4, 0.7)) + [L - 0.25, L - 0.1, L]
    s += [station for pair in SPEC["bays"]["stations"] for station in pair] + [37.45, 68.5]
    return sorted(set(round(float(v), 3) for v in s))

def build_fuselage():
    """The skin from just inside the grafted cockpit's aft end to the tail."""
    g = GRAFT - 0.05
    ss = [g] + [s for s in fuselage_stations() if s > g]
    bm = bmesh.new()
    rings = [ring(s) for s in ss[:-1]]
    loft(bm, rings, close_start=False, close_end=False)
    last = bm.verts[-N_RING:]
    w, crown, belly, mid = body_profile(L)
    end = bm.verts.new(Vector((0, L, mid)))
    for j in range(N_RING):
        bm.faces.new((last[j], last[(j + 1) % N_RING], end))
    return add("fuselage", bm, SKIN, sharp=False)

def build_wing(side):
    xs = sorted(set([0.0, 1.5, 3.0, 4.5] + [round(float(v), 3) for v in np.linspace(4.5, X_FIXED_END, 26)]
                    + [WG["chord"][1][0]]))
    bm = bmesh.new()
    last = 0
    panels = []
    for name in ("flap_1", "flap_2", "aileron"):
        a, b, end = SPEC["surfaces"][name]
        panels.extend([(last, a, 1), (a, b, end)])
        last = b
    for a, b, end in panels + [(last, X_FIXED_END, 1)]:
        rings = [wing_section(side, x, t1=end) for x in [a, *[x for x in xs if a < x < b], b]]
        if b == X_FIXED_END:
            c = STG["chord"][0]
            rings.append(section(qc(side, b) - CDIR * (0.25 * c), c, STG["thick"][0] / c, CDIR, TDIR, WG["camber"]))
        loft(bm, rings, close_end=b != X_FIXED_END)
    return add(f"wing_{'L' if side > 0 else 'R'}", bm, SKIN)

def stage_geom(side, k, extension):
    """Stage k (1..3): (inner QC point, outer QC point) along the span axis, at extension 0..1."""
    d = Vector((side * SPAN_D.x, SPAN_D.y, SPAN_D.z))
    tip = qc(side, X_FIXED_END) - d * (0.02 * k)
    out = tip + d * (STG["travel"] * k * extension)
    return out - d * STG["length"][k - 1], out, d

def build_stage(side, k, extension):
    a, b, d = stage_geom(side, k, extension)
    c, t = STG["chord"][k - 1], STG["thick"][k - 1]
    s = "L" if side > 0 else "R"
    part = surface.Part(f"wing_tele{k}_{s}", ("skin",))
    rings = [section(p - CDIR * (0.25 * c), c, t / c, CDIR, TDIR, WG["camber"]) for p in (a, (a + b) / 2, b)]
    if k == 3:
        # Feed the Centurion's finished tip builder the last slider and its enclosing sleeve. The cuff
        # needs the fixed wing's section, while the short neck through it needs the slider's.
        spec = SimpleNamespace(**vars(CENT_SPEC))
        spec.X_ROOT_TIP, spec.XI_ROOT_TIP = X_FIXED_END, X_FIXED_END * XI_PER_X
        spec.CHORD, spec.THICK = WG["chord"], [(x, thick(x)) for x, _ in WG["thick"]]
        spec.TELE = (None, (part.name, c, STG["length"][-1], 0.06))
        spec.TELE_THICK_RATIO = math.sqrt(t / thick(X_FIXED_END))
        spec.TIP_NECK = 0.08
        spec.RETRACTED_SEMISPAN = X_FIXED_END + TIP_SPAN
        spec.qc_at = lambda side, xi: qc(side, X_FIXED_END) + d * (xi - spec.XI_ROOT_TIP)
        spec.wing_le = lambda side, x: (le_at(side, x), chord(x), thick(x))
        spec.airfoil = partial(CENT_SPEC.airfoil, te=0.004)
        spec.airfoil_point = partial(CENT_SPEC.airfoil_point, te=0.004)
        wing.build_tip(spec, part, side, ("skin", "skin", None, "jet_mechanical", "light_red", "light_white", "light_formation"))
        part.bm.transform(Matrix.Translation(d * (STG["travel"] * k * extension)))
    loft(part.bm, rings, close_end=k == 3)
    obj = add(part.name, part.bm, STAGE[k - 1])
    for slot in part.slots[1:]:
        colors = {"light_red": (1, 0, 0, 1), "light_green": (0, 1, 0, 1), "light_white": (1, 1, 1, 1),
                  "light_formation": (0.55, 0.8, 0.45, 1)}
        obj.data.materials.append(DARK if slot == "jet_mechanical" else mat(slot, colors[slot]))
    return obj

def build_surfaces(side):
    s = "L" if side > 0 else "R"
    S = SPEC["surfaces"]
    for name, (x0, x1, hf) in (("flap_1", S["flap_1"]), ("flap_2", S["flap_2"]), ("aileron", S["aileron"])):
        bm = bmesh.new()
        rings = []
        for x in (x0, x1):
            sec = section(le_at(side, x), chord(x), interp(WG["thick"], x) * 1.03, CDIR, TDIR, WG["camber"], hf, 1.0)
            rings.append([p + TDIR * 0.012 for p in sec])
        loft(bm, rings)
        add(f"{name}_{s}", bm, SURF)
    for name in ("spoiler", "spoiler_in"):
        x0, x1, f0, f1 = S[name]
        bm = bmesh.new()
        rings = []
        for x in (x0, x1):
            le, c, tc = le_at(side, x), chord(x), interp(WG["thick"], x)
            top = [le + CDIR * (t * c) + TDIR * (c * (WG["camber"] * 4 * t * (1 - t) + naca(tc, t, True)) + 0.03)
                   for t in np.linspace(f0, f1, 6)]
            rings.append(top + [p - TDIR * 0.05 for p in reversed(top)])
        loft(bm, rings)
        add(f"{name}_{s}", bm, SURF)

def build_fairing():
    """The wing-root fairing: the body's upper skin swollen over the wing root, a smooth teardrop along the body that
    leaves and rejoins the crown tangentially and turns into the body's flanks below the wing's lower skin."""
    c0 = chord(0.0)
    le0 = le_at(1, 0.0).y
    s0, peak, s1 = le0 - 6.0, le0 + 0.32 * c0, le0 + c0 + 9.0
    rise = ROOT_CHORD_Z + 0.5 * thick(0.0) + 0.12 - CROWN
    phi_max = math.radians(66)
    rings = []
    for s in np.linspace(s0, s1, 46):
        k = (lambda u: u * u * (3 - 2 * u))(min(1, max(0, (s - s0) / (peak - s0)))) if s < peak else \
            (lambda u: u * u * (3 - 2 * u))(min(1, max(0, (s1 - s) / (s1 - peak))))
        w, crown, belly, mid = body_profile(s)
        pts = []
        for i in range(25):
            phi = -phi_max + 2 * phi_max * i / 24
            f = math.cos(0.5 * math.pi * phi / phi_max) ** 2
            bump = (rise + 0.04) * k * f - 0.04
            pts.append(Vector((w * math.sin(phi) + bump * math.sin(phi), s, mid + (crown - mid) * math.cos(phi) + bump * math.cos(phi))))
        inner = [Vector((w * 0.85 * math.sin(phi), s, mid + (crown - mid) * 0.85 * math.cos(phi)))
                 for phi in np.linspace(phi_max, -phi_max, 9)[1:-1]]
        rings.append(pts + inner)
    bm = bmesh.new()
    loft(bm, rings)
    return add("wing_fairing", bm, SKIN)

ENGINES = []
def place_engines():
    E = SPEC["engines"]
    r = E["od"] / 2
    for side in (1, -1):
        for n, x in enumerate(E["x"]):
            le_y = le_at(side, x, HUNG_AXES[0]).y
            front = le_y - E["ahead_of_le"]
            zs = []
            for u in np.linspace(0, 1, 60):
                y = front + E["cowl"] * u
                lz = lower_surface_z(side, x, y, HUNG_AXES)
                if lz is not None:
                    zs.append(lz - r * 1.0)
            axis_z = min(zs) - E["crown_gap"]
            ENGINES.append(dict(side=side, x=x, front=front, axis_z=axis_z, num=2 * n + (1 if side > 0 else 2)))

def build_engine(e):
    E = SPEC["engines"]
    side, x = e["side"], e["x"]
    p0 = Vector((side * x, e["front"], e["axis_z"]))
    donor = 1 if side > 0 else 2
    fan = next(o for o in CENT if o.name == f"fan_{donor}")
    nacelle = next(o for o in CENT if o.name == f"nacelle_{donor}")
    anchor = fan.matrix_world.translation.copy()
    anchor.y = min(p.y for p in mesh_points(nacelle))
    e["fan"] = p0 + fan.matrix_world.translation - anchor
    for name, material in (("fan", DARK), ("nozzle", DARK)):
        source = next(o for o in CENT if o.name == f"{name}_{donor}")
        bm = bmesh.new()
        bm.from_mesh(source.data)
        bm.transform(Matrix.Translation(p0 - anchor) @ source.matrix_world)
        for face in bm.faces:
            face.material_index = 0
        add(f"{name}_{e['num']}", bm, material)
    # Start from the uncut UltraFan wall, not the breakaway hull cut for the Centurion's strut and pylon.
    origin = e["fan"] - Vector((0, engines.FAN_A, 0))
    shell = surface.Part(f"nacelle_{e['num']}", ("skin",))
    tags = {band: ("skin" if band in ("lip", "cowl", "sleeve", "liner") else "jet_mechanical", 0)
            for _, _, band, _ in engines.WALL}
    engines.nacelle_wall(shell, origin, tags)
    shell.bm.normal_update()
    wall = BVHTree.FromBMesh(shell.bm)
    engines.revolve(shell, origin, engines.CORE_HUB, 32, [("jet_mechanical", 0)] * (len(engines.CORE_HUB) - 1))
    engines.revolve(shell, origin, [(r, a) for r, a, _ in engines.SPLITTER], engines.SPLITTER_SEG,
                    [tags[b] for _, _, b in engines.SPLITTER], loop=True)
    engines.ogvs(CENT_SPEC, shell, origin, "jet_mechanical")
    e["ports"] = [socket(shell.bm, wall, origin, e, face) for face in (-1, 1)]
    add(shell.name, shell.bm, SKIN).data.materials.append(DARK)
    r, c = E["od"] / 2, E["cowl"]
    # The pylon: a slender vertical aerofoil from the cowl's crown up into the wing's lower skin, running from a third
    # of the cowl to behind the wing's trailing edge.
    y0 = e["front"] + 0.30 * c
    y1 = le_at(side, x).y + chord(x) * CDIR.y * 0.92
    rings = []
    for z in (e["axis_z"] + r * 0.9, (lower_surface_z(side, x, (y0 + y1) / 2) or e["axis_z"] + r + 0.5) + 0.25):
        sec = section(Vector((side * x, y0, z)), y1 - y0, 0.11, Vector((0, 1, 0)), Vector((1, 0, 0)), 0.0)
        rings.append(sec)
    bm = bmesh.new()
    loft(bm, rings)
    add(f"pylon_{e['num']}", bm, SKIN)

def strut_line(side):
    """The strut's root on the body, its hubs at each engine's semi-span (on the inboard engine's axis) and its node on
    the wing's lower skin."""
    S = SPEC["strut"]
    node_x = S["node_frac"] * X_FIXED_END
    y = le_at(side, node_x).y + S["node_chord"] * chord(node_x) * CDIR.y
    node = Vector((side * node_x, y, lower_surface_z(side, node_x, y)))
    e = next(e for e in ENGINES if e["side"] == side and e["x"] == SPEC["engines"]["x"][0])
    hub = Vector((side * e["x"], e["front"] + S["through_u"] * SPEC["engines"]["cowl"], e["axis_z"] + S["through_dz"]))
    d = (hub - node).normalized()
    a, b = 0.0, 0.0
    while not inside_body(hub + d * b):
        a, b = b, b + 0.25
        if b > 40:
            raise SystemExit(f"strut line misses the body: node {tuple(round(v, 2) for v in node)} hub {tuple(round(v, 2) for v in hub)}")
    for _ in range(40):
        m = (a + b) / 2
        a, b = (a, m) if inside_body(hub + d * m) else (m, b)
    root = hub + d * (b + 0.4)
    hubs = [root.lerp(node, (x - abs(root.x)) / (abs(node.x) - abs(root.x))) for x in SPEC["engines"]["x"]]
    return root, hubs, node

def strut_section(p, axis, c, t):
    """A strut section round p, its chord in the flow direction squared off against the member's axis."""
    cd = (FLOW - axis * axis.dot(FLOW)).normalized()
    td = axis.cross(cd).normalized()
    return section(p - cd * (0.4 * c), c, t / c, cd, td, 0.0)

def socket(bm, wall, origin, e, face):
    """Land each column on the actual tapered wall. The seat and the member share that perimeter."""
    side = e["side"]
    root, hubs, node = strut_line(side)
    hub = hubs[SPEC["engines"]["x"].index(e["x"])]
    ax = (node - root).normalized()
    p = hub + ax * (face * 1.9 / abs(ax.x))
    # The swept line runs off the bypass nozzle aft on the outer engines. Narrow the shoe between
    # the guide vanes and the nozzle lip, keeping the full section on the free span.
    s = SPEC["strut"]
    front = max(origin.y + 2.65, p.y - 0.4 * s["chord"])
    rear = min(origin.y + 7.12, p.y + 0.6 * s["chord"])
    c = max(1.8, rear - front)
    p.y = rear - 0.6 * c
    out = Vector((side * face, 0, 0))

    def land(k, kt, rise):
        ring = strut_section(p, out * face, c * k, s["thick"] * kt)
        return [wall.ray_cast(q + 2 * out, -out)[0] + out * rise for q in ring]

    rings = [land(k, kt, h) for k, kt, h in ((1.12, 1.55, -0.025), (1.12, 1.55, 0.02),
                                             (1.09, 1.42, 0.055), (1.02, 1.08, 0.055),
                                             (1.02, 1.08, -0.025))]
    e.setdefault("socket_rims", {})[face] = [(q.y, q.z) for q in rings[0]]
    loft(bm, rings, loop=True)
    return [land(k, kt, h) for k, kt, h in ((1.05, 1.18, -0.02), (1.05, 1.18, 0.06),
                                            (1.01, 1.04, 0.15), (1, 1, 0.32))]

def build_strut(side):
    """Four free spans. As on the Centurion the collars stop in the wall, clear of the bypass duct."""
    S = SPEC["strut"]
    s = "L" if side > 0 else "R"
    root, hubs, node = strut_line(side)
    ax, length = (node - root).normalized(), (node - root).length
    d_hubs = [(h - root).length for h in hubs]
    sec = lambda d, k=1.0, kt=1.0: strut_section(root + ax * d, ax, S["chord"] * k, S["thick"] * kt)
    flare = lambda d: 1 + 0.45 * max(0.0, 1 - d / 2.6) ** 2
    ports = [e["ports"] for e in ENGINES if e["side"] == side]
    fit = lambda d: 1.0 - (1 - S["fit_chord"] / S["chord"]) * max(0.0, 1 - d / 2.5) ** 1.5
    ends = [0.0] + d_hubs + [length]
    for k, (d0, d1) in enumerate(zip(ends, ends[1:])):
        rings = ports[k - 1][1][:] if k else [sec(-0.6, 1.45, 1.45)]
        if k == 0:
            rings += [sec(t * d1, flare(t * d1), flare(t * d1)) for t in (0.0, 0.03, 0.08, 0.16, 0.3, 0.5)]
        if k < len(hubs):
            rings += ports[k][0][::-1]
        else:
            rings.append(sec(d0 + 0.5 * (d1 - d0)))
            rings += [sec(length - d, fit(d), 0.5 + 0.5 * min(1.0, d / 1.2)) for d in (2.5, 1.8, 1.2, 0.7, 0.35, 0.1)]
            foot = sec(length, fit(0.0), 0.5)
            rings.append([Vector((p.x, p.y, (lower_surface_z(side, abs(p.x), p.y) or p.z) + 0.03)) for p in foot])
        bm = bmesh.new()
        loft(bm, rings)
        add(f"strut_{('inner', 'middle1', 'middle2', 'outer')[k]}_{s}", bm, STRUT)
    return root, node

def build_sponson(side):
    S = SPEC["sponson"]
    rings = []
    for s in np.linspace(S["from"], S["to"], 30):
        u = (s - S["from"]) / (S["to"] - S["from"])
        f = math.sqrt(max(0.0, 1 - ((0.22 - u) / 0.22) ** 2)) if u < 0.22 else (1 - ((u - 0.62) / 0.38) ** 1.8 if u > 0.62 else 1.0)
        f = max(f, 0.04)
        cx = side * (S["x"] - (0.9 * (1 - f) if u > 0.62 else 0.6 * (1 - f)))
        cz = S["z"] + (1.2 * (1 - f) if u > 0.62 else 0.0)
        rings.append([Vector((cx + S["half_w"] * f * math.sin(2 * math.pi * i / 28), s, cz + S["half_h"] * f * math.cos(2 * math.pi * i / 28)))
                      for i in range(28)])
    bm = bmesh.new()
    loft(bm, rings)
    add(f"sponson_{'L' if side > 0 else 'R'}", bm, SKIN)

def build_gear(extension_unused=None):
    G = SPEC["gear"]
    for side in (1, -1):
        s = "L" if side > 0 else "R"
        bm = bmesh.new()
        for dy in G["axles"]:
            for k in (-1, 1):
                cx = side * (G["track"] / 2 + k * 0.38)
                c = Vector((cx, G["main_station"] + dy, G["wheel_r"]))
                prof = [(0.0, -G["wheel_w"] / 2), (G["wheel_r"] * 0.92, -G["wheel_w"] / 2), (G["wheel_r"], -G["wheel_w"] * 0.3),
                        (G["wheel_r"], G["wheel_w"] * 0.3), (G["wheel_r"] * 0.92, G["wheel_w"] / 2), (0.0, G["wheel_w"] / 2)]
                revolve(bm, prof, c, Vector((1, 0, 0)), 24)
        add(f"wheel_{s}M", bm, DARK)
        bm = bmesh.new()
        top = Vector((side * SPEC["sponson"]["x"], G["main_station"], SPEC["sponson"]["z"]))
        foot = Vector((side * G["track"] / 2, G["main_station"], G["wheel_r"]))
        revolve(bm, [(0.0, 0.0), (0.22, 0.0), (0.22, (foot - top).length), (0.0, (foot - top).length)], top, foot - top, 12)
        revolve(bm, [(0.0, -2.3), (0.16, -2.3), (0.16, 2.3), (0.0, 2.3)], foot, Vector((0, 1, 0)), 12)
        add(f"gear_{s}M", bm, DARK)
    bm = bmesh.new()
    for k in (-1, 1):
        c = Vector((k * 0.36, G["nose_station"], G["nose_wheel_r"]))
        revolve(bm, [(0.0, -0.22), (G["nose_wheel_r"], -0.2), (G["nose_wheel_r"], 0.2), (0.0, 0.22)], c, Vector((1, 0, 0)), 22)
    w, crown, belly, mid = body_profile(G["nose_station"])
    revolve(bm, [(0.0, 0.0), (0.17, 0.0), (0.17, belly + 0.2 - G["nose_wheel_r"]), (0.0, belly + 0.2 - G["nose_wheel_r"])],
            Vector((0, G["nose_station"], G["nose_wheel_r"])), Vector((0, 0, 1)), 12)
    add("gear_F", bm, DARK)

def end_round(d, d_end, run):
    """The chord fraction left at d as a panel's end rounds off over its last run metres to d_end."""
    g = max(0.0, (d - (d_end - run)) / run)
    return math.sqrt(max(0.02, 1 - g * g))

def tail_panel(name, ds, le, chord, out, side, tc, k, material, t0=0.0, t1=1.0, cdir=lambda d: Vector((0, 1, 0))):
    """A straight-tapered panel lofted through sections at ds along out; chord(d) is measured along Y and cdir(d) is the
    chord's direction (+Y unless given); k(d) rounds its ends."""
    rings = []
    for d in ds:
        cd = cdir(d)
        tdir = cd.cross(out).normalized() * -side
        c, f = chord(d) / cd.y, k(d)
        rings.append(section(le(d) + cd * (c * 0.75 * (1 - f)), c * f, tc, cd, tdir, 0.0, t0, t1))
    bm = bmesh.new()
    loft(bm, rings)
    add(name, bm, material)

def fin_out(side):
    a = math.radians(SPEC["fin"]["cant"])
    return Vector((side * math.sin(a), 0, math.cos(a)))

def fin_root_x(station):
    F = SPEC["fin"]
    return skin_x(station, F["root_z"]) - F["bury"]

def fin_le(side, d):
    F = SPEC["fin"]
    root = Vector((side * fin_root_x(F["root_station"]), F["root_station"], F["root_z"]))
    return root + fin_out(side) * d + Vector((0, d * math.tan(math.radians(F["le_sweep"])), 0))

def fin_chord(d):
    F = SPEC["fin"]
    return F["root_chord"] + (F["tip_chord"] - F["root_chord"]) * d / F["span"]

def fin_cdir(side, d):
    """The root rib follows the narrowing tail cone, so the whole rib stays buried; the inward run fades out to the tip,
    keeping the hinge straight."""
    F = SPEC["fin"]
    te_in = (fin_root_x(F["root_station"]) - fin_root_x(F["root_station"] + F["root_chord"])) * (1 - d / F["span"])
    return Vector((-side * te_in, fin_chord(d), 0)).normalized()

def tail_joint(side):
    """Where the stabiliser meets the fin: halfway up the fin's leading edge."""
    return fin_le(side, SPEC["fin"]["span"] / 2)

def stab_cdir(side, x):
    """The chord turns from straight aft at the root to the fin's chord line at the tip, so the tip section lies in the
    fin and nothing of the stabiliser shows outboard of it."""
    return Vector((0, 1, 0)).lerp(fin_cdir(side, SPEC["fin"]["span"] / 2), x / tail_joint(1).x).normalized()

def stab_le(side, x):
    S, j = SPEC["stab"], tail_joint(1)
    return Vector((side * x, S["root_station"] + (j.y - S["root_station"]) * x / j.x, j.z))

def stab_chord(x):
    S, j = SPEC["stab"], tail_joint(1)
    return S["root_chord"] + (fin_chord(SPEC["fin"]["span"] / 2) - S["root_chord"]) * x / j.x

def build_tail(side):
    """The stabiliser's root runs to the centreline inside the tail cone and its tip ends on the fin's mid-plane."""
    F, S = SPEC["fin"], SPEC["stab"]
    s = "L" if side > 0 else "R"
    out, span_x = fin_out(side), Vector((side, 0, 0))
    half, sp = F["span"] / 2, F["span"]
    ds = list(np.linspace(0.0, sp - 1.2, 9)) + [sp - 0.8, sp - 0.45, sp - 0.2, sp - 0.05]
    cd = lambda d: fin_cdir(side, d)
    for label, a, b, end in (("base", 0, half + 0.4, 1), ("mid", half + 0.4, sp - 1.25, F["hinge"]),
                              ("cap", sp - 1.25, sp - 0.05, 1)):
        tail_panel(f"fin_{label}_{s}", [a, *[d for d in ds if a < d < b], b], lambda d: fin_le(side, d), fin_chord,
                   out, side, F["thick"], lambda d: end_round(d, sp, 1.2), SKIN, t1=end, cdir=cd)
    tail_panel(f"rudder_{s}", (half + 0.4, sp - 1.25), lambda d: fin_le(side, d), fin_chord, out, side, F["thick"] * 1.12,
               lambda d: 1.0, SURF, F["hinge"], 1.0, cdir=cd)
    xj = tail_joint(1).x
    sc = lambda x: stab_cdir(side, x)
    for label, a, b, end in (("base", 0, 2.2, 1), ("mid", 2.2, xj - 0.6, S["hinge"]), ("cap", xj - 0.6, xj, 1)):
        tail_panel(f"stab_{label}_{s}", np.linspace(a, b, 5), lambda x: stab_le(side, x), stab_chord, span_x,
                   side, S["thick"], lambda x: 1.0, SKIN, t1=end, cdir=sc)
    tail_panel(f"elevator_{s}", (2.2, xj - 0.6), lambda x: stab_le(side, x), stab_chord, span_x, side, S["thick"] * 1.12,
               lambda x: 1.0, SURF, S["hinge"], 1.0, cdir=sc)

def skin_x(s, z):
    """The skin's half width at station s and height z (0 outside the section)."""
    w, crown, belly, mid = body_profile(s)
    h = (crown - mid) if z >= mid else (mid - belly)
    c = max(-1.0, min(1.0, (z - mid) / h))
    return w * math.sqrt(1 - c * c)

def skin_point(s, a):
    """The skin point at station s, a degrees from the top (positive toward +X), and its outward normal."""
    w, crown, belly, mid = body_profile(s)
    r = math.radians(a)
    h = (crown - mid) if math.cos(r) >= 0 else (mid - belly)
    p = Vector((w * math.sin(r), s, mid + h * math.cos(r)))
    n = Vector((math.sin(r) / w, 0.0, math.cos(r) / h)).normalized()
    return p, n

GRAFT_PARTS = ("radome", "cockpit", "nose_hatch_L", "nose_hatch_R", "nose_door_visible", "geardoor_FL_visible",
               "geardoor_FR_visible")

def nose_point(co):
    """A Centurion point (its station on y) at the MRB-150's nose scale."""
    return Vector((co.x * K_NOSE, co.y * K_NOSE, co.z * K_NOSE + DZ_NOSE))

def build_nose():
    """The Centurion's shipped radome, cockpit, hatches and nose gear doors, scaled uniformly; the cockpit's glass faces
    become "glazing"."""
    for name in GRAFT_PARTS:
        o = next(c for c in CENT if c.name == name)
        Mb = Matrix(o["base"]) if "base" in o else o.matrix_world
        for part, keep_glass in ((name if name != "cockpit" else "nose", False), ("glazing", True)):
            if keep_glass and name != "cockpit":
                continue
            bm = bmesh.new()
            bm.from_mesh(o.data)
            for v in bm.verts:
                v.co = nose_point(Mb @ v.co)
            glass = [i for i, m in enumerate(o.data.materials) if m and m.name.split(".")[0] == "glass"]
            bmesh.ops.delete(bm, geom=[f for f in bm.faces if (f.material_index in glass) != keep_glass], context="FACES")
            for f in bm.faces:
                f.material_index = 0
            add(part, bm, GLASS if keep_glass else SKIN, sharp=False)

def skin_strip(bm, pts, width=0.04):
    """A panel line: a thin strip on the skin through the given skin points and normals."""
    for side in (1, -1):
        vs = []
        for k, (p, nn) in enumerate(pts):
            a, b = pts[max(k - 1, 0)][0], pts[min(k + 1, len(pts) - 1)][0]
            tg = Vector((side * (b.x - a.x), b.y - a.y, b.z - a.z))
            nv = Vector((side * nn.x, nn.y, nn.z))
            bi = nv.cross(tg).normalized() * width / 2
            q = Vector((side * p.x, p.y, p.z)) + nv * 0.008
            vs.append((bm.verts.new(q - bi), bm.verts.new(q + bi)))
        for (a0, a1), (b0, b1) in zip(vs, vs[1:]):
            bm.faces.new((a0, a1, b1, b0))

def build_panel_lines():
    """Panel lines so the skin reads at its size: the joint behind the grafted cockpit, body section joints and a splice
    line along each side."""
    bm = bmesh.new()
    for s in [GRAFT] + [float(s) for s in np.arange(B["full_from"] + 4.0, B["tail_from"], 5.28)]:
        skin_strip(bm, [skin_point(s, a) for a in np.linspace(0.0, 180.0, 61)])
    skin_strip(bm, [skin_point(s, 72.0) for s in np.linspace(GRAFT, B["tail_from"], 60)])
    add("panel_lines", bm, LINE, smooth=False)

def build_bays():
    Bz = SPEC["bays"]
    for i, (s0, s1) in enumerate(Bz["stations"], 1):
        floor = bay_floor((s0, s1))
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        gap = 0.08 if i in (1, 3) else 0.0
        for v in bm.verts:
            v.co = Vector((v.co.x * Bz["w"], s0 + (v.co.y + 0.5) * (s1 - s0 - gap), floor + (v.co.z + 0.5) * Bz["h"]))
        add(f"bay_{i}", bm, BAYMATS[(i - 1) // 2], "Bays", smooth=False)

# ---------- the Centurion ----------
def axes_matrix(ax):
    r, u, f = (np.array(ax[k]) for k in ("right", "up", "forward"))
    to_b = lambda w: np.array([-w[0], -w[2], w[1]])
    return np.column_stack([to_b(-r), to_b(-f), to_b(u)])

def import_centurion():
    exp = CENTURION + "/art/export"
    parts = json.load(open(exp + "/blockout.json"))["parts"]
    objs = []
    glass = []
    for f in sorted(glob.glob(exp + "/*.fbx")):
        name = os.path.basename(f)[:-4]
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=f)
        for o in [o for o in bpy.data.objects if o not in before]:
            if o.name != name or o.type != "MESH" or name not in parts:
                bpy.data.objects.remove(o); continue
            p = parts[name]
            M4 = np.array(o.matrix_world)
            Rm = axes_matrix(p["axes_unity"])
            A = Rm @ M4[:3, :3]
            t = np.array(p["pivot_blender"]) + Rm @ M4[:3, 3]
            T = np.eye(4); T[:3, :3] = A; T[:3, 3] = t
            o.matrix_world = Matrix(T.tolist())
            for c in list(o.users_collection): c.objects.unlink(o)
            coll("Centurion").objects.link(o)
            objs.append(o)
    bpy.context.view_layer.update()
    low = min((o.matrix_world @ Vector(c)).z for o in objs if o.name.startswith("wheel_") for c in o.bound_box)
    for o in objs:
        o.matrix_world = Matrix.Translation((0, 22.475, -low)) @ o.matrix_world
    bpy.context.view_layer.update()
    for o in objs:
        for m in o.data.materials:
            if m is None: continue
            base = m.name.split(".")[0]
            m.diffuse_color = {"glass": (0.05, 0.07, 0.10, 1), "jet_mechanical": (0.2, 0.2, 0.22, 1),
                               "Centurion_gear": (0.18, 0.18, 0.19, 1)}.get(base, (0.62, 0.66, 0.74, 1))
    ck = next(o for o in objs if o.name == "cockpit")
    me_ = ck.data
    gi = [i for i, m in enumerate(me_.materials) if m and m.name.split(".")[0] == "glass"]
    Mw = ck.matrix_world
    Nw = Mw.to_3x3().inverted().transposed()
    verts = [Mw @ v.co for v in me_.vertices]
    normals = [(Nw @ v.normal).normalized() for v in me_.vertices]
    faces = [list(p.vertices) for p in me_.polygons if p.material_index in gi]
    glass.append((ck, faces, verts, normals))
    return objs, glass

def inside_ring(side, x, z):
    """Whether (x, z) lies inside the right half section given by its skin points (x >= 0), by the skin's width at z."""
    pts = sorted(side, key=lambda q: q.z)
    for a, b in zip(pts, pts[1:]):
        if a.z <= z <= b.z and b.z > a.z:
            return x <= a.x + (b.x - a.x) * (z - a.z) / (b.z - a.z)
    return False

def world_bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    return Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))), \
        Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))

def mesh_points(o):
    M = o.matrix_world
    return [M @ v.co for v in o.data.vertices]

# ---------- build ----------
CENT, CENT_GLASS = import_centurion()
GRAFT = K_NOSE * max((c.matrix_world @ Vector(b)).y for c in CENT if c.name == "cockpit" for b in c.bound_box)


print("centurion imported %.1fs" % (time.time() - T0))

def build_mrb(extension):
    for name in list(OBJ):
        o = OBJ.pop(name)
        bpy.data.objects.remove(o)
    ENGINES.clear()
    build_fuselage()
    build_fairing()
    place_engines()
    for e in ENGINES:
        build_engine(e)
    for side in (1, -1):
        build_wing(side)
        for k in (1, 2, 3):
            build_stage(side, k, extension)
        build_surfaces(side)
        build_sponson(side)
        build_strut(side)
        build_tail(side)
    build_gear()
    build_bays()
    build_nose()
    build_panel_lines()

build_mrb(0.0)
bpy.context.view_layer.update()
MRB = [o for n, o in OBJ.items() if not n.startswith("bay_")]

# ---------- measure ----------
def tail_strike():
    """The pitch angle about the aft axle's ground contact at which the first part aft of it touches the ground, and
    which part and station that is (gear and wheels excluded)."""
    G = SPEC["gear"]
    pivot = G["main_station"] + max(G["axles"])
    worst, at = 90.0, None
    for n, o in OBJ.items():
        if n.startswith(("bay_", "gear_", "wheel_", "glazing")):
            continue
        for p in mesh_points(o):
            dist = p.y - pivot
            if dist > 0.5:
                a = math.degrees(math.atan2(p.z, dist))
                if a < worst:
                    worst, at = a, (n, round(p.y, 2))
    return round(worst, 2), at

def balance():
    """CG and neutral point estimates for the concept, which has no weights yet. CG: a loaded bomber's usual mass split,
    each group at its own station. Neutral point: wing plus tail, the tail's pitch area being the stabiliser plus the
    fins' planform times cos^2 of their cant, at tail efficiency 0.9, lift slope ratio 0.8 and downwash gradient 0.35,
    less the body's destabilising shift (Perkins and Hage, K_f 0.02)."""
    G, S, F = SPEC["gear"], SPEC["stab"], SPEC["fin"]
    ss = np.linspace(0.0, L, 300)
    area = np.array([math.pi * body_profile(s)[0] * (body_profile(s)[1] - body_profile(s)[2]) / 2 for s in ss])
    body_y = float(np.trapezoid(area * ss, ss) / np.trapezoid(area, ss))
    mac_le = le_at(1, X_MAC).y
    at_chord = lambda f: mac_le + f * MAC * CDIR.y
    def panel_ac(c0, ct, span, le):
        lam = ct / c0
        mac = 2 / 3 * c0 * (1 + lam + lam * lam) / (1 + lam)
        return span * (c0 + ct) / 2, le(span / 3 * (1 + 2 * lam) / (1 + lam)).y + 0.25 * mac
    xj = tail_joint(1).x
    s_area, s_ac = panel_ac(S["root_chord"], stab_chord(xj), xj, lambda x: stab_le(1, x))
    f_area, f_ac = panel_ac(F["root_chord"], F["tip_chord"], F["span"], lambda d: fin_le(1, d))
    s_area, f_area = 2 * s_area, 2 * f_area
    groups = {"body": (0.20, body_y), "flight_deck": (0.03, NOSE["eye"][0] * K_NOSE),
              "wing": (0.17, at_chord(0.40)), "engines": (0.08, float(np.mean([e["front"] + 0.45 * SPEC["engines"]["cowl"] for e in ENGINES]))),
              "tail": (0.025, (s_area * s_ac + f_area * f_ac) / (s_area + f_area)),
              "nose_gear": (0.006, G["nose_station"]), "main_gear": (0.034, G["main_station"]),
              "fuel": (0.30, at_chord(0.35)), "payload": (0.15, float(np.mean([(a + b) / 2 for a, b in SPEC["bays"]["stations"]])))}
    def cg(skip=()):
        g = [v for k, v in groups.items() if k not in skip]
        return sum(f * y for f, y in g) / sum(f for f, y in g)
    sw = 2 * float(np.trapezoid([chord(x) for x in np.linspace(0, X_FIXED_END, 200)], np.linspace(0, X_FIXED_END, 200)))
    ar = (2 * X_FIXED_END) ** 2 / sw
    a_w = 2 * math.pi * ar / (2 + math.sqrt(4 + ar * ar * (1 + math.tan(SW) ** 2)))
    pitch_tail = s_area + f_area * math.cos(math.radians(F["cant"])) ** 2
    tail_ac = (s_area * s_ac + f_area * math.cos(math.radians(F["cant"])) ** 2 * f_ac) / pitch_tail
    k = 0.9 * 0.8 * (1 - 0.35)
    x_np = (sw * at_chord(0.25) + k * pitch_tail * tail_ac) / (sw + k * pitch_tail) - 0.02 * (2 * R) ** 2 * L / (sw * a_w / 57.3)
    out = {"assumed_mass_split": {k2: v[0] for k2, v in groups.items()}, "group_stations": {k2: round(v[1], 2) for k2, v in groups.items()},
           "mac_le_station": round(mac_le, 2), "neutral_point_station": round(x_np, 2), "tail_pitch_area_m2": round(pitch_tail, 1),
           "stab_area_m2": round(s_area, 1), "fin_area_m2": round(f_area, 1), "wing_area_m2": round(sw, 1),
           "wing_ac_station": round(at_chord(0.25), 2), "tail_ac_station": round(tail_ac, 2), "tail_factor": round(k, 3),
           "body_shift_m": round(0.02 * (2 * R) ** 2 * L / (sw * a_w / 57.3), 2), "mac_m": round(MAC * CDIR.y, 3)}
    for name, skip in (("loaded", ()), ("after_release", ("payload",)), ("no_fuel_no_payload", ("payload", "fuel"))):
        y = cg(skip)
        out[name] = {"cg_station": round(y, 2), "cg_pct_mac": round(100 * (y - mac_le) / (MAC * CDIR.y), 1),
                     "static_margin_pct_mac": round(100 * (x_np - y) / (MAC * CDIR.y), 1),
                     "nose_gear_load_pct": round(100 * (G["main_station"] - y) / (G["main_station"] - G["nose_station"]), 1),
                     "tipback_deg": round(math.degrees(math.atan2(G["main_station"] - y, ZC)), 1)}
    return out

def le_line(points, x):
    """The leading edge's station at spanwise x, from a wing mesh's points near x."""
    return min(p.y for p in points if abs(abs(p.x) - x) < 0.3)

def metrics(extension_objs=None):
    lo, hi = world_bounds(MRB)
    clo, chi = world_bounds(CENT)
    m = {}
    m["length_m"] = round(hi.y - lo.y, 2)
    m["span_retracted_m"] = round(hi.x - lo.x, 2)
    m["height_m"] = round(hi.z - min(0.0, lo.z), 2)
    m["centurion"] = {"length_m": round(chi.y - clo.y, 2), "span_m": round(chi.x - clo.x, 2), "height_m": round(chi.z, 2)}
    m["body"] = {"diameter_m": 2 * R, "crown_m": CROWN, "belly_m": B["bottom"]}
    m["span_extended_m"] = round(hi.x - lo.x + 6 * STG["travel"] * SPAN_D.x, 2)
    m["hangar"] = {"door_margin_each_m": round((SPEC["hangar"]["door"] - m["span_retracted_m"]) / 2, 2),
                   "nose_tail_margin_each_m": round((SPEC["hangar"]["depth"] - m["length_m"]) / 2, 2),
                   "under_beam_m": round(SPEC["hangar"]["beam"] - m["height_m"], 2)}
    m["wing"] = {"mac_m": round(MAC, 2), "mac_semispan_m": round(X_MAC, 2), "root_qc_station": round(ROOT_QC_Y, 2),
                 "root_le_station": round(le_at(1, 0).y, 2), "root_te_station": round(le_at(1, 0).y + chord(0) * CDIR.y, 2),
                 "area_retracted_m2": round(2 * float(np.trapezoid([chord(x) for x in np.linspace(0, X_FIXED_END, 200)], np.linspace(0, X_FIXED_END, 200))), 1),
                 "stage_chords_m": STG["chord"], "travel_m": STG["travel"],
                 "root_le_frac": round((le_at(1, 0).y - lo.y) / (hi.y - lo.y), 3)}
    # The Centurion's root leading edge, extrapolated along its sweep to the centreline, as a fraction of its length.
    cw = mesh_points(next(o for o in CENT if o.name == "wing_root_L"))
    x1 = min(abs(p.x) for p in cw) + 0.2
    x2 = x1 + 3.0
    y1, y2 = le_line(cw, x1), le_line(cw, x2)
    m["centurion"]["wing_root_le_frac"] = round((y1 - x1 * (y2 - y1) / (x2 - x1) - clo.y) / (chi.y - clo.y), 3)
    m["balance"] = balance()
    # Each bay's clear box inside the round body, with the skin's corners measured.
    fits = []
    for i, (s0, s1) in enumerate(SPEC["bays"]["stations"], 1):
        bo = OBJ[f"bay_{i}"]
        pts = mesh_points(bo)
        margin = min(min((1 - ((p.x / body_profile(p.y)[0]) ** 2 + ((p.z - body_profile(p.y)[3]) / ((body_profile(p.y)[1] - body_profile(p.y)[3]) if p.z >= body_profile(p.y)[3] else (body_profile(p.y)[3] - body_profile(p.y)[2]))) ** 2)) for p in pts), 1.0)
        corner = min(R - math.hypot(p.x, p.z - ZC) for p in pts if B["full_from"] <= p.y <= B["tail_from"]) if s0 >= B["full_from"] else None
        fits.append({"bay": i, "stations": [s0, s1], "inside": margin >= 0, "corner_skin_m": round(corner, 3) if corner is not None else None,
                     "floor_z": round(min(p.z for p in pts), 2), "roof_z": round(max(p.z for p in pts), 2)})
    m["bays"] = fits
    # The front bay's forward corners sit in the nose's taper: report the clearance there too.
    def box_clear(i):
        """The bay box's least clearance to the built skin: each corner against the ring at its station."""
        pts = mesh_points(OBJ[f"bay_{i}"])
        worst = 9.0
        for p in pts:
            rg = ring(p.y, n=256)
            side = [q for q in rg if q.x >= 0]
            worst = min(worst, min((Vector((q.x, q.z)) - Vector((abs(p.x), p.z))).length for q in side)
                        * (1 if inside_ring(side, abs(p.x), p.z) else -1))
        return round(worst, 3)

    m["bay_skin_clearance_m"] = {f"bay_{i}": box_clear(i) for i in range(1, 5)}
    G = SPEC["gear"]
    m["gear"] = {"main_station": G["main_station"], "nose_station": G["nose_station"], "track_m": G["track"],
                 "wheelbase_m": G["main_station"] - G["nose_station"]}
    m["tail_strike_deg"], m["tail_strike_at"] = tail_strike()
    m["engines"] = [{"num": e["num"], "x": e["side"] * e["x"], "intake_station": round(e["front"], 2), "axis_z": round(e["axis_z"], 2),
                     "ground_clearance_m": round(e["axis_z"] - SPEC["engines"]["od"] / 2, 2)} for e in ENGINES]
    root, hubs, node = strut_line(1)
    m["strut"] = {"root": [round(v, 2) for v in root], "hubs": [[round(v, 2) for v in h] for h in hubs],
                  "node": [round(v, 2) for v in node], "node_frac_of_fixed_half_span": SPEC["strut"]["node_frac"],
                  "centurion_node_frac": round(19.4 / 21.8, 2), "chord_m": SPEC["strut"]["chord"],
                  "thick_m": SPEC["strut"]["thick"],
                  "outboard_hub_above_axis_m": round(hubs[-1].z - next(e for e in ENGINES if e["side"] == 1 and e["x"] == SPEC["engines"]["x"][-1])["axis_z"], 2)}
    m["glazing"] = {}
    es, ez = (v * K_NOSE for v in NOSE["eye"])
    ez += DZ_NOSE
    m["nose"] = {"scale": round(K_NOSE, 4), "graft_station": round(GRAFT, 2), "eye": [round(es, 2), round(ez, 2)],
                 "headroom_m": round(crown_z(es) - ez, 2)}
    return m

M = metrics()
# The glazing's size against the Centurion's: both bounding boxes.
gl = mesh_points(OBJ["glazing"])
cg = CENT_GLASS[0]
cpts = [cg[2][i] for f in cg[1] for i in f]
ext = lambda P: [round(max(p[k] for p in P) - min(p[k] for p in P), 2) for k in range(3)]
M["glazing"]["mrb150_extent_xyz_m"] = ext(gl)
M["glazing"]["centurion_extent_xyz_m"] = ext(cpts)
print(json.dumps(M, indent=1))
json.dump(M, open(OUT + "/metrics.json", "w"), indent=1)

# ---------- render ----------
sc = bpy.context.scene
sh = sc.display.shading
sc.world = bpy.data.worlds.new("w"); sc.world.color = (0.93, 0.93, 0.93)
sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"
ENGINE = arg('--engine', 'eevee')
if ENGINE == "eevee":
    # Lit and glossy, so the sheets judge the shape: a key sun, a soft sky and a glossy skin; the background is laid in
    # after the render so the light grey page does not light the aircraft.
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.film_transparent = True
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.42, 0.45, 0.50, 1); bg.inputs[1].default_value = 0.7
    for name, rot, energy in (("key", (math.radians(50), 0, math.radians(-35)), 1.7), ("rim", (math.radians(70), 0, math.radians(150)), 0.5)):
        ld = bpy.data.lights.new(name, "SUN"); ld.energy = energy; ld.angle = math.radians(8)
        lo_ = bpy.data.objects.new(name, ld); lo_.rotation_euler = rot; sc.collection.objects.link(lo_)
    for m in bpy.data.materials:
        m.use_nodes = True
        pb = next((n_ for n_ in m.node_tree.nodes if n_.type == "BSDF_PRINCIPLED"), None)
        if pb is None: continue
        if not pb.inputs["Base Color"].is_linked:
            pb.inputs["Base Color"].default_value = m.diffuse_color
        glassy = m.name.split(".")[0] in ("MRB150_glass", "glass")
        pb.inputs["Roughness"].default_value = 0.08 if glassy else 0.42
        pb.inputs["Metallic"].default_value = 0.0
    sc.eevee.taa_render_samples = 32
else:
    sc.render.engine = "BLENDER_WORKBENCH"
    sh.light = "STUDIO"; sh.color_type = "MATERIAL"; sh.show_cavity = False
    sh.show_object_outline = True; sh.object_outline_color = (0.12, 0.12, 0.12)
    sh.show_specular_highlight = True
    try: sc.display.render_aa = "16"
    except Exception: pass
    sc.render.film_transparent = False
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.clip_end = 5000

GROUND = mat("ground_line", (0.3, 0.3, 0.3, 1))
def ground_line(name, y0, y1, x, z):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((x + v.co.x * 0.05, y0 + (v.co.y + 0.5) * (y1 - y0), z - 0.06 + v.co.z * 0.12))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); coll("Guides").objects.link(o); me.materials.append(GROUND)
    return o

def place_centurion(offset):
    for o in CENT:
        o["base"] = o.get("base") or [list(r) for r in o.matrix_world]
        o.matrix_world = Matrix.Translation(offset) @ Matrix(o["base"])

def look(loc, target, ortho=None, lens=40, res=(RES, int(RES * 0.5625))):
    cam.location = loc
    d = (Vector(target) - Vector(loc)).normalized()
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    if ortho:
        cam.data.type = "ORTHO"; cam.data.ortho_scale = ortho
    else:
        cam.data.type = "PERSP"; cam.data.lens = lens
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100

def show_bays(on):
    COLL["Bays"].hide_render = not on

def render(name):
    sc.render.filepath = OUT + "/" + name + ".png"
    bpy.ops.render.render(write_still=True)
    if sc.render.film_transparent:
        im = bpy.data.images.load(sc.render.filepath)
        px = np.array(im.pixels[:], dtype=np.float32).reshape(-1, 4)
        a = px[:, 3:4]
        px[:, :3] = px[:, :3] * a + 0.93 * (1 - a); px[:, 3] = 1.0
        im.pixels[:] = px.ravel(); im.filepath_raw = sc.render.filepath; im.file_format = "PNG"; im.save()
        bpy.data.images.remove(im)
    print("rendered", name, "%.1fs" % (time.time() - T0))


CENT_SPAN = M["centurion"]["span_m"]
if "top" in VIEWS:
    show_bays(False)
    place_centurion(Vector((-(37.4 + CENT_SPAN / 2 + 8.0), 0, 0)))
    look((-30, 40, 300), (-30, 40, 0), ortho=150)
    cam.rotation_euler = (0, 0, math.pi)
    struts = [o for n, o in OBJ.items() if n.startswith("strut_")]
    for o in struts: o.show_in_front = True  # the truss under the wing, drawn over it so the plan shows where it runs
    render("top")
    for o in struts: o.show_in_front = False
if "top_ext" in VIEWS:
    build_mrb(1.0)
    MRB[:] = [o for n, o in OBJ.items() if not n.startswith("bay_")]
    show_bays(False)
    place_centurion(Vector((-62.0, -10.0, 0)))
    look((0, 30, 400), (0, 30, 0), ortho=205)
    cam.rotation_euler = (0, 0, math.pi)
    render("top_ext")
    build_mrb(0.0)
    MRB[:] = [o for n, o in OBJ.items() if not n.startswith("bay_")]
if "side" in VIEWS:
    show_bays(True)
    place_centurion(Vector((0, 0, 20.0)))
    g1 = ground_line("ground_mrb", -4, 80, -60, 0.0)
    g2 = ground_line("ground_cent", -4, 80, -60, 20.0)
    look((300, 37.5, 14.0), (0, 37.5, 14.0), ortho=86)
    render("side")
    if "side_bays" in VIEWS:
        sh.show_xray = True; sh.xray_alpha = 0.45
        COLL["Centurion"].hide_render = True
        hidden = [o for n, o in OBJ.items() if not (n.startswith(("fuselage", "bay_", "gear_", "wheel_", "glazing")))]
        for o in hidden: o.hide_render = True
        look((300, 37.5, 5.5), (0, 37.5, 5.5), ortho=86, res=(RES, int(RES * 0.32)))
        render("side_bays")
        sh.show_xray = False
        COLL["Centurion"].hide_render = False
        for o in hidden: o.hide_render = False
    bpy.data.objects.remove(g1); bpy.data.objects.remove(g2)
if "side_rotation" in VIEWS:
    show_bays(False)
    COLL["Centurion"].hide_render = True
    G = SPEC["gear"]
    pivot = G["main_station"] + max(G["axles"])
    lines = [ground_line("ground_rot", -4, 80, 60, 0.0)]
    for deg, name in ((9.0, "rot9"), (10.0, "rot10")):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        a = math.radians(deg)
        for v in bm.verts:
            u = (v.co.y + 0.5) * 30.0
            v.co = Vector((60.0 + v.co.x * 0.05, pivot + u * math.cos(a), u * math.sin(a) + v.co.z * 0.08))
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); coll("Guides").objects.link(o)
        me.materials.append(mat(name, (0.85, 0.1, 0.1, 1) if deg == 9.0 else (0.1, 0.35, 0.9, 1)))
        lines.append(o)
    look((300, 52.0, 5.0), (0, 52.0, 5.0), ortho=48, res=(RES, int(RES * 0.42)))
    render("side_rotation")
    for o in lines: bpy.data.objects.remove(o)
    COLL["Centurion"].hide_render = False
if "front" in VIEWS:
    show_bays(False)
    place_centurion(Vector((0, 0, 20.0)))
    look((0, -300, 14.0), (0, 0, 14.0), ortho=86)
    render("front")
if "quarter" in VIEWS:
    show_bays(False)
    place_centurion(Vector((-62.0, -2.0, 0)))
    look((68, -58, 24), (-14, 32, 4), lens=30)
    render("quarter")
if "quarter_rear" in VIEWS:
    show_bays(False)
    place_centurion(Vector((-62.0, 22.0, 0)))
    look((70, 150, 78), (-20, 30, 3), lens=40)
    render("quarter_rear")
if "rear_low" in VIEWS:
    show_bays(False)
    place_centurion(Vector((-40.0, 30.0, 0)))
    look((48, 128, 10), (-6, 58, 6), lens=35)
    render("rear_low")
if "tail_close" in VIEWS:
    show_bays(False)
    COLL["Centurion"].hide_render = True
    j = tail_joint(1)
    look((j.x + 14, j.y + 24, j.z + 3), (j.x - 1, j.y + 2.5, j.z + 0.5), lens=40)
    render("tail_close")
    COLL["Centurion"].hide_render = False
if "nose" in VIEWS:
    show_bays(False)
    place_centurion(Vector((-14.0, 0, 0)))
    look((18, -24, 15), (-6, 8, 6.0), lens=40)
    render("nose")
place_centurion(Vector((0, 0, 0)))
bpy.ops.wm.save_as_mainfile(filepath=OUT + "/mrb150_airframe.blend")
print("done %.1fs" % (time.time() - T0))
