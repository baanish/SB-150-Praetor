using System.Linq;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>
/// Hangs each telescoping wing on the game's own flex hinge, as the Centurion's is, where the bundle has a fixed joint. The
/// game builds a hinge from a part's first joint once that asks for 20 solver iterations or more and names an anchor. The
/// Centurion then slides the hinge with the wing, stops it 3 degrees below and 10 above the straight wing, and makes its
/// spring and damper ten times these, more as the wing retracts (TelescopeController.NestedSpring).
/// </summary>
static class WingHinge
{
    // The wing outboard of the hinge weighs 20 t with its centre 27 m out, 12 times the Centurion's moment. Half this
    // spring let full-stick reversals at 405 kt throw the falling wing onto its lower stop, at 56% of what breaks stage 2's
    // joint, and an eighth of it at 95%.
    const float SpringNmPerRad = 2.4e8f, DamperNmsPerRad = 2.4e7f;
    /// <summary>The fewest solver iterations the game builds a hinge from. It sets a weaker spring from them, replaced below.</summary>
    const int HingeIterations = 20;
    /// <summary>What the game multiplies a fixed joint's break force and torque by. A hinge gets more, and no torque limit.</summary>
    const float FixedJointStrength = 10f;

    static bool IsHinged(UnitPart part) => part.name is "wing_tele1_L" or "wing_tele1_R";

    /// <summary>Turns the stage's joint to the outer wing into a hinge at a point in the outer wing's frame, before any joint is built.</summary>
    internal static void Place(AeroPart stage, Transform outer, Vector3 at)
    {
        Transform anchor = outer.Find(stage.name + "_hinge");
        anchor.localPosition = at;
        stage.Joints[0].anchor = anchor;
        stage.Joints[0].solverIterations = HingeIterations;
    }

    /// <summary>The hinge breaks at the loads the fixed joint did.</summary>
    [HarmonyPatch(typeof(AeroPart), nameof(AeroPart.CreateJoints))]
    static class Tune
    {
        static void Postfix(AeroPart __instance)
        {
            if (!IsHinged(__instance) || __instance.parentUnit is not Aircraft aircraft || aircraft.definition.jsonKey != PraetorSpec.JsonKey) return;
            PartJoint joint = __instance.Joints[0];
            if (joint.joint is not HingeJoint hinge) return;
            hinge.spring = new JointSpring { spring = SpringNmPerRad, damper = DamperNmsPerRad };
            hinge.breakForce = joint.breakForce * FixedJointStrength;
            hinge.breakTorque = joint.breakTorque * FixedJointStrength;
        }
    }

    /// <summary>The Centurion draws a bend of its own size on any wing with a hinge. WingFlex draws the Praetor's on the same bones.</summary>
    [HarmonyPatch]
    static class OneDrawnBend
    {
        static MethodBase? Attach => AccessTools.Method(AccessTools.TypeByName("Centurion.WingBend"), "Attach");
        static bool Prepare() => Attach != null;
        static MethodBase TargetMethod() => Attach!;
        static bool Prefix(Aircraft aircraft) => aircraft.definition.jsonKey != PraetorSpec.JsonKey;
    }
}
