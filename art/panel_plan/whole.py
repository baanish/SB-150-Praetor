"""The whole aircraft on one sheet, today's lines beside the plan: python whole.py"""
from no_blender import OUT
import math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from plan import *
Image.MAX_IMAGE_PIXELS = None
F = lambda s, b=False: ImageFont.truetype('arial%s.ttf' % ('bd' if b else ''), s)
G, INK, RED = (22, 120, 60), (20, 24, 32), (190, 40, 40)
W, GAP, M = 2496, 120, 90


def skin(s, deg):
    w, crown, belly, mid = section(s)
    sn, cs = math.sin(deg * RAD), math.cos(deg * RAD)
    r = 1 / math.hypot(sn / w, cs / ((crown - mid) if cs > 0 else (mid - belly)))
    return r * sn, s, mid + r * cs


on_wing = lambda x, t: (lambda q: (x, q.y, q.z))(m.le_at(1, x) + m.CDIR * (t * m.chord(x)))
KEY = {}
POD, FIN_HATCH = (2.52, 2.45), (10.11, 67.71, 11.06)  # from spots.py
LOCKS = ((52.51, 44.11, 7.51), (71.38, 49.07, 6.71), (90.26, 54.04, 5.9))
def mark(letter, name, *points): KEY[letter] = (name, points)
def body(i): a, b, d0, d1, *_ = BODY_HATCHES[i]; return skin((a + b) / 2, (d0 + d1) / 2)
mark('A', 'radios and computers', ('side', body(0)), ('belly', body(0)))
mark('B', 'crew door', ('side', body(1)))
mark('C', 'ground power plug', ('side', body(2)), ('belly', body(2)))
mark('D', 'flare dispensers', ('belly', body(3)), ('side', body(8)))
mark('E', 'air conditioning', ('belly', body(4)))
mark('F', 'door behind the wing', ('side', body(5)))
mark('G', 'tail hydraulics', ('belly', body(6)))
mark('H', 'power unit doors', ('belly', body(7)))
mark('J', 'refuelling', ('side', (5, 42.7, POD[0])))
mark('K', 'landing gear hydraulics', ('side', (5, 51.1, POD[1])))
mark('L', 'fuel filler', ('top', on_wing(8.2, 0.25)))
mark('M', 'fuel tank covers', *[('belly', on_wing((a + b) / 2, t)) for a, b, t, up, n in WING_HATCHES if n == 'tank' and a > 29])
mark('N', 'engine oil', *[('top', (x - 1.95, y + 2.4, 0)) for x, y in ((10.6, 24.91), (16.6, 27.09), (22.6, 28.92))])
mark('P', 'engine starter', *[('belly', (x - 1.3, y + 2.4, 0)) for x, y in ((10.6, 24.91), (16.6, 27.09), (22.6, 28.92))])
mark('Q', 'tail control motors', ('side', FIN_HATCH), ('belly', FIN_HATCH))
mark('R', 'locks for the sliding wing', *[('span_belly', q) for q in LOCKS])

BOXES = {'top': (-39, 39, -75.6, 0.6, 32), 'belly': (-39, 39, -75.6, 0.6, 32), 'side': (-0.6, 75.6, 0.6, 13.6, 32), 'span_top': (-96, 0.5, -62, -22, 26), 'span_belly': (-0.5, 96, -62, -22, 26)}
def spot(view, p):
    u0, u1, v0, v1, px = BOXES[view]; x, s, z = p
    u, v = {'top': (-x, -s), 'span_top': (-x, -s), 'belly': (x, -s), 'span_belly': (x, -s), 'side': (s, z)}[view]
    return (u - u0) * px, (v1 - v) * px


ROWS = [('top', 'From above'), ('belly', 'From below'), ('side', 'Left side'), ('span_top', 'Wing slid out, from above (left half)'), ('span_belly', 'Wing slid out, from below (left half)')]
ims = {}
for v, _ in ROWS:
    for k in ('today', 'plan'): ims[v, k] = Image.open(OUT + '/%s_%s.png' % (v, k)).convert('RGB')
    if v.startswith('span'):  # the empty bottom and top go
        for k in ('today', 'plan'): ims[v, k] = ims[v, k].crop((0, 0, ims[v, k].width, int(26 * 36)))
H = 330 + sum(ims[v, 'plan'].height + 130 for v, _ in ROWS) + 760
sheet_ = Image.new('RGB', (2 * M + 2 * W + GAP + 60, H), 'white'); d = ImageDraw.Draw(sheet_)
d.text((M, 50), 'SB-150 Praetor: panel plan', font=F(84, True), fill=INK)
x1, x2 = M, M + W + GAP
d.text((x1, 190), "Today's lines", font=F(64, True), fill=RED); d.text((x2, 190), 'The plan', font=F(64, True), fill=G)
d.text((x2 + 320, 206), '(a drawing, nothing is painted yet. Pale lines across the wings and tail are rivet rows)', font=F(40), fill=INK)
y = 300
for v, title in ROWS:
    d.text((x1, y + 10), title, font=F(48, True), fill=INK); y += 90
    for k, x in (('today', x1), ('plan', x2)): sheet_.paste(ims[v, k], (x, y))
    d = ImageDraw.Draw(sheet_)
    for L, (name, pts) in KEY.items():
        for vv, p in pts:
            if vv != v: continue
            for side in ((1, -1) if v in ('belly', 'top') else (1,)):
                a, b = spot(v, (p[0] * side, p[1], p[2])); a += x2; b += y
                dx, dy = ((62 if (a - x2) > W / 2 else -62), 0) if v in ('belly', 'top') and abs(p[0]) < 5 and L not in 'GH' else (0, 62 if v == 'side' and L in 'ACJK' else -62)
                if v == 'side' and L in 'JK': dy = 80
                if L == 'H': dx, dy = 70 if a - x2 > W / 2 else -70, 0
                if v == 'span_belly': dx, dy = 0, 85
                d.line((a, b, a + dx, b + dy), fill=G, width=5); d.ellipse((a + dx - 24, b + dy - 24, a + dx + 24, b + dy + 24), fill=G)
                d.text((a + dx, b + dy), L, font=F(32, True), fill='white', anchor='mm')
    y += ims[v, 'plan'].height + 40
d.text((M, y + 10), 'What each hatch is for', font=F(52, True), fill=INK)
for i, (L, (name, _)) in enumerate(KEY.items()):
    cx, cy = M + 30 + (i // 6) * 760, y + 120 + (i % 6) * 72
    d.ellipse((cx - 28, cy - 28, cx + 28, cy + 28), fill=G); d.text((cx, cy), L, font=F(36, True), fill='white', anchor='mm'); d.text((cx + 50, cy), name, font=F(44), fill=INK, anchor='lm')
d.text((x2, y + 10), 'What each shade means', font=F(52, True), fill=INK)
for i, (z, (tone, what)) in enumerate(TONES.items()):
    cx, cy = x2 + (i // 4) * 1100, y + 120 + (i % 4) * 100
    d.rectangle((cx, cy - 36, cx + 150, cy + 36), fill=tuple(min(250, int(c * tone)) for c in (203, 208, 215)), outline=INK, width=2); d.text((cx + 180, cy), what, font=F(44), fill=INK, anchor='lm')
sheet_ = sheet_.crop((0, 0, sheet_.width, y + 570)); sheet_.save(OUT + '/plan_whole_aircraft.png'); sheet_.convert('RGB').resize((sheet_.width // 2, sheet_.height // 2), Image.LANCZOS).save(OUT + '/plan_whole_aircraft_small.jpg', quality=90); print(sheet_.size)
