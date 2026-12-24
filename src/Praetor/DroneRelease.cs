using System;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>
/// A drone drops away from the Praetor, stays below it and turns aside. The game hands a drone the attitude it had in the bay and
/// locks its controls there for 4 s (MountedUnit.RailLaunch), and the Praetor cruises 3 to 4 degrees nose up, so a drone
/// would fly up its own nose into the belly. Its AI then holds the height above ground it was released at, so over rising
/// ground it would climb straight back through the Praetor.
/// </summary>
[HarmonyPatch]
static class DroneRelease
{
    const float NoseDownDeg = 5f;
    const float ClearanceM = 500f;
    const float ReleaseRangeM = 60f;
    const float TurnAwayDeg = 45f;
    const float TurnAwayRunM = 10000f;

    /// <summary>
    /// Points the drone below the flight path. The game reads the mount's rotation for it right after this call, when the
    /// mount itself is already hidden. At 5 degrees a drone falls 110 m before its controls unlock, so a low release
    /// points it down less.
    /// </summary>
    [HarmonyPostfix, HarmonyPatch(typeof(MountedUnit), "RemoveFromHardpoint")]
    static void AfterRemove(MountedUnit __instance, Unit ___attachedUnit)
    {
        if (___attachedUnit is not Aircraft aircraft || !IsPraetor(aircraft) || aircraft.rb == null) return;
        Vector3 path = aircraft.rb.linearVelocity;
        if (path.sqrMagnitude < 1f) return;
        float down = NoseDownDeg * Mathf.InverseLerp(100f, 300f, aircraft.radarAlt);
        Transform mount = __instance.transform;
        mount.rotation = Quaternion.LookRotation(Quaternion.AngleAxis(down, mount.right) * path, mount.up);
    }

    /// <summary>The next drone in the bay sits as the first one did.</summary>
    [HarmonyPostfix, HarmonyPatch(typeof(MountedUnit), nameof(MountedUnit.Rearm))]
    static void AfterRearm(MountedUnit __instance, Unit ___attachedUnit, Vector3 ___angle)
    {
        if (___attachedUnit is Aircraft aircraft && IsPraetor(aircraft)) __instance.transform.localEulerAngles = ___angle;
    }

    /// <summary>The height a drone's AI starts from: 500 m under the Praetor, or half its height when it is low.</summary>
    [HarmonyPostfix, HarmonyPatch(typeof(AIPilotCombatModes), nameof(AIPilotCombatModes.EnterState))]
    static void AfterEnterState(Aircraft ___aircraft, ref float ___targetHeight)
    {
        Aircraft? carrier = PraetorAbove(___aircraft);
        if (carrier == null) return;
        ___targetHeight = carrier.radarAlt - Math.Min(ClearanceM, carrier.radarAlt / 2f);
    }

    /// <summary>
    /// A drone without a target turns 45 degrees off the Praetor's heading, one of a pair to each side. The game
    /// sends it straight ahead, where it keeps pace under the Praetor, and a mountain then lifts it through.
    /// </summary>
    [HarmonyPostfix, HarmonyPatch(typeof(AIPilotCombatModes), "NoTarget")]
    static void AfterNoTarget(bool enterMode, Aircraft ___aircraft, ref GlobalPosition ___destination)
    {
        if (!enterMode) return;
        Aircraft? carrier = PraetorAbove(___aircraft);
        if (carrier == null) return;
        Vector3 ahead = carrier.transform.forward;
        ahead.y = 0f;
        float side = ___aircraft.persistentID.Id % 2 == 0 ? TurnAwayDeg : -TurnAwayDeg;
        ___destination = ___aircraft.GlobalPosition() + Quaternion.AngleAxis(side, Vector3.up) * ahead.normalized * TurnAwayRunM;
    }

    static Aircraft? PraetorAbove(Aircraft drone)
    {
        if (IsPraetor(drone)) return null;
        Vector3 position = drone.transform.position;
        return UnitRegistry.allAircraft.Find(other => other != null && IsPraetor(other) && other.NetworkHQ == drone.NetworkHQ &&
            other.transform.position.y > position.y && FastMath.InRange(other.transform.position, position, ReleaseRangeM));
    }

    static bool IsPraetor(Aircraft aircraft) => aircraft.definition.jsonKey == PraetorSpec.JsonKey;
}
