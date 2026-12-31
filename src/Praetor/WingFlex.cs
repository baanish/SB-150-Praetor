using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>
/// Draws the extended wing bent by its load, as the Centurion's WingBend does on its own wing. The physics swings the wing
/// as one straight plank on its hinge (WingHinge), so this sets the bones the stages are skinned to on one smooth curve,
/// clamped where the fixed wing ends, every frame. On the ground the drawn tip hangs a little below where the physics holds it. In flight it
/// rises with the load, and of the physics' bend only the difference between the wings is drawn. Only bones move, and all
/// that hangs on the wing except the tip's lights and vortex is inboard of the clamp. In merged physics, as every other
/// player's aircraft runs, the stages lie straight and only the rise is drawn.
/// </summary>
sealed class WingFlex : MonoBehaviour
{
    // The tip's rise at full span: the Centurion's 2.5 m at 1 g and 7.5 m at the load that tears the wing, over 2.2 times
    // the span.
    const float Rise1gM = 5.5f, RiseAtTearM = 16.5f, TearNz = 4f;
    const float MinNz = -2f, MaxNz = 4.5f;
    // The rise follows the load through a spring, slower and better damped than the Centurion's for the longer wing.
    const float SwayHz = 0.45f, SwayDamping = 0.35f, MaxStepS = 1f / 60f;
    // Without lift the wing hangs: how far its own weight lowers the tip at full span, m. The hinge is too stiff to show it.
    const float ParkedSagM = 1.5f;
    // Below this height the bend fades to the parked sag, m.
    const float GroundFadeM = 15f;
    // With less than this outboard of the clamp the wing is drawn straight, m.
    const float MinLengthM = 0.5f;
    // Another peer's aircraft moves by network corrections: its acceleration is smoothed over this, and a step that changes
    // its speed by more than the jump is left out.
    const float RemoteSmoothingS = 0.25f, RemoteJumpMps = 10f;

    sealed class Stage
    {
        internal UnitPart Part = null!;
        internal Transform[] Bones = null!;
        internal Vector3[] Rest = null!;
    }

    sealed class Side
    {
        internal Transform Outer = null!;
        internal Stage[] Stages = null!;
        /// <summary>In the outer wing's frame: where the bend starts, and the axes along the slide, up and along the chord.</summary>
        internal Vector3 Clamp, Span, Up, Chord;
        /// <summary>The wing's length outboard of the clamp at full span, m.</summary>
        internal float FullLength;
        /// <summary>Where the hinge sits in stage 1's frame.</summary>
        internal Vector3 Hinge;
        /// <summary>Where each stage's origin sits on the unbent wing, in the outer wing's frame, this frame.</summary>
        internal Vector3[] Origins = null!;
        internal int Attached;
        /// <summary>This frame: the length outboard of the clamp, and how far the physics holds the tip above the unbent wing, m.</summary>
        internal float Length, TipRise;
        internal bool Bent;
    }

    Aircraft aircraft = null!;
    Side[] sides = null!;
    Vector3 lastVelocity, smoothedAccel;
    float nz = 1f, rise, riseRate;
    bool settled;

