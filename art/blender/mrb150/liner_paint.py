"""Draw the liner maps in millimetres. Run with Python, Pillow and NumPy."""
import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from liner_sheet import RECT, SIZE, SWATCHES


PAINT = {
    "edge": ("#475764", 161), "base": ("#8195a5", 158), "light": ("#a9bbc8", 151),
    "blue": ("#5f7588", 164), "black": ("#222e38", 185), "brass": ("#c9a16b", 109),
    "silver": ("#c9d3d8", 100), "green": ("#99a381", 128), "slate": ("#657988", 152),
    "amber": ("#efb65b", 149), "rubber": ("#353e46", 200), "steel": ("#687683", 111),
    "bone": ("#e1e6de", 151), "collar": ("#87663e", 124), "glint": ("#e2c994", 102),
    "bay": ("#656b70", 167), "rib": ("#787f85", 158), "inset": ("#494f54", 170),
    "shadow": ("#354552", 183), "seat": ("#536776", 162), "rim": ("#93a8b8", 151),
    "hole": ("#15232b", 211), "lip": ("#b5c5ce", 154), "deep": ("#324655", 176),
}
STENCIL = {
    "S": ((7, 3, 5, 3, 5, 2, 2, 2, 2, 3.6, 7, 5.4, 7, 8.6, 5.6, 10, 1.4, 10, 0, 8.6, 0, 7, 2, 7, 2, 8, 5, 8, 5, 6.6, 0, 4.8, 0, 1.4, 1.4, 0, 5.6, 0, 7, 1.4),),
    "V": ((0, 0, 2.1, 0, 3.6, 7, 5.1, 0, 7.2, 0, 4.9, 10, 2.3, 10),),
    "C": ((7, 3.5, 5, 3.5, 5, 2, 2, 2, 2, 8, 5, 8, 5, 6.5, 7, 6.5, 7, 8.5, 5.5, 10, 1.5, 10, 0, 8.5, 0, 1.5, 1.5, 0, 5.5, 0, 7, 1.5),),
    "H": ((0, 0, 2, 0, 2, 4, 5, 4, 5, 0, 7, 0, 7, 10, 5, 10, 5, 6, 2, 6, 2, 10, 0, 10),),
    "P": ((0, 0, 2, 0, 2, 10, 0, 10), (1, 0, 6, 0, 7, 1, 7, 5.5, 6, 6.5, 1, 6.5, 1, 4.5, 5, 4.5, 5, 2, 1, 2)),
}
SCHEMES = {"grey": (.95, 1, 1.035), "blue-grey": (.83, 1.022, 1.14)}
EXPOSURE = {
    "roof": .65, "frame": .74, "web": .76, "rail": .78, "rack": .81, "box": .84, "door": .79,
    "bay": 1, "rib": 1.06, "inset": 1, "brass": 1, "green": 1, "pipe": .86, "bottle": .95,
    "eye": .95, "socket": .85, "plug": 1, "seal": .96, "valves": .84, "block": .83,
}


def coat(color, key):
    r, g, b = color.transpose(2, 0, 1)
    neutral = (r < b+10) & (g < b+12)
    tint = np.array(SCHEMES[args.scheme], dtype=np.float32)
    value = .2126*r + .7152*g + .0722*b
    color[neutral] = value[neutral, None]*tint
    color *= EXPOSURE.get(key, .73)


