using System.Collections.Generic;
using System.IO;
using System.Linq;
using Blueprinter;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        private const string PraetorPodFolder = PraetorFolder + "/LaserPod";
        private static string PraetorPodExport => Path.Combine(PraetorBuild.RepositoryRoot, "art/export_laser_pod");

        /// <summary>
        /// The laser pod's own model, written to art/export_laser_pod by the Centurion's tools/export_blockout.py: laser_pod
        /// with the colliders, laser_turret and laser_barrel on their axes, and the empty laser_beam at the lens. The same
        /// four names ending in _R are a mirrored right pod.
        /// </summary>
        private sealed class PraetorPodModel
        {
            private readonly Blockout export;
            private readonly Dictionary<string, PartMeshes> meshes;
            private readonly Material paint;

            private PraetorPodModel()
            {
                export = Blockout.Load(PraetorPodExport, "laser_pod");
                BlueprinterAssets.EnsureFolder(PraetorPodFolder);
                paint = new Material(Load<Shader>(Stock + "Shader/Shader Graphs_ColorableAttachment_PLACEHOLDER.shader")) { name = PraetorMeshPrefix + "laser_pod" };
                foreach (var map in WingPodMaps)
                {
                    var file = map.File.Replace("wing_pod_", "laser_pod_");
                    if (export.Textures.ContainsKey(file))
                        paint.SetTexture(map.Property, PraetorTexture(Path.Combine(PraetorPodExport, "textures", file), map.SRgb, map.NormalMap));
                }
                paint.SetColor("_Color", Liveries[0].Paint[0]);
                paint.SetFloat("_Gloss", 0f);
                paint = SaveAsset(paint, PraetorPodFolder + "/" + paint.name + ".mat");
                var slots = export.Parts.Values.SelectMany(p => p.Materials).Distinct().ToDictionary(slot => slot, SlotMaterial);
                meshes = ImportBlockout(export, slots, PraetorPodExport, PraetorPodFolder);
            }

            /// <summary>Null without an export; the pod is then the Centurion's jamming pod with the laser under it.</summary>
            public static PraetorPodModel FromExport() => File.Exists(Path.Combine(PraetorPodExport, "blockout.json")) ? new PraetorPodModel() : null;

            private Material SlotMaterial(string slot)
            {
                if (slot == SkinSlot) return paint;
                if (slot == "pod_glass" && export.Parts["laser_pod"].Props.TryGetValue("glass_rgba", out var tint))
                {
                    var rgba = ((IEnumerable<object>)tint).Select(System.Convert.ToSingle).ToArray();
                    var glass = new Material(Load<Material>(SkinFolder + "/Centurion_pod_glass.mat")) { name = PraetorMeshPrefix + "pod_glass" };
                    glass.SetColor("_BaseColor", new Color(rgba[0], rgba[1], rgba[2], rgba[3]));
                    return SaveAsset(glass, PraetorPodFolder + "/" + glass.name + ".mat");
                }
                var own = new[] { slot, slot.Replace("laser_lens", "Centurion_lens"), "Centurion_" + slot }.Select(n => SkinFolder + "/" + n + ".mat").FirstOrDefault(File.Exists);
                if (own != null) return Load<Material>(own);
                return SlotMaterials.TryGetValue(slot, out var stock) ? Load<Material>(stock)
                    : throw new InvalidDataException("art/export_laser_pod: no material for slot " + slot);
            }

            /// <summary>Puts the model on a pod whose turret hangs from <paramref name="yaw"/>.</summary>
            public void Wear(GameObject pod, Transform yaw, string side)
            {
                var suffix = side == "R" && export.Has("laser_pod_R") ? "_R" : "";
                Vector3 At(string name) => pod.transform.TransformPoint(export.Parts[name + suffix].Pivot - export.Parts["laser_pod" + suffix].Pivot);
                var body = pod.transform.Find("pod");
                foreach (var old in body.GetComponents<Collider>()) Object.DestroyImmediate(old);
                foreach (var piece in meshes["laser_pod" + suffix].Colliders)
                {
                    var collider = body.gameObject.AddComponent<MeshCollider>();
                    collider.sharedMesh = piece;
                    collider.convex = true;
                }
                Object.DestroyImmediate(body.GetComponent<MeshRenderer>());
                Object.DestroyImmediate(body.GetComponent<MeshFilter>());

                var barrel = yaw.Find("laser_turret/laser_barrel");
                yaw.position = At("laser_turret");
                barrel.position = At("laser_barrel");
                var laser = barrel.GetComponentInChildren(GameType("Laser"), true);
                var aim = (Transform)Prop(new SerializedObject(laser), "directionTransform").objectReferenceValue;
                laser.transform.position += At("laser_beam") - aim.position;

                var full = new List<Renderer>();
                var distant = new List<Renderer>();
                foreach (var (name, parent) in new[] { ("laser_pod", body), ("laser_turret", yaw.Find("laser_turret")), ("laser_barrel", barrel) })
                {
                    Renderer Draw(string suffixed, Mesh mesh, Material[] materials)
                    {
                        var visual = CramChild(suffixed, parent);
                        visual.gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
                        var renderer = visual.gameObject.AddComponent<MeshRenderer>();
                        renderer.sharedMaterials = materials;
                        return renderer;
                    }
                    var part = meshes[name + suffix];
                    full.Add(Draw(name + "_mesh", part.Render, part.Materials));
                    if (part.Lod1 != null) distant.Add(Draw(name + "_lod1", part.Lod1, part.Lod1Materials));
                }
                if (distant.Count > 0)
                {
                    var lod = pod.AddComponent<LODGroup>();
                    lod.SetLODs(new[] { new LOD(0.05f, full.ToArray()), new LOD(0.001f, distant.ToArray()) });
                    lod.RecalculateBounds();
                }
                var colors = new SerializedObject(pod.GetComponent(GameType("ColorableMount")));
                var painted = full.Concat(distant).Where(r => r.sharedMaterials.Contains(paint)).ToArray();
                var list = Prop(colors, "colorableRenderers");
                list.arraySize = painted.Length;
                for (var i = 0; i < painted.Length; i++) list.GetArrayElementAtIndex(i).objectReferenceValue = painted[i];
                colors.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        private static Texture2D PraetorTexture(string source, bool sRgb, bool normalMap, CockpitSampling sampling = null)
        {
            BlueprinterAssets.EnsureFolder(PraetorFolder + "/Textures");
            var path = PraetorFolder + "/Textures/" + Path.GetFileName(source);
            var bytes = File.ReadAllBytes(source);
            if (!File.Exists(path) || !File.ReadAllBytes(path).SequenceEqual(bytes))
            {
                File.WriteAllBytes(path, bytes);
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            }
            return ImportSkinTexture(path, sRgb, normalMap, sampling ?? CockpitSampling.Skin);
        }
    }
}
