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
        static bool Prefix(Turret __instance, Unit ___attachedUnit, List<Unit> ___potentialTargets)
        {
            if (___attachedUnit is not Aircraft { definition: { jsonKey: PraetorSpec.JsonKey } }) return true;
            if (!___attachedUnit.IsServer) return false;
            LaserPods.Of(___attachedUnit)?.FilterCandidates(__instance, ___potentialTargets);
            return true;
        }
    }

    [HarmonyPatch(typeof(Unit), nameof(Unit.RpcSetStationTargets))]
    static class DedicatedTargets
    {
        delegate void SetTargets(WeaponManager manager, ReadOnlySpan<PersistentID> targets);
        static readonly SetTargets SetTargetList = AccessTools.MethodDelegate<SetTargets>(AccessTools.Method(typeof(WeaponManager), nameof(WeaponManager.SetTargetList)));

        static void Prefix(Unit __instance, ReadOnlySpan<PersistentID> targetIDs)
        {
            if (__instance is Aircraft { IsServer: true, IsClient: false, LocalSim: false, definition: { jsonKey: PraetorSpec.JsonKey } } aircraft)
                SetTargetList(aircraft.weaponManager, targetIDs);
        }
    }

    [HarmonyPatch(typeof(Aircraft), nameof(Aircraft.RpcSetTurretVector))]
    static class DedicatedVector
    {
        static void Prefix(Aircraft __instance, byte weaponStationIndex, Vector3Compressed direction)
        {
            if (__instance is { IsServer: true, IsClient: false, LocalSim: false, definition: { jsonKey: PraetorSpec.JsonKey } })
                __instance.weaponStations[weaponStationIndex].SetTurretVector(direction.Decompress());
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
        // The game's damage call stays as it is, as other mods look for it, and this goes first, before one of them can
        // replace it. What the pods may not hurt takes the game's own way past the call for a hit with nothing to damage.
        [HarmonyPriority(Priority.First)]
        static IEnumerable<CodeInstruction> Transpiler(IEnumerable<CodeInstruction> instructions)
        {
            var code = new List<CodeInstruction>(instructions);
            var damage = AccessTools.Method(typeof(IDamageable), nameof(IDamageable.TakeDamage));
            static bool LoadsHit(CodeInstruction instruction) => (instruction.opcode == OpCodes.Ldloc || instruction.opcode == OpCodes.Ldloc_S)
                && instruction.operand is LocalVariableInfo local && local.LocalType == typeof(IDamageable);
            int call = code.FindIndex(instruction => instruction.Calls(damage));
            int nothing = code.FindIndex(LoadsHit) + 1;
            if (call < nothing || code[nothing].opcode != OpCodes.Brfalse && code[nothing].opcode != OpCodes.Brfalse_S)
            {
                PraetorPlugin.Log.LogWarning("Laser.FixedUpdate has no damage call to guard, so the laser pods can hurt whatever their beams meet");
                return code;
            }
            int target = code.FindLastIndex(call, LoadsHit);
            CodeInstruction hit = code[target].Clone();
#if PRAETOR_DEV
            code.InsertRange(call + 1, new[]
            {
                hit.Clone(), new CodeInstruction(OpCodes.Ldarg_0), new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(Damage), nameof(Count))),
            });
#endif
            code.InsertRange(target, new[]
            {
                hit.MoveLabelsFrom(code[target]), new CodeInstruction(OpCodes.Ldarg_0),
                new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(Damage), nameof(Allowed))),
                new CodeInstruction(OpCodes.Brfalse, code[nothing].operand),
            });
            return code;
        }

        static bool Allowed(IDamageable hit, Laser laser)
        {
            LaserPods? pods = LaserPods.Of(laser);
            if (pods != null && !pods.AllowsHit(laser, hit.GetUnit())) return false;
#if PRAETOR_DEV
            before = pods != null ? Health(hit) : 0f;
#endif
            return true;
        }

#if PRAETOR_DEV
        static float before;

        static void Count(IDamageable hit, Laser laser) => LaserPods.Of(laser)?.CountHit(laser, hit.GetUnit(), before, Health(hit));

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
