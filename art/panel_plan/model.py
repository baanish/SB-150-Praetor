"""The exported airframe as triangles in the aircraft's frame, each corner with its place on its layout sheet, without Blender."""
import ast, json, math, types
import numpy as np
from no_blender import REPO, Vector, airframe, layout_module

SHEETS = ("nose", "body", "fairing", "wing", "stage", "tail", "nacelle", "truss", "sponson")
m, NS = airframe()
exp = json.load(open(REPO / "art/export/airframe.json"))
dressed = json.load(open(REPO / "art/export/dressed.json"))
FAN_A, SKIRT = 1.02, (2.75, 7.0)
for e, f in zip(sorted(m.ENGINES, key=lambda e: e["num"]), np.array(exp["engines"]).reshape(-1, 3)):
    e["fan"] = Vector((-f[0], 37.45 - f[2], f[1] + 6.05))
m.GRAFT = 10.80
B = "art/blender/mrb150/"


def pick(file, names, extra):
    """These definitions of a script, run on their own."""
    ns = dict(math=math, np=np, Vector=Vector, **extra)
    for node in ast.parse((REPO / B / file).read_text(encoding="utf-8")).body:
        got = getattr(node, "name", None) or (node.targets[0].id if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) else None)
        if got in names:
            exec(compile(ast.Module([node], []), file, "exec"), ns)
    return types.SimpleNamespace(**ns)


def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


eng = types.SimpleNamespace(FAN_A=FAN_A, FAN_NOZZLE_TE=7.60, radial=lambda d: Vector((math.sin(math.radians(d)), 0, math.cos(math.radians(d)))),
                            axis_point=lambda o, r, a, d: Vector((o.x + r * math.sin(math.radians(d)), o.y + a, o.z + r * math.cos(math.radians(d)))))
cowl = pick("cowl.py", {"LIP", "SKIN", "CREST", "KEEL", "SHOULDER", "RAKE", "FLAT", "curve", "PLAIN", "Cowl", "STATIONS"}, dict(engines=eng, smooth=smooth))
body = pick("body.py", {"Hull", "crossed", "RootFairing"}, dict(smooth=smooth))
engine = pick("engine.py", {"Truss", "CHORDS", "SKIRT", "FOOT", "RATIO", "SHARED"}, dict(engines=eng, cowl=cowl, UP=Vector((0, 0, 1))))
fairing = body.RootFairing(m)
hull = fairing.hull
truss = engine.Truss(m)
cowls = truss.cowls()
breaks = truss.breaks()
y_pod = lambda s: 47.0 + (s - 25.5) * 1.2
WELL = [y_pod(s) for s in (23.1, 27.9)]
layout = layout_module(m)


def sheets(mod=layout):
    return dict(body=mod.body_sheet(m), fairing=mod.fairing_sheet(m, fairing.s0, fairing.s1, fairing.SPREAD), wing=mod.wing_sheet(m), stage=mod.stage_sheet(m),
                nacelle=mod.nacelle_sheet(m, cowls), tail=mod.tail_sheet(m), truss=mod.truss_sheet(m, breaks[-1][1] + 1.0, breaks),
                sponson=mod.sponson_sheet(m, (3.85, 2.75), 38.0, 58.0, WELL))


