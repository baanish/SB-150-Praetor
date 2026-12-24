"""Neutral clay pictures of a saved MRB-150 scene, the Centurion beside it in the same light.

blender --background <scene.blend> --python-exit-code 1 --python art/blender/mrb150/review.py -- --out DIR
    [--views name,name|all] [--samples 48] [--res 2400x1350]

Each view names a camera and a pose: how far the stages are out, whether the bays and the gear are open. The skin is one
grey; the relief is the model's own faces plus the bump of the panel layout (layout.py) on the MRB-150 and of the shipped
normal map on the Centurion, so both show the detail their paint will carry."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


REPO = Path(__file__).resolve().parents[3]
CENTURION = Path(json.loads((REPO / "tools/local-paths.json").read_text(encoding="utf-8"))["centurion"])
CLAY, CLAY_ROUGH = 0.42, 0.55
SHADES = {"glass": (0.03, 0.15), "dark": (0.09, 0.6), "gear": (0.16, 0.5), "metal": (0.24, 0.4),
          "structure": (0.30, 0.6)}
LIGHTS = {"light_red": (0.55, 0.06, 0.05), "light_green": (0.05, 0.40, 0.12), "light_white": (0.8, 0.8, 0.8),
          "light_formation": (0.42, 0.5, 0.30)}

FLAPS = 30  # degrees down
# name: (lens or ("ortho", width), camera, target, pose). Metres, station along y, the left wing on +x.
# sun: (tilt, swing) of the key light where the wing would shade the subject.
# pose: x stage extension 0..1, b bays open, g gear down, f flaps down, c Centurion offset (None hides it), m False hides the MRB-150.
VIEWS = {
    "front_three_quarter": (42, (62, -44, 24), (3, 33, 5.5), {}),
    "front_three_quarter_extended": (24, (72, -62, 34), (31, 40, 5), {"x": 1}),
    "rear_three_quarter": (42, (60, 122, 30), (2, 42, 6), {}),
    "rear_three_quarter_extended": (22, (78, 142, 40), (29.4, 43.3, 5), {"x": 1}),
    "top": (("ortho", 142), (0, 37.45, 200), (0, 37.45, 0), {}),
    "top_extended": (("ortho", 200), (0, 44, 200), (0, 44, 0), {"x": 1}),
    "underside_bays_open": (("ortho", 142), (0, 37.45, -200), (0, 37.45, 0), {"b": 1}),
    "underside_bays_open_three_quarter": (40, (34, 0, -30), (0, 37, 3.5), {"b": 1}),
    "side_gear_down": (("ortho", 80), (200, 37.45, 7.5), (0, 37.45, 7.5), {"g": 1}),
    "truss_front_low": (48, (34, 2, 1.0), (13, 32, 6.8), {}),
    "truss_rear_low": (48, (32, 62, 1.5), (13, 32, 6.8), {}),
    "truss_below": (45, (20, 24, -14), (14, 32, 6.5), {}),
    "truss_level": (55, (46, 14, 7.5), (14, 31, 7), {}),
    "truss_root": (60, (15, 13, 2.2), (3.9, 27.5, 4.9), {"sun": (72, 22)}),
    "truss_foot": (60, (37, 26, 3.4), (30.5, 39.6, 8.0), {}),
    "truss_foot_close": (90, (36, 34, 4), (32, 39.4, 8.2), {}),
    "engine_mid": (60, (24, 14, 3.6), (16.6, 31, 7.2), {}),
    "nacelle_front": (62, (21.5, 14.5, 7.4), (16.4, 30, 6.9), {}),
    "nacelle_side": (52, (43, 33, 6.4), (22.6, 33.6, 7.0), {}),
    "nacelle_truss_below": (52, (19.8, 28.5, -6.5), (17.2, 33.0, 6.2), {}),
    "wingtip": (62, (47.5, 25.5, 14.2), (36.6, 38.9, 8.2), {}),
    "wingtip_extended": (62, (106, 41, 13), (95.2, 53, 7.0), {"x": 1}),
    "stage_sleeves_extended": (45, (52, 24, 15), (37.5, 40.5, 8.6), {"x": 1}),
    "gear_fairing_closed": (48, (24, 32, 2.6), (3.4, 47, 3.6), {"sun": (64, 78)}),
    "gear_fairing_right": (40, (12, 40, -5), (-3.6, 47.5, 1.6), {}),
    "gear_fairing_below": (48, (15, 38, -7), (3.0, 47, 2.8), {}),
    "gear_fairing_open": (48, (22, 34, 1.4), (4.0, 47, 2.6), {"g": 1, "sun": (66, 78)}),
    "gear_fairing_above": (48, (17, 56, 9), (3.8, 47.5, 3.4), {"sun": (62, 12)}),
    "nose": (55, (17, -14, 8.5), (0, 8.2, 6.0), {}),
    "nose_side": (("ortho", 24), (100, 9.5, 6.2), (0, 9.5, 6.2), {}),
    "wing_root": (45, (20, 12, 22), (4, 32, 9.5), {}),
    "wing_root_rear": (45, (16, 62, 19), (4, 38, 9.5), {}),
    "wing_upper": (40, (30, 62, 26), (20, 34, 9), {}),
    "wing_lower": (40, (30, 58, -6), (18, 36, 8.5), {}),
    "flaps_down": (48, (24, 58, 4.5), (13, 36, 8.8), {"f": 1}),
    "flaps_down_upper": (48, (24, 58, 19), (13, 36, 8.8), {"f": 1}),
    "tail": (48, (26, 92, 15), (2.5, 65, 6.5), {}),
    "tail_root": (50, (17, 44, 12.5), (4.2, 62, 6.4), {}),
    "tail_end": (55, (12, 88, 6.5), (0, 71.5, 7), {}),
    "bay_inside": (30, (7, 14, -3.5), (0, 24, 5.0), {"b": 1}),
    "compare_front": (38, (74, -62, 30), (-14, 26, 4), {"c": (-60, 0, 0), "g": 1}),
    "compare_rear": (38, (74, 146, 34), (-14, 46, 4), {"c": (-60, 22, 0), "g": 1}),
    "compare_mrb_detail": (50, (30, 4, 13), (6, 27, 7), {"g": 1}),
    "compare_centurion_detail": (50, (23.6, -3.4, 9.6), (4.4, 15.5, 4.8), {"c": (0, 0, 0), "m": False}),
}


def shade(material, base, rough, bump=None, normal=None):
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    out, bsdf = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeBsdfPrincipled")
    links.new(bsdf.outputs[0], out.inputs[0])
    color = base if isinstance(base, tuple) else (base,) * 3
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if bump:
        image, uv, node = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeUVMap"), nodes.new("ShaderNodeBump")
        image.image, image.extension, uv.uv_map = bump, "EXTEND", "layout"
        links.new(uv.outputs[0], image.inputs[0])
        split = nodes.new("ShaderNodeSeparateColor")
        links.new(image.outputs[0], split.inputs[0])
        node.inputs["Distance"].default_value = 0.05
        node.inputs["Strength"].default_value = 1.0
        links.new(split.outputs[0], node.inputs["Height"])
        links.new(node.outputs[0], bsdf.inputs["Normal"])
        tone = nodes.new("ShaderNodeMix")
        tone.data_type = "RGBA"
        links.new(split.outputs[1], tone.inputs["Factor"])
        tone.inputs["A"].default_value, tone.inputs["B"].default_value = (*color, 1), (0.10, 0.10, 0.10, 1)
        links.new(tone.outputs["Result"], bsdf.inputs["Base Color"])
    if normal:
        image, node = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
        image.image, node.uv_map = normal, "UVMap"
        links.new(image.outputs[0], node.inputs["Color"])
        links.new(node.outputs[0], bsdf.inputs["Normal"])


def single_skin(me):
    """The Centurion's skin carries an inward copy of every face a hole can open; the two would shadow each other here."""
    normals = [c for n in me.corner_normals for c in n.vector]
    me.attributes.new("shading", "FLOAT_VECTOR", "CORNER").data.foreach_set("vector", normals)
    bm = bmesh.new()
    bm.from_mesh(me)
    seen, copies = set(), []
    owner = bm.faces.layers.int.get("atlas_owner")
    if owner:  # the atlas has told them apart
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f[owner] < 0], context="FACES_ONLY")
        bm.to_mesh(me)
        bm.free()
        me.normals_split_custom_set([tuple(d.vector) for d in me.attributes["shading"].data])
        return
    for f in bm.faces:
        key = frozenset(tuple(round(c, 4) for c in v.co) for v in f.verts)
        if key in seen:
            copies.append(f)
        seen.add(key)
    if copies:
        bmesh.ops.delete(bm, geom=copies, context="FACES_ONLY")
        bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-4)
        bm.normal_update()
        tree = BVHTree.FromBMesh(bm)  # copies cut into other triangles: the inward one looks at the skin behind it
        reach = lambda f: tree.ray_cast(f.calc_center_median() + f.normal * 0.01, f.normal)[3] or 99.0
        inward = []
        bm.faces.ensure_lookup_table()
        for f in bm.faces:
            for _, _, i, _ in tree.find_nearest_range(f.calc_center_median(), 1e-3):
                if bm.faces[i].normal.dot(f.normal) < -0.99 and reach(f) < reach(bm.faces[i]):
                    inward.append(f)
                    break
        bmesh.ops.delete(bm, geom=inward, context="FACES_ONLY")
        shading, facing = bm.loops.layers.float_vector["shading"], [f.normal.copy() for f in bm.faces]
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])  # where the inward copy came first, its twin was the one to keep
        for f, was in zip(bm.faces, facing):
            if f.normal.dot(was) < 0:
                for loop in f.loops:
                    loop[shading] = -loop[shading]
        bm.to_mesh(me)
        me.normals_split_custom_set([tuple(d.vector) for d in me.attributes["shading"].data])
    bm.free()


