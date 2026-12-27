"""Match the fixed liners and removable inserts to liner_sheet. All positions before the door pose."""
import math

from mathutils import Vector

from liner_sheet import uv

STATIONS = (15.5, 26.06, 39.0, 49.56)
CHANNEL = "Praetor liners"


def project(points, key, u, v):
    def bounds(axis):
        values = [axis.dot(p) for p in points]
        a, b = min(values), max(values)
        return [(x-a)/(b-a) for x in values]
    return [uv(key, x, y) for x, y in zip(bounds(u), bounds(v))]


def face(points, key):
    origin = points[0]
    u = max((p-origin for p in points), key=lambda d: d.length_squared).normalized()
    n = max((u.cross(p-origin) for p in points), key=lambda d: d.length_squared)
    return project(points, key, u, n.cross(u))


X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))


def liner(f, p, c, n, start):
    offset = start + (10.56 if c.y > start+10.56 else 0)
    if f.index < 24:
        if abs(n.z) > .99:
            return [uv("roof", (q.y-offset)/10.56, .5-q.x/4.74) for q in p]
        if abs(n.x) > .99:
            first = min(t.y for t in p)
            return [uv("wall", (q.y-first)/5.28, (6.95875-q.z)/3.885) for q in p]
        return face(p, "bay")
    if f.index < 72:
        if abs(n.y) > .99:
            key = "divider" if abs(c.y-start-10.56) < .06 else "end"
            return [uv(key, .5-n.y*q.x/5.28, (7.21-q.z)/5.2) for q in p]
        return face(p, "edge")
    if f.index < 648:
        if n.z < -.99 and c.z > 7.1:
            return project(p, "frame", Y, -X)
        if n.x*c.x < -2.5:
            return project(p, "frame", Y, -Z)
        return face(p, "inset")
    if abs(n.y) > .98:
        return face(p, "steel")
    if abs(c.x) < 1:
        key = "pipe"
    elif f.material_index == 2:
        key = "black" if c.z > 5.82 or 4.65 < c.z < 4.72 else "steel"
    elif abs(n.x) > .9:
        return [uv("rail", (q.y-start)/7.04, .5-(q.z-c.z)/.09) for q in p]
    else:
        key = "inset"
    return project(p, key, Y, n.cross(Y))


def overhead(f, p, c, n):
    if c.z < 6:
        if n.x*c.x < -2.5:
            if c.z < 4.3:
                return web(p)
            return project(p, "box" if abs(c.x) < 2.57 else "rib", n.x*Y, -Z)
        return face(p, "inset")
    if n.z < -.99:
        if abs(c.x) > .9:
            return web(p)
        if len(p) == 10:
            return project(p, "plug", X, Y)
        if abs(c.x) > .25 and max(q.x for q in p)-min(q.x for q in p) < .36:
            if max(q.y for q in p)-min(q.y for q in p) > .4:
                return project(p, "shoe", X, Y)
            return project(p, "eye", X, Y)
        return project(p, "rack", X, Y)
    return face(p, "inset")


def web(p):
    across, along = sorted((p[1]-p[0], p[2]-p[1]), key=lambda v: v.length)
    return project(p, "web", across, along)


def door(f, p, c, n, start):
    if f.material_index == 2:
        if 64 <= f.index < 128:
            return [uv("door", (q.y-start)/10.56, abs(q.x)/2.64) for q in p]
        return face(p, "rib" if n.z > .7 else "inset")
    if f.material_index == 3:
        return face(p, "steel")


def well_door(f, p, c, n):
    if f.material_index == 1:
        if 50 <= f.index < 70:
            edge = 3.2276 if abs(c.x) < 3.5596 else 3.5595
            return [uv("well door", abs(q.y-47)/2.484, (abs(q.x)-edge)/.333) for q in p]
        if 40 <= f.index < 80:
            return face(p, "slate")
        return face(p, "rim" if n.z > .6 else "edge")


def nose_door(f, p, c, n):
    if f.material_index == 1:
        return face(p, "slate" if n.z > .8 else "edge")


def inner_roof(f, p, c, n):
    if all(43.199 < q.y < 50.401 and 3.17 < abs(q.x) < 3.695 and 3.61 < q.z < 4.517 for q in p):
        return [uv("well strip", (q.y-43.2)/7.2, (4.52-q.z)/.91) for q in p]


def sponson(f, p, c, n):
    if f.material_index not in (1, 2) or not 44.119 < c.y < 49.881:
        return
    if c.z > 4.34:
        if f.material_index == 1 and min(q.z for q in p) < 3.32 and max(q.z for q in p) > 5.59:
            return face(p, "slate")
        return
    if f.material_index == 2:
        if 2.3 < c.z < 2.86 and max(q.y for q in p)-min(q.y for q in p) > 5:
            return project(p, "pipe" if c.z > 2.65 else "rail", Y, n.cross(Y))
        return face(p, "steel")
    if abs(n.y) > .99 and abs(c.y-47) > 2.875:
        key = "main end" if c.y < 47 else "main aft"
        return [uv(key, (abs(q.x)-3.15)/1.70, (4.34-q.z)/3) for q in p]
    if abs(abs(c.x)-3.174) < .0005 and abs(n.x) > .99:
        return [uv("main wall", (q.y-44.12)/5.76, (4.32-q.z)/2.7) for q in p]
    if abs(c.x) > 4.65 and abs(n.x) > .98 and all(1.94 <= q.z <= 3.457 for q in p):
        if max(q.z for q in p)-min(q.z for q in p) > 1.4:
            return [uv("well strip", .5-(abs(q.y-47)-.72)/4.32, (3.456-q.z)/1.52) for q in p]
    if n.z < -.5 and min(q.z for q in p) >= 3.45 and max(abs(q.x) for q in p) <= 4.675:
        if max(q.y for q in p)-min(q.y for q in p) > .1:
            return [uv("main roof", (q.y-44.12)/5.76, (abs(q.x)-3.174)/1.51) for q in p]
    if abs(c.x) > 4.6:
        return face(p, "blue")
    return face(p, "rim" if abs(n.y) < .1 else "edge")


