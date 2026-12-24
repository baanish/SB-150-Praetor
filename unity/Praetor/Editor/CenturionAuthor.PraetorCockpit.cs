using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        /// <summary>
        /// The Centurion's flight deck with its lettering for six engines and four bays, painted by tools/letter_cockpit.py.
        /// Every other map of the lettering sheet stays the Centurion's.
        /// </summary>
        private static void LetterPraetorCockpit(GameObject root, List<string> report)
        {
            var lettering = Load<Material>(SkinFolder + "/Centurion_cockpit_ink.mat");
            var texture = PraetorTexture(Path.Combine(PraetorBuild.RepositoryRoot, "build/cockpit/praetor_cockpit_ink_b.png"), true, false, CockpitSampling.Lettering);
            var praetor = new Material(lettering) { name = PraetorMeshPrefix + "cockpit_ink" };
            praetor.SetTexture("_BaseMap", texture);
            praetor.SetTexture("_MainTex", texture);
            praetor = SaveAsset(praetor, PraetorFolder + "/" + praetor.name + ".mat");
            var renderers = root.GetComponentsInChildren<Renderer>(true).Where(r => r.sharedMaterials.Contains(lettering)).ToArray();
            if (renderers.Length == 0) throw new InvalidDataException("Nothing in the cockpit wears " + lettering.name);
            foreach (var renderer in renderers)
                renderer.sharedMaterials = renderer.sharedMaterials.Select(m => m == lettering ? praetor : m).ToArray();
            report.Add($"cockpit lettering on {string.Join(", ", renderers.Select(r => r.name))}: {texture.width} x {texture.height} {texture.format}");
        }
    }
}
