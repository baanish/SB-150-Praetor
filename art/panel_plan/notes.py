"""Titles, numbers and notes on the close views: python notes.py"""
from no_blender import OUT
import sys
from PIL import Image, ImageDraw, ImageFont
F = lambda s, b=False: ImageFont.truetype('arial%s.ttf' % ('bd' if b else ''), s)
G = (22, 120, 60)
HEAVY = 'Lines are still drawn a little heavier here than they would be painted.'
P = {
'wing': ('plan_1_wing_middle', 'Panel plan, seen from above: wing middle (rough drawing, nothing painted yet)',
 [(600,476,1),(600,716,1),(269,1179,2),(631,1179,2),(1500,990,3),(1245,700,4),(1688,780,4),(338,290,5),(562,290,5)],
 [(1, "The front seam runs across from wing to wing. The seam along the body's side is gone on top: C-17 photos show none there."),
  (2, 'The curved edge of the raised back is the joint you see instead. Straight lines stop at it, as on a C-17.'),
  (3, "The four spoilers painted on the inner wing are gone. They aren't real parts and never moved. The outer ones, which do move, stay."),
  (4, 'The ribs are faint rivet rows now. Hard lines cross the wing only at the slide joint, beside moving parts and at the ends of the front panels.'),
  (5, 'Lines along the back end at a frame. None stops in open skin.'),
  (0, 'The skin is one grey. What stands out: gaps round moving parts, bare metal engine lips, and dirt running back over the flaps.@The one hatch on top is the fuel filler.@' + HEAVY)]),
'corner': ('plan_5_wing_corner', 'Panel plan, front left of the wing middle, from above (rough drawing, nothing painted yet)', [],
 [(0, "No square corner is left here: the seam along the body's side is gone, and the front seam bends gently and runs on across the body.@"
      "The curve on the right is the edge of the raised back. It opens towards the tail, as the fairing on a C-17 does.@"
      "The hatch on the wing is the fuel filler. Every hatch and access door now has rounded corners.@" + HEAVY)]),
'side': ('plan_2_body_side', 'Panel plan, left side with the wing and truss taken off (rough drawing, nothing painted yet)',
 [(378,500,6),(734,500,6),(1092,500,6),(1600,410,6)],
 [(6, 'Lines along the body cross every frame without a step. They start and end only at frames.'),
  (0, "Number 7, NO STEP on the body's side, goes: nobody stands there. The pale patch sits under the wing and is never seen.@"
      "Hatches, front to back: flare dispenser, air conditioning, and the door behind the wing. On the wheel fairing: refuelling.@" + HEAVY)]),
'tail': ('plan_3_tail', 'Panel plan, tail from above (rough drawing, nothing painted yet)',
 [(783,170,8),(897,170,8),(866,1240,9),(637,695,10),(1043,695,10),(573,680,11),(1108,680,11)],
 [(8, 'The walkway lines run clear. The hatches under them are gone.'),
  (9, "No line cuts through a hatch. The power unit's doors are underneath, each whole inside one panel."),
  (10, "The tail's spar lines end on its joint with the body, not in open skin."),
  (11, 'The tail ribs are faint rivet rows now. Hard lines cross the tail only at its root and its tips.'),
  (0, HEAVY)]),
'cowl': ('plan_4_cowl', 'Panel plan, outer side of engine 6 with its truss taken off (rough drawing, nothing painted yet)',
 [(960,560,12),(480,560,13),(480,340,14)],
 [(12, 'About eight hatches on this side become one, for engine oil. The only other one is underneath, for the starter.'),
  (13, "The ring joint that ran through the truss's attachment plate is gone. The rear ring is where the bare metal of the exhaust starts."),
  (14, 'The two cut-off hatches on the pylon are gone. Its joints line up with the rings on the engine.'),
  (0, HEAVY)])}


def draw(k):
    name, title, marks, legend = P[k]
    im = Image.open(OUT + '/c_%s.png' % k); W, H = im.size
    o = Image.new('RGB', (W, H + 600), 'white'); o.paste(im, (0, 50)); d = ImageDraw.Draw(o)
    fit = lambda rows, s, room: s if max(d.textlength(r, font=F(s)) for r in rows) < room else fit(rows, s - 1, room)
    d.text((14, 10), title, fill='black', font=F(fit([title], 27, W - 28)))
    def badge(x, y, n):
        d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=G); d.text((x, y), str(n), fill='white', font=F(26 if n < 10 else 23, True), anchor='mm')
    for q in marks: badge(*q)
    s = fit([r for _, t in legend for r in t.split('@')], 25, W - 100)
    y = H + 70
    for n, t in legend:
        if n: badge(38, y + 20, n)
        for r in t.split('@'): d.text((78 if n else 16, y + 6), r, fill='black', font=F(s)); y += 34
        y += 18
    o = o.crop((0, 0, W, y + 6)); o.save(OUT + '/%s.jpg' % name, quality=92); print(name, o.size)


for k in sys.argv[1:] or P: draw(k)
