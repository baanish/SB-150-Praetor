"""The MRB-150's skin maps and its four liveries, painted on its own atlas (atlas.py): the colour, metal and smoothness,
normal, occlusion and damage maps the game reads, 4096 square. Panel lines and relief come from the layout sheets, the
nose from the Centurion's own maps with this aircraft's name on it, and the paint from the Centurion's palette.

blender --background mrb150_detail.blend --python-exit-code 1 --python art/blender/mrb150/skin.py -- --out DIR
    [--samples 48] [--reuse]
../../panel_plan/paint.py then paints over everything but the nose, the light map and the damage colours.
The scene has to carry the atlas (build.py --atlas). --reuse paints again on the maps the last run baked."""
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

REPO = Path(__file__).resolve().parents[3]
CENTURION = Path(json.loads((REPO / "tools/local-paths.json").read_text(encoding="utf-8"))["centurion"])
sys.path[:0] = [str(REPO / "art/blender"), str(CENTURION / "art/blender"), str(CENTURION / "art/blender/exterior_pass")]
from damage_field import SCORCH, open_hp  # noqa: E402
from m4 import livery, paint  # noqa: E402
from m4.texture import text_mask  # noqa: E402
from mrb150 import atlas, marks  # noqa: E402

SIZE = atlas.SIZE
START = time.time()
SHEETS = ("nose", "layout_body", "layout_fairing", "layout_wing", "layout_stage", "layout_tail", "layout_nacelle", "layout_truss", "layout_sponson")
WINGLIKE = ("layout_wing", "layout_stage", "layout_tail", "layout_truss", "layout_nacelle")  # they have leading edges
HULL, HULL_SMOOTH, HULL_METAL = np.array(paint.PAINT[paint.HULL]), 0.42, 0.03
SATIN = dict(rgb=(0.46, 0.47, 0.48), smooth=0.54, metal=0.2)  # leading edges and intake lips, as the Centurion's
INKS = {"marking": (0.17, 0.175, 0.185), "stencil": (0.80, 0.80, 0.78)}
WALK = (0.58, 0.59, 0.59)
SWATCHES = {"MRB150_dark": ((0.10, 0.105, 0.11), 0.30, 0.03), "MRB150_metal": ((0.40, 0.41, 0.43), 0.55, 0.7),
            "MRB150_structure": ((0.30, 0.31, 0.295), 0.35, 0.05)}
LINE_DARK = 0.55  # how much of the paint's brightness a joint takes
TONE = 0.05  # how far one skin panel's shade is from the next
POSITION = 256.0
RADOME = 5.27  # the station the Centurion's radome ends at here
GRAIN = (0.05, 0.12)  # how far the nose's paint may stray from its own shade and still be open paint
CAMO = 1.35  # the Centurion's blotches at this size


def arg(name, default):
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return a[a.index(name) + 1] if name in a else default


def note(text):
    print(f"[{time.time() - START:6.1f}s] {text}", flush=True)


# ---------- bakes ----------
def picture(name, floating=True):
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    im = bpy.data.images.new(name, SIZE, SIZE, alpha=True, float_buffer=floating)
    im.colorspace_settings.name = "Non-Color"
    im.generated_color = (0, 0, 0, 0)
    return im


def read(im):
    px = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(px)
    return px.reshape(im.size[1], im.size[0], 4)


def skinned():
    return [o for o in bpy.data.objects if o.type == "MESH" and o.users_collection and o.users_collection[0].name == "MRB150" and o.data.uv_layers.get("atlas")]


