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
        /// <summary>The right pod's hardpoint: 35% of the chord behind the leading edge, 2 cm inside the wing's lower skin. The pod's pylons are built to it.</summary>
        private static readonly Vector3 PraetorPodPoint = new Vector3(34.2f, 2.274f, -0.2914f);

        private static void AuthorPraetorLasers(GameObject root, Object parameters, Dictionary<string, Object> racks, List<string> report)
        {
            var manager = new SerializedObject(root.GetComponentsInChildren(GameType("WeaponManager"), true).Single());
            var sets = Prop(manager, "hardpointSets");
            var mounts = new Object[2];
            var info = PraetorLaserInfo();
            var model = PraetorPodModel.FromExport();
            report.Add(model != null ? "laser pods: from art/export_laser_pod" : "laser pods: no export, so the Centurion's pod stands in");
            for (var i = 0; i < 2; i++)
            {
                var side = i == 0 ? "L" : "R";
                var point = FindDeep(root.transform, "hardpoint_pod_" + side);
                var wing = FindDeep(root.transform, "wing_outer_" + side);
                var position = PraetorPodPoint;
                if (i == 0) position.x = -position.x;
                point.SetParent(wing, false);
                point.SetPositionAndRotation(root.transform.TransformPoint(position), root.transform.rotation);
                var index = PraetorSpec.BayCount + i;
                var set = sets.GetArrayElementAtIndex(index);
                set.FindPropertyRelative("name").stringValue = "Laser " + side;
                set.FindPropertyRelative("precludingHardpointSets").arraySize = 0;
                var hp = set.FindPropertyRelative("hardpoints").GetArrayElementAtIndex(0);
                hp.FindPropertyRelative("transform").objectReferenceValue = point;
                hp.FindPropertyRelative("part").objectReferenceValue = wing.GetComponent(GameType("AeroPart"));
                hp.FindPropertyRelative("HardpointIndex").intValue = index;
                mounts[i] = PraetorLaserMount(side, index, info, model);
                report.Add($"Laser {side}: {position:F2} on {wing.name}, set {index}");
            }
            manager.ApplyModifiedPropertiesWithoutUndo();
            var obsolete = root.GetComponentsInChildren<Transform>(true)
                .Where(t => t.name == "hardpoint_laser" || t.name == "hardpoint_dorsal" || t.name == "laser_turret_mesh" || t.name == "cram_eye")
                .Select(t => (Object)t.gameObject).ToList();
            DestroyWithReferences(new Build { Root = root }, obsolete);
            manager.Update();
            sets = Prop(manager, "hardpointSets");
            for (var i = 0; i < sets.arraySize; i++)
            {
                var points = sets.GetArrayElementAtIndex(i).FindPropertyRelative("hardpoints");
                if (points.arraySize != 1) throw new InvalidDataException($"Praetor set {i}: unexpected hardpoint count {points.arraySize}");
                for (var h = 0; h < points.arraySize; h++)
                    if (points.GetArrayElementAtIndex(h).FindPropertyRelative("HardpointIndex").intValue != i)
                        throw new InvalidDataException($"Praetor set {i}: wrong pylon index for hardpoint {h}");
            }
            AuthorPraetorLoadouts(parameters, racks, mounts);
            PraetorLaserIndicators(root, sets.arraySize);
            PraetorLaserPower(root, report);
        }

        private static void PraetorLaserPower(GameObject root, List<string> report)
        {
            var power = new SerializedObject(root.GetComponent(GameType("PowerSupply")));
            var sources = Prop(power, "powerSources");
            var engines = root.GetComponentsInChildren(GameType("Turbofan"), true);
            if (engines.Length != 6) throw new InvalidDataException("Praetor needs six generator sources");
            sources.arraySize = engines.Length;
            for (var i = 0; i < engines.Length; i++)
            {
                var fan = new SerializedObject(engines[i]);
                var nacelle = engines[i].transform.parent;
                var nozzle = nacelle.GetComponentsInChildren(GameType("JetNozzle"), true).Single();
                var enginePart = nacelle.GetComponent(GameType("AeroPart"));
                var nozzlePart = nozzle.transform.parent.GetComponent(GameType("AeroPart"));
                var critical = Prop(fan, "criticalParts");
                if (enginePart == null || nozzlePart == null || Prop(fan, "part").objectReferenceValue != enginePart
                    || Prop(fan, "nozzles").arraySize != 1 || Prop(fan, "nozzles").GetArrayElementAtIndex(0).objectReferenceValue != nozzle
                    || Prop(new SerializedObject(nozzle), "part").objectReferenceValue != nozzlePart || critical.arraySize != 2
                    || critical.GetArrayElementAtIndex(0).FindPropertyRelative("part").objectReferenceValue != enginePart
                    || critical.GetArrayElementAtIndex(1).FindPropertyRelative("part").objectReferenceValue != nozzlePart)
                    throw new InvalidDataException($"Praetor {engines[i].name}: generator references outside its nacelle");
                sources.GetArrayElementAtIndex(i).objectReferenceValue = engines[i].gameObject;
            }
            float Total(string type, string field) => root.GetComponentsInChildren(GameType(type), true)
                .Sum(c => Prop(new SerializedObject(c), field).floatValue);
            var idleRpm = Total("Turbofan", "minRPM");
            var draw = 2 * CramPowerKw + Total("Radar", "powerDraw") + Total("RadarJammer", "powerUsage");
            const float idleKw = 900f;
            if (idleRpm <= 0f || draw > idleKw)
                throw new InvalidDataException($"Praetor generator budget: {idleRpm} RPM at idle, {draw} kW required");
            Num(power, "maxPower", 2 * CramPowerKw);
            Num(power, "chargePerRPM", idleKw / idleRpm);
            power.ApplyModifiedPropertiesWithoutUndo();
            report.Add($"Laser supply: six engines at {idleKw} kW idle, {idleKw * Total("Turbofan", "maxRPM") / idleRpm:F0} kW full; {draw} kW with radars and ECM");
        }

        // WeaponManager groups weapons by WeaponInfo identity, independently of the two loadout mounts.
        private static Object PraetorLaserInfo()
        {
            var info = Object.Instantiate(Load<Object>(ModFolder + "/Centurion_Cram_Info.asset"));
            info.name = "Praetor_Laser_Info";
            var iso = new SerializedObject(info);
            Prop(iso, "weaponName").stringValue = "Laser Pods";
            Prop(iso, "shortName").stringValue = "LASERS";
            Num(iso, "targetRequirements.maxRange", PraetorSpec.LaserRange);
            Num(iso, "effectiveness.antiAir", 1);
            iso.ApplyModifiedPropertiesWithoutUndo();
            return SaveAsset(info, PraetorFolder + "/" + info.name + ".asset");
        }

        private static Object PraetorLaserMount(string side, int index, Object info, PraetorPodModel model)
        {
            var name = "Praetor_Laser_" + side;
            var path = PraetorFolder + "/" + name;
            var key = side == "L" ? PraetorSpec.LeftLaserKey : PraetorSpec.RightLaserKey;
            var pod = Object.Instantiate(Load<GameObject>(WingPodPrefabPath));
            try
            {
                pod.name = name;
                foreach (var jammer in pod.GetComponentsInChildren(GameType("JammingPod"), true))
                    Object.DestroyImmediate(jammer);
                var body = pod.transform.Find("pod");
                foreach (var t in body.Cast<Transform>().Where(t => t.name.StartsWith("transmitter")).ToArray())
                    Object.DestroyImmediate(t.gameObject);
                var yaw = Object.Instantiate(Load<GameObject>(CramPrefabPath).transform.Find("cram_yaw"), body, false);
                yaw.name = "pod_yaw";
                yaw.localPosition = new Vector3(0f, -1.72f, 0f);
                yaw.localRotation = Quaternion.identity;
                var turret = new SerializedObject(yaw.GetComponentInChildren(GameType("Turret"), true));
                Prop(turret, "firingCones").arraySize = 0;
                turret.ApplyModifiedPropertiesWithoutUndo();
                Object.DestroyImmediate(yaw.Find("cram_cone_aft").gameObject);
                var barrel = yaw.Find("laser_turret/laser_barrel");
                barrel.localPosition = Vector3.zero;
                Object.DestroyImmediate(barrel.Find("laser_barrel_mesh").gameObject);
                model?.Wear(pod, yaw, side);
                var laser = new SerializedObject(barrel.GetComponentInChildren(GameType("Laser"), true));
                Prop(laser, "info").objectReferenceValue = info;
                // The Centurion's beam starts 2 m out to clear its own turret, which here is past the wing the pod hangs from.
                Num(laser, "nearClip", 0);
                laser.ApplyModifiedPropertiesWithoutUndo();
                var mount = Object.Instantiate(Load<Object>(ModFolder + "/Centurion_Cram.asset"));
                mount.name = name;
                var so = new SerializedObject(mount);
                Prop(so, "jsonKey").stringValue = key;
                Prop(so, "mountName").stringValue = "Laser Pod " + side;
                Prop(so, "info").objectReferenceValue = info;
                Prop(so, "prefab").objectReferenceValue = SavePrefab(pod, path + ".prefab");
                Num(so, "mass", WingPodMass);
                Num(so, "emptyMass", WingPodMass);
                Num(so, "drag", WingPodDrag);
                Num(so, "emptyDrag", WingPodDrag);
                Num(so, "RCS", WingPodRcs);
                Num(so, "emptyRCS", WingPodRcs);
                so.ApplyModifiedPropertiesWithoutUndo();
                OfferWeapon(key, index);
                return SaveAsset(mount, path + ".asset");
            }
            finally { Object.DestroyImmediate(pod); }
        }

        /// <summary>The rack list's key for the PAB-80LR rack that is too heavy for full fuel.</summary>
        private const string LowFuelRack = "pab80lr_low_fuel";
        /// <summary>The fuel its loadout takes off with, so that the bombs can weigh more than a full tank allows.</summary>
        private const float LowFuel = 0.3f;

        /// <summary>
        /// The standard loadouts, in the Loadout row's order (LoadoutPresets). The first is what a new player starts with. AI
        /// aircraft fly one of those marked for them at random; the rest are marked disabled, which keeps them from every AI
        /// draw. The names are written only here.
        /// </summary>
        private static void AuthorPraetorLoadouts(Object loadouts, Dictionary<string, Object> racks, Object[] lasers)
        {
            var parameters = new SerializedObject(loadouts);
            var presets = Prop(parameters, "StandardLoadouts");
            Object[] Every(string rack) => Enumerable.Repeat(racks[rack], PraetorSpec.BayCount).ToArray();
            var list = new (string Name, bool ForAi, Object[] Bays)[]
            {
                ("Mass Bombs", true, Every("b500")),
                ("Cruise Missiles", true, Every("almc450")),
                // Each kind of drone skips a bay, so two of a kind released one after the other are 23 m apart.
                ("Drones", true, new[] { racks["q4d_a2a"], racks["q4d_a2g"], racks["q4d_a2a"], racks["q4d_a2g"] }),
                ("Bunker Busters", false, Every("auger")),
                ("Demolition", false, Every("demolition")),
                ("Ballistic Missiles", false, Every("piledriver")),
                ("Standoff Strike", false, Every("tusko")),
                ("Anti-Ship", false, Every("ashm300")),
                ("SEAD", false, Every("arad")),
                ("Nuclear Cruise Missiles", false, Every("alnd4")),
                ("Nuclear Bombs", false, Every("gpon250")),
                ("Meme Load", false, Every(LowFuelRack)),
            };
            presets.arraySize = list.Length;
            for (var i = 0; i < list.Length; i++)
            {
                var mounts = list[i].Bays.Concat(lasers).ToArray();
                var preset = presets.GetArrayElementAtIndex(i);
                preset.FindPropertyRelative("disabled").boolValue = !list[i].ForAi;
                preset.FindPropertyRelative("Name").stringValue = list[i].Name;
                preset.FindPropertyRelative("FuelRatio").floatValue = list[i].Bays[0] == racks[LowFuelRack] ? LowFuel : 1f;
                SetMounts(preset.FindPropertyRelative("loadout").FindPropertyRelative("_mounts"), mounts);
                if (i == 0) SetMounts(Prop(parameters, "DefaultPlayerLoadout._mounts"), mounts);
            }
            parameters.ApplyModifiedPropertiesWithoutUndo();
        }

        private static void SetMounts(SerializedProperty list, Object[] mounts)
        {
            list.arraySize = mounts.Length;
            for (var i = 0; i < mounts.Length; i++)
                list.GetArrayElementAtIndex(i).FindPropertyRelative("WeaponMount").objectReferenceValue = mounts[i];
        }

        private static void PraetorLaserIndicators(GameObject root, int setCount)
        {
            var cockpit = root.GetComponentsInChildren(GameType("Cockpit"), true).Single();
            var screen = Object.Instantiate((GameObject)Prop(new SerializedObject(cockpit), "tacScreenUIPrefab").objectReferenceValue);
            try
            {
                screen.name = "Praetor_TacScreen";
                var profile = FindDeep(screen.transform, "frontProfile");
                var so = new SerializedObject(screen.GetComponentsInChildren(GameType("PylonIndicator"), true).Single());
                var rows = Prop(so, "pylonElementSets");
                if (rows.arraySize != 5) throw new InvalidDataException("Expected five Centurion stores rows");
                Component[] Items(int row, string field)
                {
                    var items = rows.GetArrayElementAtIndex(row).FindPropertyRelative(field);
                    return Enumerable.Range(0, items.arraySize).Select(i => (Component)items.GetArrayElementAtIndex(i).objectReferenceValue).ToArray();
                }
                RectTransform[] Markers(int row) => Items(row, "pylonImages").Select(c => (RectTransform)c.transform).Where(t => t.IsChildOf(profile)).ToArray();
                var old = Markers(4).OrderBy(t => t.anchoredPosition.x).ToArray();
                var podPositions = old.Select(t => t.anchoredPosition).ToArray();
                var panel = Items(4, "pylonTexts")[0].transform.parent;
                var stack = (RectTransform)panel.parent;
                stack.sizeDelta = new Vector2(stack.sizeDelta.x, stack.sizeDelta.y * (stack.childCount - 1) / stack.childCount);
                rows.arraySize = 4;
                so.ApplyModifiedPropertiesWithoutUndo();
                DestroyWithReferences(new Build { Root = screen }, old.Select(t => (Object)t.gameObject).Append(panel.gameObject).ToList());
                so.Update();
                rows = Prop(so, "pylonElementSets");
                while (rows.arraySize < setCount) AddStoresRow(rows, rows.arraySize);
                var front = Markers(0).Single().anchoredPosition;
                var rear = Markers(3).Single().anchoredPosition;
                for (var i = 0; i < setCount; i++)
                {
                    var marker = Markers(i).Single();
                    marker.anchoredPosition = i < PraetorSpec.BayCount ? Vector2.Lerp(front, rear, i / 3f) : podPositions[i - PraetorSpec.BayCount];
                    SetText(marker.GetComponentsInChildren<Component>(true).Single(c => c.GetType().Name == "TextMeshProUGUI"), (i + 1) + "\n");
                    var label = Items(i, "pylonTexts").Single(t => Prop(new SerializedObject(t), "m_text").stringValue.StartsWith((i + 1) + " "));
                    var name = i < PraetorSpec.BayCount ? $"BAY {i + 1}" : i == PraetorSpec.BayCount ? "LASER L" : "LASER R";
                    SetText(label, $"{i + 1} {name}");
                }
                so.ApplyModifiedPropertiesWithoutUndo();
                if (rows.arraySize != setCount) throw new InvalidDataException($"Praetor: {rows.arraySize} stores rows for {setCount} sets");
                for (var i = 0; i < rows.arraySize; i++)
                    if (Items(i, "pylonImages").Concat(Items(i, "pylonTexts")).Any(c => c == null))
                        throw new InvalidDataException($"Praetor: broken pylon reference on row {i}");
                Set(cockpit, "tacScreenUIPrefab", SavePrefab(screen, PraetorFolder + "/" + screen.name + ".prefab"));
            }
            finally { Object.DestroyImmediate(screen); }
        }
    }
}
