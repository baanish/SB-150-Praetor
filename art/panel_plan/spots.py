"""Where the hatches on the pods, the tail and the stages end up, read off the model."""
from plan import *
d = load(); P, at, part, names = d["P"], d["at"], d["part"], list(d["names"])
def find(nm, u, v):
    on = part == names.index(nm); a = at[on].mean(1); i = np.argmin(((a - (u, v)) ** 2).sum(1)); return P[on][i].mean(0).round(2).tolist()
v = lambda q: q * RAD * 1.5
print("pod", [find("sponson_L", (a + b) / 2 - 38, v((d0 + d1) / 2)) for a, b, d0, d1, *_ in POD_HATCHES])
def fin(q, t, band):
    cd, c = m.fin_cdir(1, q), m.fin_chord(q); return q + 1.0 + t * c * cd.x / cd.y * m.fin_out(1).x, m.fin_le(1, q).y + t * c - 56.5 + band * layout.TAIL_BAND
def stab(x, t, band):
    cd, c = m.stab_cdir(1, x), m.stab_chord(x); return x + 0.3 + t * c * cd.x / cd.y, m.stab_le(1, x).y + t * c - 56.5 + (2 + band) * layout.TAIL_BAND
print("fin", [find("vtail_tip_L", *fin(9.62, .5, b)) for b in (0, 1)], "stab", [find("vtail_L", *stab(5.7, .5, b)) for b in (0, 1)])
T = np.array(tuple(m.SPAN_D)) * m.STG["travel"]
for k in (1, 2, 3):
    c, length = m.STG["chord"][k - 1], m.STG["length"][k - 1]; end = length + .3
    q = find("wing_tele%d_L" % k, end - 1.95, 0.3 + .25 * c + 1.1 + layout.STAGE_BAND * (2 * (k - 1) + 1)); print("lock", k, (np.array(q) + T * k).round(2).tolist())
