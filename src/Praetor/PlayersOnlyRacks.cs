using System;
using HarmonyLib;
using NuclearOption.SavedMission;

namespace Praetor;

/// <summary>
/// Keeps the PAB-80LR racks from the AI. Where a mission allows none of the standard loadouts, the game fills each bay of an
/// AI aircraft at random from the bay's own list; a bay that draws one of these flies empty.
/// </summary>
[HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.SelectAIAircraftWeapons))]
static class PlayersOnlyRacks
{
    static void Postfix(Loadout __result)
    {
        for (int i = 0; i < __result.mounts.Count; i++)
            if (__result.mounts[i].WeaponMount is { } mount && mount.jsonKey.StartsWith(PraetorSpec.PlayersOnlyRackKey, StringComparison.Ordinal))
                __result.mounts[i] = Loadout.Mount.Empty;
    }
}
