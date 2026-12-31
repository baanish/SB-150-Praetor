# SB-150 Praetor design

## What it takes from the Centurion

The MRB-100 Centurion has to be installed. The Praetor adds no copy of its code or assets:

- **Code**: `Centurion.dll` runs the wing, bays, bomb release, HUD and AI for both aircraft. `PraetorPlugin` registers a `CenturionVariant` with the Praetor's scale, bay count and hangars, and supplies its own `ILaserDefence`. `CenturionVariant` first appears in Centurion 0.4.4.
- **Assets**: the Praetor's bundle holds its own airframe, skins, racks, prefabs, throttle quadrant, cockpit lettering, which is the Centurion's repainted for six engines and four bays, and nozzles, which are the Centurion's without the fairing that closes under its wing. The rest of the cockpit, the nose, gear, fans, sounds and shared materials are references into the Centurion's bundle, so a Centurion release that renames or drops one of them breaks the Praetor. `tools/check_shared_assets.py` checks every reference against a given Centurion bundle, and the build runs it.

## Airframe

| | |
|---|---|
| Length | 74.90 m |
| Height | 12.73 m |
| Span, wing retracted | 77.25 m |
| Span, wing extended | 190.16 m |

Only the large hangar (`hangar_large1`) offers it. The model clears that hangar by 1.38 m a side at the door, 1.95 m fore and aft and 7.22 m under the beam. A medium hangar's opening is 45.7 x 8 m.

Four bays, each 10.56 m long, 5.09 m wide and 4.08 m high, start 15.50, 26.06, 39.00 and 49.56 m aft of the nose. Each has its own doors and its own row on the loadout screen. A rack must fit all four bays, weigh at most a quarter of the payload left with full fuel and both pods, and move the empty aircraft's centre of gravity by at most 1.5 m, alone or in all four bays at once.

One tap drops one bomb. With the same bomb in every bay, holding the trigger past one firing interval opens all four bays and drops two bombs from each. Where a rack's layer ends, it drops one from each.

One pull on missiles, held, opens all four bays too, and the missiles leave them in turn at the weapon's own interval.

### Racks

Each bay offers the same racks, one per weapon, each the largest grid that keeps to those rules:

| Weapon | Per bay | Tonnes per bay |
|---|---|---|
| AGM-99 | 64 | 28.8 |
| ALM-C450 | 32 | 28.8 |
| ALND-4 (20kt) | 12 | 15.4 |
| ARAD-116 | 72 | 28.8 |
| AShM-300 | 48 | 28.8 |
| Demolition Bomb | 2 | 20.0 |
| GBM-500LR | 56 | 28.0 |
| GPO-2P Auger | 28 | 28.0 |
| GPO-500 | 56 | 28.0 |
| GPO-N (1.5kt), GPO-N (250kt) | 72 | 28.8 |
| PAB-250 | 112 | 28.0 |
| PAB-250LR | 108 | 29.2 |
| PAB-80LR | 231, or 360 at 30% fuel | 28.9, or 45.0 |
| Piledriver TBM, Piledriver TBM (20kt) | 10 | 25.0 |
| Q-4D (A2A), Q-4D (A2G) | 2 or 1 | 20.0 or 10.0 |
| Tusko-B (HE) | 42 | 27.3 |

### Standard loadouts

Twelve, each with the same weapon in every bay and both laser pods. The loadout screen offers them in a Loadout row under the livery, which the game has no equivalent of. Their names are in `AuthorPraetorLoadouts` in `unity/Praetor/Editor/CenturionAuthor.PraetorLasers.cs`.

| Weapon | Per bay | Total | Tonnes | Flown by |
|---|---|---|---|---|
| GPO-500 | 56 | 224 | 112.0 | AI and players |
| ALM-C450 | 32 | 128 | 115.2 | AI and players |
| Q-4D, A2A in bays 1 and 3, A2G in 2 and 4 | 2 | 8 | 80.0 | AI and players |
| GPO-2P Auger | 28 | 112 | 112.0 | players |
| Demolition Bomb | 2 | 8 | 80.0 | players |
| Piledriver TBM | 10 | 40 | 100.0 | players |
| Tusko-B (HE) | 42 | 168 | 109.2 | players |
| AShM-300 | 48 | 192 | 115.2 | players |
| ARAD-116 | 72 | 288 | 115.2 | players |
| ALND-4 (20kt) | 12 | 48 | 61.4 | players |
| GPO-N (250kt) | 72 | 288 | 115.2 | players |
| PAB-80LR, at 30% fuel | 360 | 1,440 | 180.0 | players |

AI Praetors fly one of their three at random, as every stock aircraft's AI does. The players' own are marked `disabled` in the aircraft's data, which every AI draw skips and the Loadout row does not.

