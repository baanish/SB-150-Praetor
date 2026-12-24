# Releasing the SB-150 Praetor

Nothing here publishes. The packager turns a finished build into the files of a release.

## Package

1. Set the version in `src/Praetor/PraetorSpec.cs` and `src/Praetor/Praetor.csproj`, update `CHANGELOG.md`, and commit. The bundle's version comes from `PraetorSpec.cs`.
2. Build with `pwsh -NoProfile -File tools/Build-Praetor.ps1` ([BUILD.md](../BUILD.md)), with `centurion_release` in `tools/local-paths.json` on the Centurion release the Praetor needs.
3. Run `python tools/package_release.py` and require a final `PACKAGE PASS` line.

The files are in `build/package/v<version>/`:

| File | Purpose |
|---|---|
| `Praetor-v<version>-nomm.zip` | For the mod manager: the files alone, as it makes the folder itself |
| `Praetor-v<version>-plugin-only.zip` | For a manual install: holds `BepInEx/plugins/baanish.praetor/` |
| `SHA256SUMS.txt` | SHA-256 of both zips |
| `Praetor-v<version>-nomnom.json` | The catalog listing. Not uploaded |

The first three are the release's assets. GitHub sorts them by name, which puts the NOMM zip first, and the catalog reads the first one.

## What the packager refuses

- A version that differs between the plugin, the project and the bundle's modinfo.
- A bundle that holds a copy of one of the Centurion's meshes, textures, sounds or videos, or that points at one the Centurion release does not have.
- A DLL that carries a folder path of the PC that built it.
- A `-Dev` build.
- Uncommitted changes, or a DLL built before the last change to `src`, `unity` or `art`. The DLL names its commit. The bundle does not, so don't release a `-SkipUnity` build.
- A README or known issues page that names another game version than the installed game's.
- A dependency that differs between the plugin and the catalog listing.

## The Centurion dependency

The Praetor is released for Centurion 0.5.0. `PraetorPlugin.cs` also lets 0.4.4 load, which was never released. Three places name a version, and the packager refuses a listing older than what the plugin needs:

- `PraetorPlugin.cs`: BepInEx does not load the Praetor without it, or with an older one.
- `packaging/NOMNOM-MANIFEST.template.json`: the catalog listing. NOMM installs what it names.
- `meta.json` in both zips: NOMM reports a missing or disabled dependency from it.

NOMM does not compare versions, so BepInEx is what enforces 0.4.4.

## Check the package in the game

Extract the plugin-only zips of the Centurion and the Praetor into a clean game with BepInEx and Blueprinter. The log should name the Praetor and hold no errors from it, and the aircraft should spawn. Then remove the Centurion: the log should refuse the Praetor and name `baanish.centurion`.
