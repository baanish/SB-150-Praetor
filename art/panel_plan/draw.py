"""Drawings of the aircraft from one side: python draw.py VIEW today|plan|both [px]"""
from no_blender import OUT
import sys, os
from PIL import Image
import raster, plan as pl
from model import *
from plan import *
d = load()
P, N, sheet, at, partn = d["P"], d["N"], d["sheet"], d["at"], d["names"]
T = m.SPAN_D * 19.5
LEFT = {"top": (-39, 39, -75.6, 0.6), "side": (-0.6, 75.6, 0.6, 13.6)}
VIEWS = {"top": ((-1, 0, 0), (0, -1, 0), (0, 0, 1), LEFT["top"], 0), "belly": ((1, 0, 0), (0, -1, 0), (0, 0, -1), LEFT["top"], 0),
         "side": ((0, 1, 0), (0, 0, 1), (1, 0, 0), LEFT["side"], 0),
         "span_top": ((-1, 0, 0), (0, -1, 0), (0, 0, 1), (-96, 0.5, -62, -22), 1), "span_belly": ((1, 0, 0), (0, -1, 0), (0, 0, -1), (-0.5, 96, -62, -22), 1),
         "fin_out": ((0, 1, 0), (.7071, 0, .7071), (.7071, 0, -.7071), (55.6, 73.4, 5.0, 17.6), 0),
         "stages_top": ((-1, 0, 0), (0, -1, 0), (0, 0, 1), (-57, -26, -49, -33.5), 1)}
KEEP, COVERED = {}, set()
BOLD, THIN = 0.062, 0.046
THINNER, FAINT, ROWS_AT = 0.65, 0.55, 0.35  # the plan is drawn thin and pale, as it is to be painted: its joints, then its rivet rows against them


class Bold(layout.Sheet):
    """Today's sheet with its lines wide enough to see on a drawing."""
    def groove(self, path, width=layout.GAP, depth=0, tone=1.0, closed=False):
        super().groove(path, BOLD if width >= 0.016 else THIN, depth, 1.0, closed)
    def box(self, u0, v0, u1, v1, r, inside=None, width=layout.GAP, depth=0, tone=1, fill=0.0):
        super().box(u0, v0, u1, v1, r, None, THIN, 0, 1.0, 0.0)
    def dots(self, *a, **k): pass
    def dot(self, *a, **k): pass


def today_sheets(px=40):
    real = layout.Sheet
    class Px(Bold):
        def __init__(self, name, w, h, p, project): super().__init__(name, w, h, px, project)
    layout.Sheet = Px
    try: return sheets()
    finally: layout.Sheet = real


def labels(sh):
    from scipy import ndimage
    return ndimage.label(sh.T < 0.5)[0]


def scene(view, px):
    r, u, t, box, out = VIEWS[view]
    cache = OUT + "/g_%s_%d.npz" % (view, px)
    p = P
    if out:
        p = P.copy()
        for k in (1, 2, 3):
            for s, sg in (("L", 1), ("R", -1)):
                for nm in ["wing_tele%d_%s" % (k, s)] + (["navlight_" + s] if k == 3 else []):
                    on = d["part"] == list(partn).index(nm)
                    p[on] += np.array([sg * T.x, T.y, T.z], np.float32) * k
    face_n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]); flip = np.einsum("ij,ij->i", face_n, N.sum(1)) < 0; face_n[flip] *= -1
    ids = np.flatnonzero(face_n @ np.array(t, np.float32) > 0)
    if view in KEEP: ids = ids[KEEP[view](partn[d["part"][ids]])]
    if view == "fin_out": ids = ids[np.isin(d["part"][ids], [i for i, n in enumerate(partn) if n in ("vtail_tip_L", "ruddervator_L2")])]
    face, frame = raster.gbuffer(p[ids], ids, r, u, t, box, px)
    return p, face, frame, np.array(t, float)