    /// <summary>Called while the stages are still retracted and parented as the prefab has them.</summary>
    internal static void Attach(Aircraft aircraft)
    {
        Dictionary<string, UnitPart> parts = aircraft.GetComponentsInChildren<UnitPart>(true).GroupBy(p => p.name).ToDictionary(g => g.Key, g => g.First());
        var sides = new List<Side>();
        foreach (string name in new[] { "L", "R" })
        {
            var stages = new List<Stage>();
            for (int n = 1; parts.TryGetValue("wing_tele" + n + "_" + name, out UnitPart part); n++)
            {
                Transform[] bones = Enumerable.Range(0, part.transform.childCount).Select(k => part.transform.Find(part.name + "_bone" + k))
                    .TakeWhile(bone => bone != null).ToArray();
                if (bones.Length > 1) stages.Add(new Stage { Part = part, Bones = bones, Rest = bones.Select(b => b.localPosition).ToArray() });
            }

            if (stages.Count != 3 || !parts.TryGetValue("wing_outer_" + name, out UnitPart outer))
            {
                PraetorPlugin.Log.LogError($"wing flex off on {aircraft.name}: the {name} wing has {stages.Count} stages with bones");
                return;
            }

            Transform wing = outer.transform;
            Stage first = stages[0];
            Vector3 extended = wing.Find(first.Part.name + "_extended").localPosition;
            Vector3 travel = extended - first.Part.transform.localPosition;
            Vector3 span = travel.normalized;
            Vector3 up = Vector3.ProjectOnPlane(wing.InverseTransformDirection(aircraft.transform.up), span).normalized;
            Vector3 clamp = wing.InverseTransformPoint(first.Bones.Last().position);
            WingHinge.Place((AeroPart)first.Part, wing, clamp);
            sides.Add(new Side
            {
                Outer = wing, Stages = stages.ToArray(), Span = span, Up = up, Chord = Vector3.Cross(span, up),
                Clamp = clamp, FullLength = travel.magnitude * stages.Count, Hinge = clamp - extended, Origins = new Vector3[stages.Count],
            });
            // The skinned bounds were authored for a smaller bend, and a wing outside its bounds is culled.
            foreach (Stage stage in stages)
                foreach (SkinnedMeshRenderer skin in stage.Part.GetComponentsInChildren<SkinnedMeshRenderer>(true).Where(s => s.bones.Contains(stage.Bones[0])))
                {
                    Bounds bounds = skin.localBounds;
                    bounds.Expand(2f * RiseAtTearM);
                    skin.localBounds = bounds;
                }
        }

        var flex = aircraft.gameObject.AddComponent<WingFlex>();
        flex.aircraft = aircraft;
        flex.sides = sides.ToArray();
        PraetorPlugin.Log.LogInfo($"wing flex on {aircraft.name}: {sides[0].Stages.Sum(s => s.Bones.Length)} bones a side, {sides[0].FullLength:0.0} m outboard of the clamp");
    }

    /// <summary>The load factor along the aircraft's up. The game's own gForce leaves gravity out.</summary>
    void FixedUpdate()
    {
        Vector3 velocity = aircraft.CockpitRB().linearVelocity;
        Vector3 change = velocity - lastVelocity;
        bool first = lastVelocity == Vector3.zero;
        lastVelocity = velocity;
        if (first) return;
        Vector3 accel = change / Time.fixedDeltaTime;
        if (!aircraft.LocalSim)
        {
            if (change.magnitude < RemoteJumpMps)
                smoothedAccel += (accel - smoothedAccel) * Mathf.Min(Time.fixedDeltaTime / RemoteSmoothingS, 1f);
            accel = smoothedAccel;
        }
        nz = Mathf.Clamp(Vector3.Dot(accel / 9.81f + Vector3.up, aircraft.cockpit.transform.up), MinNz, MaxNz);
    }

    float InFlight => Mathf.Clamp01(aircraft.radarAlt / GroundFadeM);

    void LateUpdate()
    {
        StepRise(Time.deltaTime);
        float shared = 0f;
        int carried = 0;
        foreach (Side side in sides)
        {
            Measure(side);
            if (side.Attached == 0) continue;
            shared += side.TipRise;
            carried++;
        }
        // The hinge bends with the first stage's angle of attack, not with the load, so what both wings share is left out in flight.
        if (carried > 0) shared *= InFlight / carried;
        foreach (Side side in sides) Pose(side, shared);
    }

    void StepRise(float dt)
    {
        float target = Mathf.Lerp(-ParkedSagM, nz <= 1f ? Rise1gM * nz : Rise1gM + (nz - 1f) * (RiseAtTearM - Rise1gM) / (TearNz - 1f), InFlight);
        if (!settled)
        {
            settled = true;
            rise = target;
        }
        const float omega = 2f * Mathf.PI * SwayHz;
        for (float left = Mathf.Min(dt, 0.25f); left > 0f; left -= MaxStepS)
        {
            float step = Mathf.Min(left, MaxStepS);
            riseRate += (omega * omega * (target - rise) - 2f * SwayDamping * omega * riseRate) * step;
            rise += riseRate * step;
        }
    }

