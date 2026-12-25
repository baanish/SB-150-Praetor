"""The line check, on the skins laid flat: python sheetcheck.py [plan] [today] [--self-test]

A line is a joint only where it has a different panel on each side. The skin is shared out among the panels, each pixel to its nearest, so two
panels meet along the middle of the line between them, however wide it is drawn. A line's middle that lies on no such meeting ends in open skin.
Skin that nothing can see (under the wing, inside a cowl's collar) bounds the panels like an edge does. Any fault in the plan makes the exit code 1."""
import hashlib, sys
from pathlib import Path
import numpy as np
from scipy import ndimage
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
import raster
from no_blender import OUT
from plan import *
from draw import P, N, sheet, at, partn, d, today_sheets, T

PX = 40
LOOSE, NARROW, SMALL, TEAR = 0.15, 0.12, 0.02, 0.25  # metres of line, metres across a panel, square metres of it, metres apart
MEET = 0.12  # metres round a line's end in which the next skin has to carry it on
OWN = ("bayDoor", "geardoor", "flap", "aileron", "spoiler", "ruddervator", "wing_tele", "navlight")  # these move, so a line may stop at them
COVER = ("strut",)  # bolted over the cowls: a cowl's rings run on under them
GROUP = np.unique(["body" if q in ("fuselage_F", "Centurion", "fuselage_R", "tailcone", "tail_end") else
                   "wing" if q.startswith(("wing_root", "wing_outer")) else q.replace("strut_inner", "strut").replace("strut_outer", "strut") for q in partn], return_inverse=True)[1]


def eyes():
    """Ways to look at the aircraft from all round it, with the wing in and out."""
    out = []
    for up in (-90, -60, -30, -8, 8, 30, 60, 90):
        for turn in ((0,) if abs(up) == 90 else range(0, 360, 30)):
            a, b = math.radians(up), math.radians(turn)
            t = np.array((math.cos(a) * math.cos(b), math.cos(a) * math.sin(b), math.sin(a)))
            r = np.array((-math.sin(b), math.cos(b), 0.0))
            out.append((r, np.cross(t, r), t))
    return out


class Sight:
    """Depth pictures from every eye, to tell the skin that can be seen from the skin that can't."""
    PX, SLACK = 14, 0.10

    def __init__(self):
        self.views = []
        for out in (0, 1):
            p = P + self.slide(d["part"], out)[:, None]
            for r, u, t in eyes():
                X, Y = p.reshape(-1, 3) @ r, p.reshape(-1, 3) @ u
                box = (X.min() - .2, X.max() + .2, Y.min() - .2, Y.max() + .2)
                face, fr = raster.gbuffer(p, np.arange(len(p)), r, u, t, box, self.PX)
                R, C, f, w = raster.corners(p, face, fr)
                z = np.full(face.shape, -1e9, np.float32); z[R, C] = np.einsum("ij,ij->i", w, p[f] @ t.astype(np.float32))
                self.views.append((out, r, u, t, box, z))

    @staticmethod
    def slide(part, out):
        k = np.array([int(n[9]) if n.startswith("wing_tele") else 3 if n.startswith("navlight") else 0 for n in partn])[part] * out
        side = np.array([-1 if n.endswith("_R") else 1 for n in partn])[part]
        return np.stack([side * T.x, np.full(len(part), T.y), np.full(len(part), T.z)], 1).astype(np.float32) * k[:, None]

    def seen(self, pos, nrm, part):
        out = np.zeros(len(pos), bool)
        for slid, r, u, t, box, z in self.views:
            on = np.flatnonzero(~out & (nrm @ t > 0.2))
            p = pos[on] + self.slide(part[on], slid)
            c, w = ((p @ r - box[0]) * self.PX).astype(int), ((box[3] - p @ u) * self.PX).astype(int)
            out[on] = p @ t > z[np.clip(w, 0, z.shape[0] - 1), np.clip(c, 0, z.shape[1] - 1)] - self.SLACK / (nrm[on] @ t)
        return out


def sights(flats):
    """What can be seen of each flat sheet. It takes minutes, so it is kept until the model, the sheets or this script changes."""
    mark = hashlib.sha256(Path(__file__).read_bytes())
    for a in (P, d["part"], partn, np.array(tuple(T)), *(q[k] for q in flats for k in ("pos", "nrm", "part"))): mark.update(a.tobytes())
    kept = Path(OUT) / ("sight_%s_%d.npz" % (mark.hexdigest()[:16], len(flats)))
    if not kept.exists():
        sight = Sight()
        np.savez_compressed(kept, *[sight.seen(q["pos"], q["nrm"], q["part"]) for q in flats])
    with np.load(kept) as z: return [z["arr_%d" % i] for i in range(len(flats))]


