"""The skin's colour, metal, smoothness and relief, painted from the panel plan onto the exported model's texture, without Blender.

python paint.py [--liveries bdf_matte_gray,...] [--out DIR]
Run it after ../blender/mrb150/skin.py, whose light map, damage colours and nose it keeps: it writes over the other textures in art/export/textures.
It stops first if sheetcheck.py finds a line that ends in open skin or a sliver of a panel. Running it again gives the same pictures."""
import argparse, importlib, json, subprocess, sys, time
from pathlib import Path
from unittest.mock import MagicMock
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
import raster
from no_blender import REPO
from plan import *

CENTURION = Path(json.loads((REPO / "tools/local-paths.json").read_text(encoding="utf-8"))["centurion"])
sys.path.insert(0, str(CENTURION / "art/blender"))
for blender in ("bpy", "bmesh", "bmesh.types", "mathutils", "mathutils.bvhtree", "mathutils.kdtree", "mathutils.noise"):
    sys.modules[blender] = MagicMock()
livery, paint = (importlib.import_module("m4." + k) for k in ("livery", "paint"))

SIZE, TEXTURES, MARGIN = 4096, REPO / "art/export/textures", 6
WIDTH = 0.45  # the plan's drawn widths times this: a skin joint is 27 mm
DARK, RIVET, GAP, DARKEST = 0.45, 0.35, 1.6, 0.85  # what a joint takes of the paint's brightness; a rivet row and a gap round a moving surface against it; the most any takes
DEEP, RIVET_DEEP = 0.006, 0.0015  # metres in the relief
HULL, HULL_SMOOTH, HULL_METAL = np.array(paint.PAINT[paint.HULL]), 0.42, 0.03
RIM, RIM_SMOOTH, RIM_METAL = (0.76, 0.77, 0.78), 0.78, 0.95  # the engines' lips, bare metal in every livery: any smoother and they are mirrors
METAL, METAL_SMOOTH, METAL_METAL = (0.53, 0.54, 0.55), 0.50, 0.30  # the wing's slide rails and the bands at its sliding joints
WALK = (0.58, 0.59, 0.59)
INKS = {"marking": (0.17, 0.175, 0.185), "stencil": (0.80, 0.80, 0.78)}
FONT = "bahnschrift.ttf", "SemiBold"  # the cockpit's letters, at their normal width: condensed, they close up at the skin's few texels
TEXELS, FINEST = 55, 80  # texels a metre on most of the skin; a sliver of a face can claim more than the second, and would lose its lines
TAPS = [(x / 3, y / 3) for x in (-1, 0, 1) for y in (-1, 0, 1)]  # a texel takes the mean of the drawing under it, or a thin line comes out as dashes
START = time.time()


def note(*a):
    print("%5.0fs" % (time.time() - START), *a, flush=True)


def picture(name):
    """Bottom row first, as the texture's v runs."""
    return np.asarray(Image.open(TEXTURES / (name + ".png")).convert("RGBA"))[::-1]


def owners(d):
    """The face each texel belongs to (-1 none). The two sides share most of the texture, and there the left one's faces own it."""
    P, N, sheet, atlas = (d[k] for k in ("P", "N", "sheet", "atlas"))
    skin = np.flatnonzero(sheet >= 0)
    c = P[skin].mean(1).astype(float)
    facing = (np.sign(N[skin].mean(1)[:, 2]) == np.sign(above_wing(c))) & (sheet[skin] == SHEETS.index("wing"))
    rank = facing * 2.0 + (c[:, 0] > 0)
    flat = np.dstack([atlas[skin], np.repeat(rank[:, None], 3, 1)]).astype(np.float32)
    return raster.gbuffer(flat, skin, (1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 1, 0, 1), SIZE)[0][::-1].copy()


def font(size):
    f = ImageFont.truetype(FONT[0], size)
    f.set_variation_by_name(FONT[1])
    return f


