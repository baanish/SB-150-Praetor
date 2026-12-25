# The panel plan

`plan.py` holds the Praetor's body frames, wing spars and ribs, hatches and shades as numbers. `paint.py` paints the skin from it, and the other scripts draw it on the exported model, beside the lines of `../blender/mrb150/layout.py`. None of them needs Blender.

They need Python with `numpy`, `pillow` and `scipy`, and `paint.py` also the `centurion` clone of `tools/local-paths.json`. Drawings go to `.cache/art/panel_plan`. Run them from this folder:

```powershell
python paint.py                     # the four liveries and their relief, into art/export/textures; --liveries bdf_matte_gray for one
python draw.py top both 32          # also belly, side, fin_out; span_top and span_belly at 26
python whole.py                     # one sheet, from those five views
python closeups.py corner wing side tail cowl
python notes.py                     # numbers and notes on the close views
python sheetcheck.py --self-test    # lines that end in open skin or stop where two skins meet, and slivers; exits 1 on any. The self-test plants faults and must find them
```

`paint.py` runs the line check first and paints nothing if it finds a fault, and `tools/Build-Praetor.ps1` stops on one too. The values to change by eye are at its top: line width, how dark lines are, and the bare metal.

- **What it keeps:** the nose, the light map and the damage colours, which `skin.py` made.
- **Writing:** `writing.json` places it. The two sides share most of their texture, so a word can only go where the right side has its own: the places in that file.