def joined(objs):
    """One mesh of every skin. Faces that wear another's texels, and those that wear a swatch, lie outside the picture."""
    names, copies = {}, []
    for sheet in SHEETS + ("other",):
        names[sheet] = bpy.data.materials.new("bake_" + sheet)
    for o in objs:
        me = o.data.copy()
        me.transform(o.matrix_world)
        kinds = [(m.name.split(".")[0] if m else "").replace("MRB150_skin_", "").replace("MRB150_nose", "nose") for m in me.materials]
        kinds = [k if k in SHEETS else "other" for k in kinds]
        own = np.empty(len(me.polygons), int)
        me.attributes["atlas_owner"].data.foreach_get("value", own)
        slot = np.empty(len(me.polygons), int)
        me.polygons.foreach_get("material_index", slot)
        away = (own < 1) | np.array([k == "other" for k in kinds])[slot]
        count = np.empty(len(me.polygons), int)
        me.polygons.foreach_get("loop_total", count)
        layer = me.uv_layers["atlas"]
        uv = np.empty(len(me.loops) * 2)
        layer.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2) + 5.0 * np.repeat(away, count)[:, None]
        layer.data.foreach_set("uv", uv.ravel())
        me.attributes.new("kind", "FLOAT", "FACE").data.foreach_set("value", np.array([SHEETS.index(k) if k in SHEETS else 0 for k in kinds], float)[slot])
        for i, k in enumerate(kinds):
            me.materials[i] = names[k]
        if "nose" in kinds:  # its inward copy lies on the skin itself and would shade it
            shell = bmesh.new()
            shell.from_mesh(me)
            shell.faces.ensure_lookup_table()
            bmesh.ops.delete(shell, geom=[shell.faces[i] for i in atlas.inward_copies(me, None)], context="FACES")
            shell.to_mesh(me)
            shell.free()
        c = bpy.data.objects.new("bake_" + o.name, me)
        bpy.context.scene.collection.objects.link(c)
        copies.append(c)
        o.hide_render = True
    for o in bpy.context.view_layer.objects:
        o.select_set(o in copies)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    skin = copies[0]
    skin.data.uv_layers["atlas"].active = True
    skin.data.uv_layers["atlas"].active_render = True
    return skin


def node(nt, kind, **inputs):
    n = nt.nodes.new("ShaderNode" + kind)
    for k, v in inputs.items():
        n.inputs[k].default_value = v
    return n


def texture(nt, image, layer):
    uv, im = nt.nodes.new("ShaderNodeUVMap"), nt.nodes.new("ShaderNodeTexImage")
    uv.uv_map, im.image, im.extension = layer, image, "EXTEND"
    nt.links.new(uv.outputs[0], im.inputs[0])
    return im


def donor(file):
    im = bpy.data.images.load(str(CENTURION / "art/export/textures" / file), check_existing=True)
    im.colorspace_settings.name = "Non-Color"
    im.alpha_mode = "CHANNEL_PACKED"
    return im


def bake(skin, kind, wire, samples=1, normal=False):
    """wire(nodes, sheet) gives the socket to bake: a colour, or with normal the shading normal (None for the mesh's)."""
    image = picture("bake")
    for sheet in SHEETS + ("other",):
        nt = bpy.data.materials["bake_" + sheet].node_tree or None
        material = bpy.data.materials["bake_" + sheet]
        material.use_nodes = True
        nt = material.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        shader = nt.nodes.new("ShaderNodeBsdfDiffuse" if kind != "EMIT" else "ShaderNodeEmission")
        nt.links.new(shader.outputs[0], out.inputs[0])
        socket = wire(nt, sheet) if wire and sheet != "other" else None
        if socket:
            nt.links.new(socket, shader.inputs["Normal" if normal else "Color"])
        target = nt.nodes.new("ShaderNodeTexImage")
        target.image = image
        nt.nodes.active = target
    sc = bpy.context.scene
    sc.cycles.samples = samples
    for o in bpy.context.view_layer.objects:
        o.select_set(o == skin)
    bpy.context.view_layer.objects.active = skin
    bpy.ops.object.bake(type=kind, target="IMAGE_TEXTURES", use_clear=True, margin=6, margin_type="EXTEND")
    px = read(image).copy()
    bpy.data.images.remove(image)
    return px


def packed(nt, output):
    m = nt.nodes.new("ShaderNodeVectorMath")
    m.operation = "MULTIPLY_ADD"
    scale = 1 / POSITION if output == "Position" else 0.5
    m.inputs[1].default_value, m.inputs[2].default_value = (scale,) * 3, (0.5,) * 3
    nt.links.new(nt.nodes.new("ShaderNodeNewGeometry").outputs[output], m.inputs[0])
    return m.outputs[0]


