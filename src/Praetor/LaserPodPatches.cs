using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>What the pods need from the game beyond the Centurion's own laser gates, which ask <see cref="LaserPods.Allows"/>.</summary>
static class LaserPodPatches
{
    [HarmonyPatch(typeof(Turret), "ChooseTarget", typeof(bool))]
    static class TargetChoice
    {
        static void Prefix(Turret __instance, Unit ___attachedUnit, List<Unit> ___potentialTargets)
        {
            if (___attachedUnit is Aircraft { definition: { jsonKey: PraetorSpec.JsonKey } })
                LaserPods.Of(___attachedUnit)?.FilterCandidates(__instance, ___potentialTargets);
        }
    }

    [HarmonyPatch(typeof(Laser), nameof(Laser.Fire))]
    static class SplitFire
    {
        // An automatic turret fires every weapon on its station, so a shot meant for the other pod's target is refused.
        static bool Prefix(Laser __instance, Unit target) =>
            target == null || LaserPods.Of(__instance) == null || target == __instance.GetTarget();

        // The station also has to be ready again in the same step for the second pod, so a shot counts as half a step old.
        // It has to count: 0.2 s after a station's last shot the game tells the server that it has stopped firing.
        static void Postfix(Laser __instance, WeaponStation weaponStation, bool __runOriginal)
        {
            if (__runOriginal && LaserPods.Of(__instance) is { Split: true }) weaponStation.LastFiredTime -= Time.fixedDeltaTime / 2f;
        }
    }

    [HarmonyPatch]
    static class OwnPod
    {
        static IEnumerable<MethodBase> TargetMethods() => new MethodBase[]
        {
            AccessTools.Method(typeof(Laser), "FixedUpdate"), AccessTools.Method(typeof(Turret), "FixedUpdate"),
        };

        // The game's cast stays in place, as other mods look for it, and this goes first, before one of them can replace it.
        [HarmonyPriority(Priority.First)]
        static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions, ILGenerator generator, MethodBase original)
        {
            var cast = AccessTools.Method(typeof(Physics), nameof(Physics.Linecast),
                new[] { typeof(Vector3), typeof(Vector3), typeof(RaycastHit).MakeByRefType(), typeof(int) });
            bool found = false;
            foreach (CodeInstruction instruction in instructions)
            {
                if (!instruction.Calls(cast))
                {
                    yield return instruction;
                    continue;
                }
                found = true;
                LocalBuilder[] arguments = Array.ConvertAll(cast.GetParameters(), parameter => generator.DeclareLocal(parameter.ParameterType));
                for (int i = arguments.Length - 1; i >= 0; i--)
                {
                    var store = new CodeInstruction(OpCodes.Stloc, arguments[i]);
                    yield return i == arguments.Length - 1 ? store.MoveLabelsFrom(instruction) : store;
                }
                foreach (LocalBuilder argument in arguments) yield return new CodeInstruction(OpCodes.Ldloc, argument);
                yield return instruction;
                foreach (LocalBuilder argument in arguments) yield return new CodeInstruction(OpCodes.Ldloc, argument);
                yield return new CodeInstruction(OpCodes.Ldarg_0);
                yield return new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(LaserPods), nameof(LaserPods.PastOwnPod)));
            }
            if (!found)
                PraetorPlugin.Log.LogWarning($"{original.DeclaringType!.Name}.{original.Name} has no line of fire check to correct, so the laser pods can be blocked by their own mounts");
        }
    }

    [HarmonyPatch(typeof(Laser), "FixedUpdate")]
    static class Damage
    {
        static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
        {
            var damage = AccessTools.Method(typeof(IDamageable), nameof(IDamageable.TakeDamage));
            int calls = 0;
            foreach (CodeInstruction instruction in instructions)
            {
                if (!instruction.Calls(damage))
                {
                    yield return instruction;
                    continue;
                }
                calls++;
                yield return new CodeInstruction(OpCodes.Ldarg_0).MoveLabelsFrom(instruction);
                yield return new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(Damage), nameof(Apply)));
            }
            if (calls != 1) throw new InvalidOperationException("Laser.FixedUpdate no longer deals its damage in one place");
        }

        static void Apply(IDamageable hit, float pierce, float blast, float amount, float fire, float impact, PersistentID dealer, Laser laser)
        {
            LaserPods? pods = LaserPods.Of(laser);
            if (pods != null && !pods.AllowsHit(laser, hit.GetUnit())) return;
#if PRAETOR_DEV
            float before = pods != null ? Health(hit) : 0f;
#endif
            hit.TakeDamage(pierce, blast, amount, fire, impact, dealer);
#if PRAETOR_DEV
            pods?.CountHit(laser, hit.GetUnit(), before, Health(hit));
#endif
        }

#if PRAETOR_DEV
        static readonly AccessTools.FieldRef<Missile, float> MissileHealth = AccessTools.FieldRefAccess<Missile, float>("hitpoints");

        static float Health(IDamageable hit) => hit switch
        {
            Missile missile => MissileHealth(missile),
            UnitPart part => part.hitPoints,
            _ => 0f,
        };
#endif
    }
}
