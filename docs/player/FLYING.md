# Flying the SB-150 Praetor

The Praetor weighs up to three times as much as the Centurion and turns wide. Plan turns and landings early. It handles like a larger Centurion, so the [Centurion's pilot's guide](https://github.com/baanish/MRB-100-Centurion/blob/main/docs/player/FLYING.md) also helps.

The numbers marked "measured" come from single-player test flights with the game's autopilot. A hand-flown Praetor may differ.

## Controls

The mod adds no keys.

| Action | Control |
|---|---|
| Slide the wing out or in | Custom Axis 1: 0 is in, 1 is out |
| Drop or fire | Select the weapon, designate a target if it needs one, press the trigger |
| Aim the laser pods yourself | Select Laser Pods, designate a target, hold the trigger |
| Radars | Radar toggle |
| Flares and jamming | Countermeasure controls |

## Four bays

All four bays offer the same weapons, and you load each one separately. The same weapon in several bays shows as one weapon in the cockpit.

- **Bombs, one tap:** one bomb. Only that bomb's bay opens.
- **Bombs, trigger held:** all four bays open and drop together, two bombs from each at a time. Measured: all 224 GPO-500s were gone in under 9 seconds.
- **Bombs in someone else's game:** they leave about half as fast, 14 a second, because the game limits how quickly a player who joined can launch. All 224 GPO-500s take about 16 seconds and all 1,440 PAB-80LRs about 100, so keep holding the trigger.
- **Missiles, trigger held:** they leave the four bays in turn, one at a time.
- **Drones, trigger held:** they leave one a second, from two bays in turn. The lower drone in a bay goes first.

Hold the aircraft steady until the doors close.

| Weapon | Per bay | All four |
|---|---:|---:|
| AGM-99 | 64 | 256 |
| ALM-C450 | 32 | 128 |
| ALND-4 (20kt) | 12 | 48 |
| ARAD-116 | 72 | 288 |
| AShM-300 | 48 | 192 |
| Demolition Bomb | 2 | 8 |
| GBM-500LR | 56 | 224 |
| GPO-2P Auger | 28 | 112 |
| GPO-500 | 56 | 224 |
| GPO-N (1.5kt), GPO-N (250kt) | 72 | 288 |
| PAB-250 | 112 | 448 |
| PAB-250LR | 108 | 432 |
| PAB-80LR | 231 | 924 |
| Piledriver TBM, Piledriver TBM (20kt) | 10 | 40 |
| Q-4D (A2A), Q-4D (A2G) | 2 or 1 | 8 or 4 |
| Tusko-B (HE) | 42 | 168 |

Any of these fits in all four bays with full fuel. Nuclear weapons appear only when the mission allows them. There are no air-to-air missiles.

## Loadout presets

The Loadout row, under Livery on the loadout screen, fills all four bays at once. It keeps your livery, and your fuel except where the table says so, and shows Custom when you change a bay by hand. AI Praetors use the first three only.

| Preset | What it carries | Use it for |
|---|---|---|
| Mass Bombs | 224 GPO-500 | Vehicles and buildings, all in one pass |
| Cruise Missiles | 128 ALM-C450 | Swamping defences from long range |
| Drones | Four Q-4D (A2A) and four Q-4D (A2G) | Clearing the air and striking the ground together |
| Bunker Busters | 112 GPO-2P Auger | Bunkers and hardened targets |
| Demolition | 8 Demolition Bomb | One big target at a time |
| Ballistic Missiles | 40 Piledriver TBM | Fixed targets at long range |
| Standoff Strike | 168 Tusko-B (HE) | Ground targets from outside their defences |
| Anti-Ship | 192 AShM-300 | Fleets |
| SEAD | 288 ARAD-116 | Radars and air defences |
| Nuclear Cruise Missiles | 48 ALND-4 (20kt) | Nuclear strike from long range |
| Nuclear Bombs | 288 GPO-N (250kt) | Nuclear strike overhead |
| Meme Load | 1,440 PAB-80LR | Seeing 1,440 bombs fall. It sets your fuel to 30% |

The two nuclear presets appear only when the mission allows their warheads, your rank is high enough, and the base has a warhead for every weapon: 48 or 288.

Your own nuclear blasts can damage you. In tests, a full drop of 250 kt bombs from 33,000 ft (10,000 m) in level flight did no harm, and 20 kt warheads going off about 4 miles (6.4 km) away cost 5% health. Dropped together on one target, most of the bombs are destroyed by the first blasts.

After release a drone drops away nose down, stays below you and flies itself. Without a target it turns aside. Release drones from at least 1,000 ft (300 m) above the ground: each one falls about 360 ft (110 m) before it starts flying itself, and lower releases have not been tested.

## The wing

Full travel takes 8 seconds. The gauge on the HUD and the wing display in the cockpit show where the wing is.

- **In** for taxiing and speed.
- **Out** for climbing and staying up.
- **Keep it in near buildings.** Out, it is 624 ft (190 m) across. Close to a large hangar on the ground, the wing stays in whatever you command.
- **It flexes.** Out, the wing droops when parked, bends up in flight and more in a pull, and the tips move apart in a roll.
- **Pull gently with it out.** With the wing more than a quarter out, more than +4 g or less than -1 g for half a second tears the outer sections off, and what is left stays where it is. The flight controls hold a normal pull to about 2 g.

## Laser pods

Both pods come with every loadout and work on their own from the start.

- **Automatic:** each pod shoots enemy missiles within 15 km and enemy aircraft within 8 km, when they are below the aircraft and nothing of its own is in the way. The two never shoot the same missile, so they can stop two at once. They leave ground targets alone.
- **By hand:** select Laser Pods, designate an enemy within 15 km and hold the trigger. Each pod with a clear shot below the aircraft fires at it. Let go and they return to automatic, even with Laser Pods still selected.
- **Range matters:** damage falls with distance. A missile at 15 km takes half of what it would up close. An aircraft or ground target takes half at 7.5 km and almost nothing at 15 km.
- **Parked vehicles:** a laser does no damage to a ground vehicle that is standing still. That is the game's own rule.
- **Blind spots:** the pods never fire above the aircraft, even by hand. That limit banks and pitches with the aircraft. A pod also holds its fire while the wing, an engine or the body is in the way. A missile from above can get through.

Tested in 0.1.5: a missile from below was shot down in 3 seconds. One from above hit and cost 5% health. Tested in earlier versions, whose pods could also fire upwards: two missiles fired together from behind, 6 km away, were both shot down. So were four fired from behind at 8 to 10 km, in a two-player game. A larger salvo has not been tested.

## Fire in the bays

If the fuel tank over a loaded bay burns for 10 seconds, that bay goes off and takes every other loaded bay with it, front to back, in just over a second. The aircraft is lost. The forward tank is over bays 1 and 2, the aft tank over bays 3 and 4.

- **More aboard, bigger blast.** Each bay goes off with half the explosive still in it. A full load of 224 GPO-500s makes four blasts of 11.2 t of TNT.
- **Park a full load well away from anything you want to keep.** Measured with 224 GPO-500s on a base: the hangar beside the Praetor and another 147 m away were destroyed. One 272 m away lost a quarter of its health.
- **Harmless:** an empty bay, a nuclear weapon or a drone adds nothing.
- **Your protection is the laser pods,** which can stop the missile that would start the fire. Emptying the bays also works, but there is rarely time. Measured: 224 GPO-500s took 8.5 seconds to drop, and 128 cruise missiles took 66 seconds to fire.

## Take-off

1. Taxi out of the large hangar with the wing in. The tips clear the door by 4.5 ft (1.4 m) a side, so keep to the centre line.
2. Line up, set full throttle and let the speed build. The flaps set themselves.
3. Raise the nose gently. Measured at 521 t: 175 kt just after lift-off, at 100 ft.
4. Raise the gear once you are climbing.

A take-off with 128 cruise missiles and full fuel (566 t) has been tested.

## Landing

1. Line up far out. The game's autopilot needs a 9 km pattern when the aircraft is heavy.
2. Slide the wing partly out. The autopilot lands with it at 30%.
3. Lower the gear. The flaps set themselves.
4. Hold a steady, shallow descent, with the nose low enough to keep the tail off the runway.
5. Touch down, close the throttle and brake. Slide the wing in before you taxi.

| Measured at touchdown, two landings each | 402 t, bays empty | 521 t, 224 bombs aboard |
|---|---:|---:|
| Ground speed | 168 kt | 178 kt |
| Rate of descent | 380 to 420 ft/min | 480 to 770 ft/min |

These landings did no damage. Heavier ones have not been tested, so drop or fire your weapons, or burn fuel, before you land from a full load.

## Flying on four engines

Tested with 224 bombs aboard, once with one engine lost on each side and once with the two outer left ones lost. At full throttle the Praetor held 10,000 ft (3,000 m) at about 485 kt, and both times it landed without further damage. The autopilot did the flying and the game's AI pilot the landings: nobody has flown it by hand like this.

- **One lost on each side:** it flies straight without rudder.
- **Two lost on one side:** hold rudder away from the dead engines, about 10% at 485 kt and up to 20% below 400 kt.
