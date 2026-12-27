# Building the SB-150 Praetor

The mod is one file, `Praetor.dll`: the BepInEx plugin from `src/Praetor` with the aircraft's Blueprinter bundle inside it. It is built on the [MRB-100 Centurion](https://github.com/baanish/MRB-100-Centurion). The Unity author in `unity/Praetor` starts from the Centurion's finished prefab and compiles into the Centurion's Unity project, and the bundle points at the Centurion's bundle for every mesh, texture, material and sound the two share.

## What you need

- Everything the Centurion's own BUILD.md lists: Windows, PowerShell 7, Git with Git LFS, the .NET SDK, Unity 6000.3.28f1, the game with BepInEx 5, and an asset export of the game.
- Python 3.9 or later as `python`, with `python -m pip install numpy pillow scipy UnityPy`.
- A clone of the Centurion at tag `v0.5.1`, prepared and built once as its BUILD.md says. Use a clone kept for this: the build copies the Praetor's author into its `unity/Assets/Praetor` and writes the Praetor's assets to `unity/Assets/Blueprinter/Mods/praetor`.
- A folder with the `Centurion.dll` and `centurion_<version>.nobp` the Praetor will be installed with. Both must be 0.5.4 or later, the first that stops a bomb salvo when the pilot ejects.

Copy `tools/local-paths.example.json` to `tools/local-paths.json` and fill it in:

| Key | Path |
|---|---|
| `centurion` | the Centurion clone |
| `centurion_release` | the folder with `Centurion.dll` and its `.nobp` |
| `game` | the game's install folder |
| `game_export` | the export's `ExportedProject/Assets` folder, which has the faction roundels |
| `unity` | `Unity.exe` |

## Build

```powershell
pwsh -NoProfile -File tools/Build-Praetor.ps1
```

It checks `art/export` and the panel plan against `art/export-manifest.json`, checks that no panel line is broken (a few minutes), paints the roundels, letters the cockpit for six engines and four bays, authors and builds the bundle in Unity, checks every reference into the Centurion's bundle against the release in `centurion_release`, and compiles the plugin. The last line is `PRAETOR PASS: build/release/Praetor.dll ...` or `PRAETOR FAIL: <why>`. Unity's logs stay in `build/logs`.

`-Dev` writes `build/dev/Praetor.dll`, with the readout the scenarios in `tests/agentic` need. `-SkipUnity` reuses the bundle already in `build`.

The game's PALA and BDF roundels are never in the repository. The liveries in `art/export/textures` are without them, `art/export/roundels.json` says where they go, and `tools/paint_roundels.py` paints them from your game export.

## Install

Install Blueprinter 2.2.1 or later and the Centurion, then copy `Praetor.dll` to `BepInEx/plugins/baanish.praetor/`. Without the Centurion, BepInEx refuses to load the plugin and nothing of the Praetor appears.

## Change the model

The model is made by Python scripts in `art/blender`, run in Blender 5.3. They use the Centurion's shape scripts and export from the `centurion` clone.

```powershell
blender --background --factory-startup --python-exit-code 1 --python art/blender/mrb150/build.py -- --views none --atlas --flat-export art/export
blender --background .cache/art/mrb150_airframe/mrb150_detail.blend --python-exit-code 1 --python art/blender/mrb150/skin.py
Copy-Item .cache/art/mrb150_skin/textures/*.png art/export/textures/
python art/panel_plan/paint.py
blender --background .cache/art/mrb150_airframe/mrb150_detail.blend --python-exit-code 1 --python art/blender/mrb150/liner_export.py -- art/export
python art/blender/mrb150/liner_paint.py --out art/export/textures
python tools/export_manifest.py --write
```

`mrb150_airframe.py` holds the aircraft's measurements and its plain shape, which gives the colliders and the distant meshes. `mrb150/build.py` builds the detailed model over it, checks it, lays out the skin's texture and writes the meshes and roundel places to `art/export`. `mrb150/skin.py` bakes the textures, which fit only the meshes of the same build, and paints the nose. `art/panel_plan/paint.py` then paints the rest of the skin from the panel plan, and stops if a panel line is broken. The last command pins the export; commit all of it. `mrb150/review.py` renders pictures of the saved scene.

`liner_export.py` starts from the plain export. It checks the inserts against the drop path, doors and gear, then puts the liner faces on the parts that carry them. `liner_paint.py` writes the blue-grey colour, normal and packed smoothness sheets. The exterior paint step above makes the plain skin, not the Strong finish. To retain Strong on an unchanged atlas, keep the checked-in exterior textures.

The boot screen's clip is drawn from the same model, so draw it again after a change of shape. It needs FFmpeg and the Python packages of the Centurion's `art/textures/boot_video.py`; pin it the same way.

```powershell
blender --background --factory-startup --python-exit-code 1 --python art/blender/boot_edges.py -- --views none
python art/textures/boot_video.py --clip
```

The laser pods are the model in `art/export_laser_pod`; without that folder the Centurion's jamming pod stands in. The Centurion's `tools/export_blockout.py -- --blend <file.blend> --out <this repository>/art/export_laser_pod` writes it; pin it the same way. `unity/Praetor/Editor/CenturionAuthor.PraetorPodModel.cs` lists the parts it needs.