def word(text, px):
    """Its ink's coverage, bottom row first, px pixels to the letters' full height, the word in the middle."""
    f = font(px * 4)
    left, top, right, bottom = (round(v) for v in f.getbbox(text))
    im = Image.new("L", (right - left + 16, bottom - top + 16), 0)
    ImageDraw.Draw(im).text((8 - left, 8 - top), text, fill=255, font=f)
    return np.asarray(im.resize((im.width // 4, im.height // 4), Image.BOX))[::-1].astype(np.float32) / 255


def letter(rgb, pos, nrm, marks, paler, printed):
    for i, mark in enumerate(marks):
        c, up, n = (np.array(mark[k]) for k in ("centre", "up", "normal"))
        right = np.cross(up, n)
        rel = pos - c
        near = np.flatnonzero((np.abs(rel @ right) < mark["width"]) & (np.abs(rel @ up) < mark["height"]) & (np.abs(rel @ n) < 0.3) & (nrm @ n > 0.5))
        if not len(near): continue
        px = max(8, round(1.5 * TEXELS * mark["height"]))
        ink = np.pad(word(mark["text"], px), 1)
        x, y = (rel[near] @ a * px / mark["height"] + k / 2 for a, k in ((right, ink.shape[1]), (up, ink.shape[0])))
        cover = raster.bilinear(ink, x, y)
        rgb[near] += (np.array(paler.get(mark["ink"], INKS[mark["ink"]])) - rgb[near]) * cover[:, None]
        printed[i] += (cover > 0.3).sum()


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--liveries", default=",".join(livery.LIVERIES)); ask.add_argument("--out", type=Path, default=TEXTURES)
    got = ask.parse_args()
    if subprocess.run([sys.executable, "sheetcheck.py", "plan"], cwd=Path(__file__).parent).returncode: sys.exit("the plan has faults: nothing painted")
    got.out.mkdir(parents=True, exist_ok=True)
    d = load()
    P, N, at, sheet, atlas = (d[k] for k in ("P", "N", "at", "sheet", "atlas"))
    face = owners(d)
    covered = face >= 0
    face[covered] = np.where(sheet[face[covered]] > 0, face[covered], -1)  # the nose keeps its own paint
    known = face >= 0
    flat = np.dstack([atlas, np.zeros(atlas.shape[:2])]).astype(np.float32)
    frame = (np.array((1, 0, 0), np.float32), np.array((0, 1, 0), np.float32), np.array((0, 0, 1), np.float32), 0.0, 1.0, SIZE)
    rows, cols, f, w = raster.corners(flat, face[::-1], frame)
    rows = SIZE - 1 - rows
    n = len(rows)
    gone, beside = ndimage.distance_transform_edt(~known, return_indices=True)
    margin = (gone <= MARGIN) & ~covered
    beside = beside[0][margin], beside[1][margin]
    del gone, flat
    note(n, "texels to paint,", int(covered.sum()) - n, "of the nose kept")
    e1, e2, g1, g2 = P[:, 1] - P[:, 0], P[:, 2] - P[:, 0], atlas[:, 1] - atlas[:, 0], atlas[:, 2] - atlas[:, 0]
    density = SIZE * np.sqrt(np.abs(g1[:, 0] * g2[:, 1] - g1[:, 1] * g2[:, 0]) / np.maximum(np.linalg.norm(np.cross(e1, e2), axis=1), 1e-9))
    density = np.minimum(density, FINEST).astype(np.float32)
    # how far one texel's step goes on the face's sheet, across and up the texture
    a, b = (np.stack([q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]], 2).astype(float) for q in (at, atlas * SIZE))
    turn = np.stack([b[:, 1, 1], -b[:, 0, 1], -b[:, 1, 0], b[:, 0, 0]], 1).reshape(-1, 2, 2) / np.where(np.abs(np.linalg.det(b)) > 1e-9, np.linalg.det(b), np.inf)[:, None, None]
    step = np.clip(a @ turn, -0.1, 0.1).astype(np.float32)

    SCALE[0] = WIDTH
    px = 64
    drawn = [{k: s.T for k, s in strokes(px, kind).items()} for kind in ("joints", "rows", "gaps")]
    marks = json.loads((Path(__file__).parent / "writing.json").read_text(encoding="utf-8"))
    printed = np.zeros(len(marks))
    light = np.clip((picture("mrb150_ao")[rows, cols, 0] / np.float32(255) - 0.35) / 0.65, 0, 1).astype(np.float32)
    torn = picture("mrb150_dmg_b")[rows, cols, 0] == round(0.06 * 255)  # skin.py paints the tears this dark
    picks = got.liveries.split(",")
    colours = {k: np.empty((n, 3), np.uint8) for k in picks}
    shine, height, dents = np.empty((n, 4), np.uint8), np.empty(n, np.float32), np.empty(n, np.float32)
    byte = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    WING, OVER_WING = SHEETS.index("wing"), [SHEETS.index(k) for k in ("wing", "body", "fairing")]
    for a in range(0, n, 1 << 19):
        c = slice(a, min(a + (1 << 19), n))
        mix = lambda v: np.einsum("ij,ijk->ik", w[c], v[f[c]]).astype(np.float32)
        pos, nrm, uv = mix(P).astype(float), mix(N), mix(at)
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
        part, on, dens, ao = d["names"][d["part"][f[c]]], sheet[f[c]], density[f[c]], light[c]
        noise = lambda scale, octaves, seed: paint.fbm(pos, scale, octaves, seed=seed).astype(np.float32)
        joint, rivet, gap = (np.zeros(len(pos), np.float32) for _ in range(3))
        for out, inks in zip((joint, rivet, gap), drawn):
            for k, ink in inks.items():
                here = np.flatnonzero(on == SHEETS.index(k))
                for x, y in TAPS if len(here) else ():
                    u, v = (uv[here] + step[f[c]][here] @ np.array((x, y), np.float32)).T
                    out[here] += raster.bilinear(ink, u * px, v * px) / len(TAPS)
        bump = (wing_place(pos)[2] > 0.035) & (np.abs(pos[:, 0]) > 5.4) & (on == WING)  # the flap tracks' covers stand over the wing's lines
        joint[bump] = rivet[bump] = gap[bump] = 0
        root = tail_root(pos, part)
        joint[root] = rivet[root] = 0
        lines, stripe = frames_at(pos, nrm, on, uv, part, dens)
        joint = np.maximum(joint, lines)
        mark = np.minimum(np.maximum(np.maximum(joint, RIVET * rivet), GAP * gap), DARKEST / DARK)
        metal, hot, rail, band = bare_parts(pos, uv, on, part, dens)
        zone, tone = zones(pos, nrm, on, uv, part), np.ones(len(pos), np.float32)
        for z in ("control", "slide", "walk"): tone[zone == z] = TONES[z][0]
        tone[bump] = 1
        mottle, fine = noise(2.5, 3, 3) - 0.5, noise(0.35, 1, 9) - 0.5
        # the light map is dark where the raised back meets the wing: that is shade, not dirt
        clean = paint.smoothstep(5.4, 4.4, np.abs(pos[:, 0])) * paint.smoothstep(0.3, 0.7, nrm[:, 2]) * paint.smoothstep(45, 43, pos[:, 1]) * np.isin(on, OVER_WING)
        grime = paint.smoothstep(0.9, 0.6, ao) * (0.5 + 0.5 * noise(0.6, 2, 11)) * (1 - clean)
        rgb = HULL * (tone * (1 - dirt(pos, nrm, part)) * (1 - (1 - TONES["hot"][0]) * hot) * (1 + 0.045 * mottle + 0.02 * fine))[:, None]
        rgb = rgb * (1 - 0.12 * grime)[:, None] + np.array([0.20, 0.17, 0.13]) * 0.12 * grime[:, None]
        rgb += (WALK - rgb) * stripe[:, None]
        grain = (1 + 0.05 * mottle + 0.05 * fine)[:, None]
        rgb += (np.array(RIM) * grain - rgb) * metal[:, None]
        rgb += (np.array(METAL) * TONES["rail"][0] * grain - rgb) * rail[:, None]
        rgb += (np.array(METAL) * grain - rgb) * band[:, None]
        bare = np.maximum(np.maximum(metal, rail), band)
        smooth = HULL_SMOOTH + (METAL_SMOOTH - HULL_SMOOTH) * (rail + band) + (RIM_SMOOTH - HULL_SMOOTH) * metal - 0.1 * grime - 0.08 * mark
        shine[c] = byte(np.column_stack([np.repeat((HULL_METAL + (METAL_METAL - HULL_METAL) * (rail + band) + (RIM_METAL - HULL_METAL) * metal)[:, None], 3, 1), smooth]))
        weight, lum = livery.paint_weight(rgb, np.full(len(rgb), HULL_METAL), np.zeros(len(rgb), np.int8))
        weight = weight * (1 - bare)
        for k in picks:
            tones = livery.LIVERIES[k][2]
            coat = livery.camo_tone(tones, pos / 1.35) if len(tones) > 1 else np.asarray(tones[0])[None]
            out = rgb + (coat * (lum / livery.L0)[:, None] - rgb) * weight[:, None]
            # dark ink on the black and white ink on the sand would not read
            paler = {"marking": (0.30, 0.305, 0.315)} if np.mean(tones[0]) < 0.2 else {"stencil": (0.24, 0.21, 0.17)} if np.mean(tones[0]) > 0.5 else {}
            out *= (1 - (1 - min(1, np.mean(tones[0]) / livery.L0)) * rail)[:, None]  # the rails are duller on the dark liveries, or they would shine out of them
            out *= (1 - DARK * mark)[:, None]
            letter(out, pos, nrm, marks, paler, printed)
            colours[k][c] = byte(out)
        height[c] = -DEEP * joint - RIVET_DEEP * rivet
        dents[c] = -0.006 * paint.smoothstep(0.5, 0.9, noise(0.45, 3, 31)) - 0.004 * torn[c]
        note("%3.0f%%" % (100 * c.stop / n))
    lost = [q["text"] for q, k in zip(marks, printed) if k < 20]
    if lost: sys.exit("prints on nothing: " + ", ".join(lost))

    def relief(metres):
        im = np.zeros((SIZE, SIZE), np.float32)
        im[rows, cols] = metres
        v = np.ones((n, 3), np.float32)
        for k, axis in enumerate((1, 0)):
            inside = known & np.roll(known, 1, axis) & np.roll(known, -1, axis)
            v[:, k] = -np.where(inside, np.gradient(im, axis=axis), 0)[rows, cols] * density[f]
        return byte(v / np.linalg.norm(v, axis=1, keepdims=True) * 0.5 + 0.5)

    def save(name, values):
        im = picture(name).copy()
        q = im[rows, cols]
        q[:, :values.shape[1]] = values
        im[rows, cols] = q
        im[margin] = im[beside]
        Image.fromarray(im[::-1]).save(got.out / (name + ".png"))
        note("wrote", name)

    for k in picks:
        save("mrb150_livery_" + k, colours[k])
        if k == "bdf_matte_gray": save("mrb150_b", colours[k])
    save("mrb150_m", shine)
    save("mrb150_n", relief(height))
    save("mrb150_dmg_n", relief(height + dents))


main()
