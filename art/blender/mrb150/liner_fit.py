"""Conservative separation of the inserts from the load prisms and moving meshes, in metres."""
import math

import numpy as np


def points(obj):
    return np.array([obj.matrix_world @ v.co for v in obj.data.vertices])


def verify(objects, new):
    bays = np.concatenate([points(o) for o in new[:4]])
    mains = np.concatenate([points(o) for o in new[4:6]])
    nose = points(new[6])
    gaps = {}

    def keep(name, gap):
        gaps[name] = round(float(gap), 5)
        if gap < .005:
            raise ValueError(f"{name}: separation {gap:.5f} m")

    # Reserve even the 100 mm margin of the generated racks, with no lower limit on the drop.
    for o in new:
        p = points(o)
        faces = np.array([f.vertices[:] for f in o.data.loop_triangles])
        low, high = p[faces].min(1), p[faces].max(1)
        for station in (15.5, 26.06, 39, 49.56):
            gaps_xyz = [low[:, 0] - 2.545, -2.545 - high[:, 0], low[:, 2] - 7.13376,
                        low[:, 1] - station - 10.56, station - high[:, 1]]
            keep(f"{o.name} / drop at {station}", np.max(gaps_xyz, axis=0).min())

    # A leaf's highest vertex over the arc, plus the furthest a point could travel to the nearest sample.
    doors = [o for o in objects if o.get("moves") in ("gear", "bays")]
    assert len(doors) == 12
    for o in doors:
        base = np.array(o["hinge_a"])
        axis = np.array(o["hinge_b"]) - base
        axis /= np.linalg.norm(axis)
        v = points(o) - base
        u = np.cross(axis, v)
        along = np.outer(v @ axis, axis)
        degrees = int(abs(o["open_deg"]))
        angles = np.radians(np.linspace(0, o["open_deg"], 2 * degrees + 1))
        z = base[2] + along[:, 2] + np.outer(np.cos(angles), (v - along)[:, 2]) + np.outer(np.sin(angles), u[:, 2])
        drift = np.linalg.norm(u, axis=1).max() * math.radians(.25)
        limit = z.max() + drift
        if o["moves"] == "bays":
            assert degrees == 70
            x = base[0] + along[:, 0] + np.outer(np.cos(angles), (v - along)[:, 0]) + np.outer(np.sin(angles), u[:, 0])
            keep(o.name + " / well", abs(mains[:, 0]).min() - abs(x).max() - drift)
            bottom = bays[:, 2].min()
        else:
            assert degrees == 90
            bottom = (nose if o.name.startswith("nose_") else mains)[:, 2].min()
        keep(f"{o.name} {degrees} deg", bottom - limit)

    front = nose[abs(nose[:, 0]) < .9]
    sides = nose[nose[:, 1] > 6.1]
    wheel = points(objects["mrb_wheel_F"]) - (0, 8.7, .66)
    radius = np.linalg.norm(wheel, axis=1).max()
    keep("nose tyre / ends", 8.7 - (2.48 - .66) - radius - front[:, 1].max())
    keep("nose tyre / walls", abs(sides[:, 0]).min() - radius)
    leg = points(objects["mrb_gear_F"])
    reach = np.linalg.norm(leg[:, 1:] - (8.7, 2.48), axis=1).max()
    keep("nose leg / ends", 8.7 - reach - front[:, 1].max())
    keep("nose leg / walls", abs(sides[:, 0]).min() - abs(leg[:, 0]).max())

    ends = abs(mains[:, 1] - 47).min()
    assert ends > 2.45
    for side in ("LM", "RM"):
        leg = points(objects["mrb_gear_" + side])
        wheel = points(objects["mrb_wheel_" + side])
        keep(side + " bogie / ends", ends - abs(wheel[:, 1] - 47).max())
        keep(side + " bogie / liner", fold_clearance(wheel, bays, True))
        keep(side + " leg / liner", fold_clearance(leg, bays, False))
        t = np.array([f.vertices[:] for f in objects["mrb_gear_" + side].data.loop_triangles])
        far = leg[t[(abs(leg[t, 1] - 47) > 2.45).any(1)]].reshape(-1, 3)
        keep(side + " leg / ends", fold_clearance(far, mains, False))
    return gaps


def fold_clearance(v, fixed, unsprung):
    """Half-degree steps, allowing the whole bump stroke while ground contact is possible."""
    x, z = abs(v[:, 0]) - 4.902792, v[:, 2] - 2.52
    lift = np.array([-.233208, 1.476])
    lift *= .64 / np.linalg.norm(lift)
    gap = math.inf
    for step in range(241):
        k = step / 240
        angle = math.radians(120 * k)
        c, s = math.cos(angle), math.sin(angle)
        dx, dz = lift * k if unsprung else (0, 0)
        bump = 1.6 if unsprung and k <= .2 else 0
        out = 4.902792 + (x + dx) * c + (z + dz) * s
        height = 2.52 - (x + dx) * s + (z + dz + bump) * c
        below = fixed[:, 2].min() - height.max()
        away = out.min() - abs(fixed[:, 0]).max()
        gap = min(gap, max(below, away))
    # Half a step of rotation and closure, plus the 60 m shrink arm's deviation from a slide.
    return gap - .036
