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
        private const float PraetorDoorHold = 5.5f;
        private const float PraetorHardpointHeight = 2.8f;
        /// <summary>One bay about its hardpoint, which hangs PraetorHardpointHeight over the bay's floor.</summary>
        private static readonly Bounds PraetorBay = new Bounds(new Vector3(0, 2.04f - PraetorHardpointHeight, 0), new Vector3(5.09f, 4.08f, 10.56f));
        private static readonly float PraetorRackTop = PraetorBay.max.y - 0.1001f;
        /// <summary>The bay and the hollow of its closed doors, which curve down to 0.8 m below its floor.</summary>
        private static readonly Bounds PraetorBayToDoors = new Bounds(PraetorBay.center + Vector3.down * 0.5f, PraetorBay.size + Vector3.up);
        /// <summary>How far apart the two Q-4Ds of a pair hang: the upper one's belly sits between the lower one's folded wings.</summary>
        private const float DronePairPitch = 2.15f;
        private const float DronePairRoofGap = 0.22f;

        /// <summary>The Centurion rack each of the Praetor's takes its store from, by weapon.</summary>
        private static readonly (string Slug, int Count)[] PraetorRackSources =
        {
            ("b500", 45), ("b250", 90), ("b250lr", 84), ("tusko", 24), ("auger", 16), ("arad", 16), ("ashm300", 18), ("gbm500lr", 32),
            ("gpon15", 50), ("gpon250", 50), ("piledriver", 6), ("piledriver20kt", 6), ("demolition", 2), ("almc450", 12), ("alnd4", 4),
            ("agm99", 50), ("pab80lr", 196),
        };

        /// <summary>
        /// A launched Piledriver's fins stand 0.23 m wider a side than its body, and cut the front bay's open doors from the
        /// outer columns of a rack at the usual gap.
        /// </summary>
        private static Vector3 PraetorStoreGap(string slug) =>
            new Vector3(slug.StartsWith("piledriver") ? 0.01f : BombStoreGap, BombStoreGap, BombStoreGap);

        private static void SplitBays(GameObject root, PraetorAirframe airframe)
        {
            var so = new SerializedObject(root.GetComponentInChildren(GameType("WeaponManager"), true));
            var sets = Prop(so, "hardpointSets");
            // The Centurion's two bays become four, and its dorsal and laser sets the two pods'. Its wing pod set goes.
            sets.arraySize = 4;
            for (int s = 0; s < PraetorSpec.BayCount; s += 2)
            {
                sets.InsertArrayElementAtIndex(s);
                var points = sets.GetArrayElementAtIndex(s).FindPropertyRelative("hardpoints");
                if (points.arraySize != 1) throw new InvalidDataException($"Set {s} has {points.arraySize} hardpoints, expected the Centurion's one");
                var fore = (Transform)points.GetArrayElementAtIndex(0).FindPropertyRelative("transform").objectReferenceValue;
                var aft = Object.Instantiate(fore.gameObject, fore.parent).transform;
                aft.name = fore.name + "_2";
                fore.name += "_1";
                fore.position = new Vector3(0, airframe.floor + PraetorHardpointHeight, airframe.bays[s]);
                aft.position = new Vector3(0, fore.position.y, airframe.bays[s + 1]);
                var copy = sets.GetArrayElementAtIndex(s + 1).FindPropertyRelative("hardpoints").GetArrayElementAtIndex(0);
                copy.FindPropertyRelative("transform").objectReferenceValue = aft;
                var doors = copy.FindPropertyRelative("bayDoors");
                for (int d = 0; d < doors.arraySize; d++)
                {
                    var mount = ((Component)doors.GetArrayElementAtIndex(d).objectReferenceValue).transform.parent;
                    var aftMount = Object.Instantiate(mount.gameObject, mount.parent).transform;
                    aftMount.name = mount.name + "_aft";
                    aftMount.GetChild(0).GetChild(0).name += "_aft";
                    doors.GetArrayElementAtIndex(d).objectReferenceValue = aftMount.GetChild(0).GetComponent(GameType("BayDoor"));
                }
            }
            for (int i = 0; i < PraetorSpec.BayCount; i++)
            {
                var set = sets.GetArrayElementAtIndex(i);
                set.FindPropertyRelative("name").stringValue = $"Bay {i + 1}";
                set.FindPropertyRelative("precludingHardpointSets").arraySize = 0;
                var point = set.FindPropertyRelative("hardpoints").GetArrayElementAtIndex(0);
                point.FindPropertyRelative("HardpointIndex").intValue = i;
                point.FindPropertyRelative("doorOpenDuration").floatValue = PraetorDoorHold;
            }
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        /// <summary>
        /// One rack per weapon: the largest grid that clears every bay and stays within the payload and balance limits, so
        /// all four bays offer the same list. The low-fuel loadout's own PAB-80LR rack takes the weight of the fuel that
        /// loadout leaves behind instead, and keeps to no balance limit: it is meant for all four bays at once.
        /// </summary>
        private static Dictionary<string, Object> AuthorPraetorRacks(GameObject root, float[] stations, float dryZ, float emptyMass, float fuel, float payload, List<string> report)
        {
            // Any one loaded rack, or all four, moves the dry centre of gravity by at most 1.5 m, not counting the stores in
            // the total mass.
            var arms = stations.Select(z => dryZ - z).ToArray();
            var worstArm = Mathf.Max(arms.Max(a => Mathf.Abs(a)), Mathf.Abs(arms.Sum()));
            var limit = Mathf.Floor(Mathf.Min(payload / PraetorSpec.BayCount, emptyMass * 1.5f / worstArm));
            report.Add($"bays: {payload:F0} kg after full fuel and pods, {limit:F0} kg per bay about dry z {dryZ:F3}");
            var manager = new SerializedObject(root.GetComponentInChildren(GameType("WeaponManager"), true));
            var bays = new Vector3[PraetorSpec.BayCount][][];
            for (int i = 0; i < PraetorSpec.BayCount; i++)
            {
                var set = Prop(manager, "hardpointSets").GetArrayElementAtIndex(i);
                set.FindPropertyRelative("massLimit").floatValue = limit;
                var point = (Transform)set.FindPropertyRelative("hardpoints").GetArrayElementAtIndex(0).FindPropertyRelative("transform").objectReferenceValue;
                bays[i] = TrianglesInBay(root, point);
                report.Add($"Bay {i + 1}: {point.name} at z {point.position.z:F2}, arm {arms[i]:F3} m");
            }
            manager.ApplyModifiedPropertiesWithoutUndo();

            var racks = new Dictionary<string, Object>();
            var lowFuelLimit = (payload + (1 - LowFuel) * fuel) / PraetorSpec.BayCount;
            foreach (var (slug, sourceCount, id, most) in PraetorRackSources.Select(s => (s.Slug, s.Count, s.Slug, limit))
                .Append(("pab80lr", 196, LowFuelRack, lowFuelLimit)))
            {
                var source = Load<Object>($"{ModFolder}/{JsonKey}_{slug}_{sourceCount}.asset");
                var so = new SerializedObject(source);
                var prefab = (GameObject)Prop(so, "prefab").objectReferenceValue;
                var store = prefab.GetComponentsInChildren(GameType("MountedMissile"))[0];
                var mass = Prop(so, "mass").floatValue / Prop(so, "ammo").intValue;
                var gap = PraetorStoreGap(slug);
                var pitch = BombStoreBounds(store.transform, prefab.transform).size + gap;
                var space = PraetorBay.size - Vector3.one * 0.2f + gap;
                var grid = (from c in Enumerable.Range(1, Mathf.FloorToInt(space.x / pitch.x))
                            from l in Enumerable.Range(1, Mathf.FloorToInt(space.y / pitch.y))
                            from t in Enumerable.Range(1, Mathf.FloorToInt(space.z / pitch.z))
                            where c * l * t * mass <= most
                            orderby c * l * t descending, l
                            select new Vector3Int(c, l, t)).Cast<Vector3Int?>().FirstOrDefault(g => FitsEveryBay(Vector3.Scale(pitch, g.Value) - gap))
                    ?? throw new InvalidDataException($"No {slug} rack clears all four bays");
                var rack = AuthorPraetorRack(source, store.gameObject, slug, grid, mass);
                racks.Add(id, rack);
                OfferWeapon(rack.name, Enumerable.Range(0, PraetorSpec.BayCount).ToArray());
                var kg = grid.x * grid.y * grid.z * mass;
                report.Add($"Rack {rack.name}: {grid.x}x{grid.y}x{grid.z}, {grid.x * pitch.x - gap.x:F2} m wide, {kg} kg per bay, all four {kg * PraetorSpec.BayCount} kg and {arms.Sum() * kg / 1000:F2} t*m");
            }
            foreach (var (_, centurionKey, name, _) in DroneMounts)
            {
                var slug = centurionKey.Substring(JsonKey.Length + 1);
                var pair = AuthorDronePair(Load<Object>($"{ModFolder}/{name}_Forward.asset"), $"{PraetorSpec.JsonKey}_{slug}_2");
                var kg = Prop(new SerializedObject(pair), "mass").floatValue;
                if (kg > limit) throw new InvalidDataException($"{pair.name}: {kg} kg is over the bay's {limit} kg");
                racks.Add(slug, pair);
                OfferWeapon(pair.name, Enumerable.Range(0, PraetorSpec.BayCount).ToArray());
                report.Add($"Rack {pair.name}: {kg} kg per bay, all four {kg * PraetorSpec.BayCount} kg and {arms.Sum() * kg / 1000:F2} t*m");
                for (int i = 0; i < PraetorSpec.BayCount; i++)
                {
                    CheckDronesFit($"{ModFolder}/{name}_{(i < PraetorSpec.BayCount / 2 ? "Forward" : "Aft")}.prefab", i + 1, bays[i], report);
                    CheckDronesFit($"{PraetorFolder}/{pair.name}.prefab", i + 1, bays[i], report);
                }
            }
            return racks;

            bool FitsEveryBay(Vector3 extent)
            {
                var bounds = new Bounds(Vector3.up * (PraetorRackTop - extent.y / 2), extent);
                bounds.Expand(0.2f);
                return PraetorBay.Contains(bounds.min) && PraetorBay.Contains(bounds.max) && bays.All(bay => BoxClearOf(bounds, bay));
            }
        }

        /// <summary>
        /// Two of the Centurion's Q-4Ds in one bay, level, one above the other. The lower one leaves first, and the upper
        /// one's rail is longer by the height between them, so both let go at the same place under the bay.
        /// </summary>
        private static Object AuthorDronePair(Object source, string key)
        {
            var so = new SerializedObject(source);
            var drone = (GameObject)Prop(so, "prefab").objectReferenceValue;
            var parts = DroneBounds(drone.GetComponent(GameType("MountedUnit")));
            var whole = parts[0].Box;
            foreach (var part in parts) whole.Encapsulate(part.Box);
            var top = new Vector3(0, PraetorBay.max.y - DronePairRoofGap - whole.max.y, -whole.center.z);
            var root = new GameObject(key);
            try
            {
                foreach (var (name, above) in new[] { ("drone_lower", 0f), ("drone_upper", DronePairPitch) })
                {
                    var slot = Object.Instantiate(drone, root.transform, false);
                    slot.name = name;
                    slot.transform.localPosition = top + Vector3.up * (above - DronePairPitch);
                    var weapon = new SerializedObject(slot.GetComponent(GameType("MountedUnit")));
                    Num(weapon, "railLength", Prop(weapon, "railLength").floatValue + above);
                    // The game fires ascending priority.
                    Num(weapon, "priority", above > 0 ? 1 : 0);
                    weapon.ApplyModifiedPropertiesWithoutUndo();
                }
                var mount = Object.Instantiate(source);
                mount.name = key;
                so = new SerializedObject(mount);
                Prop(so, "jsonKey").stringValue = key;
                Prop(so, "mountName").stringValue += " x2";
                Prop(so, "prefab").objectReferenceValue = SavePrefab(root, PraetorFolder + "/" + key + ".prefab");
                Num(so, "ammo", 2);
                foreach (var field in new[] { "mass", "drag", "RCS" }) Num(so, field, 2 * Prop(so, field).floatValue);
                so.ApplyModifiedPropertiesWithoutUndo();
                return SaveAsset(mount, PraetorFolder + "/" + key + ".asset");
            }
            finally { Object.DestroyImmediate(root); }
        }

        private static List<(string Name, Bounds Box)> DroneBounds(Component mountedUnit)
        {
            var definition = new SerializedObject(Prop(new SerializedObject(mountedUnit), "definition").objectReferenceValue);
            // One of the game's stand-in meshes, never drawn on a carried drone, has a space after its _LOD1.
            return DroneCopyBounds((GameObject)Prop(definition, "unitPrefab").objectReferenceValue, Prop(definition, "spawnOffset").vector3Value.y)
                .Where(part => !part.Name.TrimEnd().EndsWith("_LOD1")).ToList();
        }

        /// <summary>Checks every part of each Q-4D on a mount against the bay, its closed doors and the mount's other Q-4D.</summary>
        private static void CheckDronesFit(string path, int bay, Vector3[][] triangles, List<string> report)
        {
            var mount = Load<GameObject>(path);
            var drones = mount.GetComponentsInChildren(GameType("MountedUnit")).Select(unit => DroneBounds(unit)
                .Select(part => (part.Name, Box: new Bounds(part.Box.center + unit.transform.position, part.Box.size))).ToArray()).ToArray();
            // The first of a ladder of gaps the box clears grown by; a negative one is how far it reaches in.
            float Clearance(Bounds part, System.Func<Bounds, bool> clears) =>
                new[] { 0.5f, 0.4f, 0.3f, 0.2f, 0.1f, 0.05f, 0f, -0.02f, -0.05f, -0.1f, -0.2f }.Cast<float?>().FirstOrDefault(gap =>
                {
                    var box = part;
                    box.Expand(2 * gap.Value);
                    return clears(box);
                }) ?? -1f;
            var gaps = new List<(string Part, string Obstacle, float Clearance)>();
            foreach (var drone in drones)
            {
                var others = drones.Where(other => other != drone).SelectMany(other => other.Select(part => part.Box)).ToArray();
                foreach (var (name, box) in drone)
                {
                    gaps.Add((name, "the bay's limits", Clearance(box, b => PraetorBayToDoors.Contains(b.min) && PraetorBayToDoors.Contains(b.max))));
                    gaps.Add((name, "the aircraft or a door", Clearance(box, b => BoxClearOf(b, triangles))));
                    gaps.Add((name, "the other drone", Clearance(box, b => !others.Any(b.Intersects))));
                }
            }
            var (closest, obstacle, clearance) = gaps.OrderBy(gap => gap.Clearance).First();
            if (clearance < 0) throw new InvalidDataException($"{mount.name} in bay {bay}: {closest} reaches up to {-clearance:F2} m into {obstacle}");
            report.Add($"Drones of {mount.name} in bay {bay}: {closest} is at least {clearance:F2} m clear of {obstacle}");
        }

        private static Vector3[][] TrianglesInBay(GameObject aircraft, Transform bay)
        {
            var triangles = new List<Vector3[]>();
            foreach (var filter in aircraft.GetComponentsInChildren<MeshFilter>())
            {
                if (filter.name.EndsWith("_lod1") || filter.sharedMesh == null) continue;
                var vertices = filter.sharedMesh.vertices.Select(v => bay.InverseTransformPoint(filter.transform.TransformPoint(v))).ToArray();
                var indices = filter.sharedMesh.triangles;
                for (var i = 0; i < indices.Length; i += 3)
                {
                    var triangle = new[] { vertices[indices[i]], vertices[indices[i + 1]], vertices[indices[i + 2]] };
                    var box = new Bounds(triangle[0], Vector3.zero);
                    box.Encapsulate(triangle[1]);
                    box.Encapsulate(triangle[2]);
                    if (box.Intersects(PraetorBayToDoors)) triangles.Add(triangle);
                }
            }
            return triangles.ToArray();
        }

        private static Object AuthorPraetorRack(Object source, GameObject store, string slug, Vector3Int grid, float mass)
        {
            var count = grid.x * grid.y * grid.z;
            var key = $"{PraetorSpec.JsonKey}_{slug}_{count}";
            var root = new GameObject(key);
            try
            {
                var template = Object.Instantiate(store, root.transform, false);
                // Racked stores hang inside the fuselage's own collision shapes, which would push them apart hard if a joint broke.
                foreach (var shape in template.GetComponentsInChildren<Collider>(true)) Object.DestroyImmediate(shape);
                var bounds = BombStoreBounds(template.transform, root.transform);
                var offset = bounds.center - template.transform.localPosition;
                var pitch = bounds.size + PraetorStoreGap(slug);
                for (var layer = 0; layer < grid.y; layer++)
                    for (var row = 0; row < grid.z; row++)
                        for (var column = 0; column < grid.x; column++)
                        {
                            var slot = Object.Instantiate(template, root.transform, false);
                            slot.name = $"bomb_{layer}_{row}_{column}";
                            slot.transform.localPosition = new Vector3((column - (grid.x - 1) * 0.5f) * pitch.x,
                                PraetorRackTop - bounds.size.y * 0.5f - (grid.y - 1 - layer) * pitch.y,
                                (row - (grid.z - 1) * 0.5f) * pitch.z) - offset;
                            var weapon = new SerializedObject(slot.GetComponent(GameType("MountedMissile")));
                            // The rail carries even a top-layer store below the closed doors before it ignites.
                            var rail = Mathf.Max(Prop(weapon, "railLength").floatValue, PraetorRackTop - PraetorBay.min.y + 0.1f);
                            Num(weapon, "railLength", rail);
                            if (Prop(weapon, "railDelay").floatValue + rail / Prop(weapon, "railSpeed").floatValue > PraetorDoorHold - 0.5f)
                                throw new InvalidDataException(key + ": rail travel outlasts the bay doors");
                            // The game fires ascending priority: lower layers go before an upper one's rails pass through them.
                            Num(weapon, "priority", layer);
                            weapon.ApplyModifiedPropertiesWithoutUndo();
                        }
                Object.DestroyImmediate(template);
                var mount = Object.Instantiate(source);
                mount.name = key;
                var so = new SerializedObject(mount);
                var info = new SerializedObject(Prop(so, "info").objectReferenceValue);
                Prop(so, "jsonKey").stringValue = key;
                Prop(so, "mountName").stringValue = Prop(info, "weaponName").stringValue + " x" + count;
                Prop(so, "prefab").objectReferenceValue = SavePrefab(root, PraetorFolder + "/" + key + ".prefab");
                Num(so, "ammo", count);
                Num(so, "mass", mass * count);
                foreach (var field in new[] { "emptyMass", "drag", "emptyDrag", "RCS", "emptyRCS" }) Num(so, field, 0f);
                so.ApplyModifiedPropertiesWithoutUndo();
                return SaveAsset(mount, PraetorFolder + "/" + key + ".asset");
            }
            finally { Object.DestroyImmediate(root); }
        }
    }
}
