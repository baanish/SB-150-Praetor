"""Letter the Centurion's cockpit for the Praetor's six engines and four bays.

The controls stay the Centurion's, two of each: one works the three engines on its side (1, 3 and 5 left; 2, 4 and 6
right), and one the two forward or the two aft bays (1 and 2; 3 and 4). Only the colour map of the cockpit's lettering
sheet differs. Each legend's patch of the sheet is cut to the word on it, so a new word fits the old one's place.

  python tools/letter_cockpit.py --centurion <clone> --out <folder>
"""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SHEET = "art/export_cockpit/textures/cockpit_ink_b.png"
FONT = "bahnschrift.ttf", "Bold Condensed"  # the Centurion's flightdeck_cards.py letters in it
SUPER = 4
MARGIN_PX = 8  # painted above and below a word
MATCH_MIN = 0.9  # how closely the old word, drawn again, must match the sheet

# old word, new word, the old word's ink on the sheet (left, top, right, bottom)
LEGENDS = [
    ("FAN 2", "FAN R", (14, 901, 127, 946)),
    ("GEN 1", "GEN L", (898, 926, 1000, 970)),
    ("FIRE 2", "FIRE R", (1120, 925, 1240, 969)),
    ("GEN 2", "GEN R", (1382, 923, 1493, 968)),
    ("EEC 2", "EEC R", (1928, 924, 2033, 968)),
    ("ENGINE 1", "ENGINES L", (1104, 992, 1263, 1036)),
    ("ENGINE 2", "ENGINES R", (1749, 992, 1918, 1035)),
    ("EEC 1", "EEC L", (348, 1062, 437, 1103)),
    ("FIRE 1", "FIRE L", (1314, 1059, 1418, 1101)),
    ("FIRE 1", "FIRE L", (1447, 1060, 1550, 1101)),
    ("FAN 1", "FAN L", (1579, 1059, 1676, 1101)),
    ("FIRE 2", "FIRE R", (1705, 1123, 1814, 1164)),
    ("ENG 2", "ENG R", (689, 1414, 769, 1446)),
    ("ENG 1", "ENG L", (795, 1414, 868, 1446)),
    ("FAN 2", "FAN R", (810, 1709, 863, 1730)),
    ("START 2", "START R", (435, 1754, 503, 1773)),
    ("START 1", "START L", (706, 1754, 770, 1773)),
    ("CUTOFF 2", "CUTOFF R", (1469, 1753, 1546, 1772)),
    ("CUTOFF 1", "CUTOFF L", (1570, 1753, 1643, 1772)),
    ("FAN 1", "FAN L", (800, 1796, 846, 1817)),
    ("2 OPEN", "A OPEN", (1224, 1796, 1283, 1815)),
    ("1 OPEN", "F OPEN", (1472, 1796, 1528, 1815)),
    ("BAY 1", "FWD", (12, 1883, 54, 1902)),
    ("BAY 2", "AFT", (441, 1882, 488, 1901)),
    ("BAY 2", "AFT", (512, 1882, 559, 1901)),
    ("BAY 2", "AFT", (583, 1882, 629, 1901)),
    ("BAY 1", "FWD", (792, 1882, 835, 1901)),
    ("BAY 1", "FWD", (860, 1882, 903, 1901)),
]
# The caution lamps under the engine page.
CAUTIONS = [
    ("GEN 1", "GEN L", (470, 1307, 519, 1328)),
    ("GEN 2", "GEN R", (612, 1307, 665, 1328)),
    ("BAY 2", "BAY AFT", (756, 1308, 809, 1329)),
    ("BAY 1", "BAY FWD", (1830, 1307, 1879, 1328)),
    ("FIRE 1", "FIRE L", (765, 1364, 819, 1385)),
    ("FIRE 2", "FIRE R", (907, 1364, 965, 1385)),
]
# The throttle quadrant's captions go on a free band of the sheet, where art/cockpit/throttle_quadrant.py maps them.
QUADRANT = Path(__file__).resolve().parents[1] / "art/export/throttles.json"
PLATE, PLATE_INK, PLATE_EDGE = (17, 18, 19), (205, 205, 201), 5
CAP_HEIGHT = 0.71  # over the font size



def font(size):
    f = ImageFont.truetype(FONT[0], size)
    f.set_variation_by_name(FONT[1])
    return f


def ink_span(word):
    """Where the word's ink starts and ends, right of its origin, over the font size."""
    im = Image.new("L", (400 * len(word), 800), 0)
    ImageDraw.Draw(im).text((0, 600), word, fill=255, font=font(400), anchor="ls")
    left, _, right, _ = im.getbbox()
    return left / 400, right / 400


