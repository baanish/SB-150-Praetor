using System.Collections.Generic;
using System.Linq;
using HarmonyLib;

namespace Praetor;

/// <summary>
/// Missiles of one kind leave the bays in turn, one from each, so a held trigger opens all four and empties them evenly.
/// The game would empty the lowest layer of one bay after another. The Centurion does this for bombs, which also drop
/// several in one step; a missile keeps its own firing interval. The game sorts a station on every peer as the loadout
/// spawns, and each launch is "the station's next store", so the order agrees on all of them.
/// </summary>
[HarmonyPatch(typeof(WeaponStation), nameof(WeaponStation.SortWeapons))]
static class MissileRelease
{
    static readonly AccessTools.FieldRef<Weapon, Hardpoint> HardpointOf = AccessTools.FieldRefAccess<Weapon, Hardpoint>("hardpoint");

    static void Postfix(WeaponStation __instance, Aircraft aircraft)
    {
        if (aircraft.definition.jsonKey != PraetorSpec.JsonKey || __instance.WeaponInfo is not { missile: true, bomb: false, glideBomb: false }) return;
        var bays = __instance.Weapons.GroupBy(store => HardpointOf(store));
        if (__instance.WeaponInfo.name == "ballisticMissile1_info")
            bays = bays.OrderBy(bay => bay.Key.HardpointIndex);
        List<Weapon> inTurn = bays
            .SelectMany(bay => bay.Select((store, place) => (store, place)))
            .OrderBy(entry => entry.place).Select(entry => entry.store).ToList();
        __instance.Weapons.Clear();
        __instance.Weapons.AddRange(inTurn);
    }
}