def lay_flat(i, pylon=1):
    """One flat sheet: where each pixel is on the aircraft. The three pylons lie on one place of theirs, so one at a time."""
    k = SHEETS[i]
    on = np.flatnonzero(sheet == i); c = P[on].mean(1)
    if k in ("wing", "stage", "tail", "nacelle", "truss", "sponson"): on = on[c[:, 0] > 0]
    if k == "truss": on = on[[not n.startswith("pylon") or n == "pylon_%d" % pylon for n in partn[d["part"][on]]]]
    c, n = P[on].mean(1), N[on].mean(1)
    if k in ("body", "fairing"): on = on[off_body(c) < 0.03]
    elif k == "wing": on = on[(wing_place(c)[2] < 0.035) | (c[:, 0] < 5.4)]  # without the flap tracks' covers
    flat = lambda a: np.concatenate([a, np.zeros((len(a), 3, 1), np.float32)], 2)
    face, fr = raster.gbuffer(flat(at[on]), on, (1, 0, 0), (0, -1, 0), (0, 0, 1), (0, SH[k].w, -SH[k].h, 0), PX)
    R, C, f, w = raster.corners(flat(at), face, fr)
    mix = lambda a: np.einsum("ij,ijk->ik", w, a[f])
    nrm = mix(N); nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    return dict(k=k, i=i, shape=face.shape, R=R, C=C, pos=mix(P), nrm=nrm, uv=mix(at), part=d["part"][f])


def tidy(mask):
    """The mask without its specks and hairs."""
    core = ndimage.binary_opening(mask, iterations=3)
    return mask & ndimage.binary_dilation(core, iterations=4)


def faults(q, line, sight):
    """(loose lines, slivers) as (part, x, station, height, size)."""
    shape, R, C = q["shape"], q["R"], q["C"]
    there = np.zeros(shape, bool); there[R, C] = True
    skin = np.zeros(shape, bool); skin[R, C] = sight
    skin = tidy(~tidy(~skin & there) & there) & there
    group = np.full(shape, -1); group[R, C] = GROUP[q["part"]]
    edge = np.zeros(shape, bool); edge[:, 1:] |= group[:, 1:] != group[:, :-1]; edge[1:] |= group[1:] != group[:-1]
    ln = line > 0.4
    def panels():
        lab, count = ndimage.label(skin & ~ln & ~edge)
        size = np.bincount(lab.ravel(), minlength=count + 1); size[0] = 0
        lab[size[lab] < 16] = 0
        return lab, size
    lab, size = panels()
    wide = ndimage.maximum(ndimage.distance_transform_edt(lab > 0), lab, np.arange(len(size))) * 2 / PX
    partly = lab[ndimage.binary_dilation(there & ~skin, iterations=3)]  # wider than what shows of it
    rim = ndimage.binary_dilation(ln, iterations=2)
    along = np.bincount(lab[rim], minlength=len(size)) / np.maximum(np.bincount(lab[ndimage.binary_dilation(lab == 0, iterations=2)], minlength=len(size)), 1)
    narrow = (size > SMALL * PX * PX) & (wide < NARROW) & (along > 0.4)  # a line runs along it, not just up to it
    thin = [(lab == j, wide[j]) for j in np.setdiff1d(np.flatnonzero(narrow), partly)]
    place = np.zeros(shape + (3,), np.float32); place[R, C] = q["pos"]  # neighbours on the sheet that are apart on the aircraft
    edge[:, 1:] |= np.abs(place[:, 1:] - place[:, :-1]).sum(2) > TEAR; edge[1:] |= np.abs(place[1:] - place[:-1]).sum(2) > TEAR
    lab, size = panels()
    near = ndimage.distance_transform_edt(lab == 0, return_distances=False, return_indices=True)
    share = lab[near[0], near[1]]
    meet = edge | ~skin
    meet[:, 1:] |= share[:, 1:] != share[:, :-1]; meet[1:] |= share[1:] != share[:-1]
    thick = ndimage.distance_transform_edt(ln)
    middle = ln & skin & (thick >= ndimage.maximum_filter(thick, 3) - 1e-6)
    away = ndimage.distance_transform_edt(~meet)
    loose = middle & (away > np.maximum(3.0, 1.5 * thick))
    groups, n = ndimage.label(ndimage.binary_dilation(loose, iterations=3))
    def where(mask):
        y, x = ndimage.center_of_mass(mask); j = np.argmin((R - y) ** 2 + (C - x) ** 2)
        return (str(partn[q["part"][j]]), *(round(float(v), 1) for v in q["pos"][j]))
    ends = []
    for j, box in enumerate(ndimage.find_objects(groups), 1):
        length = max(b.stop - b.start - 6 for b in box) / PX
        if length > LOOSE: ends.append(where(groups == j) + (round(length, 2),))
    return ends, [where(at_) + (round(float(w), 2),) for at_, w in thin]


def strength(q, kind, sheets_):
    s = sheets_[q["k"]]
    v = raster.bilinear(s.T, q["uv"][:, 0] * PX, q["uv"][:, 1] * PX)
    if kind == "plan": v = np.maximum(v * ~tail_root(q["pos"], partn[q["part"]]), frames_at(q["pos"], q["nrm"], np.full(len(v), q["i"]), q["uv"], partn[q["part"]], PX)[0])
    out = np.zeros(q["shape"], np.float32); out[q["R"], q["C"]] = v
    return out