def main_equipment(f, p, c, n):
    if abs(c.x) < 3.51:
        return face(p, "steel")
    if c.y > 47:
        if n.y < -.99 and c.y < 49.81:
            return project(p, "box", X, -Z)
        return face(p, "rim" if n.y < -.99 else "edge")
    if c.y < 44.17 and c.z > 2.37:
        return project(p, "valves", -X, -Z) if n.y > .99 else face(p, "edge")
    if c.z < 2.47 or c.z > 3.4:
        return face(p, "brass" if 2.41 < c.z < 2.47 or c.z > 3.43 else "steel")
    if len(p) == 12 or max(q.z for q in p)-min(q.z for q in p) < .14:
        if abs(c.y-44.335) < .145 and (abs(c.z-2.64) < .04 or abs(c.z-3.23) < .04):
            return face(p, "rim" if abs(n.y) > .65 else "steel")
        return face(p, "steel")
    f.use_smooth = True
    x = math.copysign(3.85, c.x)
    angles = [math.atan2(x-q.x, q.y-44.335) for q in p]
    if max(angles)-min(angles) > math.pi:
        angles = [math.pi if abs(a+math.pi) < .001 else a for a in angles]
        if min(angles) < 0:
            angles = [-math.pi if abs(a-math.pi) < .001 else a for a in angles]
    return [uv("bottle", .5+a/math.tau, (3.4-q.z)/.93) for a, q in zip(angles, p)]


def nose(f, p, c, n):
    if any(abs(q.x) > 1.048 or not 5.744 < q.y < 9.965 or not 2.06 < q.z < 4.34 for q in p):
        return
    if abs(n.y) > .99 and (c.y < 5.747 or c.y > 9.96):
        key = "nose end" if c.y < 7 else "nose aft"
        return [uv(key, .5-q.x*n.y/2.1, (4.29-q.z)/2.24) for q in p]
    if abs(n.x) > .99 and abs(c.x) > 1.046:
        return [uv("nose wall", (q.y-5.745)/4.22, (4.35-q.z)/2.31) for q in p]
    if n.z < -.8 and min(q.z for q in p) > 4.08:
        return [uv("nose roof", (q.y-5.745)/4.22, .5-q.x/2.1) for q in p]
    if f.material_index == 0 and c.z > 3.79:
        return face(p, "light" if n.z < -.8 else "slate")


def service(f, p, c, n):
    if c.y < 5.82 and abs(c.x) < .6:
        if n.y > .99:
            return [uv("socket", .5-q.x/1.15, .5-(q.z-3.409)/.62) for q in p]
        return face(p, "edge")
    if abs(c.x) < .6:
        center = math.copysign(.286, c.x)
        if n.y > .99:
            if len(p) == 8:
                return [uv("plug" if c.x > 0 else "test", .5-(q.x-center)/.2, .5-(q.z-3.41)/.2) for q in p]
            return [uv("seal", .5-(q.x-center)/.28, .5-(q.z-3.41)/.28) for q in p]
        return face(p, "rubber" if n.x*(c.x-center)+n.z*(c.z-3.41) < 0 else "steel")
    if n.x*c.x < -.85:
        if len(p) == 8:
            return project(p, "block", n.x*Y, -Z)
        if c.z < 3.2:
            return project(p, "pipe", Y, -Z)
        if abs(c.x) < .96 and c.z > 3.3 and max(q.z for q in p)-min(q.z for q in p) < .31:
            return face(p, "steel")
        return face(p, "light")
    return face(p, "edge")


def map_part(obj, material, mapper, *args):
    mesh = obj.data
    old = [f.material_index for f in mesh.polygons]
    index = len(mesh.materials)
    mesh.materials.append(material)
    layer = mesh.uv_layers.new(name=CHANNEL, do_init=False)
    world = obj.matrix_world
    for f in mesh.polygons:
        points = [world @ mesh.vertices[i].co for i in f.vertices]
        coords = mapper(f, points, world @ f.center, (world.to_3x3() @ f.normal).normalized(), *args)
        if coords:
            for loop, coord in zip(f.loop_indices, coords):
                layer.data[loop].uv = coord
            f.material_index = index
    mesh.update()
    return mesh, old, [f.material_index for f in mesh.polygons]


def apply(objects, material):
    for obj in objects:
        name = obj.name
        if name.startswith("bay_liner_"):
            yield map_part(obj, material, liner, STATIONS[0 if name.endswith("F") else 2])
        elif name.startswith("Bay ") and "shear webs" in name:
            yield map_part(obj, material, overhead)
        elif name.startswith("bay_door_"):
            yield map_part(obj, material, door, STATIONS[int(name[9])-1])
        elif name.startswith("sponson_"):
            yield map_part(obj, material, sponson)
        elif name.startswith(("geardoor_LM", "geardoor_RM")):
            yield map_part(obj, material, well_door)
        elif name.startswith("nose_geardoor_"):
            yield map_part(obj, material, nose_door)
        elif name == "fuselage":
            yield map_part(obj, material, inner_roof)
        elif "accumulator and work light" in name:
            yield map_part(obj, material, main_equipment)
        elif name == "nose_cockpit":
            yield map_part(obj, material, nose)
        elif "service block" in name:
            yield map_part(obj, material, service)
