"""Untextured inserts for mrb150_detail.blend. Coordinates are metres aft of the nose, with +X to port.

blender -b mrb150_detail.blend --python-exit-code 1 -P art/blender/mrb150/liners.py -- study.blend
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


class Insert:
    def __init__(self, name):
        self.name = name
        self.vertices = []
        self.faces = []

    def loft(self, rings, cap=True):
        first = len(self.vertices)
        n = len(rings[0])
        for ring in rings:
            self.vertices.extend(ring)
        for start in range(first, len(self.vertices) - n, n):
            for i in range(n):
                a, b = start + i, start + (i + 1) % n
                self.faces.append((a, b, b + n, a + n))
        last = len(self.vertices) - n
        self.faces.append(tuple(range(last, last + n)))
        if cap:
            self.faces.append(tuple(reversed(range(first, first + n))))

    def pad(self, origin, u, v, depth, bevel=0, clip=0):
        """Formed cover with the open back seated on the liner."""
        o, a, b = map(Vector, (origin, u, v))
        normal = a.cross(b).normalized()
        if depth < 0:
            a.negate()
            normal.negate()
        def rim(z, inset):
            x, y = a.length / 2 - inset, b.length / 2 - inset
            corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
            if clip:
                corners = [(-x + clip, -y), (x - clip, -y), (x, -y + clip), (x, y - clip),
                           (x - clip, y), (-x + clip, y), (-x, y - clip), (-x, -y + clip)]
            return [o + a.normalized() * i + b.normalized() * j + normal * z for i, j in corners]
        self.loft([rim(-0.002, 0), rim(abs(depth), bevel)], cap=False)

    def cylinder(self, a, b, radius, sides=6, seated=False):
        start, end = Vector(a), Vector(b)
        axis = (end - start).normalized()
        u = axis.orthogonal().normalized() * radius
        v = axis.cross(u)
        ring = [u * math.cos(math.tau * k / sides) + v * math.sin(math.tau * k / sides) for k in range(sides)]
        self.loft([[p + r for r in ring] for p in (start, end)], cap=not seated)

    def finish(self, collection):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        assert not mesh.validate() and min(p.area for p in mesh.polygons) > 1e-7
        obj = bpy.data.objects.new(self.name, mesh)
        collection.objects.link(obj)
        return obj


def bay(index, station):
    part = Insert(f"Bay {index} | overhead feeds and shear webs")
    ceiling = 7.20875
    for side in (-1, 1):
        for k in (0, 1, 4, 5, 9, 10):
            y = station + 0.99 + k * 0.88
            slope = -1 if k % 2 else 1
            part.pad((side * 1.64, y, ceiling), (1.43, slope * side * .88, 0),
                     (-slope * side * .057, .093, 0), -.057, .016)
            if k not in (4, 5):
                part.pad((side * 2.62, y, 3.78), (0, .88, slope * .61),
                         (0, -slope * .066, .095), -side * .054, .016)
        for k in (2, 8):
            y = station + 0.99 + k * 0.88
            part.pad((side * 2.62, y, 5.05), (0, .69, 0), (0, 0, .51), -side * .047, .022, .075)
            part.pad((side * 2.573, y, 5.05), (0, .42, 0), (0, 0, .285), -side * .015, .009)
        end = station if index % 2 else station + 10.56
        for z in (4.644, 5.804):
            part.pad((side*2.585, end, z), (.068, 0, 0), (0, 0, .188), -.078 if index % 2 else .078, .004)
    y = station + 5.28
    part.pad((0, y, ceiling), (1.56, 0, 0), (0, .54, 0), -.044, .024, .085)
    for x in (-.43, .43):
        part.cylinder((x, y, ceiling-.043), (x, y, ceiling-.064), .174, 8, seated=True)
        for dy in (-.88, .88):
            part.pad((x, y+dy, ceiling), (.36, 0, 0), (0, .54, 0), -.059, .018, .061)
    part.cylinder((0, y, ceiling-.043), (0, y, ceiling-.062), .107, 10, seated=True)
    return part


def main_well(side):
    part = Insert(("Port" if side > 0 else "Starboard") + " | accumulator and work light")
    for sign in (-1, 1):
        y = 47 - sign * 2.88
        for z, radius in ((2.34, .029), (2.40, .022), (2.82, .039)):
            part.cylinder((side*3.294, y, z), (side*3.294, y+sign*.095, z), radius, 8, seated=True)
    x = side*3.85
    part.pad((x, 44.12, 2.94), (.63, 0, 0), (0, 0, 1.13), -.048, .018, .074)
    for z in (2.64, 3.23):
        part.pad((x, 44.168, z), (.45, 0, 0), (0, 0, .10), -.063, .014)
        part.cylinder((x, 44.335, z-.036), (x, 44.335, z+.036), .139, 12)
    part.loft([[(x+r*math.cos(k*math.tau/12), 44.335+r*math.sin(k*math.tau/12), z) for k in range(12)]
               for z, r in ((2.47, .054), (2.496, .10), (2.55, .125), (3.32, .125), (3.374, .10), (3.40, .054))])
    for z, h, r in ((3.393, .051, .035), (3.44, .031, .047), (2.416, .059, .047)):
        part.cylinder((x, 44.335, z), (x, 44.335, z+h), r)
    rings = []
    for offset, z, tilt in ((.215, 2.437, 0), (.215, 2.375, 23), (.16, 2.34, 68), (-.002, 2.34, 90)):
        centre = Vector((x, 44.12+offset, z))
        a = math.radians(tilt)
        u, v = Vector((-1, 0, 0)), Vector((0, math.cos(a), -math.sin(a)))
        rings.append([centre+.021*(u*math.cos(k*math.pi/4)+v*math.sin(k*math.pi/4)) for k in range(8)])
    part.loft(rings, cap=False)
    part.pad((x, 49.88, 2.82), (.69, 0, 0), (0, 0, .34), .052, .022, .06)
    part.pad((x, 49.828, 2.82), (.49, 0, 0), (0, 0, .21), .023, .012, .035)
    part.cylinder((side*3.294, 49.858, 2.82), (side*3.53, 49.858, 2.82), .018)
    return part


def nose_well():
    part = Insert("Nose well | service block and side channels")
    part.pad((0, 5.74545, 3.409), (1.15, 0, 0), (0, 0, .62), -.07, .03, .09)
    for x in (-.286, .286):
        rings = []
        for r, y in ((.154, 5.81), (.139, 5.935), (.099, 5.935), (.099, 5.835)):
            rings.append([(x + r * math.cos(k * math.pi / 4), y, 3.41 - r * math.sin(k * math.pi / 4)) for k in range(8)])
        part.loft(rings, cap=False)
    for side in (-1, 1):
        x = side * 1.04727
        part.pad((x, 7.8545, 3.1), (0, 4.221, 0), (0, 0, .164), -side * .068, .024)
        for y in (5.802, 7.30, 8.48, 9.907):
            part.pad((x, y, 3.543), (0, .116, 0), (0, 0, .733), -side * .10, .021)
        part.pad((x, 7.89, 3.54), (0, .86, 0), (0, 0, .478), -side * .075, .03, .083)
        for y in (7.78, 8.00):
            part.pad((x - side * .075, y, 3.54), (0, .084, 0), (0, 0, .26), -side * .036, .012)
    return part


def study():
    scene = bpy.context.scene
    original = [o for o in scene.objects if o.get("part") and not o.name.startswith("nose_")]
    baseline = sum(len(o.data.loop_triangles) for o in original)
    assert baseline == 256314
    print("Atlas:", json.loads(scene["atlas"])["parts"]["fuselage"])
    inserts = bpy.data.collections.new("SB-150 | removable well and bay inserts")
    scene.collection.children.link(inserts)
    parts = [bay(i, y) for i, y in enumerate((15.5, 26.06, 39, 49.56), 1)]
    parts += [main_well(1), main_well(-1), nose_well()]
    new = [part.finish(inserts) for part in parts]
    counts = {o.name: len(o.data.loop_triangles) for o in new}
    assert baseline + sum(counts.values()) == 259988, counts
    print("Inserts:", counts, "Total:", baseline + sum(counts.values()))
    sys.path.insert(0, str(Path(__file__).parent))
    from liner_fit import verify
    print("Clearances:", json.dumps(verify(scene.objects, new)))
    return new


if __name__ == "__main__":
    study()
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(sys.argv[sys.argv.index("--") + 1]).resolve()), compress=True)
