# Praetor flight checks

Pick the flight that covers the change. Keep one-off scenarios local unless they replace a flight here.

Run NO-Agentic-Framework from the repository root. Put Blueprinter 2.2.1 or later in `.cache/blueprinter/` and the released Centurion 0.5.4 DLL and bundle in `.cache/centurion/`. For `praetor_load`, `praetor_circuit` and `praetor_pair`, put the DLL and bundle from the Centurion's current `-Dev` build in `.cache/centurion-dev/` instead. Those flights read wing or multiplayer state that the release does not expose.

`praetor_presets`, `praetor_pab80lr_takeoff`, `praetor_bay_cookoff` and `praetor_pair` use `build/release/Praetor.dll`. The others use `build/dev/Praetor.dll`. See [BUILD.md](../../BUILD.md) for both builds.

```powershell
no-agentic lint tests/agentic/praetor_presets.scenario.jsonc
no-agentic run tests/agentic/praetor_presets.scenario.jsonc --digest
```

| Scenario | What it checks |
|---|---|
| `praetor_presets` | Pick mixed racks and presets, restore the player's fuel and spawn with cruise missiles. |
| `praetor_load` | Six engines, four bays and both pods load, and the wing extends and retracts in flight. |
| `praetor_circuit` | Taxi, take off, climb, turn back and land without damage. |
| `praetor_pab80lr_takeoff` | The heaviest preset sets fuel to 30% and clears the runway. |
| `praetor_salvo` | One bomb opens one bay. Holding the trigger empties all four. |
| `praetor_pab80lr` | All 1,440 glide bombs clear their racks. |
| `praetor_cruise_missiles` | Each bay launches 32 cruise missiles without striking a door. |
| `praetor_bay_doors_clear` | The widest anti-ship missiles clear the doors. |
| `praetor_drones` | All eight drones separate and keep flying. |
| `praetor_laser_aircraft` | The pods engage enemy aircraft automatically in range. |
| `praetor_laser_manual` | Manual fire gives way to automatic missile defence when the pilot releases the trigger. |
| `praetor_engine_page` | Damage to each engine shows on its own gauge. |
| `praetor_bay_cookoff` | A fire in one loaded bay sets off all four. |
| `praetor_weapons_respawned` | Recreated weapons still fire and the stores display follows a rearm. |
| `praetor_pair` | A loopback host sees the joined player's full bomb salvo without a disconnect. |
