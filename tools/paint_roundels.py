"""Paint the game's faction roundels onto the liveries, which the repository holds without them.

art/export/roundels.json says where each goes: the airframe part, the centre and outward normal in the prefab frame, and
the width in metres. A face within 60 degrees of level reads with its top toward the nose, a steeper one with its top up.
The roundels are the game's own PALA_roundel.png and BDF_roundel.png, read from the builder's game export.

  python tools/paint_roundels.py --game-export <ExportedProject/Assets> --out <folder>
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

EXPORT = Path(__file__).resolve().parents[1] / "art/export"
SHEET_M = 0.3  # a roundel prints on skin within this of its plane, never the far face of a wing or fin
BLEED_PX = 6  # and this far past each triangle, into the margin the mipmaps read
INK_MIN = 0.97


def right_handed(points):
    """Prefab frame (left-handed) to one where cross products keep their usual sense."""
    return np.stack([-points[..., 0], -points[..., 2], points[..., 1]], axis=-1)


def roundel(path):
    """The stock roundel cropped to its ink, premultiplied, top row first."""
    px = np.asarray(Image.open(path).convert("RGBA"), dtype=np.float64) / 255
    ink = np.argwhere(px[..., 3] > 0.02)
    (r0, c0), (r1, c1) = ink.min(0), ink.max(0) + 1
    px = px[r0:r1, c0:c1].copy()
    px[..., :3] *= px[..., 3:4]
    return px


def sample(img, s, t):
    h, w = img.shape[:2]
    x, y = np.clip(s * w - 0.5, 0, w - 1.001), np.clip((1 - t) * h - 0.5, 0, h - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = (x - x0)[:, None], (y - y0)[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy)
            + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def texels(part, mark, shape, aspect):
    """The atlas texels under one roundel and where each samples it: row, column, s, t."""
    points = right_handed(np.array(part["vertices"]).reshape(-1, 3))
    normals = right_handed(np.array(part["normals"]).reshape(-1, 3))
    h, w = shape
    uv = np.array(part["uvs"]).reshape(-1, 2) * (w, -h) + (0, h) - 0.5
    centre, normal = right_handed(np.array(mark["centre"])), right_handed(np.array(mark["normal"]))
    up = np.array((0.0, -1.0, 0.0)) if abs(normal[2]) >= 0.5 else np.array((0.0, 0.0, 1.0))
    up -= up @ normal * normal
    up /= np.linalg.norm(up)
    right = np.cross(up, normal)
    width, height = mark["width"], mark["width"] * aspect
    found = {}
    for tri in np.array(part["triangles"]).reshape(-1, 3):
        rel = points[tri] - centre
        across, along = rel @ right / width + 0.5, rel @ up / height + 0.5
        if (across.max() < 0 or across.min() > 1 or along.max() < 0 or along.min() > 1
                or np.abs(rel @ normal).min() > SHEET_M or (normals[tri] @ normal).min() < 0.5):
            continue
        a, b, c = uv[tri]
        edges = np.column_stack([b - a, c - a])
        area = np.linalg.det(edges)
        if abs(area) < 1e-9:
            continue
        lo = np.maximum(np.floor(uv[tri].min(0)).astype(int) - BLEED_PX, 0)
        hi = np.minimum(np.ceil(uv[tri].max(0)).astype(int) + BLEED_PX, (w - 1, h - 1))
        x, y = (g.ravel() for g in np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1)))
        v1, v2 = np.linalg.solve(edges, np.stack([x - a[0], y - a[1]]))
        bary = np.stack([1 - v1 - v2, v1, v2])
        reach = np.array([np.linalg.norm(c - b), np.linalg.norm(c - a), np.linalg.norm(b - a)]) / abs(area)
        outside = np.maximum(-bary / reach[:, None], 0).max(0)  # texels past the nearest edge
        s, t = across @ bary, along @ bary
        for i in np.flatnonzero((outside <= BLEED_PX) & (s > 0) & (s < 1) & (t > 0) & (t < 1)):
            texel = (y[i], x[i])
            if texel not in found or outside[i] < found[texel][0]:
                found[texel] = (outside[i], s[i], t[i])
    if not found:
        raise SystemExit(f"roundel on {part['name']} at {mark['centre']}: no skin there")
    rows, columns = np.array(list(found)).T
    outside, s, t = np.array(list(found.values())).T
    return rows, columns, s, t, outside == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game-export", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    parts = {p["name"]: p for p in json.loads((EXPORT / "airframe.json").read_text(encoding="utf-8"))["parts"]}
    marks = json.loads((EXPORT / "roundels.json").read_text(encoding="utf-8"))
    placed = {}
    for source in sorted((EXPORT / "textures").glob("mrb150_livery_*.png")):
        faction = source.stem.split("_")[2].upper()
        decal = roundel(args.game_export / "Texture2D" / f"{faction}_roundel.png")
        aspect = decal.shape[0] / decal.shape[1]
        image = np.asarray(Image.open(source).convert("RGBA"), dtype=np.float64) / 255
        if faction not in placed:
            placed[faction] = [texels(parts[m["part"]], m, image.shape[:2], aspect) for m in marks]
        image = image.copy()
        for mark, (rows, columns, s, t, inside) in zip(marks, placed[faction]):
            ink = sample(decal, s, t)
            # The share of the roundel's box that lies on skin, from how much of a coarse grid over it is covered.
            grid = np.zeros((40, 40), dtype=bool)
            grid[(t[inside] * 40).astype(int), (s[inside] * 40).astype(int)] = True
            if grid.mean() < INK_MIN:
                raise SystemExit(f"roundel on {mark['part']} at {mark['centre']}: only {grid.mean():.0%} of it is on skin")
            image[rows, columns, :3] = image[rows, columns, :3] * (1 - ink[:, 3:4]) + ink[:, :3]
        Image.fromarray(np.rint(np.clip(image, 0, 1) * 255).astype(np.uint8)).save(args.out / source.name)
        print(f"{source.name}: {len(marks)} {faction} roundels")


if __name__ == "__main__":
    main()