def paint(view, kinds, px, band=700):
    p, face, frame, toward = scene(view, px)
    H, W = face.shape
    todays = today_sheets() if "today" in kinds else None
    SCALE[0] = 1.0 if CHECK else THINNER
    plans, rows_ = (strokes(), strokes(kind="rows")) if "plan" in kinds else (None, None)
    cells = {k: labels(s) for k, s in todays.items()} if todays else None
    images = {k: np.full((H, W, 3), 255, np.uint8) for k in kinds}
    R, U, TT, u0, v1, _ = frame
    # part edges: where the part or the depth changes
    pid = np.where(face >= 0, d["part"][np.maximum(face, 0)], -1)
    for y in range(0, H, band):
        fr = (R, U, TT, u0, v1 - y / px, px)
        rows, cols, f, w = raster.corners(p, face[y:y + band], fr)
        if not len(f): continue
        mix = lambda a: np.einsum("ij,ijk->ik", w, a[f])
        pos, nrm, uv = mix(P), mix(N), mix(at)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
        sh, part = sheet[f], partn[d["part"][f]]
        light = np.array((0.75 * np.sign(toward[0]), -0.3, 0.6)) if abs(toward[2]) < .9 else np.array((0.3, -0.3, 0.9 * np.sign(toward[2])))
        if view == "fin_out": light = np.array((.7, -.3, -.5))
        light = light / np.linalg.norm(light)
        shade = 0.62 + 0.38 * np.clip(nrm @ light, 0, 1)
        plain, nose = sh < 0, sh == 0
        for kind in kinds:
            sheets_ = todays if kind == "today" else plans
            line, tone, rivet = np.zeros(len(f)), np.ones(len(f)), np.zeros(len(f))
            for i, k in enumerate(SHEETS):
                on = np.flatnonzero(sh == i)
                if i and len(on):
                    s = sheets_[k]
                    line[on] = raster.bilinear(s.T, uv[on, 0] * s.px, uv[on, 1] * s.px)
                    if kind == "plan": rivet[on] = raster.bilinear(rows_[k].T, uv[on, 0] * s.px, uv[on, 1] * s.px)
                    if kind == "today":
                        c = cells[k]; cc = c[np.clip((uv[on, 1] * s.px).astype(int), 0, c.shape[0] - 1), np.clip((uv[on, 0] * s.px).astype(int), 0, c.shape[1] - 1)].astype(np.int64)
                        tone[on] = 1 + 0.10 * np.where(cc > 0, ((cc * 2654435761) % 1000) / 1000 - 0.5, 0)
            white = np.zeros(len(f))
            if kind == "plan":
                fr_ink, white = frames_at(pos, nrm, sh, uv, part, px)
                _, _, off = wing_place(pos)
                canoe = (sh == SHEETS.index("wing")) & (off > 0.035) & (np.abs(pos[:, 0]) > 5.4)
                fit = np.isin(sh, (1, 2)) & (off_body(pos) > 0.03)
                hidden = canoe | fit | tail_root(pos, part)
                line[hidden] = 0; rivet[hidden] = 0
                line = np.maximum(line, fr_ink)
                zn = zones(pos, nrm, sh, uv, part)
                for z_, (tv, _) in TONES.items(): tone[zn == z_] = tv
                tone[canoe] = 1
                tone *= 1 - dirt(pos, nrm, part)
                tone[np.char.startswith(part, "radome")] = 0.62
            else:
                sat = np.clip((-nrm[:, 1] - 0.62) / 0.16, 0, 1) * np.isin(sh, [SHEETS.index(q) for q in ("wing", "stage", "tail", "truss", "nacelle")])
                tone = tone * (1 - 0.06 * sat)
                on = np.isin(sh, (1, 2)) & (nrm[:, 2] > .8) & (pos[:, 1] > 44.6) & (pos[:, 1] < 63.8) & (pos[:, 1] % 0.45 < 0.28)
                white = ink(np.abs(np.abs(pos[:, 0]) - 0.9), 0.05, px) * on
                tone[np.char.startswith(part, "radome")] = 0.62
            if view in COVERED:  # skin the wing hides, seen here only because the wing is off
                wx, wt, wo = wing_place(pos)
                hid = np.isin(sh, (1, 2)) & (wo < 0.12) & (wt > 0) & (wt < 1)
                line[hid] = 0; rivet[hid] = 0; tone[hid] = 1.22
            if CHECK: LINES.setdefault(kind, np.zeros((H, W), bool))[y + rows, cols] = line > 0.45
            base = np.array((203, 208, 215)) * (tone * shade)[:, None]
            base[plain] = np.array((112, 117, 124)) * shade[plain][:, None]
            if kind == "plan": line = FAINT * np.maximum(line, ROWS_AT * rivet)
            col = np.minimum(base, 250) * (1 - line[:, None]) + np.array((22, 27, 38)) * line[:, None]
            col = col * (1 - white[:, None]) + 246 * white[:, None]
            images[kind][y + rows, cols] = np.clip(col, 0, 255).astype(np.uint8)
    # outlines
    edge = np.zeros((H, W), bool)
    edge[:, 1:] |= pid[:, 1:] != pid[:, :-1]; edge[1:] |= pid[1:] != pid[:-1]
    group = lambda n: n.replace("fuselage_F", "B").replace("Centurion", "B").replace("fuselage_R", "B").replace("tailcone", "B").replace("tail_end", "B").replace("wing_root", "W").replace("wing_outer", "W").replace("strut_inner", "T").replace("strut_outer", "T")
    gid = {n: i for i, n in enumerate(sorted({group(n) for n in partn}))}
    lut = np.array([gid[group(n)] for n in partn] + [-1])
    g = lut[pid]
    e2 = np.zeros((H, W), bool); e2[:, 1:] |= g[:, 1:] != g[:, :-1]; e2[1:] |= g[1:] != g[:-1]
    soft = blend_edges(g, gid)
    if CHECK: check(view, kinds, H, W, e2 & ~soft, face >= 0, LINES, px)
    for k in images:
        images[k][e2 & ~soft] = (images[k][e2 & ~soft] * 0.45).astype(np.uint8)
    return images


