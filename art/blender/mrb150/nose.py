"""The nose: the Centurion's radome, cockpit, hatches, crew door and nose gear doors at this body's scale, their shading and
their skin's own UVs kept."""
import bpy
from mathutils import Matrix, Vector

from m4 import nose as donor

from . import kit

PARTS = {"radome": "radome", "cockpit": "cockpit", "nose_hatch_L": "nose_hatch_L_mesh", "nose_hatch_R": "nose_hatch_R_mesh",
         "nose_door_visible": "nose_door_visible_mesh", "geardoor_FL_visible": "geardoor_FL_visible",
         "geardoor_FR_visible": "geardoor_FR_visible"}


def build(m):
    skin = m.mat("MRB150_nose", (0.66, 0.67, 0.69, 1))
    grow = Matrix.Translation((0, 0, m.DZ_NOSE)) @ Matrix.Scale(m.K_NOSE, 4)
    for name, target in PARTS.items():
        source = next(o for o in m.CENT if o.name.split(".")[0] == name)
        me = source.data.copy()
        me.transform(grow @ source.matrix_world)
        for i, material in enumerate(me.materials):
            if material and material.name.startswith("Centurion_skin"):
                me.materials[i] = skin
        obj = bpy.data.objects.new("nose_" + name, me)
        m.coll("MRB150").objects.link(obj)
        m.OBJ[obj.name] = obj
        obj["part"] = target
        if name.startswith("geardoor"):
            side = 1 if name.endswith("L_visible") else -1
            s0, s1 = donor.WELL_S[0] + 0.03, donor.WELL_S[1] - 0.03
            a, b = (grow @ Vector((side * donor.WELL_X, s, m.CENT_SPEC.fus_bottom_z(s, donor.WELL_X))) for s in (s0, s1))
            me.transform(kit.about(a, (b - a).normalized(), side * 90))  # shut
            obj["moves"], obj["hinge_a"], obj["hinge_b"], obj["open_deg"] = "gear", tuple(a), tuple(b), -side * 90.0