def cut_off(flats, lines, sights_):
    """Lines that stop where one skin runs into the next: there is a line at the skin's border and none on the skin it meets. As (part, x, station, height, pixels)."""
    pos, nrm, ink_, group, part, rim = [], [], [], [], [], []
    for q, line, see in zip(flats, lines, sights_):
        there = np.zeros(q["shape"], bool); there[q["R"][see], q["C"][see]] = True
        rim.append(~ndimage.binary_erosion(there, iterations=3)[q["R"], q["C"]][see])
        pos.append(q["pos"][see]); nrm.append(q["nrm"][see]); ink_.append(line[q["R"], q["C"]][see]); group.append(GROUP[q["part"]][see]); part.append(q["part"][see])
    pos, nrm, ink_, group, part, rim = (np.concatenate(a) for a in (pos, nrm, ink_, group, part, rim))
    moves, covers, cowl = (np.char.startswith(partn[:, None], q).any(1)[part] for q in (OWN, COVER, ("nacelle",)))
    tree, lost = cKDTree(pos), []
    ends = np.flatnonzero(rim & (ink_ > 0.6))
    for i, near in zip(ends, tree.query_ball_point(pos[ends], MEET)):
        near = np.array(near)
        over = near[(group[near] != group[i]) & (nrm[near] @ nrm[i] > 0.8) & ~moves[near] & ~(cowl[i] & covers[near])]
        if len(over) > 3 and np.linalg.norm(pos[over] - pos[i], axis=1).min() < MEET / 2 and ink_[over].max() < 0.3: lost.append(i)
    if not lost: return []
    spot = pos[lost]
    n, which = connected_components(cKDTree(spot).sparse_distance_matrix(cKDTree(spot), 0.3))
    return [(str(partn[part[lost[k[0]]]]), *(round(float(v), 1) for v in spot[k].mean(0)), len(k)) for k in (np.flatnonzero(which == j) for j in range(n)) if len(k) > 4]


def self_test(q, line, sight):
    """Faults put in on purpose, one skin at a time: a line cut short, thin and thick, then two lines side by side. Each has to be found where it was put."""
    base = [len(v) for v in faults(q, line, sight)]
    free = np.zeros(q["shape"], bool); free[q["R"], q["C"]] = sight
    group = np.full(q["shape"], -1); group[q["R"], q["C"]] = GROUP[q["part"]]
    one = ndimage.maximum_filter(group, 3) == ndimage.minimum_filter(group, 3)
    room = ndimage.distance_transform_edt(np.pad(free & one & (line < 0.1), 1))[1:-1, 1:-1]
    y, x = np.unravel_index(np.argmax(room), room.shape); r = int(room[y, x])
    got = []
    for half in (1, min(5, r // 8)):
        bad = line.copy(); bad[y - half:y + half + 1, x:x + r + 12] = 1
        got.append(len(faults(q, bad, sight)[0]) - base[0])
    bad = line.copy(); g = min(r - 2, 60); bad[y - 4:y + 5, x - g:x + g] = 1; bad[y - 1:y + 2, x - g + 3:x + g - 3] = 0
    got.append(len(faults(q, bad, sight)[1]) - base[1])
    return got


if __name__ == "__main__":
    kinds = [k for k in ("plan", "today") if k in sys.argv[1:]] or ["plan"]
    drawn = {"plan": strokes, "today": today_sheets}
    drawn = {k: drawn[k](PX) for k in kinds}
    total, missed = dict.fromkeys(kinds, 0), 0
    flats = [lay_flat(i) for i in range(1, len(SHEETS))] + [lay_flat(SHEETS.index("truss"), n) for n in (3, 5)]
    seen = sights(flats)
    for kind in kinds:
        stop = cut_off(flats, [strength(q, kind, drawn[kind]) for q in flats], seen)
        total[kind] += len(stop)
        print(kind, "| cut off where skins meet", len(stop), stop[:20], flush=True)
        if kind == "plan" and "--self-test" in sys.argv:  # the body's own lines taken off: those that ran on over the wing's and the fins' roots now stop there
            got = len(cut_off(flats, [strength(q, kind, drawn[kind]) * (q["k"] != "body") for q in flats], seen)) - len(stop)
            missed += got < 1
            print("   planted: the body's lines taken off", got, flush=True)
    for q, see in zip(flats, seen):
        for kind in kinds:
            line = strength(q, kind, drawn[kind])
            ends, thin = faults(q, line, see)
            total[kind] += len(ends) + len(thin)
            print(q["k"], kind, "| seen %d%%" % (100 * see.mean()), "| ends in open skin", len(ends), ends[:12], "| slivers", len(thin), thin[:12], flush=True)
            if kind == "plan" and "--self-test" in sys.argv:
                got = self_test(q, line, see); missed += min(got) < 1
                print("   planted: cut short", got[0], "cut short and thick", got[1], "side by side", got[2], flush=True)
    print("faults", total, "| sheets where a planted fault was missed:", missed if "--self-test" in sys.argv else "not tried")
    sys.exit(1 if total.get("plan") or missed else 0)
