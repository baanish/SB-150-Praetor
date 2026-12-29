# SB-150 Praetor

A six-engine strategic bomber for Nuclear Option. It carries up to 180 tonnes of weapons in four bays, or 116 tonnes with full fuel. Its wing slides out from 77 m to 190 m in flight, and a laser pod under each wing shoots down missiles.

The Praetor is an add-on to the [MRB-100 Centurion](https://github.com/baanish/MRB-100-Centurion). It flies on the Centurion's systems and uses its cockpit, sounds and other shared parts, so it does not load without it.

Version 0.1.4 is a pre-release, tested in single player. Earlier versions were also tested in two-player games, flown by the host and by the player who joined. 0.1.4 only changes how the laser code works beside other mods.

[Flying guide](docs/player/FLYING.md) | [Known issues](docs/player/KNOWN-ISSUES.md) | [Changelog](CHANGELOG.md)

## What you need

| | |
|---|---|
| Game | Nuclear Option 0.35.4 on Windows |
| Mod loader | [BepInEx 5](https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.4) for Windows x64 |
| [Blueprinter](https://github.com/nikkorap/NOBlueprinter-Releases/releases) | 2.2.1 or later |
| [MRB-100 Centurion](https://github.com/baanish/MRB-100-Centurion/releases) | 0.5.4 or later |

## Install by hand

1. Close the game. Install BepInEx 5 in the game folder, beside `NuclearOption.exe`.
2. Put the Blueprinter DLL in `BepInEx/plugins/`.
3. If you have an older Centurion, delete `BepInEx/plugins/baanish.centurion/`. Files of two versions in that folder can stop every Blueprinter aircraft from loading. Then extract `Centurion-v0.5.4-plugin-only.zip`, or a later version, beside `NuclearOption.exe`.
4. Extract `Praetor-v<version>-plugin-only.zip` beside `NuclearOption.exe`. This creates `BepInEx/plugins/baanish.praetor/` with `Praetor.dll`, `meta.json`, this README and the licence.
5. Start the game. `BepInEx/LogOutput.log` should include `SB-150 Praetor <version> (baanish.praetor)`, and bases with a large hangar offer the Praetor.

To update, close the game and replace `BepInEx/plugins/baanish.praetor/`. To remove the mod, delete that folder.

## Install with the mod manager

This works once the Praetor is in the catalog of [Nuclear Option Mod Manager](https://github.com/Combat787/NOMM/releases/latest) (NOMM). Until then, install it by hand.

1. Search the catalog for **SB-150 Praetor** and install it. NOMM also installs the Centurion and Blueprinter. If it installs BepInEx first, let that finish and install the Praetor again.
2. Check in your library that the Centurion is enabled and at least 0.5.4, and Blueprinter at least 2.2.1. NOMM does not compare versions.

This route has not been tested yet.

## If the Praetor does not appear

Without the Centurion, or with one older than 0.5.4, the Praetor does not load and the rest of the game works as before. `BepInEx/LogOutput.log` then has a line that starts with `Could not load [SB-150 Praetor` and names what is missing. Only large hangars offer the Praetor: it does not fit a medium one.

## Multiplayer

In two-player games the wing, the laser pods and a drop of all 224 bombs work for the host and for the player who joins. More players and dedicated servers have not been tested. [Known issues](docs/player/KNOWN-ISSUES.md) lists what looks different to the other player.

## At a glance

| | |
|---|---|
| Role | Strategic bomber, with cruise missiles or drones as alternatives |
| Cost and rank | $900M, rank 6 |
| Hangar | Large only |
| Length and height | 246 ft (74.9 m), 41.8 ft (12.7 m) |
| Wingspan | 253 ft (77 m) in, 624 ft (190 m) out |
| Mass | 380 t empty, 70 t of fuel, 582 t maximum take-off |
| Engines | Six, 330 kN each |
| Bays | Four, with the same weapons offered in each |
| Defence | Two laser pods, on every loadout |
| Radar | 60 km nose and 40 km tail |
| Liveries | BDF Matte Gray and Forest Green; PALA Matte Black and Desert Camo |

There are twelve ready-made loadouts, from 224 GPO-500 bombs or 128 ALM-C450 cruise missiles to eight Q-4D drones. The [flying guide](docs/player/FLYING.md) lists them all, and everything the bays take.

## Report a problem

Open a [GitHub issue](https://github.com/baanish/SB-150-Praetor/issues) with the versions of the game, the Praetor, the Centurion and Blueprinter, your other mods, what you did, and `BepInEx/LogOutput.log`. Check the log for personal details first.

## Credits

- Made by baanish, with Claude Opus. The models and textures are AI-made. Contributions of human-made art are welcome.
- [Blueprinter](https://github.com/nikkorap/NOBlueprinter-Releases) by nikkorap, a separate download.
- Nuclear Option and its content belong to Shockfront. The faction roundels on the liveries are painted from the game's own files.

This project is an unofficial community modification and is not affiliated with, sponsored by, or endorsed by Shockfront Studios Pty Ltd. Original Nuclear Option assets, vehicle designs, audio, and code are Copyright Shockfront Studios Pty Ltd 2026. All rights reserved. Nuclear Option, the Nuclear Option logo, Shockfront Studios, the Shockfront Studios logo, and all associated logos, illustrations, images, names, vehicles, aircraft, locations, weapons, characters, and the distinctive likeness thereof, are either ® or ™, and/or © Shockfront Studios Pty Ltd, variably registered around the world. Developed and published by Shockfront Studios Pty Ltd. All other trademarks, logos, and copyrights are property of their respective owners.

[MIT licence](LICENSE). To build the mod, see [BUILD.md](BUILD.md); its design is in [DESIGN.md](DESIGN.md).