    static void Measure(Side side)
    {
        side.Attached = 0;
        if (side.Outer == null) return;
        int attached = 0;
        while (attached < side.Stages.Length && side.Stages[attached].Part != null && !side.Stages[attached].Part.IsDetached()) attached++;
        if (attached == 0) return;
        side.Origins[0] = side.Outer.InverseTransformPoint(side.Stages[0].Part.transform.TransformPoint(side.Hinge)) - side.Hinge;
        for (int i = 1; i < attached; i++)
            side.Origins[i] = side.Origins[i - 1] + side.Stages[i - 1].Part.transform.InverseTransformPoint(side.Stages[i].Part.transform.position);
        Stage last = side.Stages[attached - 1];
        Vector3 tip = last.Rest[last.Rest.Length - 1], straight = side.Origins[attached - 1] + tip;
        side.Length = Vector3.Dot(straight - side.Clamp, side.Span);
        if (side.Length < MinLengthM) return;
        side.TipRise = Vector3.Dot(side.Outer.InverseTransformPoint(last.Part.transform.TransformPoint(tip)) - straight, side.Up);
        side.Attached = attached;
    }

    void Pose(Side side, float shared)
    {
        if (side.Bent) Straighten(side, side.Attached);
        side.Bent = side.Attached > 0;
        if (!side.Bent) return;

        // A fixed total lift bends a cantilever by its length cubed.
        float tip = side.TipRise - shared + rise * Mathf.Pow(Mathf.Min(side.Length / side.FullLength, 1f), 3f);
        Quaternion wing = side.Outer.rotation;
        for (int i = 0; i < side.Attached; i++)
        {
            Stage stage = side.Stages[i];
            for (int j = 0; j < stage.Bones.Length; j++)
            {
                Vector3 at = side.Origins[i] + stage.Rest[j] - side.Clamp;
                float s = Vector3.Dot(at, side.Span), d = Vector3.Dot(at, side.Up), c = Vector3.Dot(at, side.Chord);
                Curve(s, tip, side.Length, out float lift, out float sin, out float cos, out float shortening);
                Vector3 bent = side.Clamp + side.Span * (s - shortening - d * sin) + side.Up * (lift + d * cos) + side.Chord * c;
                Quaternion turn = Quaternion.FromToRotation(side.Span, side.Span * cos + side.Up * sin);
                stage.Bones[j].SetPositionAndRotation(side.Outer.TransformPoint(bent), wing * turn);
            }
        }
    }

    static void Straighten(Side side, int from)
    {
        for (int i = from; i < side.Stages.Length; i++)
            for (int j = 0; j < side.Stages[i].Bones.Length; j++)
                if (side.Stages[i].Bones[j] != null)
                    side.Stages[i].Bones[j].SetLocalPositionAndRotation(side.Stages[i].Rest[j], Quaternion.identity);
    }

    /// <summary>
    /// The Centurion's curve: a cantilever under a uniform load, clamped at s = 0. With x = s / length its rise is
    /// tip (6x^2 - 4x^3 + x^4) / 3, and the shortening is half the integral of its slope squared. Past the tip it runs on straight.
    /// </summary>
    static void Curve(float s, float tip, float length, out float lift, out float sin, out float cos, out float shortening)
    {
        float x = Mathf.Clamp01(s / length), x2 = x * x, x3 = x2 * x, x4 = x3 * x;
        lift = tip * (6f * x2 - 4f * x3 + x4) / 3f;
        float slope = tip / length * (4f * x - 4f * x2 + 4f / 3f * x3);
        shortening = 8f / 9f * tip * tip / length * (3f * x3 - 4.5f * x4 + 3f * x4 * x - x3 * x3 + x4 * x3 / 7f);
        cos = 1f / Mathf.Sqrt(1f + slope * slope);
        sin = slope * cos;
        float past = Mathf.Max(s - length, 0f);
        lift += slope * past;
        shortening += past * (1f - cos);
    }
}

[HarmonyPatch(typeof(Aircraft), nameof(Aircraft.Awake))]
static class WingFlexAttach
{
    static void Postfix(Aircraft __instance)
    {
        if (__instance.definition != null && __instance.definition.jsonKey == PraetorSpec.JsonKey) WingFlex.Attach(__instance);
    }
}