def dress():
    for me in {o.data for o in bpy.data.objects if o.type == "MESH" and any(
            m and m.name.split(".")[0] in ("Centurion_skin", "MRB150_nose") for m in o.data.materials)}:
        single_skin(me)
    path = CENTURION / "art/export/textures/centurion_n.png"
    relief = bpy.data.images.load(str(path)) if path.exists() else None
    if relief:
        relief.colorspace_settings.name = "Non-Color"
    for o in bpy.data.objects:
        if o.type == "MESH":  # flat faces break up the shadows of low light
            o.shadow_terminator_shading_offset = 0.5
            o.shadow_terminator_geometry_offset = 0.1
    for m in bpy.data.materials:
        name = m.name.split(".")[0]
        if name in LIGHTS:
            shade(m, LIGHTS[name], 0.3)
        elif "glass" in name.lower():
            shade(m, *SHADES["glass"])
        elif name in ("jet_mechanical", "MRB150_dark", "Centurion_trim_cut"):
            shade(m, *SHADES["dark"])
        elif name == "Centurion_gear":
            shade(m, *SHADES["gear"])
        elif name in ("MRB150_metal", "MRB150_structure"):
            shade(m, *SHADES[name[7:]])
        elif name in ("Centurion_skin", "MRB150_nose"):
            shade(m, CLAY, CLAY_ROUGH, normal=relief)
        else:
            shade(m, CLAY, CLAY_ROUGH, bump=bpy.data.images.get(m.get("sheet", "")))