The row leaves out a loadout whose weapons the player could not take by hand. A nuclear one needs the escalation and the rank its warheads need, and a warhead at the airbase for every weapon it carries.

- **GPO-500**: 224 of the heaviest guided bomb the bays hold in number, good against vehicles and buildings alike, and all four bays drop it together.
- **ALM-C450**: 128 of the conventional cruise missile with the longest reach, which hides low and is meant to swamp a defence by number.
- **Q-4D**: four air-to-air to clear the way and four air-to-ground to strike. The two in a bay hang level, one above the other, with the upper one's belly between the lower one's folded wings. The bay is too narrow for two side by side. The lower one leaves first, and the upper one rides a longer rail, so both let go at the same place under the bay. The two kinds take alternate bays, so a held trigger fires one a second from two bays 23 m apart in turn, and two drones from one bay leave 2.5 s apart. Each leaves with its nose 5 degrees below the flight path: the game holds a new drone's attitude for 4 s, and at the Praetor's own nose-up cruise attitude it would climb back into the belly. Its AI then starts from a height 500 m under the Praetor's, or half the Praetor's height when that is low, and without a target it turns 45 degrees aside, half of them to each side. The game would have it keep the height above ground it was released at, straight ahead, and rising ground would bring it back up through the Praetor.
- **PAB-80LR**: 1,440 of the smallest glide bomb. The 180 t of bombs leave room for 30% fuel under the maximum load, so picking it lowers the fuel to that. Its rack is a second PAB-80LR choice in each bay's list and the one exception to the weight and balance rules above. An AI bay that draws a PAB-80LR rack from its own list flies empty.

## Wing flex

Each telescoping wing hangs on the game's own flex hinge, as the Centurion's does. The Centurion slides the hinge with the wing and stops it 3 degrees below and 10 above the straight wing. `src/Praetor/WingHinge.cs` sets a stiffer spring for the longer, heavier wing, and break loads equal to those of the fixed joint it replaces.

The hinge swings the wing as one straight plank, so `src/Praetor/WingFlex.cs` draws the bend on the wing's bones. At full span the drawn tip rises 5.5 m at 1 g and 16.5 m at 4 g, and hangs 1.5 m lower when parked. The difference between the two hinges is added to that, which moves the tips apart in a roll. Nothing about the bend is sent over the network: on another player's aircraft it is worked out from that aircraft's motion, without the hinges' part.

## Engines

The Praetor has six of the Centurion's 330 kN engines. At the 582.1 t maximum load, six give a thrust-to-weight ratio of 0.347 and an estimated take-off run of 1,053 m; four would give 0.231 and 1,643 m.

Each engine's heat runs from 1.25 to 5 with its thrust, 1.25 times the Centurion's. The game doesn't add engines up: the heat gauge and a heat-seeking missile each read one.

The wing falls only when the wing itself is destroyed, however many engines are lost. On the Centurion a destroyed engine or landing gear pod takes the wing on its side.

## Laser pods

A pod hangs under each outer wing and turns with its own turret. The pair replaces the Centurion's tail laser and jamming pods.

- The two never engage the same missile. The second turret skips the first one's target when it chooses and again when it fires.
- They engage missiles within 15 km and aircraft within 8 km. Under the pilot's control both fire at one target.
- Damage falls in a straight line from the full 20 a second at point blank to half at 15 km and zero at 30 km, as the Centurion's laser does. The game doubles the distance for anything but a missile, so an aircraft takes half at 7.5 km and nothing from 15 km.
- Each beam passes through its own pod, whose nose, tail and roof stand around the turret. The wing, truss, engines, body and the other pod stop it. `BeamPassesOwnPod` in `src/Praetor/LaserPods.cs` turns this off, which gives each turret the blind spots its pod really has.

## Bay cook-off

Fire in the tank above a loaded bay sets off the whole load. The forward tank is over bays 1 and 2, the aft tank over bays 3 and 4.

- **Fuse**: 10 seconds after a tank catches fire, if either bay under it still holds a conventional weapon.
- **Chain**: every bay that holds one goes off, front to back, 0.4 seconds apart, whichever tank burned.
- **Yield**: each bay gives half the explosive left in it, with no upper limit. A full bay of GPO-500 gives 11.2 t of TNT.
- **Nothing added** by an empty bay, a nuclear weapon or a drone. With only those under the burning tank, nothing goes off.

Each blast is the game's own explosion for its size, drawn larger or smaller with the cube root of the yield, because the game draws an explosion at one size whatever its yield. The host decides and sends all four yields in one message, so every player sees the same chain. The numbers are at the top of `src/Praetor/BayCookoffChain.cs`.

The Centurion's own rule, 20 seconds and a quarter of a bay's explosive up to 5 t, stays off on the Praetor. The Centurion keeps it.

## Price

$900M, twice the Centurion's: twice the bays and two independent defences.
