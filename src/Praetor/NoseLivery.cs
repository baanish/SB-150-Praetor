using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>
/// The parts taken unchanged from the Centurion, the nose among them, wear the Centurion's skin and need its livery map,
/// while the game gives every part the one map of the chosen livery. The prefab carries a material per livery, with the
/// Praetor's map as its base colour and the Centurion's as its livery; this puts the second on those parts.
/// </summary>
[HarmonyPatch(typeof(LiveryBehaviour), "SetLivery")]
static class NoseLivery
{
    static readonly int Basecolor = Shader.PropertyToID("_Basecolor"), Livery = Shader.PropertyToID("_Livery");

    static void Postfix(Aircraft ___aircraft, LiveryData livery)
    {
        if (___aircraft.definition.jsonKey != PraetorSpec.JsonKey) return;
        Transform node = ___aircraft.transform.Find(PraetorSpec.LiveryPairsNode);
        if (node == null) return;
        Material[] pairs = node.GetComponent<Renderer>().sharedMaterials;
        // A skin from the workshop paints only the Praetor's own atlas, so the shared parts keep the first livery.
        Texture shared = pairs[0].GetTexture(Livery);
        foreach (Material pair in pairs)
            if (pair.GetTexture(Basecolor) == livery.Texture) shared = pair.GetTexture(Livery);
        foreach (UnitPart part in ___aircraft.partLookup)
            foreach (Renderer renderer in part.GetComponentsInChildren<Renderer>(true))
                if (renderer.sharedMaterial != null && renderer.sharedMaterial.name.StartsWith(PraetorSpec.CenturionSkin, System.StringComparison.Ordinal))
                    renderer.material.SetTexture(Livery, shared);
    }
}
