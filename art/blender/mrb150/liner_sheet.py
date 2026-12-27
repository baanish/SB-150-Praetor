"""Pixel rectangles in the liner atlas, origin at top left. Opposing walls share upright islands."""

SIZE = 2048
RECT = {
    "roof": (5, 5, 1100, 498),
    "wall": (5, 513, 1080, 790),
    "frame": (1095, 513, 36, 890),
    "door": (1141, 5, 790, 202),
    "main wall": (1141, 217, 710, 329),
    "main roof": (1141, 556, 710, 206),
    "pipe": (1141, 772, 687, 32),
    "nose wall": (5, 1413, 586, 325),
    "nose roof": (601, 1413, 586, 291),
    "rack": (5, 1748, 547, 238),
    "end": (1141, 814, 543, 262),
    "divider": (1141, 1086, 543, 263),
    "web": (1941, 5, 63, 535),
    "well strip": (5, 1313, 528, 70),
    "well door": (543, 1313, 528, 90),
    "main end": (1694, 814, 310, 226),
    "main aft": (1694, 1050, 310, 226),
    "socket": (562, 1748, 422, 228),
    "nose end": (1694, 1286, 344, 183),
    "nose aft": (1694, 1479, 344, 183),
    "valves": (1197, 1359, 338, 370),
    "box": (994, 1746, 306, 210),
    "bottle": (1545, 1672, 238, 282),
    "block": (1793, 1672, 238, 135),
    "eye": (1310, 1739, 218, 218),
    "plug": (1545, 1359, 139, 139),
    "seal": (1545, 1508, 139, 90),
    "shoe": (1861, 550, 107, 128),
    "test": (1861, 688, 107, 107),
    "rail": (0, 2013, SIZE, 30),
}
SWATCHES = ("edge", "base", "light", "blue", "black", "brass", "silver", "green",
            "slate", "amber", "rubber", "steel", "rim", "bay", "rib", "inset")
for i, name in enumerate(SWATCHES):
    RECT[name] = (601 + i * 29, 1714, 19, 22)


def uv(key, x, y):
    left, top, width, height = RECT[key]
    return ((left + width * x) / SIZE, 1 - (top + height * y) / SIZE)
