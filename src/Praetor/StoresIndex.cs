using HarmonyLib;

namespace Praetor;

/// <summary>
/// The game lists each hardpoint's weapons for the cockpit's stores page and never takes the old ones off when weapons
/// spawn again, as they do on a client joining a game. The page would then show an emptied bay as loaded.
/// </summary>
[HarmonyPatch(typeof(WeaponManager), nameof(WeaponManager.RemoveWeapons))]
static class StoresIndex
{
    static void Postfix(WeaponManager __instance, Aircraft ___aircraft)
    {
        if (___aircraft.definition.jsonKey == PraetorSpec.JsonKey) __instance.HardpointsIndexes.Clear();
    }
}
