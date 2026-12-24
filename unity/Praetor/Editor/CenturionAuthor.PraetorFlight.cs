using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        /// <summary>
        /// How far each part's lift sits nose-up on the body, in degrees, by the start of the part's name. These are whole angles,
        /// so a change to the Centurion's wing never reaches this one. The wing and truss are 2 degrees over those of Centurion
        /// 0.4.4, so the body flies flatter at height, and art/export/airframe.json draws them at that angle. Light and flat out
        /// near sea level the nose sits just under the flight path.
        /// </summary>
        private static readonly (string Part, float Degrees)[] PraetorWingLift =
        {
            ("wing_tele", 0f), ("wing_", 3.31f), ("strut_", 2f), ("aileron_", 1.97f), ("spoiler_", 1.76f),
            ("flap_L1", 1.86f), ("flap_R1", 1.86f), ("flap_L2", 1.61f), ("flap_R2", 1.61f),
        };
        private const float PraetorBodyLiftDeg = -0.2f;
        /// <summary>Follows the body's flatter attitude, so level flight still trims with the elevators near neutral.</summary>
        private const float PraetorTailIncidenceDeg = -1.5f;

        private static (float DryZ, float FullMass) TunePraetorFlight(GameObject root, Object parameters, List<string> report)
        {
            // Heavy, at 521 t, 48 degrees of bank turns too wide for the Centurion's 6 km pattern, and the AI never lines up with the runway.
            Set(parameters, "turningRadius", 9000f);
            var parts = root.GetComponentsInChildren(GameType("AeroPart"), true).ToDictionary(p => p.name);
            foreach (var part in parts.Values)
            {
                // Of the lift frame alone: hinges, wing stages, engines and pods keep their axes. TailPair sets the tail's below.
                var lift = (Transform)Prop(new SerializedObject(part), "liftNormal").objectReferenceValue;
                if (!lift || part.name.StartsWith("vtail_") || part.name.StartsWith("ruddervator_")) continue;
                var wing = PraetorWingLift.FirstOrDefault(w => part.name.StartsWith(w.Part));
                var now = Mathf.Atan2(lift.forward.y, lift.forward.z) * Mathf.Rad2Deg;
                var wanted = wing.Part == null ? PraetorBodyLiftDeg : wing.Degrees;
                lift.rotation = Quaternion.AngleAxis(now - wanted, Vector3.right) * lift.rotation;
                report.Add($"lift {part.name}: {wanted:F2} deg nose-up, {wanted - now:F2} over the Centurion's");
            }
            foreach (var side in new[] { "L", "R" })
            {
                // The extended aileron's force acts at its CoM. The inboard pivot put a 3.4 m lever on a joint
                // rated for 1.2 m, exceeding its torque limit at full throw near 213 m/s EAS in the landing turn.
                var aileron = new SerializedObject(parts["aileron_" + side]);
                var center = (Transform)Prop(aileron, "centerOfMass").objectReferenceValue;
                if (!center) throw new InvalidDataException($"aileron_{side} has no mass marker for its joint");
                Prop(aileron, "joints").GetArrayElementAtIndex(0).FindPropertyRelative("anchor").objectReferenceValue = center;
                aileron.ApplyModifiedPropertiesWithoutUndo();

                // The two horizontal panels total 161 m2, the canted fins 209 m2 (265.5 m2 in pitch).
                // The game applies control input only to the moving share: 80% for rotation, 60% for engine-out yaw.
                var cant = side == "L" ? -45f : 45f;
                TailPair("vtail_" + side, "ruddervator_" + side + "1", 0f, 161f / 2, 0.8f);
                TailPair("vtail_tip_" + side, "ruddervator_" + side + "2", cant, 209f / 2, 0.6f);
            }

            var aircraft = new SerializedObject(root.GetComponent(GameType("Aircraft")));
            var filter = new SerializedObject(Prop(aircraft, "controlsFilter").objectReferenceValue);
            var autopilot = new SerializedObject(root.GetComponentsInChildren(GameType("AutopilotPlane"), true).Single());
            Num(autopilot, "bankLimit", 48f);
            var limit = Prop(filter, "flyByWire.gLimitPositive");
            // Keep the autopilot's pitch loop gain (PID times g limit) as in TuneFlyByWire.
            Prop(autopilot, "forwardFlightController.pitchFlightPID.PID").vector3Value *= limit.floatValue / 2f;
            limit.floatValue = 2f;
            Num(filter, "flyByWire.alphaLimiter", 4f);
            Num(filter, "flyByWire.maxPitchAngularVel", 0.15f);
            Num(filter, "flyByWire.maxRollAngularVel", 0.8f);
            Num(filter, "flyByWire.rollTightness", 1f);
            filter.ApplyModifiedPropertiesWithoutUndo();
            autopilot.ApplyModifiedPropertiesWithoutUndo();
            return ReportPraetorFlight(root, parts.Values, report);

            void TailPair(string panel, string surface, float cant, float area, float movingShare)
            {
                var rotation = Rigged(Quaternion.AngleAxis(cant, Vector3.forward), PraetorTailIncidenceDeg, 0);
                TailPanel(panel, rotation, area * (1f - movingShare));
                TailPanel(surface, rotation, area * movingShare);

                var control = new SerializedObject(parts[surface].GetComponent(GameType("ControlSurface")));
                var hinge = ((GameObject)Prop(control, "visibleMesh").objectReferenceValue).transform;
                var force = DeflectionForce(rotation, hinge.right);
                // Positive pitch sends the tail up, positive yaw sends it left.
                Num(control, "pitchRange", cant == 0 ? 25f * Mathf.Sign(force.y) : 0f);
                Num(control, "yawRange", cant == 0 ? 0f : -25f * Mathf.Sign(force.x));
                control.ApplyModifiedPropertiesWithoutUndo();
            }

            void TailPanel(string name, Quaternion rotation, float area)
            {
                var part = new SerializedObject(parts[name]);
                var lift = (Transform)Prop(part, "liftNormal").objectReferenceValue;
                lift.rotation = rotation;
                Num(part, "wingArea", area);
                // The Centurion's split fin offsets refer to the old shared panel, not these separate surfaces.
                Prop(part, "centerOfLift").vector3Value = Vector3.zero;
                part.ApplyModifiedPropertiesWithoutUndo();
            }
        }

        private static (float DryZ, float FullMass) ReportPraetorFlight(GameObject root, IEnumerable<Component> parts, List<string> report)
        {
            float mass = 0, moment = 0, slope = 0, liftMoment = 0;
            foreach (var part in parts)
            {
                var so = new SerializedObject(part);
                var kg = Prop(so, "mass").floatValue;
                var z = ((Transform)Prop(so, "centerOfMass").objectReferenceValue).position.z;
                mass += kg;
                moment += kg * z;
                var area = Prop(so, "wingArea").floatValue;
                if (area == 0) continue;
                var lift = (Transform)Prop(so, "liftNormal").objectReferenceValue;
                var gradient = Prop(so, "airfoil").intValue == TailAirfoil ? 4f : 4.6f;
                var weight = area * gradient * lift.up.y * lift.up.y;
                slope += weight;
                liftMoment += weight * (z + (lift.rotation * Prop(so, "centerOfLift").vector3Value).z);
            }
            var dryZ = moment / mass;
            foreach (var tank in root.GetComponentsInChildren(GameType("FuelTank"), true))
            {
                var so = new SerializedObject(tank);
                var fuel = Prop(so, "fuelCapacity").floatValue;
                var part = new SerializedObject(Prop(so, "part").objectReferenceValue);
                mass += fuel;
                moment += fuel * ((Transform)Prop(part, "centerOfMass").objectReferenceValue).position.z;
            }
            var engines = root.GetComponentsInChildren(GameType("Turbofan"), true);
            var thrust = engines.Sum(e => Prop(new SerializedObject(e), "staticThrust").floatValue);
            report.Add($"flight: {engines.Length} engines, {thrust / 1000:F0} kN static, full fuel clean {mass / 1000:F1} t, T/W {thrust / (mass * 9.81f):F3}; retracted z forward: dry CG {dryZ:F2}, full fuel CG {moment / mass:F2}, estimated neutral point {liftMoment / slope:F2} m");
            return (dryZ, mass);
        }
    }
}