def bake_all(samples):
    """Every map the paint needs, one row a covered texel: its place, normal, sheet and place on it, line and relief, the nose's own maps
    and the occlusion."""
    sc = bpy.context.scene
    sc.render.engine, sc.cycles.device = "CYCLES", "CPU"
    objs = skinned()
    skin = joined(objs)
    for o in bpy.data.objects:
        if o.users_collection and (o.users_collection[0].name in ("Centurion", "Guides", "Bays") or o.name.startswith(("gear_", "wheel_", "mrb_gear", "mrb_wheel")) or o.name.endswith("_stowed")):
            o.hide_render = True
    out = {}
    px = bake(skin, "EMIT", lambda nt, sheet: packed(nt, "Position"))
    valid = px[..., 3] > 0.5
    out["valid"], out["pos"] = valid, (px[valid, :3] - 0.5) * POSITION
    note(f"{valid.mean():.3f} of the picture is skin")
    n = bake(skin, "EMIT", lambda nt, sheet: packed(nt, "Normal"))[valid, :3] * 2 - 1
    out["nrm"] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)

    def places(nt, sheet):
        uv = nt.nodes.new("ShaderNodeUVMap")
        uv.uv_map = "UVMap" if sheet == "nose" else "layout"
        split, join = nt.nodes.new("ShaderNodeSeparateXYZ"), nt.nodes.new("ShaderNodeCombineXYZ")
        nt.links.new(uv.outputs[0], split.inputs[0])
        nt.links.new(split.outputs[0], join.inputs[0])
        nt.links.new(split.outputs[1], join.inputs[1])
        join.inputs[2].default_value = SHEETS.index(sheet) / 16
        return join.outputs[0]
    px = bake(skin, "EMIT", places)[valid]
    out["sheet"], out["place"] = np.rint(px[:, 2] * 16).astype(np.int8), px[:, :2]

    def lines(nt, sheet):
        if sheet == "nose":
            return None
        return texture(nt, bpy.data.images[sheet], "layout").outputs[0]
    px = bake(skin, "EMIT", lines, 16)[valid]
    out["line"] = np.where(out["sheet"] == 0, 0, px[:, 1])
    out["donor"] = bake(skin, "EMIT", lambda nt, sheet: texture(nt, donor("centurion_b.png"), "UVMap").outputs[0] if sheet == "nose" else None, 4)[valid, :3]

    def sheen(nt, sheet):
        if sheet != "nose":
            return None
        im, split, join = texture(nt, donor("centurion_m.png"), "UVMap"), nt.nodes.new("ShaderNodeSeparateColor"), nt.nodes.new("ShaderNodeCombineColor")
        nt.links.new(im.outputs[0], split.inputs[0])
        nt.links.new(split.outputs[0], join.inputs[0])
        nt.links.new(im.outputs[1], join.inputs[1])
        return join.outputs[0]
    out["sheen"] = bake(skin, "EMIT", sheen, 4)[valid, :2]

    def relief(nt, sheet):
        if sheet == "nose":
            m = nt.nodes.new("ShaderNodeNormalMap")
            m.uv_map = "UVMap"
            nt.links.new(texture(nt, donor("centurion_n.png"), "UVMap").outputs[0], m.inputs["Color"])
            return m.outputs[0]
        split, bump = nt.nodes.new("ShaderNodeSeparateColor"), node(nt, "Bump", Distance=0.05, Strength=1.0)
        nt.links.new(texture(nt, bpy.data.images[sheet], "layout").outputs[0], split.inputs[0])
        nt.links.new(split.outputs[0], bump.inputs["Height"])
        return bump.outputs[0]
    out["normal"] = bake(skin, "NORMAL", relief, 16, normal=True)[valid, :3]
    sc.world = sc.world or bpy.data.worlds.new("w")
    sc.world.light_settings.distance = 2.0
    ao = bake(skin, "AO", None, samples)[..., 0]
    sc.world.light_settings.distance = 0.03
    out["ao"] = beside(ao, valid & (bake(skin, "AO", None, 16)[..., 0] < 0.35), valid)[valid]
    note("baked")
    return out


