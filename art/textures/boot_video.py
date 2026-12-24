"""The Praetor's boot video for the cockpit tac screen: the Centurion's art/textures/boot_video.py, from the clone in
tools/local-paths.json, drawing the Praetor's airframe, name and systems.

  python art/textures/boot_video.py [--edges NPZ] [--out DIR] [--clip]

--edges is art/blender/boot_edges.py's output. --clip also writes art/export/boot/Praetor_BootVideo.webm, which the
build puts on the tac screen; pin it with tools/export_manifest.py. Its number stands where the Centurion's clip shows
the BDF roundel, which is the game's art.
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
CENTURION = Path(json.loads((ROOT / "tools/local-paths.json").read_text())["centurion"])
sys.path.insert(0, str(CENTURION / "art/textures"))
spec = importlib.util.spec_from_file_location("centurion_boot_video", CENTURION / "art/textures/boot_video.py")
boot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

TEXTS = {"MRB-100": "SB-150", "CENTURION": "PRAETOR", "MRB-100  HEAVY BOMBER / AWACS": "SB-150  STRATEGIC BOMBER"}
centurion_text = boot.stroke_text


def praetor_text(pen, text, *args, **kwargs):
    text = TEXTS.get(text, text)
    if "100" in text and "%" not in text or "CENTURION" in text:
        raise SystemExit(f"BOOT VIDEO FAIL: the Centurion's clip says {text!r}, which has no Praetor text")
    return centurion_text(pen, text, *args, **kwargs)


def number_mark(_, height):
    mark = Image.new("L", (round(height * 2.4), height), 0)
    centurion_text(ImageDraw.Draw(mark), "150", mark.size[0] / 2, height * .1, height * .8, anchor="centre")
    return mark


boot.stroke_text = praetor_text
boot.traced_insignia = number_mark
boot.ROOT = ROOT
boot.CLIP = ROOT / "art/export/boot/Praetor_BootVideo.webm"
boot.SPAN_M = (77.25, 190.16)
boot.SYSTEMS = (("ENG 1-6", ("nacelle", "nozzle", "fan", "pylon")), ("BAY 1-4", ("fuselage",)), ("SPAN", ("wing_tele",)),
                ("LASERS", ()), ("RADAR", ("radome",)))
boot.BOOT_TITLE = "SB-150 PRAETOR"
boot.BOOT_LINES = tuple(line.replace("BAYS F/A ", "BAYS 1-4 ").replace("ENG 1/2", "ENG 1-6").replace("LASER ", "LASERS")
                        for line in boot.BOOT_LINES)

if __name__ == "__main__":
    if "--edges" not in sys.argv:
        sys.argv += ["--edges", str(ROOT / ".cache/art/boot/praetor_edges.npz")]
    boot.main()
