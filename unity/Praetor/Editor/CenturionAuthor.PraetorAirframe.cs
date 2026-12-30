using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Praetor;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        /// <summary>art/export/airframe.json, written by art/blender/mrb150_export.py in the prefab's frame.</summary>
        [Serializable]
        private sealed class PraetorAirframe
        {
            public PraetorPanel[] parts;
            public float[] engines, bays;
            public float floor;
        }

        [Serializable]
        private sealed class PraetorTrim
        {
            public string slot;
            public int[] triangles;
            /// <summary>These faces are mapped to their own slot's sheet. Without it they carry the skin atlas's UVs.</summary>
            public bool own_uvs;
        }

        [Serializable]
        private sealed class PraetorPanel
        {
            public string name;
            public float[] vertices, normals, uvs, pivot, axis, travel, tip, hull;
            /// <summary>Where the part's weight and lift sit when its hull also covers a fairing. Without it they sit in the middle of the hull.</summary>
            public float[] centre;
            public int[] triangles;
            public PraetorTrim[] trim;

            public Vector3[] Points(float[] values) => Enumerable.Range(0, values.Length / 3).Select(i => Triple(values, i)).ToArray();

            /// <summary>The mechanical faces mapped to the skin atlas are drawn as skin: the stock mechanical sheet is cut out by alpha.</summary>
            private static bool IsSkin(PraetorTrim trim) => trim.slot == "jet_mechanical" && !trim.own_uvs;

            public PraetorTrim[] Trim => (trim ?? new PraetorTrim[0]).Where(t => !IsSkin(t)).ToArray();

            public Mesh MeshFor(Transform target)
            {
                var points = Points(vertices);
                if (uvs == null || uvs.Length != 2 * points.Length)
                    throw new InvalidDataException($"{name}: expected one UV pair per vertex");
                var mesh = new Mesh
                {
                    name = PraetorMeshPrefix + target.name,
                    indexFormat = points.Length > 65535 ? UnityEngine.Rendering.IndexFormat.UInt32 : UnityEngine.Rendering.IndexFormat.UInt16,
                    vertices = points.Select(target.InverseTransformPoint).ToArray(),
                    normals = Points(normals).Select(target.InverseTransformDirection).ToArray(),
                    uv = Enumerable.Range(0, points.Length).Select(i => new Vector2(uvs[2 * i], uvs[2 * i + 1])).ToArray(),
                    triangles = (trim ?? new PraetorTrim[0]).Where(IsSkin).Aggregate(triangles, (all, t) => all.Concat(t.triangles).ToArray()),
                };
                var others = Trim;
                mesh.subMeshCount = others.Length + 1;
                for (var i = 0; i < others.Length; i++) mesh.SetTriangles(others[i].triangles, i + 1);
                mesh.RecalculateTangents();
                return mesh;
            }
        }

        private static Vector3 Triple(float[] values, int i = 0) => new Vector3(values[3 * i], values[3 * i + 1], values[3 * i + 2]);

        private const string LinerPath = PraetorFolder + "/Praetor_liner.mat";

        private static Material PraetorLiner()
        {
            var liner = new Material(Load<Material>(SkinFolder + "/Centurion_gear.mat")) { name = "Praetor_liner" };
            foreach (var map in GearMaps)
            {
                var file = Path.Combine(PraetorBuild.RepositoryRoot, "art/export/textures", map.File.Replace("gear_trim_", "liner_"));
                liner.SetTexture(map.Property, PraetorTexture(file, map.SRgb, map.NormalMap));
            }
            return SaveAsset(liner, LinerPath);
        }

        private static Material TrimMaterial(PraetorTrim trim, string part)
        {
            if (trim.slot == "liner") return Load<Material>(LinerPath);
            var own = SkinFolder + "/" + trim.slot + ".mat";
            var material = Load<Material>(File.Exists(own) ? own : SlotMaterials[trim.slot]);
            if (material.mainTexture != null && !trim.own_uvs)
                throw new InvalidDataException($"{part}: {trim.slot} is textured, so its faces need own_uvs");
            return material;
        }

        private static void PlacePraetorAirframe(GameObject root, PraetorAirframe airframe, List<string> report)
        {
            var liner = PraetorLiner();
            var meshes = new List<Mesh>();
            Transform Node(string name) => FindDeep(root.transform, name) ?? throw new MissingReferenceException("airframe.json: no prefab node " + name);
            const float noseZ = 37.45f, centurionNoseZ = 21f;
            var nose = Node("cockpit");
            void ScaleNose(Transform t)
            {
                t.position = (t.position - Vector3.forward * centurionNoseZ) * PraetorNoseScale + Vector3.forward * noseZ;
                t.localScale *= PraetorNoseScale;
            }
            ScaleNose(nose);
            foreach (var deck in new[] { "flightdeck_int", "WSO" }.Select(Node))
                if (!deck.IsChildOf(nose)) ScaleNose(deck);

            // Wheel and door places by height over the ground and metres aft of the nose.
            foreach (var side in new[] { "L", "R" })
            {
                var sign = side == "L" ? -1 : 1;
                var mount = Node("gearMount_" + side);
                mount.localScale *= PraetorGearScale;
                mount.position += new Vector3(sign * 5.1f, 0.72f + PraetorGroundY, noseZ - 47f) - Node("wheel_" + side + "M_mesh").position;
                var door = Node("geardoor_" + side + "M");
                door.position = new Vector3(sign * 3.174f, 1.694f + PraetorGroundY, noseZ - 47f);
                door.localScale *= PraetorGearScale;
            }
            var front = Node("gearhinge_F");
            front.localScale *= PraetorGearScale / PraetorNoseScale;
            front.position += new Vector3(0, 0.66f + PraetorGroundY, noseZ - 8.7f) - Node("wheel_F_mesh").position;
            FitPraetorGear(Node, meshes, report);
            DropNozzleFairings(root, meshes, report);
            for (int i = 0; i < airframe.engines.Length / 3; i++)
                Node("pylon_" + (i + 1)).position += Triple(airframe.engines, i) - Node("fan_" + (i + 1) + "_mesh").position;
            foreach (var t in root.GetComponentsInChildren<Transform>(true))
                if (t.name.StartsWith("spine_cover") || t.name.Contains("_fairing") || t.name.Contains("_cylinder_") ||
                    t.name.Contains("_rod_") || t.name.Contains("_visible_lower"))
                    t.gameObject.SetActive(false);

            var distant = airframe.parts.Where(p => p.name.EndsWith("_lod1")).ToDictionary(p => p.name.Substring(0, p.name.Length - 5));
            foreach (var panel in airframe.parts.Where(p => !p.name.EndsWith("_lod1")))
            {
                var name = panel.name;
                var part = name == Path.GetFileNameWithoutExtension(PrefabPath) ? root.transform : Node(name);
                var visual = part;
                if (name.StartsWith("bayDoor_"))
                {
                    var mount = part.parent.parent;
                    mount.position = Triple(panel.pivot);
                    mount.rotation = Quaternion.identity;
                    Set(part.parent.GetComponent(GameType("BayDoor")), "hingeAngle", Mathf.Sign(mount.position.x) * PraetorBayDoorDeg);
                }
                else if (panel.axis != null && panel.axis.Length > 0)
                {
                    part.position = Triple(panel.pivot);
                    Node(name + "_hinge").SetPositionAndRotation(part.position, HingeFrame(Triple(panel.axis), Vector3.forward));
                    visual = Node(name + "_visible");
                }
                else if (name.StartsWith("wing_tele"))
                {
                    part.position = Triple(panel.pivot);
                    Node(name + "_extended").position = part.position + Triple(panel.travel);
                }
                var mesh = panel.MeshFor(visual);
                meshes.Add(mesh);
                if (name.StartsWith("navlight_"))
                {
                    visual.GetComponent<MeshFilter>().sharedMesh = mesh;
                    var outward = mesh.normals.Aggregate(Vector3.zero, (a, b) => a + b).normalized;
                    var crown = mesh.vertices.OrderByDescending(v => Vector3.Dot(v, outward)).First();
                    Node(name + "_effects").position = visual.TransformPoint(crown + outward * NavGlowOut);
                    continue;
                }
                WearMesh(visual, mesh, panel);
                var lod = visual.Find(visual.name + "_lod1");
                if (lod != null)
                {
                    var far = distant.TryGetValue(name, out var simple) ? simple : panel;
                    var farMesh = far == panel ? mesh : far.MeshFor(visual);
                    if (farMesh != mesh) meshes.Add(farMesh);
                    WearMesh(lod, farMesh, far, panel);
                }
                if (name.StartsWith("wing_tele3_"))
                    Node("wingtipvortex_" + name.Last()).position = mesh.vertices.Select(visual.TransformPoint)
                        .OrderByDescending(v => Mathf.Abs(v.x)).First();
                if (name.StartsWith("bayDoor_") || part.GetComponent<MeshCollider>() == null) continue;

                var outline = panel.hull != null && panel.hull.Length > 0 ? panel.Points(panel.hull) : mesh.vertices.Select(visual.TransformPoint);
                var hull = ConvexHull(PraetorMeshPrefix + visual.name + "_hull", outline.Select(part.InverseTransformPoint).ToArray());
                meshes.Add(hull);
                var colliders = part.GetComponents<MeshCollider>();
                colliders[0].sharedMesh = hull;
                foreach (var extra in colliders.Skip(1)) Object.DestroyImmediate(extra);
                var centre = panel.centre != null && panel.centre.Length > 0 ? Triple(panel.centre) : part.TransformPoint(hull.bounds.center);
                part.Find("CoM").position = centre;
                var aero = part.GetComponent(GameType("AeroPart"));
                var lift = (Transform)Prop(new SerializedObject(aero), "liftNormal").objectReferenceValue;
                if (lift && lift != part) lift.position = centre;
                Set(aero, "centerOfLift", Vector3.zero);
            }

            // The Centurion's own nose parts on this aircraft's skin and with its number, and the main gear doors its fairings need.
            var dressed = Path.Combine(PraetorBuild.RepositoryRoot, "art/export/dressed.json");
            foreach (var panel in JsonUtility.FromJson<PraetorAirframe>(File.ReadAllText(dressed)).parts)
            {
                var worn = Node(panel.name);
                var mesh = panel.MeshFor(worn);
                var gap = Vector3.Distance(worn.TransformPoint(mesh.bounds.center), worn.GetComponent<Renderer>().bounds.center);
                report.Add($"dressed: {panel.name}, {mesh.triangles.Length / 3} triangles, {gap:F2} m from the part it replaces");
                // Its trims are the Centurion's own, in the order of the materials already there.
                var renderer = worn.GetComponent<Renderer>();
                var lined = panel.Trim.LastOrDefault()?.slot == "liner";
                var inherited = mesh.subMeshCount - (lined ? 1 : 0);
                if (renderer.sharedMaterials.Length < inherited)
                    throw new InvalidDataException($"dressed.json: {panel.name} has {mesh.subMeshCount} slots, its node fewer");
                var materials = renderer.sharedMaterials.Take(inherited);
                renderer.sharedMaterials = (lined ? materials.Append(liner) : materials).ToArray();
                worn.GetComponent<MeshFilter>().sharedMesh = mesh;
                meshes.Add(mesh);
            }

            var lodGroup = root.GetComponent<LODGroup>();
            var renderers = root.GetComponentsInChildren<Renderer>(true)
                .Where(r => r.gameObject.layer != 3 && !(r is ParticleSystemRenderer)).ToArray();
            var hulls = renderers.Where(r => r.name.EndsWith("_lod1")).ToArray();
            lodGroup.SetLODs(new[] { new LOD(0.05f, renderers.Except(hulls).ToArray()), new LOD(0.001f, hulls) });
            lodGroup.RecalculateBounds();
            AssetDatabase.CreateAsset(meshes[0], PraetorMeshesPath);
            foreach (var mesh in meshes.Skip(1)) AssetDatabase.AddObjectToAsset(mesh, PraetorMeshesPath);
            AssetDatabase.SaveAssets();
            report.Add($"airframe: {airframe.parts.Length} parts, {meshes.Count} meshes, {meshes.Sum(m => m.triangles.Length / 3)} triangles");
        }

        /// <summary>As far as the aft doors swing beside the gear fairings, still clear of the stores' way out.</summary>
        private const float PraetorBayDoorDeg = 70f;
        /// <summary>The body stands higher over its nose wheels than the Centurion's, so the nose strut is this much longer between two heights over the ground.</summary>
        private const float NoseLegLonger = 0.68f, NoseLegFrom = 0.98f, NoseLegTo = 1.24f, NoseLegFoldDeg = 118f;
        /// <summary>How far each main strut closes as it folds, so its wheels stop short of the well's inner wall.</summary>
        private const float MainStrutCloses = 0.64f;

        private static void FitPraetorGear(System.Func<string, Transform> node, List<Mesh> meshes, List<string> report)
        {
            var hinge = node("gearhinge_F");
            var longer = Vector3.up * NoseLegLonger;
            hinge.position += longer;
            foreach (var low in new[] { "bumpstop", "gear_unsprung_F", "gearlight_F", "arm" }.Select(name => node("gear_F").Find(name)))
                low.position -= longer;
            foreach (var leg in new[] { "gear_F_mesh", "gear_F_lod1" }.Select(node))
            {
                var filter = leg.GetComponent<MeshFilter>();
                var mesh = Object.Instantiate(filter.sharedMesh);
                mesh.name = leg.name + "_longer";
                mesh.vertices = mesh.vertices.Select(v =>
                {
                    var at = leg.TransformPoint(v) - longer;
                    at.y += NoseLegLonger * Mathf.SmoothStep(0, 1, Mathf.InverseLerp(NoseLegFrom, NoseLegTo, at.y - PraetorGroundY));
                    return leg.InverseTransformPoint(at);
                }).ToArray();
                mesh.RecalculateBounds();
                filter.sharedMesh = mesh;
                meshes.Add(mesh);
            }
            var gear = new SerializedObject(node("gear_F").GetComponent(GameType("LandingGear")));
            Num(gear, "foldDegrees", Mathf.Sign(Prop(gear, "foldDegrees").floatValue) * NoseLegFoldDeg);
            gear.ApplyModifiedPropertiesWithoutUndo();
            report.Add($"nose gear: hinge {hinge.position}, wheel {node("wheel_F_mesh").position}, folds {NoseLegFoldDeg} deg");

            foreach (var side in new[] { "gear_L", "gear_R" })
            {
                gear = new SerializedObject(node(side).GetComponent(GameType("LandingGear")));
                var parts = Prop(gear, "movingParts");
                var shrink = parts.GetArrayElementAtIndex(parts.arraySize - 1);
                if (((Transform)shrink.FindPropertyRelative("transform").objectReferenceValue).name != side + "_strut_shrink")
                    throw new InvalidDataException(side + ": its last moving part is not the strut's closure");
                // The closure is a small turn about a far pivot, so it grows with the angle.
                shrink.FindPropertyRelative("foldAngles").vector3Value *= MainStrutCloses / (MainShrinkM * PraetorGearScale);
                gear.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        /// <summary>The Centurion's nozzle ends in a fairing over its core that closes under the Centurion's wing. Every loose piece of it stands this far over the nozzle's own origin.</summary>
        private const float NozzleFairingAbove = 0.4f;

        /// <summary>
        /// The Praetor's own pylons close over the core, and the Centurion's fairing would stick out through them. Only the
        /// drawn meshes change: colliders, weights, glow and exhaust stay the Centurion's.
        /// </summary>
        private static void DropNozzleFairings(GameObject root, List<Mesh> meshes, List<string> report)
        {
            var bare = new Dictionary<Mesh, Mesh>();
            var filters = root.GetComponentsInChildren<MeshFilter>(true).Where(f => f.name.StartsWith("nozzle_") && f.sharedMesh != null).ToArray();
            foreach (var filter in filters)
            {
                if (!bare.TryGetValue(filter.sharedMesh, out var mesh))
                {
                    bare[filter.sharedMesh] = mesh = WithoutFairing(filter, report);
                    if (mesh != filter.sharedMesh) meshes.Add(mesh);
                }
                filter.sharedMesh = mesh;
            }
            var changed = filters.Count(f => f.sharedMesh.name.EndsWith("_bare"));
            if (changed != 12) throw new InvalidDataException($"the fairing came off {changed} nozzle meshes, not 12, a near and a far one on each engine");
        }

        private static Mesh WithoutFairing(MeshFilter nozzle, List<string> report)
        {
            var source = nozzle.sharedMesh;
            var points = source.vertices;
            // Pieces are joined by place: the mesh has a vertex for each normal and UV at one point.
            var first = new Dictionary<Vector3Int, int>();
            var piece = points.Select((p, i) =>
            {
                var place = Vector3Int.RoundToInt(p * 10000);
                if (!first.TryGetValue(place, out var same)) first[place] = same = i;
                return same;
            }).ToArray();
            int Piece(int i)
            {
                while (piece[i] != i) i = piece[i] = piece[piece[i]];
                return i;
            }
            for (var s = 0; s < source.subMeshCount; s++)
            {
                var triangles = source.GetTriangles(s);
                for (var i = 0; i < triangles.Length; i++) piece[Piece(triangles[i])] = Piece(triangles[i - i % 3]);
            }
            var lowest = new Dictionary<int, float>();
            for (var i = 0; i < points.Length; i++)
            {
                var height = nozzle.transform.TransformPoint(points[i]).y - nozzle.transform.position.y;
                lowest[Piece(i)] = lowest.TryGetValue(Piece(i), out var low) ? Mathf.Min(low, height) : height;
            }
            var mesh = Object.Instantiate(source);
            // Not PraetorMeshPrefix: the nozzle keeps the Centurion's skin.
            mesh.name = nozzle.name + "_bare";
            int before = 0, after = 0;
            for (var s = 0; s < source.subMeshCount; s++)
            {
                var triangles = source.GetTriangles(s);
                var kept = triangles.Where((_, i) => lowest[Piece(triangles[i - i % 3])] < NozzleFairingAbove).ToArray();
                mesh.SetTriangles(kept, s);
                before += triangles.Length / 3;
                after += kept.Length / 3;
            }
            report.Add($"{nozzle.name}: {before - after} of {before} triangles off with the fairing");
            if (after == before)
            {
                Object.DestroyImmediate(mesh);
                return source;
            }
            mesh.RecalculateBounds();
            return mesh;
        }

        /// <summary>Puts a panel's mesh and trims on a renderer. Slot 0 stays the Centurion's skin until PaintPraetorAirframe.</summary>
        private static void WearMesh(Transform target, Mesh mesh, PraetorPanel panel, PraetorPanel stage = null)
        {
            target.GetComponent<Renderer>().sharedMaterials = panel.Trim.Select(t => TrimMaterial(t, panel.name)).Prepend(Load<Material>(SkinPath)).ToArray();
            if (target.TryGetComponent<SkinnedMeshRenderer>(out var skin)) BindWingStage(skin, mesh, stage ?? panel);
            else target.GetComponent<MeshFilter>().sharedMesh = mesh;
        }

        private static Mesh RenderedMesh(Renderer renderer) => renderer is SkinnedMeshRenderer skin ? skin.sharedMesh :
            renderer is MeshRenderer && renderer.TryGetComponent<MeshFilter>(out var filter) ? filter.sharedMesh : null;

        /// <summary>
        /// The Praetor's own atlas and liveries on its own meshes. The parts it takes from the Centurion keep the Centurion's
        /// skin, whose livery map the plugin picks from the pairs stored here.
        /// </summary>
        private static void PaintPraetorAirframe(GameObject root, Object parameters, List<string> report)
        {
            var skin = Load<Material>(SkinPath);
            var paint = new Material(skin) { name = PraetorMeshPrefix + "skin" };
            foreach (var map in SkinMaps)
                paint.SetTexture(map.Property, PraetorTexture(Path.Combine(PraetorBuild.RepositoryRoot, "art/export/textures", map.File.Replace("centurion_", "mrb150_")), map.SRgb, map.NormalMap));
            var so = new SerializedObject(parameters);
            var entries = Prop(so, "liveries");
            var pairs = new List<Material>();
            for (int i = 0; i < Liveries.Length; i++)
            {
                var key = Liveries[i].Key;
                // tools/paint_roundels.py puts the factions' roundels on these before Unity starts.
                var texture = PraetorTexture(Path.Combine(PraetorBuild.RepositoryRoot, "build/liveries", "mrb150_livery_" + key + ".png"), true, false);
                if (i == 0) paint.SetTexture("_Livery", texture);
                var guid = entries.GetArrayElementAtIndex(i).FindPropertyRelative("assetReference").FindPropertyRelative("m_AssetGUID");
                var centurionLivery = Load<Object>(AssetDatabase.GUIDToAssetPath(guid.stringValue));
                var path = PraetorFolder + "/" + PraetorMeshPrefix + key + ".asset";
                Set(PraetorCopy(centurionLivery, path), "Texture", texture);
                guid.stringValue = AssetDatabase.AssetPathToGUID(path);
                var pair = new Material(paint) { name = PraetorMeshPrefix + "pair_" + key };
                pair.SetTexture("_Basecolor", texture);
                pair.SetTexture("_Livery", (Texture)Prop(new SerializedObject(centurionLivery), "Texture").objectReferenceValue);
                pairs.Add(SaveAsset(pair, PraetorFolder + "/" + pair.name + ".mat"));
            }
            so.ApplyModifiedPropertiesWithoutUndo();
            paint = SaveAsset(paint, PraetorFolder + "/" + paint.name + ".mat");

            var count = 0;
            foreach (var renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                var mesh = RenderedMesh(renderer);
                if (mesh == null || !mesh.name.StartsWith(PraetorMeshPrefix) || mesh.name.StartsWith(PraetorMeshPrefix + "navlight_")) continue;
                if (renderer.sharedMaterial != skin) continue;
                renderer.sharedMaterials = renderer.sharedMaterials.Skip(1).Prepend(paint).ToArray();
                count++;
            }
            var node = new GameObject(PraetorSpec.LiveryPairsNode);
            node.transform.SetParent(root.transform, false);
            var holder = node.AddComponent<MeshRenderer>();
            holder.enabled = false;
            holder.sharedMaterials = pairs.ToArray();
            var build = new Build { Root = root, Skin = paint };
            ListLiveryRenderers(build);
            report.Add($"skin: {count} painted renderers, {build.Report.Count} added to their part's livery");
        }

        /// <summary>A convex mesh through at most 120 of the points: PhysX takes 255 faces, and a hull of 120 points has at most 236.</summary>
        private static Mesh ConvexHull(string name, Vector3[] outline)
        {
            var points = new HashSet<Vector3>();
            for (int i = 0; i < 120; i++)
            {
                var y = 1f - 2f * (i + 0.5f) / 120;
                var radius = Mathf.Sqrt(1f - y * y);
                var direction = new Vector3(radius * Mathf.Cos(i * 2.399963f), y, radius * Mathf.Sin(i * 2.399963f));
                var best = outline[0];
                foreach (var v in outline)
                    if (Vector3.Dot(v - best, direction) > 0) best = v;
                points.Add(best);
            }
            var hull = new Mesh { name = name, vertices = points.ToArray() };
            hull.triangles = Enumerable.Range(2, points.Count - 2).SelectMany(i => new[] { 0, i - 1, i }).ToArray();
            return hull;
        }

        private static void BindWingStage(SkinnedMeshRenderer skin, Mesh mesh, PraetorPanel panel)
        {
            var stage = skin.transform;
            var bones = skin.bones;
            var axis = Triple(panel.travel).normalized;
            var origin = Triple(panel.pivot);
            var length = Vector3.Distance(Triple(panel.tip), origin);
            for (int i = 0; i < bones.Length; i++)
                bones[i].position = origin + axis * (length * i / (bones.Length - 1));
            mesh.boneWeights = mesh.vertices.Select(v =>
            {
                float span = Vector3.Dot(stage.TransformPoint(v) - origin, axis);
                float x = Mathf.Clamp(span / length * (bones.Length - 1), 0, bones.Length - 1.0001f);
                int k = (int)x;
                return new BoneWeight { boneIndex0 = k, boneIndex1 = k + 1, weight0 = 1 - (x - k), weight1 = x - k };
            }).ToArray();
            mesh.bindposes = bones.Select(b => b.worldToLocalMatrix * stage.localToWorldMatrix).ToArray();
            skin.sharedMesh = mesh;
            var bounds = mesh.bounds;
            bounds.Expand(new Vector3(0, 2 * WingBendBoundsM, 0));
            skin.localBounds = bounds;
        }
    }
}
