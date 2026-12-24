using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>
/// The body's and wing's collision shapes run into each other, some by metres, and only a joint keeps two joined parts from
/// colliding. When a part was destroyed its shape was pushed out of its neighbours hard enough to break the tail off, so no
/// part of a Praetor collides with another of the same aircraft. The ground, weapons and other aircraft still hit them all.
/// </summary>
[HarmonyPatch(typeof(Aircraft), nameof(Aircraft.SetLocalSim))]
static class PartCollisions
{
    static void Postfix(Aircraft __instance)
    {
        if (__instance.definition.jsonKey != PraetorSpec.JsonKey) return;
        Collider[] shapes = __instance.partLookup.SelectMany(part => part.GetComponents<Collider>()).ToArray();
        for (int i = 0; i < shapes.Length; i++)
            for (int j = i + 1; j < shapes.Length; j++)
                Physics.IgnoreCollision(shapes[i], shapes[j]);
    }
}
