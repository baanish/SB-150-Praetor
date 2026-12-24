using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Blueprinter;
using Praetor;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    /// <summary>
    /// Authors the Praetor from the finished Centurion prefab: the same cockpit, gear, systems and part tree, under its own
    /// airframe with four more engines, a third wing stage, two more bays and two laser pods.
    /// </summary>
    public static partial class CenturionAuthor
    {
        private const string PraetorFolder = BlueprinterSettings.ModRootFolder + "/" + PraetorSpec.ModName;
        private const string PraetorPrefabPath = PraetorFolder + "/Praetor.prefab";
        private const string PraetorDefinitionPath = PraetorFolder + "/Praetor.asset";
        private const string PraetorParametersPath = PraetorFolder + "/Praetor_Parameters.asset";
        private const string PraetorMeshesPath = PraetorFolder + "/Praetor_meshes.asset";
        private const string PraetorMeshPrefix = "Praetor_";
        private const float PraetorGearScale = 1.2f;
        private const float PraetorNoseScale = 8f / 5.5f;
        private const float PraetorGroundY = -6.05f;
        private const float PraetorHeatScale = 5f / 4f; // over the Centurion's, which is 4 per engine at full thrust

        public static void AuthorPraetor()
        {
            BlueprinterAssets.EnsureFolder(PraetorFolder);
            // Only what is imported from the exports outlives a build, while its source is still there.
            var sources = new[] { "art/export/textures", "art/export_laser_pod/textures", "art/export_laser_pod" }.Select(f => Path.Combine(PraetorBuild.RepositoryRoot, f)).ToArray();
            foreach (var path in Directory.GetFiles(PraetorFolder, "*", SearchOption.AllDirectories).Where(p => !p.EndsWith(".meta", StringComparison.Ordinal)
                         && !sources.Any(folder => File.Exists(Path.Combine(folder, Path.GetFileName(p))))))
                AssetDatabase.DeleteAsset(path.Replace('\\', '/'));

            var airframe = JsonUtility.FromJson<PraetorAirframe>(File.ReadAllText(Path.Combine(PraetorBuild.RepositoryRoot, "art/export/airframe.json")));
            var centurionDefinition = Load<Object>(DefinitionPath);
            var maxWeight = Prop(new SerializedObject(centurionDefinition), "aircraftInfo.maxWeight").floatValue * PraetorSpec.AreaScale;
            var parameters = PraetorCopy(Load<Object>(ParametersPath), PraetorParametersPath);
            var definition = PraetorCopy(centurionDefinition, PraetorDefinitionPath);

            var root = Object.Instantiate(Load<GameObject>(PrefabPath), Vector3.zero, Quaternion.identity);
            var report = new List<string>();
            GameObject prefab;
            float mass;
            PraetorOutline outline;
            try
            {
                root.name = Path.GetFileNameWithoutExtension(PraetorPrefabPath);
                Set(root.GetComponent(GameType("Aircraft")), "definition", definition);
                AddOutboardEngines(root);
                BindPraetorEngines(root);
                DropWingRootTrips(root);
                AddThirdStages(root, report);
                SplitBays(root, airframe);
                PlacePraetorAirframe(root, airframe, report);
                PaintPraetorAirframe(root, parameters, report);
                LetterPraetorCockpit(root, report);
                AuthorPraetorQuadrant(root, report);
                mass = ScaleSystems(root, report);
                root.GetComponent<Rigidbody>().mass = mass;
                var (dryZ, fullMass) = TunePraetorFlight(root, parameters, report);
                var racks = AuthorPraetorRacks(root, airframe.bays, dryZ, mass, fullMass - mass, maxWeight - fullMass - 2 * WingPodMass, report);
                AuthorPraetorLasers(root, parameters, racks, report);
                BracePraetorContacts(root, report);
                outline = DrawPraetorOutline(root, report);
                DrawPraetorStoresPage(root, outline);
                DrawPraetorEnginePage(root);
                DrawPraetorWingDisplay(root, outline);
                prefab = SavePrefab(root, PraetorPrefabPath);
            }
            finally
            {
                Object.DestroyImmediate(root);
            }

            var bounds = PraetorBounds(prefab);
            var name = new SerializedObject(parameters);
            Prop(name, "aircraftName").stringValue = PraetorSpec.JsonKey;
            name.ApplyModifiedPropertiesWithoutUndo();
            var so = new SerializedObject(definition);
            Prop(so, "jsonKey").stringValue = PraetorSpec.JsonKey;
            Prop(so, "unitName").stringValue = PraetorSpec.Name;
            Prop(so, "code").stringValue = PraetorSpec.Code;
            Prop(so, "WorkshopTag").stringValue = PraetorSpec.Name;
            Prop(so, "description").stringValue = "Six-engine strategic bomber with four internal bays, telescoping wings and two laser defence pods.";
            Num(so, "radarSize", Prop(so, "radarSize").floatValue * PraetorSpec.AreaScale);
            Num(so, "roleIdentity.antiAir", 0.1f);
            Num(so, "length", bounds.size.z);
            Num(so, "width", bounds.size.x);
            Num(so, "height", bounds.size.y);
            Num(so, "mass", mass);
            Num(so, "value", 900f);
            Prop(so, "aircraftParameters").objectReferenceValue = parameters;
            Prop(so, "unitPrefab").objectReferenceValue = prefab;
            Prop(so, "spawnOffset").vector3Value = new Vector3(0, -PraetorGroundY, 0);
            Prop(so, "restRotation").vector3Value = Vector3.zero;
            Num(so, "aircraftInfo.emptyWeight", mass);
            Num(so, "aircraftInfo.maxWeight", maxWeight);
            so.ApplyModifiedPropertiesWithoutUndo();
            AuthorPraetorOps();
            AssetDatabase.SaveAssets();
            CopyReferencedPrefabs(report);
            DrawPraetorHud(outline, report);
            AuthorPraetorBoot(report);
            AssetDatabase.SaveAssets();
            report.Add($"definition: centre {bounds.center}, nose z {bounds.max.z:F2}, tail z {bounds.min.z:F2}; {bounds.size.z:F2} m long, {bounds.size.x:F2} m span retracted, {bounds.size.y:F2} m tall, empty {mass / 1000:F1} t");
            foreach (var line in report)
                Debug.Log("[Praetor] " + line);
        }

        private static Object PraetorCopy(Object source, string path)
        {
            var copy = Object.Instantiate(source);
            copy.name = Path.GetFileNameWithoutExtension(path);
            return SaveAsset(copy, path);
        }

        private static Bounds PraetorBounds(GameObject prefab)
        {
            var b = new Bounds();
            var first = true;
            foreach (var r in prefab.GetComponentsInChildren<Renderer>(true).Where(r => !r.name.EndsWith("_lod1") && r.gameObject.activeSelf))
            {
                var mesh = RenderedMesh(r);
                if (mesh == null || !mesh.isReadable) continue;
                foreach (var v in mesh.vertices)
                {
                    var w = r.transform.TransformPoint(v);
                    if (first) b = new Bounds(w, Vector3.zero);
                    else b.Encapsulate(w);
                    first = false;
                }
            }
            return b;
        }

        private static void AddOutboardEngines(GameObject root)
        {
            for (var i = 3; i <= 6; i++)
            {
                var donor = i % 2 == 1 ? 1 : 2;
                var source = FindDeep(root.transform, "pylon_" + donor);
                var copy = Object.Instantiate(source.gameObject, source.parent);
                foreach (var t in copy.GetComponentsInChildren<Transform>(true))
                {
                    var name = t.name.Replace("(Clone)", "");
                    foreach (var prefix in new[] { "pylon_", "nacelle_", "engine", "nozzle_", "nozzle", "fan_", "heat_haze_" })
                        name = name.Replace(prefix + donor, prefix + i);
                    t.name = name;
                }
            }
        }

        /// <summary>The number the player knows an engine by: 1 to 6 from the left wing's outer engine to the right's. The objects engine1 and engine2 are the Centurion's inner pair.</summary>
        private static int PraetorEngineNumber(int engine) => engine % 2 == 1 ? (7 - engine) / 2 : 3 + engine / 2;

        private static void BindPraetorEngines(GameObject root)
        {
            var cockpit = new SerializedObject(root.GetComponentInChildren(GameType("Cockpit"), true));
            var aircraft = new SerializedObject(root.GetComponent(GameType("Aircraft")));
            var sources = Prop(cockpit, "engineSources");
            var nozzles = Prop(aircraft, "nozzles");
            var engines = root.GetComponentsInChildren(GameType("Turbofan"), true).OrderBy(e => e.name).ToArray();
            sources.arraySize = nozzles.arraySize = engines.Length;
            for (int i = 0; i < engines.Length; i++)
            {
                sources.GetArrayElementAtIndex(i).objectReferenceValue = engines[i].gameObject;
                nozzles.GetArrayElementAtIndex(i).objectReferenceValue =
                    Prop(new SerializedObject(engines[i]), "nozzles").GetArrayElementAtIndex(0).objectReferenceValue;
                // The game has a voice line for each of four engines and one that names none.
                var number = PraetorEngineNumber(int.Parse(engines[i].name.Substring("engine".Length)));
                var fire = new SerializedObject(engines[i]);
                Prop(fire, "failureMessage").stringValue = PraetorFireMessage(number);
                Prop(fire, "failureMessageAudio").objectReferenceValue = Load<AudioClip>(Stock + "AudioClip/engine" + (number <= 4 ? number.ToString() : "") + "Fire_PLACEHOLDER.ogg");
                fire.ApplyModifiedPropertiesWithoutUndo();
            }
            cockpit.ApplyModifiedPropertiesWithoutUndo();
            aircraft.ApplyModifiedPropertiesWithoutUndo();
        }

        /// <summary>
        /// On the Centurion a destroyed engine or landing gear pod takes its wing. The Praetor's wing falls only when the wing
        /// itself is destroyed, so this drops the joints that carry the others' loss to the wing root.
        /// </summary>
        private static void DropWingRootTrips(GameObject root)
        {
            foreach (var wingRoot in WingRootTrips)
            {
                var so = new SerializedObject(FindDeep(root.transform, wingRoot.Key).GetComponent(GameType("AeroPart")));
                var joints = Prop(so, "joints");
                foreach (var part in wingRoot.Value)
                    joints.DeleteArrayElementAtIndex(Enumerable.Range(0, joints.arraySize)
                        .Single(i => joints.GetArrayElementAtIndex(i).FindPropertyRelative("tensor").objectReferenceValue?.name == part));
                so.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        private static void AddThirdStages(GameObject root, List<string> report)
        {
            var aeroType = GameType("AeroPart");
            foreach (var side in new[] { "L", "R" })
            {
                var stage2 = FindDeep(root.transform, "wing_tele2_" + side);
                var stage1 = FindDeep(root.transform, "wing_tele1_" + side);
                var outer = FindDeep(root.transform, "wing_outer_" + side);
                var copy = Object.Instantiate(stage2.gameObject, stage2, true).transform;
                copy.name = "wing_tele3_" + side;
                foreach (var t in copy.GetComponentsInChildren<Transform>(true))
                    t.name = t.name.Replace("(Clone)", "").Replace("wing_tele2_", "wing_tele3_");
                foreach (var tip in new[] { "wingtipvortex_" + side, "navlight_" + side })
                {
                    var duplicate = FindDeep(copy, tip);
                    var rider = FindDeep(stage2, tip);
                    rider.SetParent(duplicate.parent, true);
                    Object.DestroyImmediate(duplicate.gameObject);
                }

                var marker = new GameObject(copy.name + "_extended").transform;
                marker.SetParent(stage2, false);
                var so = new SerializedObject(copy.GetComponent(aeroType));
                var joints = so.FindProperty("joints");
                var moved = new List<string>();
                for (var i = 0; i < joints.arraySize; i++)
                {
                    var to = joints.GetArrayElementAtIndex(i).FindPropertyRelative("connectedPart");
                    var from = (to.objectReferenceValue as Component)?.transform;
                    if (from == stage1) to.objectReferenceValue = stage2.GetComponent(aeroType);
                    else if (from == outer) to.objectReferenceValue = stage1.GetComponent(aeroType);
                    moved.Add($"{from?.name} -> {(to.objectReferenceValue as Component)?.name}");
                }
                // A third brace, to the outer wing it also nests in: the telescope makes every joint after the slider a free one
                // without collision, so this only keeps the two apart.
                joints.InsertArrayElementAtIndex(1);
                joints.MoveArrayElement(1, joints.arraySize - 1);
                joints.GetArrayElementAtIndex(joints.arraySize - 1).FindPropertyRelative("connectedPart").objectReferenceValue = outer.GetComponent(aeroType);
                moved.Add("+ " + outer.name);
                so.ApplyModifiedPropertiesWithoutUndo();
                report.Add($"stage 3 {copy.name}: joints {string.Join("; ", moved)}");
            }
        }

        private static float ScaleSystems(GameObject root, List<string> report)
        {
            void Scale(Component c, float factor, params string[] fields)
            {
                var so = new SerializedObject(c);
                foreach (var field in fields) Num(so, field, Prop(so, field).floatValue * factor);
                so.ApplyModifiedPropertiesWithoutUndo();
            }

            float parts = 0;
            foreach (var part in root.GetComponentsInChildren(GameType("AeroPart"), true))
            {
                if (!part.name.StartsWith("pylon_") && !part.name.StartsWith("nacelle_") && !part.name.StartsWith("nozzle_"))
                    Scale(part, PraetorSpec.AreaScale, "mass", "wingArea", "dragArea");
                var so = new SerializedObject(part);
                var joints = so.FindProperty("joints");
                for (int i = 0; i < joints.arraySize; i++)
                {
                    var joint = joints.GetArrayElementAtIndex(i);
                    if (i == 0 && FlexHingeStages.Contains(part.name))
                    {
                        joint.FindPropertyRelative("solverIterations").intValue = 6;
                        joint.FindPropertyRelative("anchor").objectReferenceValue = null;
                    }
                    Num(joint.FindPropertyRelative("breakForce"), joint.FindPropertyRelative("breakForce").floatValue * PraetorSpec.AreaScale);
                    Num(joint.FindPropertyRelative("breakTorque"), joint.FindPropertyRelative("breakTorque").floatValue * PraetorSpec.AreaScale * PraetorGearScale);
                }
                so.ApplyModifiedPropertiesWithoutUndo();
                parts += so.FindProperty("mass").floatValue;
            }
            foreach (var tank in root.GetComponentsInChildren(GameType("FuelTank"), true))
                Scale(tank, PraetorSpec.AreaScale, "fuelCapacity", "fuelMass");
            foreach (var gear in root.GetComponentsInChildren(GameType("LandingGear"), true))
            {
                Scale(gear, PraetorSpec.AreaScale, "springRate", "dampingRate", "contactArea", "mass");
                Scale(gear, PraetorGearScale, "wheelRadius", "suspensionTravel", "maxCompression");
            }
            var engines = root.GetComponentsInChildren(GameType("Turbofan"), true);
            if (engines.Length != 6) throw new InvalidDataException($"Expected six engines, got {engines.Length}");
            foreach (var nozzle in root.GetComponentsInChildren(GameType("JetNozzle"), true))
                Scale(nozzle, PraetorHeatScale, "IRMin", "IRMax");
            report.Add($"systems: {parts / 1000:F1} t of parts, {engines.Length} Centurion engines");
            return parts;
        }

        /// <summary>Joins parts whose colliders overlap at rest or on the wing's way out, so contact never pushes them apart.</summary>
        private static void BracePraetorContacts(GameObject root, List<string> report)
        {
            var aeroType = GameType("AeroPart");
            var linked = new HashSet<(Object, Object)>();
            foreach (var part in root.GetComponentsInChildren(aeroType, true))
            {
                var joints = new SerializedObject(part).FindProperty("joints");
                for (var i = 0; i < joints.arraySize; i++)
                {
                    var other = joints.GetArrayElementAtIndex(i).FindPropertyRelative("connectedPart").objectReferenceValue;
                    linked.Add((part, other));
                    linked.Add((other, part));
                }
            }
            var colliders = root.GetComponentsInChildren<Collider>(true).Where(c => c.enabled && !c.isTrigger)
                .Select(c => (collider: c, part: c.GetComponentInParent(aeroType, true))).ToArray();
            var stages = root.GetComponentsInChildren(aeroType, true).Where(p => p.name.StartsWith("wing_tele"))
                .Select(p => (stage: p.transform, rest: p.transform.localPosition,
                    end: p.transform.parent.Find(p.name + "_extended").localPosition)).ToArray();
            foreach (var extension in CheckedExtensions)
            {
                foreach (var (stage, rest, end) in stages)
                    stage.localPosition = Vector3.Lerp(rest, end, extension);
                Physics.SyncTransforms();
                for (var i = 0; i < colliders.Length; i++)
                    for (var j = i + 1; j < colliders.Length; j++)
                    {
                        var (a, pa) = colliders[i];
                        var (b, pb) = colliders[j];
                        if (pa == pb || linked.Contains((pa, pb)) || !a.bounds.Intersects(b.bounds)) continue;
                        if (!Physics.ComputePenetration(a, a.transform.position, a.transform.rotation, b, b.transform.position,
                                b.transform.rotation, out _, out var depth) || depth <= 0.005f) continue;
                        // The stage must own a sliding contact. TelescopeController frees every brace after its first joint.
                        if (pb.name.StartsWith("wing_tele") || (!pa.name.StartsWith("wing_tele") && pb.transform.IsChildOf(pa.transform)))
                            (pa, pb) = (pb, pa);
                        var owner = new SerializedObject(pa);
                        var joints = Prop(owner, "joints");
                        var index = joints.arraySize;
                        if (index == 0) throw new InvalidDataException($"No primary joint on {pa.name} for contact with {pb.name}");
                        joints.InsertArrayElementAtIndex(index);
                        var brace = joints.GetArrayElementAtIndex(index);
                        brace.FindPropertyRelative("connectedPart").objectReferenceValue = pb;
                        brace.FindPropertyRelative("tensor").objectReferenceValue = joints.GetArrayElementAtIndex(0).FindPropertyRelative("connectedPart").objectReferenceValue;
                        brace.FindPropertyRelative("anchor").objectReferenceValue = Prop(owner, "centerOfMass").objectReferenceValue;
                        brace.FindPropertyRelative("solverIterations").intValue = 6;
                        owner.ApplyModifiedPropertiesWithoutUndo();
                        linked.Add((pa, pb));
                        linked.Add((pb, pa));
                        report.Add($"contact brace {pa.name} to {pb.name}: {depth:F3} m at extension {extension:F2}");
                    }
            }
            foreach (var (stage, rest, _) in stages) stage.localPosition = rest;
            Physics.SyncTransforms();
        }

        private static void AuthorPraetorOps()
        {
            OpReferenceIndex.Refresh();
            var hangar = OpReferenceIndex.Load().HangarUnits.Find(h => h.jsonKey == PraetorSpec.HangarKey)
                ?? throw new InvalidDataException("The game has no hangar unit " + PraetorSpec.HangarKey);
            var op = ScriptableObject.CreateInstance<OpAddAircraftToHangars>();
            op.name = "OpAddAircraftToHangars_" + PraetorSpec.ModName;
            op.aircraftJsonKey = PraetorSpec.JsonKey;
            op.hangars.Add(new OpAddAircraftToHangars.HangarTarget { hangarUnitJsonKey = hangar.jsonKey, hangarNames = new List<string>(hangar.hangarNames) });
            SaveAsset(op, PraetorFolder + "/" + op.name + ".asset");
            // The Centurion's plugin holds the front half of the bays to its forward bay's drones and the rest to its aft bay's.
            foreach (var (_, key, _, _) in DroneMounts)
            {
                OfferWeapon(key + "_forward", 0, 1);
                OfferWeapon(key + "_aft", 2, 3);
            }
        }

        private static void OfferWeapon(string key, params int[] sets)
        {
            var op = ScriptableObject.CreateInstance<OpAddWeaponToHardpoint>();
            op.name = "OpAddWeaponToHardpoint_" + key;
            op.weaponJsonKey = key;
            op.aircraft.Add(new OpAddWeaponToHardpoint.AircraftTarget { aircraftJsonKey = PraetorSpec.JsonKey, hardpointIndices = sets.ToList() });
            SaveAsset(op, PraetorFolder + "/" + op.name + ".asset");
        }

        /// <summary>
        /// Gives the Praetor its own copy of each Centurion prefab it points at (the damage diagram, the HUD parts). Each
        /// Centurion build renumbers the objects inside its prefabs, so a reference to one from this bundle would not find it.
        /// </summary>
        private static void CopyReferencedPrefabs(List<string> report)
        {
            var copies = new Dictionary<string, Dictionary<long, Object>>();
            var pending = new Queue<string>(BlueprinterAssets.GetModAssetPaths(PraetorSpec.ModName));
            while (pending.Count > 0)
            {
                var path = pending.Dequeue();
                var prefab = AssetDatabase.LoadMainAssetAtPath(path) as GameObject;
                var changed = false;
                foreach (var owner in ObjectsIn(path))
                {
                    if (owner is GameObject || owner is Transform || owner is Mesh || owner is Texture) continue;
                    var so = new SerializedObject(owner);
                    for (var it = so.GetIterator(); it.Next(true);)
                    {
                        if (it.propertyType != SerializedPropertyType.ObjectReference || it.objectReferenceValue == null) continue;
                        var source = AssetDatabase.GetAssetPath(it.objectReferenceValue);
                        if (!source.StartsWith(ModFolder + "/", StringComparison.Ordinal) || !source.EndsWith(".prefab", StringComparison.Ordinal)) continue;
                        if (source == PrefabPath) throw new InvalidDataException($"{path}: {owner.name}.{it.propertyPath} points at the Centurion itself");
                        if (!copies.TryGetValue(source, out var copy))
                        {
                            var target = PraetorFolder + "/" + Path.GetFileName(source).Replace("Centurion_", "Praetor_");
                            if (!AssetDatabase.CopyAsset(source, target)) throw new IOException("Could not copy " + source);
                            copies[source] = copy = ObjectsIn(target).ToDictionary(LocalId);
                            pending.Enqueue(target);
                        }
                        it.objectReferenceValue = copy[LocalId(it.objectReferenceValue)];
                    }
                    if (!so.ApplyModifiedPropertiesWithoutUndo()) continue;
                    EditorUtility.SetDirty(owner);
                    changed = true;
                }
                if (changed && prefab != null) PrefabUtility.SavePrefabAsset(prefab);
            }
            report.Add($"prefabs copied from the Centurion: {string.Join(", ", copies.Keys.Select(Path.GetFileNameWithoutExtension))}");
        }

        private static IEnumerable<Object> ObjectsIn(string path)
        {
            if (!(AssetDatabase.LoadMainAssetAtPath(path) is GameObject prefab))
                return AssetDatabase.LoadAllAssetsAtPath(path).Where(o => o != null);
            return prefab.GetComponentsInChildren<Transform>(true).SelectMany(t => t.GetComponents<Component>().Cast<Object>().Append(t.gameObject)).Where(o => o != null);
        }

        private static long LocalId(Object target) => AssetDatabase.TryGetGUIDAndLocalFileIdentifier(target, out _, out long id) ? id
            : throw new InvalidDataException("No file identifier for " + target.name);
    }
}