def painted(folder, key):
    """Dress the skin in its own maps, for a livery's pictures: --textures DIR --livery KEY."""
    def load(name, space="Non-Color"):
        image = bpy.data.images.load(str(Path(folder) / f"{name}.png"))
        image.colorspace_settings.name = space
        image.alpha_mode = "CHANNEL_PACKED"
        return image
    colour, ao, sheen, normal = load(f"mrb150_livery_{key}", "sRGB"), load("mrb150_ao"), load("mrb150_m"), load("mrb150_n")
    for m in bpy.data.materials:
        if not m.name.startswith(("MRB150_skin_", "MRB150_nose", "MRB150_dark", "MRB150_metal", "MRB150_structure")):
            continue
        nodes, links = m.node_tree.nodes, m.node_tree.links
        nodes.clear()
        out, bsdf, uv = (nodes.new("ShaderNode" + k) for k in ("OutputMaterial", "BsdfPrincipled", "UVMap"))
        uv.uv_map = "atlas"
        links.new(bsdf.outputs[0], out.inputs[0])

        def picture(image):
            n = nodes.new("ShaderNodeTexImage")
            n.image = image
            links.new(uv.outputs[0], n.inputs[0])
            return n
        shade_, split, bend = nodes.new("ShaderNodeMix"), nodes.new("ShaderNodeSeparateColor"), nodes.new("ShaderNodeNormalMap")
        shade_.data_type, shade_.blend_type, shade_.inputs["Factor"].default_value = "RGBA", "MULTIPLY", 1.0
        links.new(picture(colour).outputs[0], shade_.inputs["A"])
        links.new(picture(ao).outputs[0], shade_.inputs["B"])
        links.new(shade_.outputs["Result"], bsdf.inputs["Base Color"])
        s = picture(sheen)
        links.new(s.outputs[0], split.inputs[0])
        links.new(split.outputs[0], bsdf.inputs["Metallic"])
        rough = nodes.new("ShaderNodeMath")
        rough.operation, rough.inputs[0].default_value = "SUBTRACT", 1.0
        links.new(s.outputs[1], rough.inputs[1])
        links.new(rough.outputs[0], bsdf.inputs["Roughness"])
        bend.uv_map = "atlas"
        links.new(picture(normal).outputs[0], bend.inputs["Color"])
        links.new(bend.outputs[0], bsdf.inputs["Normal"])