def places(name, tri, n, c):
    """(sheet, metres across, metres up) of a face's corners. tri 3x3, n and c the face's normal and centre."""
    side = 1 if c.x > 0 else -1
    s = SH
    if name.startswith(("wing_root", "wing_outer", "flap", "aileron", "spoiler")):
        k = "wing"
    elif name.startswith("wing_tele"):
        k = "stage"; s[k].at = int(name[9])
    elif name.startswith("nacelle"):
        k = "nacelle"; num = int(name[8]); i = (num - 1) // 2; o = cowls[i].o
        s[k].at = (Vector((side * o.x, o.y, o.z)), side, i)
    elif name.startswith("pylon"):
        k = "truss"; o = cowls[(int(name[6]) - 1) // 2].o; s[k].at = (Vector((side * o.x, o.y, o.z)),)
    elif name.startswith("strut"):
        k = "truss"; f = (side, 1, 1); s[k].at = tuple(Vector([a * b for a, b in zip(v, f)]) for v in (truss.root, truss.axis, truss.along))
    elif name.startswith(("sponson", "geardoor_LM", "geardoor_RM")):
        k = "sponson"
    elif name.startswith(("vtail_tip", "ruddervator_L2", "ruddervator_R2")):
        k = "tail"; s[k].at = "fin"
    elif name.startswith(("vtail", "ruddervator")):
        k = "tail"; s[k].at = "stab"
    elif name.startswith(("cockpit", "radome", "nose", "geardoor_F")):
        return 0, np.zeros((3, 2))
    else:
        k = "body"
        if fairing.s0 < c.y < fairing.s1:
            deg = math.degrees(math.atan2(c.x, c.z - m.body_profile(c.y)[3]))
            if abs(deg) < fairing.SPREAD and fairing.bump(c.y, deg) > -0.005 and hull.distance(c) > 0.0 and fairing.distance(c) < 0.05:
                k = "fairing"
    return SHEETS.index(k), np.array([s[k].project(Vector(p), n, c) for p in tri])


def load():
    P, N, U, S, UV, ID, names = [], [], [], [], [], [], []
    for part in exp["parts"] + dressed["parts"]:
        name = part["name"]
        if "_lod1" in name or name in ("bay_F", "bay_A"):
            continue
        V, W, T = (np.array(part[k], float).reshape(-1, w) for k, w in (("vertices", 3), ("normals", 3), ("uvs", 2)))
        V = np.column_stack([-V[:, 0], 37.45 - V[:, 2], V[:, 1] + 6.05]); W = np.column_stack([-W[:, 0], -W[:, 2], W[:, 1]])
        sets = [(np.array(part["triangles"]).reshape(-1, 3), True)] + [(np.array(t["triangles"]).reshape(-1, 3), False) for t in part.get("trim", [])]
        names.append(name)
        for tris, skin in sets:
            for t in tris:
                p, w, u = V[t], W[t], T[t]
                g = np.cross(p[1] - p[0], p[2] - p[0]); l = np.linalg.norm(g)
                if l < 1e-10: continue
                g /= l
                if g @ w.sum(0) < 0: g = -g
                plain = np.ptp(u, 0).max() < 1e-6
                if skin and not plain:
                    k, at = places(name, p, Vector(g), Vector(p.mean(0)))
                else:
                    k, at = -1, np.zeros((3, 2))
                P.append(p); N.append(w); U.append(u); S.append(k); UV.append(at); ID.append(len(names) - 1)
    return dict(P=np.array(P, np.float32), N=np.array(N, np.float32), atlas=np.array(U, np.float32), sheet=np.array(S, np.int8), at=np.array(UV, np.float32),
                part=np.array(ID, np.int16), names=np.array(names))


SH = {k: types.SimpleNamespace(at=None) for k in SHEETS}


def projections():
    """The sheets' own project functions, on sheets too coarse to hold a picture."""
    real = layout.Sheet
    class Tiny(real):
        def __init__(self, name, w, h, px, project): super().__init__(name, w, h, 2, project)
    layout.Sheet = Tiny
    got = sheets()
    layout.Sheet = real
    return got


SH.update(projections())
if __name__ == "__main__":
    d = load()
    print({k: v.shape for k, v in d.items()})
    for i, s in enumerate(SHEETS):
        on = d["sheet"] == i
        print(s, on.sum(), d["at"][on].min((0, 1)) if on.any() else "", d["at"][on].max((0, 1)) if on.any() else "", (SH[s].w, SH[s].h) if s in SH and hasattr(SH[s], "w") else "")
    print("plain", (d["sheet"] == -1).sum())