def beside(values, covered, valid, reach=10):
    """Where one skin runs out just over another, the lower one's texels are black. Those within reach of the open take the light of
    the skin beside them, so no dark line follows the edge."""
    out, known = np.where(covered | ~valid, 0, values), valid & ~covered
    for _ in range(reach):
        total, count = np.zeros_like(out), np.zeros_like(out)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            total += np.roll(np.where(known, out, 0), step, axis)
            count += np.roll(known, step, axis)
        new = covered & ~known & (count > 0)
        out[new] = total[new] / count[new]
        known |= new
    return np.where(known, out, values)


# ---------- blends ----------
def tree(points):
    out = KDTree(len(points))
    for i, p in enumerate(points):
        out.insert(p, i)
    out.balance()
    return out


def dense(ring, step):
    a, b = np.array(ring), np.roll(np.array(ring), -1, 0)
    return np.concatenate([p + (q - p) * np.arange(0, 1, step / max(np.linalg.norm(q - p), step))[:, None] for p, q in zip(a, b)])


def blended(b, blends):
    """(how far the panels' tones are let show at each texel, which texels lie along a blend's edge or in the dark beside it). A blend
    is one skin with what it runs into, so neither a tone nor the shade under its edge may draw its outline."""
    rows, cols = np.nonzero(b["valid"])
    block = (rows // 8).astype(np.int64) * SIZE + cols // 8
    _, first, back = np.unique(block, return_index=True, return_inverse=True)
    body = tree(np.concatenate([dense(ring, 0.1) for rings in blends for ring in rings]))
    edges = tree(np.concatenate([dense(ring, 0.02) for rings in blends for ring in (rings[0], rings[-1])]))
    tone = smoothstep(0.15, 0.9, np.array([body.find(p)[2] for p in b["pos"][first]]))
    near = np.array([edges.find(p)[2] for p in b["pos"][first]]) < 0.06 + 0.25
    close = np.flatnonzero(near[back])
    along = np.zeros(len(rows), bool)
    along[close] = b["ao"][close] < 0.15
    along[close] |= [edges.find(p)[2] < 0.06 for p in b["pos"][close]]
    return tone[back].astype(np.float32), along


# ---------- paint ----------
def chunks(n, size=1 << 20):
    return [slice(a, min(a + size, n)) for a in range(0, n, size)]


def noise(pos, scale, octaves, seed, squash=(1, 1, 1)):
    out = np.empty(len(pos), np.float32)
    for c in chunks(len(pos)):
        out[c] = paint.fbm(pos[c].astype(float) * np.array(squash), scale, octaves, seed=seed)
    return out


def panels(name):
    """A number for each skin on a sheet, from the joints drawn round it, at half the sheet's size."""
    im = bpy.data.images[name]
    line = read(im)[..., 1]
    h, w = (line.shape[0] // 2) * 2, (line.shape[1] // 2) * 2
    line = line[:h, :w].reshape(h // 2, 2, w // 2, 2).max((1, 3)) > 0.5
    label = np.zeros(line.shape, np.int32)
    parent, above = [0], []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for r, row in enumerate(line):
        edge = np.flatnonzero(np.diff(np.concatenate(([True], row, [True])).astype(np.int8)))
        runs, k = [], 0
        for a, b in zip(edge[::2], edge[1::2]):
            while k < len(above) and above[k][1] <= a:
                k += 1
            i, j = 0, k
            while j < len(above) and above[j][0] < b:
                other = find(above[j][2])
                if i and i != other:
                    parent[max(i, other)] = min(i, other)
                    i = min(i, other)
                i = i or other
                j += 1
            if not i:
                i = len(parent)
                parent.append(i)
            label[r, a:b] = i
            runs.append((a, b, i))
        above = runs
    root = np.array([find(i) for i in range(len(parent))])
    return root[label]


def smoothstep(a, b, x):
    return paint.smoothstep(a, b, x)


def lettering(b, texel, written):
    """(texels, coverage, ink) of every piece of writing."""
    out = []
    for mark in written:
        if mark["kind"] != "text":
            continue
        c, right, up, n = (np.array(v) for v in marks.frame(mark))
        rel = b["pos"] - c
        near = np.flatnonzero((np.abs(rel @ right) < mark["width"]) & (np.abs(rel @ up) < mark["height"]) & (np.abs(rel @ n) < 0.3) & (b["nrm"] @ n > 0.5))
        fine = max(1, round(256 * texel / mark["height"] / 1.5))
        ink = text_mask(mark["text"], 256)
        h, w = (ink.shape[0] // fine) * fine, (ink.shape[1] // fine) * fine
        ink = np.pad(ink[:h, :w].reshape(h // fine, fine, w // fine, fine).mean((1, 3)), 1)
        scale = 256 / fine / mark["height"]
        x = np.clip(rel[near] @ right * scale + ink.shape[1] / 2 - 0.5, 0, ink.shape[1] - 1.001)
        y = np.clip(rel[near] @ up * scale + ink.shape[0] / 2 - 0.5, 0, ink.shape[0] - 1.001)
        i, j = x.astype(int), y.astype(int)
        s, t = x - i, y - j
        cover = (ink[j, i] * (1 - s) + ink[j, i + 1] * s) * (1 - t) + (ink[j + 1, i] * (1 - s) + ink[j + 1, i + 1] * s) * t
        if (cover > 0.3).sum() < 20:
            raise ValueError(f"{mark['text']} on {mark['part']} prints on nothing")
        out.append((near, cover, INKS[mark["ink"]], mark))
    return out


def base_paint(b, written, texel):
    """The skin in the hull's grey: colour, smoothness and metal of every texel, before any livery."""
    pos, nrm, line, ao = b["pos"], b["nrm"], b["line"], b["ao"]
    rgb = np.repeat(HULL[None].astype(np.float32), len(pos), 0)
    smooth, metal = np.full(len(pos), HULL_SMOOTH, np.float32), np.full(len(pos), HULL_METAL, np.float32)
    lead = smoothstep(-0.62, -0.78, nrm[:, 1]) * np.isin(b["sheet"], [SHEETS.index(s) for s in WINGLIKE])
    rgb += (np.array(SATIN["rgb"]) - rgb) * lead[:, None]
    smooth += (SATIN["smooth"] - smooth) * lead
    metal += (SATIN["metal"] - metal) * lead
    for k, name in enumerate(SHEETS):
        if k:
            on = np.flatnonzero(b["sheet"] == k)
            label = panels(name)
            row = np.clip((b["place"][on, 1] * label.shape[0]).astype(int), 0, label.shape[0] - 1)
            col = np.clip((b["place"][on, 0] * label.shape[1]).astype(int), 0, label.shape[1] - 1)
            cell = label[row, col].astype(np.int64)
            tone = np.where(cell > 0, ((cell * 2654435761) % 1000) / 1000 - 0.5, 0) * b["tone"][on]
            rgb[on] *= (1 + TONE * tone)[:, None]
    # the walkway along the spine, over the body aft of the wing
    on = np.isin(b["sheet"], [SHEETS.index("layout_body"), SHEETS.index("layout_fairing")]) & (nrm[:, 2] > 0.8) & (pos[:, 1] > 44.6) & (pos[:, 1] < 63.8) & (pos[:, 1] % 0.45 < 0.28)
    cover = np.clip(0.5 + (0.036 / 2 - np.abs(np.abs(pos[:, 0]) - 0.9)) / texel, 0, 1) * on
    rgb += (np.array(WALK) - rgb) * cover[:, None]
    mottle, fine = noise(pos, 2.5, 3, 3) - 0.5, noise(pos, 0.35, 1, 9) - 0.5
    grime = smoothstep(0.9, 0.6, ao) * (0.5 + 0.5 * noise(pos, 0.6, 2, 11))
    streak = smoothstep(-0.2, -0.8, nrm[:, 2]) * noise(pos, 1.2, 2, 13, (3.0, 0.4, 3.0))
    soot = smoothstep(72.6, 74.6, pos[:, 1]) * (0.6 + 0.4 * noise(pos, 0.8, 2, 17))
    rgb *= (1 + 0.07 * mottle + 0.025 * fine)[:, None]
    rgb = rgb * (1 - 0.15 * grime)[:, None] + np.array([0.20, 0.17, 0.13]) * 0.15 * grime[:, None]
    rgb *= ((1 - 0.10 * streak) * (1 - 0.35 * soot))[:, None]
    rgb *= (1 - LINE_DARK * line)[:, None]
    smooth -= 0.1 * grime + 0.08 * line
    nose = np.flatnonzero(b["sheet"] == 0)
    grain, sheen = rgb[nose] / HULL, smooth[nose] - HULL_SMOOTH
    rgb[nose], metal[nose], smooth[nose] = b["donor"][nose], b["sheen"][nose, 0], b["sheen"][nose, 1]
    ahead = pos[nose, 1] < RADOME
    for zone, plain in ((ahead, None), (~ahead, HULL)):  # its open paint takes the body's grain, its lines and marks stay
        at = nose[zone]
        found, shine = np.median(rgb[at], 0), np.median(smooth[at])
        keep = smoothstep(*GRAIN, np.abs(rgb[at] - found).max(1))
        note(f"nose paint {found.round(3)} at {shine:.2f}, {1 - keep.mean():.2f} of it open")
        rgb[at] += ((found if plain is None else plain) * grain[zone] - rgb[at]) * (1 - keep)[:, None]
        smooth[at] += ((shine if plain is None else HULL_SMOOTH) + sheen[zone] - smooth[at]) * (1 - keep)
    words = lettering(b, texel, written)
    for near, cover, ink, mark in words:
        if "over" in mark:  # the Centurion's own name comes off first
            c, right, up, n = (np.array(v) for v in marks.frame(mark))
            rel = pos[near] - c
            box = (np.abs(rel @ right) < mark["over"][0]) & (np.abs(rel @ up) < mark["over"][1])
            lum = rgb[near].mean(1)
            old = near[box & (lum > 0.40)]
            rgb[old] = HULL * (1 + 0.07 * mottle[old])[:, None]
        rgb[near] += (np.array(ink) - rgb[near]) * cover[:, None]
    return np.clip(rgb, 0, 1).astype(np.float32), np.clip(smooth, 0.05, 0.95), np.clip(metal, 0, 1), words, (mottle, fine)


def damaged(b):
    """(what the paint is multiplied by, the dents in metres) at 0 HP; the game fades both in as a part's health falls. The tears are the
    Centurion's (damage_field), but painted black and never cut open: this airframe has no structure behind its skin to show."""
    pos = b["pos"].astype(float)
    tone, dent = np.empty(len(pos), np.float32), np.empty(len(pos), np.float32)
    for c in chunks(len(pos)):
        p, hp = pos[c], open_hp(pos[c], paint)
        torn, rim = hp > 0, (hp <= 0) & (hp > -400 * SCORCH)
        soot = smoothstep(0.45, 0.8, paint.fbm(p, 1.6, 3, seed=21))
        t = np.clip(0.92 - 0.45 * soot - 0.1 * (1 - b["ao"][c]), 0.15, 1.0)
        tone[c] = np.where(torn, 0.06, t * np.where(rim, 0.3 + 0.25 * paint.fbm(p, 0.03, 4, seed=59), 1.0))
        dent[c] = -0.006 * smoothstep(0.5, 0.9, paint.fbm(p, 0.45, 3, seed=31)) - 0.004 * torn
    return tone, dent


def dented(normal, dent, valid, density):
    """The normal map with the dents added to its slopes."""
    height = np.zeros(valid.shape, np.float32)
    height[valid] = dent
    n = normal * 2 - 1
    for axis, k in ((1, 0), (0, 1)):
        inside = valid & np.roll(valid, 1, axis) & np.roll(valid, -1, axis)
        slope = np.where(inside, np.gradient(height, axis=axis), 0) * density
        n[:, k] -= slope[valid] * n[:, 2]
    return n / np.linalg.norm(n, axis=1, keepdims=True) * 0.5 + 0.5


def main():
    out = Path(arg("--out", str(REPO / ".cache/art/mrb150_skin")))
    (out / "textures").mkdir(parents=True, exist_ok=True)
    kept = out / "baked.npz"
    if "--reuse" in sys.argv:
        b = dict(np.load(kept))
    else:
        b = bake_all(int(arg("--samples", "48")))
        np.savez(kept, **b)
    valid = b["valid"]
    stage = b["sheet"] == SHEETS.index("layout_stage")
    b["ao"] = np.where(stage, 1.0, b["ao"])  # the stages wait inside the wing, but are only seen in the open
    b["tone"], edge = blended(b, json.loads(bpy.context.scene["blends"]))
    light = np.zeros(valid.shape)
    light[valid] = b["ao"]
    covered = np.zeros(valid.shape, bool)
    covered[valid] = edge
    b["ao"] = beside(light, covered, valid)[valid]
    note(f"{edge.mean():.4f} of the skin lies along a blend's edge")
    report = json.loads(bpy.context.scene["atlas"])
    texel = 1 / report["parts"]["fuselage"]["mean"]
    rgb, smooth, metal, words, (mottle, fine) = base_paint(b, json.loads(bpy.context.scene["marks"]), texel)
    note("base paint")

    def save(name, values, blank, alpha=None, swatch=None):
        px = np.empty((SIZE, SIZE, 4), np.float32)
        px[:] = (*blank, 1.0) if len(blank) == 3 else blank
        px[valid, :3] = values
        if alpha is not None:
            px[valid, 3] = alpha
        for k, (u, v) in report["swatches"].items():
            if swatch:
                x, y, r = int(u * SIZE), int(v * SIZE), 14
                px[y - r:y + r, x - r:x + r] = swatch(*SWATCHES[k])
        im = bpy.data.images.new(name, SIZE, SIZE, alpha=True)
        im.colorspace_settings.name = "Non-Color"
        im.pixels.foreach_set(np.clip(px, 0, 1).ravel())
        im.filepath_raw, im.file_format = str(out / "textures" / f"{name}.png"), "PNG"
        im.save()
        bpy.data.images.remove(im)
        note(f"wrote {name}")

    weight, lum = livery.paint_weight(rgb, metal, np.zeros(len(rgb), np.int8))
    colour = lambda c, s, m: (*c, 1)
    pick = arg("--liveries", ",".join(livery.LIVERIES)).split(",")
    for key, (_, _, tones, _) in livery.LIVERIES.items():
        if key not in pick:
            continue
        target = np.empty_like(rgb)
        for c in chunks(len(rgb)):
            target[c] = livery.camo_tone(tones, b["pos"][c].astype(float) / CAMO) if len(tones) > 1 else tones[0]
        px = rgb + (target * (lum / livery.L0)[:, None] - rgb) * weight[:, None]
        paler = {"marking": (0.30, 0.305, 0.315)} if np.mean(tones[0]) < 0.2 else {"stencil": (0.24, 0.21, 0.17)} if np.mean(tones[0]) > 0.5 else {}
        for near, cover, ink, mark in words:  # dark ink on the black and white ink on the sand would not read
            if mark["ink"] in paler:
                px[near] += (np.array(paler[mark["ink"]]) - px[near]) * cover[:, None]
        save(f"mrb150_livery_{key}", px, tones[0], swatch=colour)
        if key == "bdf_matte_gray":
            save("mrb150_b", px, tones[0], swatch=colour)
    save("mrb150_m", metal[:, None], (HULL_METAL,) * 3 + (HULL_SMOOTH,), alpha=smooth, swatch=lambda c, s, m: (m, m, m, s))
    save("mrb150_ao", (0.35 + 0.65 * b["ao"])[:, None], (1, 1, 1), swatch=lambda c, s, m: (0.75, 0.75, 0.75, 1))
    save("mrb150_n", b["normal"], (0.5, 0.5, 1))
    tone, dent = damaged(b)
    save("mrb150_dmg_b", tone[:, None] * np.array((1.0, 0.97, 0.93)), (1, 1, 1), swatch=lambda c, s, m: (1, 1, 1, 1))
    save("mrb150_dmg_n", dented(b["normal"], dent, valid, 1 / texel), (0.5, 0.5, 1))
    note("done")


main()