def rig(samples, res):
    scene = bpy.context.scene
    for o in list(scene.objects):
        if o.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(o)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples, scene.cycles.use_denoising = samples, True
    scene.cycles.max_bounces, scene.cycles.diffuse_bounces = 4, 3
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform, scene.view_settings.look = "AgX", "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.1
    scene.render.film_transparent = False
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = *res, 100
    scene.render.image_settings.file_format = "PNG"
    world = scene.world = bpy.data.worlds.new("clay")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.62, 0.66, 0.72, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.42
    lights = []
    for name, energy, rot in (("key", 3.9, (46, 0, 38)), ("low", 0.7, (118, 0, 60))):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))
        lamp.data.energy, lamp.data.angle = energy, math.radians(3)
        lamp.rotation_euler = [math.radians(a) for a in rot]
        scene.collection.objects.link(lamp)
        lights.append(lamp)
    me = bpy.data.meshes.new("floor")
    me.from_pydata([(-900, -900, 0), (900, -900, 0), (900, 900, 0), (-900, 900, 0)], [], [(0, 1, 2, 3)])
    floor = bpy.data.objects.new("floor", me)
    scene.collection.objects.link(floor)
    material = bpy.data.materials.new("floor")
    shade(material, 0.30, 0.9)
    me.materials.append(material)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.clip_end = 4000
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam, floor, lights


def turn(obj, a, b, degrees):
    axis = (b - a).normalized()
    return Matrix.Translation(a) @ Matrix.Rotation(math.radians(degrees), 4, axis) @ Matrix.Translation(-a)


def pose(rest, extension=0.0, bays=0.0, gear=0.0, flaps=0.0):
    """Every moving object from its rest matrix (stages in, doors shut, gear up)."""
    for o, m in rest.items():
        move = Matrix()
        if "travel" in o:
            move = Matrix.Translation(Vector(o["travel"]) * extension)
        if "open_deg" in o:
            share = bays if o["moves"] == "bays" else gear
            move = turn(o, Vector(o["hinge_a"]), Vector(o["hinge_b"]), o["open_deg"] * share)
        if o.name.startswith("flap_"):
            move = turn(o, Vector(o["hinge_a"]), Vector(o["hinge_b"]), (-1 if o["hinge_b"][0] > 0 else 1) * FLAPS * flaps)
        if "gear_pose" in o:
            o.hide_render = (o["gear_pose"] == "down") != bool(gear)
        o.matrix_world = move @ m


def main():
    out = Path(arg("--out", str(REPO / ".cache/art/mrb150_review")))
    out.mkdir(parents=True, exist_ok=True)
    res = tuple(int(v) for v in arg("--res", "2400x1350").split("x"))
    names = arg("--views", "all")
    names = list(VIEWS) if names == "all" else names.split(",")
    dress()
    if arg("--textures", ""):
        painted(arg("--textures", ""), arg("--livery", "bdf_matte_gray"))
    cam, floor, lights = rig(int(arg("--samples", "48")), res)
    colls = bpy.data.collections
    if "Bays" in colls:
        colls["Bays"].hide_render = True
    mrb, cent = colls["MRB150"], colls["Centurion"]
    rest = {o: o.matrix_world.copy() for o in mrb.objects}
    cent_rest = {o: o.matrix_world.copy() for o in cent.objects}
    for name in names:
        lens, loc, target, p = VIEWS[name]
        pose(rest, p.get("x", 0), p.get("b", 0), p.get("g", 0), p.get("f", 0))
        mrb.hide_render = not p.get("m", True)
        cent.hide_render = "c" not in p
        if "c" in p:
            for o, m in cent_rest.items():
                o.matrix_world = Matrix.Translation(p["c"]) @ m
        flying = not p.get("g") and "c" not in p
        floor.hide_render = flying
        cam.location = loc
        aim = Vector(target) - Vector(loc)
        cam.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
        if abs(aim.x) + abs(aim.y) < 1e-6:
            cam.rotation_euler = (0, 0, math.pi) if aim.z < 0 else (math.pi, 0, 0)  # the nose at the top
        if isinstance(lens, tuple):
            cam.data.type, cam.data.ortho_scale = "ORTHO", lens[1]
        else:
            cam.data.type, cam.data.lens = "PERSP", lens
        below = aim.z > 0.15 * aim.length
        azimuth = math.degrees(math.atan2(aim.x, -aim.y)) if abs(aim.x) + abs(aim.y) > 1 else 145
        for lamp, tilt, swing in zip(lights, (150, 118) if p.get("b") else (134, 60) if below else (66, 105) if p.get("g") else (48, 112), (-42, 65)):
            lamp.rotation_euler = [math.radians(a) for a in (tilt, 0, azimuth + 180 + swing)]
        if "sun" in p:
            lights[0].rotation_euler = [math.radians(a) for a in (p["sun"][0], 0, azimuth + 180 + p["sun"][1])]
        bpy.context.scene.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        print("rendered", name, flush=True)


main()
