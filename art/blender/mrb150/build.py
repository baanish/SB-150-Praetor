"""The detailed MRB-150: every exterior part built over the measured airframe (mrb150_airframe.py), checked against it and
saved for the clay pictures (review.py).

blender --background --factory-startup --python-exit-code 1 --python art/blender/mrb150/build.py -- --views none
    [--out DIR] [--only body,wing,engine,gear,tail,nose] [--atlas] [--flat-export DIR]
Writes mrb150_detail.blend and detail.json to the output directory (.cache/art/mrb150_airframe by default)."""
import json
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
START = time.time()
import mrb150_airframe as m  # noqa: E402
import mrb150_export  # noqa: E402

from mrb150 import atlas, body, checks, engine, export, gear, kit, layout, marks, nose, tail, wing  # noqa: E402

NAME, IDENT = "MRB-150", "mrb150"
CALLED = "PRAETOR"


def note(text):
    print(f"[{time.time() - START:6.1f}s] {text}", flush=True)


def main():
    only = m.arg("--only", "body,wing,engine,gear,tail,nose").split(",")
    m.PLAIN_FAIRING = [v.co.copy() for v in m.OBJ["wing_fairing"].data.vertices]
    if m.arg("--flat-export", ""):  # the detailed export takes its colliders and distant meshes from the measured one
        mrb150_export.write(m, str(Path(m.OUT, "measured")))
    measured = m.world_bounds([o for n, o in m.OBJ.items() if not n.startswith("bay_")])
    for n in list(m.OBJ):
        if not n.startswith("bay_"):
            bpy.data.objects.remove(m.OBJ.pop(n))
    m.TARGETS, m.BLENDS = {}, []
    fairing = body.RootFairing(m)
    sheets = {"body": layout.body_sheet(m), "fairing": layout.fairing_sheet(m, fairing.s0, fairing.s1, fairing.SPREAD),
              "wing": layout.wing_sheet(m), "stage": layout.stage_sheet(m), "nacelle": layout.nacelle_sheet(m, engine.Truss(m).cowls()), "tail": layout.tail_sheet(m)}
    truss = engine.Truss(m)
    breaks = truss.breaks()
    sheets["truss"] = layout.truss_sheet(m, breaks[-1][1] + 1.0, breaks)
    well = [gear.Pod(m).y(s) for s in (23.1, 27.9)]
    hinge, _ = gear.main_frame(m)
    sheets["sponson"] = layout.sponson_sheet(m, (3.85, 2.75), 38.0, 58.0, well)
    note("layout sheets drawn")
    if "body" in only:
        body.build_skin(m, sheets["body"], fairing)
        body.build_fairing(m, sheets["fairing"], fairing)
        body.build_doors(m, sheets["body"], body.OPEN_DEG)
        body.build_liner(m, sheets["body"])
        note("body")
    if "wing" in only:
        wing.build(m, sheets, fairing)
        note("wing")
    if "engine" in only:
        engine.build(m, sheets)
        note("engines and truss")
    if "gear" in only:
        gear.build_fairings(m, sheets["sponson"])
        gear.build_gear(m)
        note("gear")
    if "tail" in only:
        tail.build(m, sheets["tail"])
        note("tail")
    if "nose" in only:
        nose.build(m)
        note("nose")
    for sheet in sheets.values():
        sheet.image()
    bpy.context.view_layer.update()
    report = checks.run(m, measured) if set(only) >= {"body", "wing", "engine", "gear", "tail", "nose"} else checks.triangles(m)
    Path(m.OUT, "detail.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    if set(only) >= {"body", "wing", "tail"}:
        written = marks.gather(m)
        bpy.context.scene["marks"] = json.dumps(written)
        bpy.context.scene["blends"] = json.dumps([[[list(p) for p in ring] for ring in rings] for rings in m.BLENDS])
        if "--atlas" in sys.argv:
            flat, _, _, laid = atlas.lay_out({n: o for n, o in m.OBJ.items() if o.get("part")}, marks.apart(written))
            bpy.data.objects.remove(flat)
            bpy.context.scene["atlas"] = json.dumps(laid)
            Path(m.OUT, "atlas.json").write_text(json.dumps(laid, indent=1), encoding="utf-8")
            note(f"atlas: {laid['filled']} of the picture, {laid['parts']['fuselage']['mean']} px a metre")
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(m.OUT, "mrb150_detail.blend")))
    note("saved")
    if m.arg("--flat-export", ""):
        export.write(m, m.arg("--flat-export", ""), Path(m.OUT, "measured/airframe.json"), fairing)
        marks.write_roundels(m, written, Path(m.arg("--flat-export", ""), "roundels.json"))
        note("exported")


main()