CHECK, LINES = "--check" in sys.argv, {}


def check(view, kinds, H, W, edge, skin, lines, px):
    """A line that has the same panel on both sides ends in open skin: how many, where, and any slivers."""
    from scipy import ndimage
    u0, _, _, v1 = VIEWS[view][3]
    for k in kinds:
        ln = ndimage.binary_closing(lines[k], np.ones((3, 3))) & skin
        wall = ln | edge | ~skin
        lab, n = ndimage.label(~wall)
        size = np.bincount(lab.ravel(), minlength=n + 1); size[0] = 0
        big = np.where(size[lab] > (0.004 * px * px), lab, 0)
        r = 5
        hi = ndimage.maximum_filter(big, 2 * r + 1)
        lo = ndimage.minimum_filter(np.where(big > 0, big, 1 << 30), 2 * r + 1)
        near = ndimage.binary_dilation(edge | ~skin, iterations=4)
        loose = ln & (hi == lo) & ~near
        c, m_ = ndimage.label(ndimage.binary_dilation(loose, iterations=3))
        ends = [(ndimage.sum(loose, c, i), ndimage.center_of_mass(c == i)) for i in range(1, m_ + 1) if ndimage.sum(loose, c, i) > 0.35 * px] if m_ < 400 else []
        print("CHECK", view, k, "loose lines:", len(ends), ["%.1f,%.1f(%d)" % (u0 + q[1] / px, v1 - q[0] / px, a) for a, q in ends][:40])
        touch = np.unique(lab[ndimage.binary_dilation(ln, iterations=2)])
        thick = ndimage.distance_transform_edt(~wall)
        half = ndimage.maximum(thick, lab, np.arange(n + 1))
        sl = [i for i in touch if i and size[i] > 0.02 * px * px and (half[i] < 0.09 * px)]
        print("CHECK", view, k, "slivers:", len(sl), ["%.1f,%.1f" % ((lambda q: (u0 + q[1] / px, v1 - q[0] / px))(ndimage.center_of_mass(lab == i))) for i in sl][:30])


def blend_edges(g, gid):
    """The body and the wing's, fins' and truss's roots are one skin: no outline between them."""
    H, W = g.shape
    soft = np.zeros((H, W), bool)
    pairs = [("B", "W_L"), ("B", "W_R"), ("W_L", "W_R"), ("B", "T_L"), ("B", "T_R"), ("B", "vtail_tip_L"), ("B", "vtail_tip_R"), ("B", "vtail_L"), ("B", "vtail_R"), ("vtail_L", "vtail_tip_L"), ("vtail_R", "vtail_tip_R"), ("B", "sponson_L"), ("B", "sponson_R")]
    for a, b in pairs:
        i, j = gid.get(a, -9), gid.get(b, -9)
        for q, r in ((g[:, 1:], g[:, :-1]), ):
            soft[:, 1:] |= ((q == i) & (r == j)) | ((q == j) & (r == i))
        soft[1:] |= ((g[1:] == i) & (g[:-1] == j)) | ((g[1:] == j) & (g[:-1] == i))
    return soft


if __name__ == "__main__":
    view, kinds, px = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 32
    kinds = ("today", "plan") if kinds == "both" else (kinds,)
    for k, im in paint(view, kinds, px).items():
        Image.fromarray(im).save(OUT + "/%s_%s.png" % (view, k)); print(view, k, im.shape)