class Panel:
    def __init__(self, key, width, height, shade):
        self.key, self.w, self.h = key, width, height
        _, _, w, h = RECT[key]
        self.scale = min(4, 8192 // max(w, h))
        self.size = w * args.scale, h * args.scale
        self.sx, self.sy = w * self.scale / width, h * self.scale / height
        size = w * self.scale, h * self.scale
        self.color = Image.new("RGB", size, PAINT[shade][0])
        self.surface = Image.new("LA", size, (128, PAINT[shade][1]))
        self.shade = Image.new("L", size)
        self.layers = [ImageDraw.Draw(i) for i in (self.color, self.surface)]

    def draw(self, method, points, color, height, **options):
        if color == "ao":
            getattr(ImageDraw.Draw(self.shade), method)(points, fill=height, **options)
            return
        rgb, rough = PAINT[color]
        getattr(self.layers[0], method)(points, fill=rgb, **options)
        if height is not None:
            getattr(self.layers[1], method)(points, fill=(height, rough), **options)

    def box(self, x, y, w, h, color, height=128, radius=0):
        p = (round((x-w/2)*self.sx), round((y-h/2)*self.sy),
             round((x+w/2)*self.sx), round((y+h/2)*self.sy))
        self.draw("rounded_rectangle", p, color, height, radius=round(radius*min(self.sx, self.sy)))

    def disc(self, x, y, r, color, height=128):
        self.draw("ellipse", ((x-r)*self.sx, (y-r)*self.sy, (x+r)*self.sx, (y+r)*self.sy), color, height)

    def poly(self, points, color, height=None):
        self.draw("polygon", [(x*self.sx, y*self.sy) for x, y in points], color, height)

    def text(self, x, y, text, size):
        step = size / 10
        x -= step * (9*len(text)-2)/2
        for k, char in enumerate(text):
            for points in STENCIL[char]:
                self.poly([(x+step*(9*k+u), y+step*(v-5)) for u,v in zip(points[::2],points[1::2])], "bone")

    def bolt(self, x, y, r=27):
        self.disc(x, y, r*1.1, "rim", 129)
        self.disc(x, y, r, "seat", 108)
        self.disc(x, y, r*.73, "lip", 146)
        self.disc(x, y, r*.29, "edge", 120)

    def corners(self, x, y, w, h, r):
        for i in (-1, 1):
            for j in (-1, 1):
                self.bolt(x+i*w/2, y+j*h/2, r)

    def recess(self, x, y, w, h, r, color="slate", line=13):
        s = line * args.lines
        self.box(x, y+line*.45, w+line, h+line, "rim", 135, r+line*.4)
        self.box(x, y, w, h, "shadow", 93, r)
        self.box(x, y+line*.45, w-2*s, h-2*s, color, 114, max(0, r-s))

    def plate(self, x, y, w, h, color="base", line=12, rad=34):
        self.box(x, y, w, h, "ao", 80, rad)
        s = line * args.lines
        self.box(x, y+line*.55, w, h, "black", 96, rad)
        self.box(x, y, w-2*s, h-2*s, "lip", 159, rad*.86)
        self.box(x, y+line*.25, w-3*s, h-3*s, color, 151, rad*.78)

    def loom(self, points, diameter=42):
        for extra, color, height in ((24, "ao", 90), (12, "edge", 110), (0, "green", 154), (-22, "lip", 165)):
            path = [(round(x*self.sx), round(y*self.sy)) for x, y in points]
            self.draw("line", path, color, height, width=round((diameter+extra)*min(self.sx, self.sy)), joint="curve")

    def finish(self, sheets):
        w, h = self.size
        def raster(im):
            return np.asarray(im.resize(self.size, Image.Resampling.LANCZOS), np.float32)

        hmap, rough = [raster(i) for i in self.surface.split()]
        bevel = Image.fromarray(hmap.clip(0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.58*args.scale))
        dy, dx = np.gradient(np.asarray(bevel, np.float32))
        normal = np.stack((-dx, dy, np.full_like(dx, 32/args.scale)), axis=2)
        normal /= np.linalg.norm(normal, axis=2, keepdims=True)
        shade = self.shade.resize((w, h), Image.Resampling.LANCZOS)
        ao = np.asarray(shade.filter(ImageFilter.GaussianBlur(max(1, 36*w/self.w))), np.float32)
        fine = np.asarray(shade, np.float32)
        color = raster(self.color) * (1-(ao-.85*fine).clip(0)/250)[:, :, None]
        coat(color, self.key)
        if self.key == "pipe":
            profile = np.linspace(-.84, .84, h)[:, None]
            normal[:, :, 1] = -profile
            normal[:, :, 2] = np.sqrt(1-profile**2)
            color *= 1.03-.31*profile[:, :, None]**2
        if self.key in ("wall", "roof", "main roof", "nose wall", "nose roof", "end"):
            yy, xx = np.indices((h, w), dtype=np.float32)
            distance = np.minimum(np.minimum(xx, w-xx), np.minimum(yy, h-yy))
            color *= (1-.17*np.exp(-distance/(18*args.scale)))[:, :, None]
        grain = rng.normal(0, 1, (h, w)).astype(np.float32)
        wear = args.wear * (grain * 2 + (1-normal[:, :, 2])*42*(grain+.6))
        color += wear[:, :, None]
        rough += args.wear * grain * 5
        x, y = RECT[self.key][:2]
        border = 4*args.scale
        for sheet, data in zip(sheets, (color, (normal+1)*127.5, rough)):
            pad = [(border, border)]*2 + [(0, 0)]*(data.ndim-2)
            img = Image.fromarray(np.pad(np.rint(data).clip(0, 255).astype(np.uint8), pad, mode="edge"))
            sheet.paste(img, (x*args.scale-border, y*args.scale-border))


def ceiling():
    p = Panel("roof", 10560, 4740, "base")
    for i in range(12):
        p.box(550+880*i, 2370, 98, 4740, "ao", 88)
    for side in (-1, 1):
        y = 2370+side*1630
        p.box(5280, y+side*690, 10560, 105, "ao", 110)
        p.box(5280, 2370+side*900, 10560, 104, "ao", 85)
        for k in range(11):
            x = 990+880*k
            p.recess(x, y, 675, 1210, 101, "slate", 19)
            p.corners(x, y, 534, 1064, 22)
            if 3 <= k <= 7:
                continue
            p.recess(x, 2370+side*420, 660, 695, 80, "blue", 16)
            p.corners(x, 2370+side*420, 523, 556, 21)
        p.plate(5390, 2370+side*430, 4160, 605, "base", 17, 65)
        for k in range(5):
            x = 3630+k*880
            p.corners(x, 2370+side*430, 525, 459, 23)
        p.box(5280, 2370+side*430, 2260, 350, "ao", 98, 68)
    p.loom([(5280, 1470), (5280, 2370)])
    p.box(5280, 1542, 142, 73, "steel", 157, 12)
    p.box(5280, 2370, 524, 1550, "ao", 105, 85)
    return p


def wall():
    p = Panel("wall", 5280, 3885, "base")
    for i in range(6):
        p.box(550+i*880, 1943, 100, 3990, "ao", 95)
    for y in (505, 1605, 2805):
        p.box(2640, y, 5280, 100, "ao", 81)
    for k in range(5):
        x = 990+880*k
        p.recess(x, 253, 664, 323, 60, "blue", 16)
        p.recess(x, 3344, 650, 778, 83, "slate", 15)
        p.corners(x, 3344, 524, 638, 20)
        if k == 2:
            p.box(x, 1909, 685, 510, "ao", 126, 75)
            p.loom([(x, 1205), (x, 1750)])
            p.box(x, 1400, 112, 52, "rim", 162, 8)
            p.bolt(x-40, 1400, 12)
            p.bolt(x+40, 1400, 12)
        else:
            p.recess(x, 1943, 634, 453, 71, "slate", 15)
            p.corners(x, 1943, 521, 339, 22)
        p.corners(x, 930, 595, 550, 23)
        p.corners(x, 2507, 592, 345, 22)
    for y in (1205, 2315):
        p.box(2640, y, 5280, 102, "ao", 88)
        for x in (650, 2410, 4170):
            p.plate(x, y-40, 105, 226, "rim", 8, 18)
            p.bolt(x, y+38, 18)
    return p


def bulkheads():
    for key in ("end", "divider"):
        p = Panel(key, 5280, 5200, "slate")
        for side in (-1, 1):
            x = 2640+side*1665
            p.recess(x, 2070, 1440, 3660, 162, "blue", 23)
            for y in (1065, 2680):
                p.plate(x, y, 1180, 1320, "base", 21, 105)
                p.corners(x, y, 996, 1126, 32)
                p.recess(x, y, 850, 980, 80, "slate", 14)
            p.box(x, 3610, 1045, 130, "edge", 98, 51)
            for d in (-1, 1):
                p.bolt(x+d*596, 3610, 30)
            for y in (1406, 2566):
                p.box(2640+side*2560, y, 164, 320, "rubber", 84, 40)
            p.box(2640+side*900, 60, 232, 126, "edge", 104, 20)
        p.recess(2640, 2070, 1630, 3660, 212, "seat", 20)
        if key == "divider":
            for x in (2250, 3030):
                p.recess(x, 2070, 524, 3230, 192, "slate", 25)
                for y in (610, 3530):
                    p.bolt(x, y, 38)
        else:
            p.plate(2640, 2070, 1340, 3180, "base", 26, 175)
            p.corners(2640, 2070, 1070, 2860, 36)
            for y in (1230, 2070, 2910):
                p.recess(2640, y, 870, 563, 126, "slate", 20)
            p.box(2640, 4132, 5350, 118, "shadow", 102)
            p.box(2640, 4120, 5350, 71, "rim", 160)
            p.recess(2640, 4511, 2420, 388, 90, "blue", 15)
        yield p


def door():
    p = Panel("door", 10560, 2640, "slate")
    for i in range(8):
        x = 370+(i+.5)*1227.5
        for y, h in ((353, 528), (1192, 797), (2057, 736)):
            p.recess(x, y, 1024, h, 96, "seat", 17)
            p.corners(x, y, 866, h-155, 22)
    return p


def rack():
    p = Panel("rack", 1560, 540, "light")
    p.plate(780, 270, 1484, 473, "rim", 13, 84)
    p.loom([(1560, 270), (1450, 270), (1370, 60), (1040, 60), (930, 270), (780, 270)], 33)
    for x in (350, 1210):
        p.disc(x, 270, 215, "edge", 126)
        p.disc(x, 270, 197, "slate", 145)
        for a in range(8):
            theta = (a+.5)*math.pi/4
            p.bolt(x+190*math.cos(theta), 270+190*math.sin(theta), 12)
    p.corners(780, 270, 1298, 345, 19)
    p.recess(780, 270, 307, 361, 49, "deep", 12)
    p.disc(780, 270, 129, "silver", 165)
    p.disc(780, 270, 117, "black", 112)
    return p


def lock():
    p = Panel("eye", 348, 348, "slate")
    for r, c, z in ((157, "black", 116), (146, "steel", 155), (138, "silver", 169),
                    (121, "edge", 114), (111, "hole", 65), (91, "shadow", 86)):
        p.disc(174, 174, r, c, z)
    p.box(174, 174, 68, 188, "hole", 70, 17)
    for i in (-1, 1):
        p.box(174+54*i, 174, 39, 130, "brass", 140, 6)
        p.box(174+54*i, 174, 21, 101, "silver", 166, 3)
        p.disc(174, 174+60*i, 12, "steel", 126)
    return p


def lamp():
    p = Panel("box", 420, 230, "edge")
    p.plate(210, 115, 400, 212, "base", 6, 25)
    p.corners(210, 115, 342, 156, 10)
    p.recess(210, 115, 301, 157, 34, "rubber", 6)
    p.box(210, 115, 271, 130, "bone", 162, 22)
    for x in (150, 270):
        p.box(x, 115, 13, 159, "steel", 181, 5)
    return p


def trims():
    p = Panel("frame", 100, 4300, "light")
    p.box(50, 2150, 88, 4300, "rim", 143)
    for y in (115, 1240, 3060, 4185):
        p.bolt(50, y, 21)
    yield p
    p = Panel("web", 110, 1680, "rim")
    p.recess(55, 840, 61, 1390, 30, "base", 7)
    for y in (80, 1600):
        p.bolt(55, y, 20)
    yield p
    p = Panel("pipe", 7040, 300, "green")
    for i in (0, 2, 3, 5, 7):
        x = 382+i*880
        p.box(x, 150, 159, 316, "rubber", 162)
        if i in (2, 5):
            p.box(x, 150, 94, 316, "brass", 181)
    yield p
    p = Panel("rail", 7040, 90, "rim")
    for i in (0, 2, 3, 6):
        x = 382+i*880
        p.box(x, 45, 150, 94, "rubber", 139)
        p.box(x, 45, 122, 94, "collar", 157)
        p.box(x-3, 45, 101, 94, "brass", 169)
        p.box(x-49, 45, 7, 94, "glint", 173)
        p.bolt(x, 45, 20)
        p.box(x, 45, 18, 5, "rubber", 115)
    yield p
    p = Panel("shoe", 360, 540, "rim")
    p.plate(180, 270, 316, 486, "base", 9, 46)
    p.corners(180, 270, 225, 393, 16)
    p.recess(180, 270, 183, 301, 58, "edge", 11)
    p.box(180, 270, 136, 249, "steel", 157, 43)
    p.box(180, 270, 105, 211, "lip", 165, 34)
    yield p


def main_panels():
    p = Panel("well door", 2484, 333, "slate")
    for x in (621, 1863):
        p.recess(x, 166, 1074, 247, 56, "blue", 11)
        for dx in (-455, 455):
            for y in (98, 234):
                p.disc(x+dx, y, 15, "shadow", 104)
                p.disc(x+dx, y, 10.5, "lip", 152)
                p.box(x+dx, y, 12.5, 3.5, "edge", 110)
    yield p
    p = Panel("well strip", 5688, 720, "slate")
    for x in (980, 2222, 3466, 4708):
        for y in (171, 549):
            p.recess(x, y, 1082, 246, 64, "blue", 15)
            p.corners(x, y, 929, 149, 22)
    yield p
    p = Panel("main roof", 5760, 1510, "base")
    for x in (780, 1800, 2880, 3960, 4980):
        p.box(x, 632, 63, 1264, "ao", 123)
        p.box(x, 746, 112, 1463, "blue", 140)
        p.box(x, 746, 66, 1463, "light", 166)
        for y in (75, 1406):
            p.bolt(x, y, 20)
    for x, w in ((380, 512), (1290, 794), (2340, 854), (3420, 854), (4470, 794), (5380, 512)):
        p.recess(x, 751, w, 1280, 92, "blue", 18)
        p.corners(x, 751, w-138, 1138, 24)
    yield p
    p = Panel("main wall", 5760, 2700, "base")
    for x in (420, 1200, 1980, 3780, 4560, 5340):
        p.box(x, 1760, 65, 1450, "ao", 104)
        p.box(x, 763, 78, 1314, "rim", 142)
    for x in (810, 1590, 4170, 4950):
        p.recess(x, 596, 588, 918, 83, "slate", 16)
        p.corners(x, 596, 460, 783, 23)
        p.recess(x, 1420, 598, 252, 49, "blue", 14)
        p.corners(x, 2302, 510, 200, 22)
    p.plate(2880, 608, 1470, 846, "slate", 16, 98)
    p.corners(2880, 608, 1300, 694, 21)
    for x in (2440, 2880, 3320):
        p.recess(x, 608, 259, 513, 74, "blue", 17)
    p.box(2880, 1154, 5700, 53, "shadow", 113)
    p.box(2880, 1141, 5700, 32, "light", 165)
    for y in (1260, 1510, 1740, 1975, 2220):
        p.box(2880, y, 5760, 65, "ao", 72)
    for x in (420, 1980, 3780, 5340):
        for y in (1500, 1950):
            p.plate(x+112, y, 106, 247, "rim", 9, 14)
            p.bolt(x+112, y-85, 18)
    yield p
    for key in ("main end", "main aft"):
        p = Panel(key, 1700, 3000, "slate")
        p.recess(837, 1430, 1493, 2206, 157, "blue", 23)
        for y in (1520, 1940, 2000):
            p.disc(144, y, 49, "steel", 147)
            p.disc(144, y, 39, "edge", 109)
        if key == "main end":
            p.plate(700, 1420, 854, 1445, "base", 21, 85)
            p.corners(700, 1340, 711, 1096, 25)
            p.box(700, 1400, 624, 1126, "ao", 140, 89)
            p.loom([(144, 2000), (700, 2000)])
            p.box(287, 2000, 104, 104, "steel", 173, 12)
            p.box(287, 2000, 64, 110, "rubber", 178, 9)
            p.disc(700, 2000, 66, "steel", 160)
            p.disc(700, 2000, 43, "rubber", 92)
        else:
            p.plate(774, 1006, 1038, 414, "base", 17, 63)
            p.corners(774, 1006, 880, 285, 21)
            p.box(700, 1520, 706, 358, "ao", 106, 73)
            p.loom([(144, 2000), (970, 2000), (1180, 1790), (1180, 1350)])
            p.loom([(144, 1940), (946, 1940), (1110, 1776), (1110, 1350)], 32)
            for x in (423, 807):
                p.box(x, 1970, 58, 179, "rim", 170, 11)
            p.plate(1145, 1333, 206, 145, "steel", 11, 32)
            p.corners(1145, 1333, 134, 82, 11)
        yield p
    p = Panel("valves", 630, 1130, "rim")
    p.recess(315, 565, 516, 1010, 81, "slate", 14)
    p.recess(315, 565, 332, 949, 115, "seat", 16)
    p.corners(315, 565, 460, 897, 19)
    yield p
    p = Panel("bottle", 785, 930, "green")
    for y in (170, 760):
        p.box(393, y, 787, 112, "rubber", 143)
    p.box(393, 295, 787, 25, "bone", None)
    p.box(393, 433, 191, 146, "rubber", 132, 11)
    p.text(393, 433, "HP", 81)
    yield p


def nose_panels():
    p = Panel("nose roof", 4220, 2100, "rim")
    for x, w in ((472, 714), (1919, 1628), (3510, 1012)):
        p.recess(x, 1050, w, 1630, 113, "slate", 18)
        p.corners(x, 1050, w-141, 1477, 24)
        if w > 1500:
            p.recess(x, 1050, 1397, 361, 66, "seat")
            for y in (564, 1536):
                p.plate(x, y, 1316, 427, "base", 13, 39)
                p.corners(x, y, 1206, 312, 21)
                p.recess(x, y, 929, 228, 67, "blue")
    for x in (950, 2880):
        p.box(x, 1050, 122, 2100, "ao", 92)
    yield p
    p = Panel("nose wall", 4220, 2310, "base")
    for x in (57, 1555, 2735, 4162):
        p.box(x, 800, 117, 740, "ao", 113)
        p.box(x, 764, 145, 996, "slate", 115, 45)
    p.box(2110, 1250, 4080, 163, "ao", 107, 33)
    for x in (1030, 3275):
        p.recess(x, 797, 727, 545, 71, "blue", 18)
        p.corners(x, 797, 574, 410, 23)
        p.recess(x, 1554, 821, 279, 59, "slate", 13)
        p.corners(x, 1554, 677, 160, 20)
    p.plate(2145, 815, 934, 578, "seat", 17, 85)
    p.box(2145, 815, 808, 402, "ao", 88)
    p.loom([(2145, 1250), (2145, 930)])
    p.box(2145, 1135, 102, 54, "steel", 166, 8)
    yield p
    for key in ("nose end", "nose aft"):
        p = Panel(key, 2100, 2240, "base")
        p.recess(1050, 914, 1761, 1230, 156, "slate", 19)
        p.corners(1050, 914, 1533, 1010, 36)
        if key == "nose end":
            p.plate(1050, 881, 1324, 749, "blue", 18, 115)
            p.box(1050, 881, 1150, 620, "ao", 132, 86)
            for sign in (-1, 1):
                p.loom([(1050+sign*510, 922), (1050+sign*704, 922), (1050+sign*945, 1190), (1050+sign*1050, 1190)])
                p.box(1050+sign*913, 1160, 62, 138, "steel", 171, 11)
        else:
            p.plate(1050, 946, 1190, 790, "blue", 19, 93)
            p.corners(1050, 946, 1020, 602, 25)
            p.recess(1050, 946, 728, 462, 65, "slate", 16)
            for sign in (-1, 1):
                p.loom([(1050+sign*1050, 1190), (1050+sign*839, 1190), (1050+sign*695, 1334), (1050+sign*695, 1450)])
                p.box(1050+sign*695, 1446, 120, 116, "rubber", 136, 26)
                p.disc(1050+sign*695, 1446, 41, "steel", 161)
        yield p
    p = Panel("socket", 1150, 620, "rim")
    p.recess(575, 310, 1000, 495, 100, "base", 10)
    p.corners(575, 310, 854, 386, 20)
    for x in (289, 861):
        p.disc(x, 310, 179, "shadow", 90)
        p.disc(x, 310, 163, "steel", 138)
    p.box(575, 308, 191, 236, "edge", 123, 13)
    p.text(575, 252, "SVC", 61)
    p.box(575, 347, 125, 12, "bone", None)
    yield p
    p = Panel("seal", 280, 280, "steel")
    for r, c, z in ((130, "black", 110), (124, "brass", 147), (109, "edge", 121)):
        p.disc(140, 140, r, c, z)
    for i in range(4):
        a = math.pi/4+i*math.pi/2
        p.bolt(140+116*math.cos(a), 140+116*math.sin(a), 6)
    p.box(140, 23, 11, 22, "bone", None)
    yield p
    p = Panel("plug", 200, 200, "hole")
    p.disc(100, 100, 85, "deep", 107)
    p.disc(100, 100, 70, "black", 112)
    for x, y in ((100, 100), (63, 73), (137, 73), (100, 145)):
        p.disc(x, y, 15, "hole", 81)
        p.disc(x, y, 10, "brass", 154)
        p.disc(x, y, 6, "bone", 166)
    yield p
    p = Panel("test", 200, 200, "hole")
    p.disc(100, 100, 85, "steel", 114)
    p.disc(100, 100, 73, "black", 102)
    for i in range(8):
        a = i*math.pi/4
        p.disc(100+48*math.cos(a), 100+48*math.sin(a), 8, "brass", 153)
    p.box(100, 100, 20, 27, "deep", 75, 4)
    yield p
    p = Panel("block", 860, 478, "slate")
    p.plate(430, 239, 763, 397, "rim", 13, 52)
    p.corners(430, 239, 623, 276, 21)
    p.recess(430, 239, 524, 260, 57, "rubber", 14)
    p.box(430, 239, 459, 196, "bone", 161, 31)
    yield p


def paint():
    size = (SIZE*args.scale,)*2
    sheets = (Image.new("RGB", size, "#435564"), Image.new("RGB", size, "#8080ff"),
              Image.new("L", size, 155))
    for key in SWATCHES:
        Panel(key, 150, 183, key).finish(sheets)
    for fn in (ceiling, wall, door, rack, lock, lamp):
        fn().finish(sheets)
    for group in (bulkheads, trims, main_panels, nose_panels):
        for panel in group():
            panel.finish(sheets)
    color, normal, roughness = sheets
    black = Image.new("L", size)
    packed = Image.merge("RGBA", (black, black, black, ImageOps.invert(roughness)))
    for image, label in zip((color, normal, packed), ("b", "n", "m")):
        image.save(args.out / f"liner_{label}.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--wear", type=float, default=.28)
    parser.add_argument("--lines", type=float, default=1.0)
    parser.add_argument("--scheme", choices=SCHEMES, default="blue-grey")
    parser.add_argument("--scale", type=int, choices=(1, 2), default=1)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(150)
    paint()