def size_to_fit(word, width):
    """The font size, in supersampled pixels, at which the word's ink is this many sheet pixels wide."""
    left, right = ink_span(word)
    return width * SUPER / (right - left)


def draw(word, size, stroke, centre, baseline, patch):
    """The word's coverage over a patch of the sheet."""
    x0, y0, x1, y1 = patch
    im = Image.new("L", ((x1 - x0) * SUPER, (y1 - y0) * SUPER), 0)
    origin = (centre - x0) * SUPER - sum(ink_span(word)) / 2 * size, (baseline - y0) * SUPER
    ImageDraw.Draw(im).text(origin, word, fill=255, font=font(size), anchor="ls", stroke_width=stroke)
    return np.asarray(im.resize((x1 - x0, y1 - y0), Image.LANCZOS), dtype=np.float64) / 255


def erase(region, rng):
    """The region's paint with its lettering replaced by paint from beside it, and the lettering's colour."""
    level = region.max(-1)
    paint, ink = np.median(level[level < 60]), np.percentile(level, 99.5)
    colour = np.median(region[level > 0.97 * ink], axis=0)
    lettered = level > paint + 0.04 * (ink - paint)
    grown = np.pad(lettered, 2)
    lettered = np.any([np.roll(grown, (dy, dx), (0, 1)) for dy in range(-2, 3) for dx in range(-2, 3)], axis=0)[2:-2, 2:-2]
    clean = region.copy()
    clean[lettered] = rng.choice(region[~lettered], lettered.sum())
    return clean, colour


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--centurion", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    sheet = np.asarray(Image.open(args.centurion / SHEET).convert("RGB"), dtype=np.float64).copy()
    rng = np.random.default_rng(1)

    def letter(patch, widest, word, size, stroke, centre, baseline):
        x0, y0, x1, y1 = patch
        clean, colour = erase(sheet[y0:y1, x0:x1], rng)
        mask = draw(word, min(size, size_to_fit(word, widest)), stroke, centre, baseline, patch)[..., None]
        sheet[y0:y1, x0:x1] = clean * (1 - mask) + colour * mask

    # The last number is how far a word may run past the old one, each side.
    for (old, new, (x0, y0, x1, y1)), spare in [(legend, 4) for legend in LEGENDS] + [(caution, 28) for caution in CAUTIONS]:
        patch = x0 - spare - 4, y0 - MARGIN_PX, x1 + spare + 4, y1 + MARGIN_PX
        size, centre = size_to_fit(old, x1 - x0), (x0 + x1) / 2
        level = sheet[patch[1]:patch[3], patch[0]:patch[2]].max(-1)
        # The far panels' words are stroked out a little, for the light to reach them.
        match, stroke = max((np.corrcoef(level.ravel(), draw(old, size, s, centre, y1, patch).ravel())[0, 1], s) for s in (0, 1))
        if match < MATCH_MIN:
            raise SystemExit(f"COCKPIT LETTERING FAIL: no {old} at {x0}, {y0} on {SHEET} ({match:.2f})")
        letter(patch, x1 - x0 + 2 * spare, new, size, stroke, centre, y1)
    captions = json.loads(QUADRANT.read_text(encoding="utf-8"))["captions"]
    for caption in captions:
        x0, y0, x1, y1 = caption["patch"]
        patch = x0 - PLATE_EDGE, y0 - PLATE_EDGE, x1 + PLATE_EDGE, y1 + PLATE_EDGE
        mask = sum(draw(word, caption["height"] * SUPER / CAP_HEIGHT, 0, x, (y0 + y1 + caption["height"]) / 2, patch)
                   for word, x in zip(caption["words"], caption["at"]))[..., None]
        if sheet[patch[1]:patch[3], patch[0]:patch[2]].any():
            raise SystemExit(f"COCKPIT LETTERING FAIL: the sheet is not free at {patch}")
        sheet[patch[1]:patch[3], patch[0]:patch[2]] = np.array(PLATE) * (1 - mask) + np.array(PLATE_INK) * mask

    args.out.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.rint(np.clip(sheet, 0, 255)).astype(np.uint8)).save(args.out / "praetor_cockpit_ink_b.png")
    print(f"cockpit lettering: {len(LEGENDS + CAUTIONS)} legends, {len(captions)} throttle captions")


if __name__ == "__main__":
    main()
