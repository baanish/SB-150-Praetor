using System;
using System.Collections.Generic;
using Centurion;
using HarmonyLib;
using NuclearOption.SavedMission;
using UnityEngine;

namespace Praetor;

/// <summary>
/// The two laser pods. Each turret finds its own targets, missiles to 15 km and aircraft to 8 km, and never the missile
/// the other pod is on. The pilot's trigger takes both over and points them at the designated target; letting go hands
/// them back. The pods share one weapon station, as the game groups weapons by kind.
/// </summary>
sealed class LaserPods : ILaserDefence
{
    const float AircraftRange = 8000f;
    const float AirframeSpan = 200f;
    const float HorizonMargin = 0.002f;
    /// <summary>
    /// Whether a beam passes through its own pod, whose nose, tail and roof stand around the turret. The wing, the truss,
    /// the engines, the body and the other pod always stop it. False gives each turret its real blind spots.
    /// </summary>
    const bool BeamPassesOwnPod = true;
    /// <summary>
    /// The bit of the aircraft's firing states that says the pilot's trigger has the pods. The game sends those from the
    /// pilot to every player, one bit for each weapon station, and an aircraft has nowhere near 31 stations.
    /// </summary>
    const int TriggerBit = 30;
    static readonly AccessTools.FieldRef<Turret, float> MaxElevation = AccessTools.FieldRefAccess<Turret, float>("maxElevation");
    static readonly AccessTools.FieldRef<Turret, Vector3> ManualVector = AccessTools.FieldRefAccess<Turret, Vector3>("manualVector");
    static readonly AccessTools.FieldRef<Laser, Vector3> Wander = AccessTools.FieldRefAccess<Laser, Vector3>("beamWanderSmoothed");
    static readonly AccessTools.FieldRef<Unit, WeaponMask> FiringStates = AccessTools.FieldRefAccess<Unit, WeaponMask>("localWeaponStates");
    static readonly Action<Unit, WeaponMask> SendFiringStates =
        AccessTools.MethodDelegate<Action<Unit, WeaponMask>>(AccessTools.Method(typeof(Unit), "CmdSetFiringState"));
    static readonly string[] Keys = { PraetorSpec.LeftLaserKey, PraetorSpec.RightLaserKey };
    static readonly Dictionary<Laser, LaserPods> ByLaser = new();

    readonly Aircraft aircraft;
    readonly Pod?[] pods = new Pod?[2];
    bool manual;

    public LaserPods(Aircraft aircraft) => this.aircraft = aircraft;

    public WeaponStation? Station { get; private set; }

    sealed class Pod
    {
        internal readonly Turret Turret;
        internal readonly Laser Laser;
        /// <summary>The mount the pod, its turret and every collider of theirs hang from.</summary>
        internal readonly Transform Mount;
#if PRAETOR_DEV
        internal int MissileHits, AircraftHits;
#endif
        internal Pod(Turret turret, Laser laser, Transform mount)
        {
            Turret = turret;
            MaxElevation(turret) = 0f;
            Laser = laser;
            Mount = mount;
        }

        internal bool Live => Turret != null && Laser != null && Laser.IsAttached();

        internal bool Defends(Unit target) => target is Missile or Aircraft
            && CanReach(target, target is Missile ? PraetorSpec.LaserRange : AircraftRange);

        internal bool CanReach(Unit target, float range)
        {
            if (target == null || target.disabled || target.NetworkHQ == null || target.NetworkHQ == Laser.attachedUnit.NetworkHQ
                || !Within(target, range)) return false;
            Vector3 point = target.transform.position;
            if (!Clear(point - Laser.transform.position)) return false;
            if (target != Laser.GetTarget()) return true;
            var hq = Laser.attachedUnit.NetworkHQ;
            Vector3 aim = !hq.IsTargetBeingTracked(target) && hq.TryGetKnownPosition(target, out var known)
                ? known.ToLocalPosition() : point;
            if (target is not Missile) aim += Wander(Laser);
            return aim == point || Clear(aim - Laser.transform.position);
        }

        internal bool FreeAim => Below(ManualVector(Turret)) && Clear(Laser.transform.forward * AirframeSpan);

        bool Below(Vector3 offset) => Vector3.Dot(Laser.attachedUnit.transform.up, offset) < -HorizonMargin * offset.magnitude;

        bool Clear(Vector3 offset)
        {
            if (!Below(offset)) return false;
            Vector3 start = Laser.transform.position, end = start + Vector3.ClampMagnitude(offset, AirframeSpan);
            int mask = ~PhysicsLayers.ExclusionZonesMask.value;
            if (!Physics.Linecast(start, end, out var hit, mask) || !PastMount(start, end, ref hit, mask, Mount)) return true;
            Transform obstacle = hit.collider.transform;
            return !obstacle.IsChildOf(Laser.attachedUnit.transform)
                && obstacle.GetComponentInParent<UnitPart>()?.parentUnit != Laser.attachedUnit;
        }

        internal bool Within(Unit target, float range) =>
            (target.transform.position - Laser.transform.position).sqrMagnitude <= range * range;
    }

    internal static LaserPods? Of(Laser laser) => ByLaser.TryGetValue(laser, out LaserPods pods) ? pods : null;

    internal static LaserPods? Of(Unit unit)
    {
        foreach (LaserPods pods in ByLaser.Values)
            if (pods.aircraft == unit) return pods;
        return null;
    }

    /// <summary>The pods are part of the aircraft: every loadout carries both, whatever a saved one says.</summary>
    internal static void Fit(Aircraft aircraft, List<Loadout.Mount> mounts)
    {
        HardpointSet[] sets = aircraft.weaponManager.hardpointSets;
        while (mounts.Count < sets.Length) mounts.Add(Loadout.Mount.Empty);
        if (mounts.Count > sets.Length) mounts.RemoveRange(sets.Length, mounts.Count - sets.Length);
        for (int i = 0; i < Keys.Length; i++)
        {
            int set = sets.Length - Keys.Length + i;
            WeaponMount pod = sets[set].weaponOptions.Find(option => option != null && option.jsonKey == Keys[i]);
            mounts[set] = pod != null ? new Loadout.Mount(pod) : Loadout.Mount.Empty;
        }
    }

    public IReadOnlyCollection<Laser> Bind()
    {
        foreach (Laser laser in new List<Laser>(ByLaser.Keys))
            if (laser == null || ByLaser[laser] == this) ByLaser.Remove(laser!);
        var fitted = new List<Laser>();
        Station = null;
        manual = false;
        Array.Clear(pods, 0, pods.Length);
        foreach (HardpointSet set in aircraft.weaponManager.hardpointSets)
        {
            int i = Array.IndexOf(Keys, set.mount.WeaponMount?.jsonKey);
            // The hardpoint holds the pod it has now. HardpointsIndexes also lists those of every earlier spawn.
            GameObject? fittedPod = i < 0 ? null : set.hardpoints[0].GetSpawnedPrefab();
            if (fittedPod == null) continue;
            var laser = fittedPod.GetComponentInChildren<Laser>();
            var turret = fittedPod.GetComponentInChildren<Turret>();
            if (laser == null || turret == null) continue;
            Station = turret.GetWeaponStation();
            pods[i] = new Pod(turret, laser, fittedPod.transform);
            ByLaser[laser] = this;
            fitted.Add(laser);
        }
        if (fitted.Count < pods.Length)
            PraetorPlugin.Log.LogWarning($"{aircraft.persistentID}: laser pods missing (left {pods[0] != null}, right {pods[1] != null})");
        return fitted;
    }

    public bool CanEngage(Missile missile)
    {
        foreach (Pod? pod in pods)
            if (pod is { Live: true } && pod.Defends(missile)) return true;
        return false;
    }

    /// <summary>Leaves a turret only what its pod defends against, less the missile the other pod is on.</summary>
    internal void FilterCandidates(Turret turret, List<Unit> candidates)
    {
        int i = Array.FindIndex(pods, pod => pod?.Turret == turret);
        if (i < 0) return;
        Pod own = pods[i]!;
        Pod? other = pods[1 - i];
        candidates.RemoveAll(target => !own.Live || !own.Defends(target) || target is Missile
            && other is { Live: true } && target == other.Turret.GetTarget() && other.Defends(target));
    }

    bool Selected => Station != null && aircraft.Player != null && aircraft.weaponManager.currentWeaponStation == Station;

    public void Aim()
    {
        if (Selected && aircraft.LocalSim) TakeOver();
    }

    void TakeOver()
    {
        List<Unit> targets = aircraft.weaponManager.GetTargetList();
        Unit? target = targets.Count == 0 ? null : targets[0];
        foreach (Pod? pod in pods)
        {
            if (pod is not { Live: true }) continue;
            if (!manual) pod.Turret.SetManual(true);
            if (pod.Turret.GetTarget() != target) pod.Turret.SetTarget(IdOf(target), Station!.Number);
            if (pod.Laser.GetTarget() != target) pod.Laser.SetTarget(target);
        }
        manual = true;
    }

    /// <summary>Tells the other players whether the trigger has the pods, as the server deals the damage by the same rule.</summary>
    void ShareTrigger()
    {
        ref WeaponMask states = ref FiringStates(aircraft);
        if (states.Get(TriggerBit) == manual) return;
        states = WeaponMask.Set(states, TriggerBit, manual);
        if (aircraft.IsServer) aircraft.NetworkremoteWeaponStates = states;
        else SendFiringStates(aircraft, states);
    }

    static PersistentID IdOf(Unit? unit) => unit != null ? unit.persistentID : PersistentID.None;

    /// <summary>Whether the turrets are on different targets, each waiting for its own chance to fire.</summary>
    internal bool Split => !manual && aircraft.LocalSim && pods[0]?.Turret.GetTarget() != pods[1]?.Turret.GetTarget();

    public bool Allows(Laser laser)
    {
        int i = Array.FindIndex(pods, pod => pod?.Laser == laser);
        if (i < 0 || aircraft.disabled || !pods[i]!.Live) return false;
        Pod pod = pods[i]!;
        Unit target = laser.GetTarget();
        if (pod.Turret.GetTarget() != target) return false;
        if (manual) return target == null ? pod.FreeAim : pod.CanReach(target, PraetorSpec.LaserRange);
        return pod.Defends(target)
            && (i == 0 || target is not Missile || pods[0] is not { Live: true } left || left.Turret.GetTarget() != target || !left.Defends(target));
    }

    /// <summary>
    /// Corrects the game's linecast along a beam, for the beam itself and for the turret's check that the way is clear, to
    /// leave out what hangs from the pod that fires it.
    /// </summary>
    internal static bool PastOwnPod(bool blocked, Vector3 start, Vector3 end, ref RaycastHit hit, int mask, Component source)
    {
        if (!blocked || Mount(source) is not { } mount) return blocked;
        return PastMount(start, end, ref hit, mask, mount);
    }

    static bool PastMount(Vector3 start, Vector3 end, ref RaycastHit hit, int mask, Transform mount)
    {
        Vector3 step = (end - start).normalized * 0.01f, from = start;
        while (BeamPassesOwnPod && hit.collider.transform.IsChildOf(mount))
        {
            // A cast that starts inside a collider does not hit it, so one step past the surface is past the piece.
            from = hit.point + step;
            if (!Physics.Linecast(from, end, out hit, mask)) return false;
        }
        hit.distance = Vector3.Distance(start, hit.point);
        return true;
    }

    static Transform? Mount(Component source)
    {
        foreach (LaserPods pods in ByLaser.Values)
            foreach (Pod? pod in pods.pods)
                if (pod != null && (pod.Laser == source || pod.Turret == source)) return pod.Mount;
        return null;
    }

    /// <summary>Whether the beam may hurt what it met: its target, or under the trigger without one, any enemy.</summary>
    internal bool AllowsHit(Laser laser, Unit hit) => Allows(laser)
        && (manual && laser.GetTarget() == null ? hit != null && hit.NetworkHQ != aircraft.NetworkHQ : hit == laser.GetTarget());

    public void Step(int triggerFrame)
    {
        if (Station == null) return;
        bool selected = Selected;
        bool held = aircraft.LocalSim ? selected && triggerFrame >= Time.frameCount - 1 : aircraft.NetworkremoteWeaponStates.Get(TriggerBit);
        if (held && !aircraft.LocalSim) TakeOver();
        bool released = manual && !held;
        if (released) manual = false;
        if (aircraft.LocalSim) ShareTrigger();
#if PRAETOR_DEV
        if (!manual && !released && pods[0] is { Live: true } left && pods[1] is { Live: true } right
            && left.Turret.GetTarget() is Missile shared && right.Turret.GetTarget() == shared) sharedMissileSteps++;
#endif
        // A dedicated server hears of the pilot's trigger only as the station's remote state.
        bool dedicated = aircraft.IsServer && !aircraft.IsClient;
        foreach (Pod? pod in pods)
        {
            if (pod is not { Live: true }) continue;
            // The game turns a selected station's turrets manual; the pods stay automatic until the trigger.
            if (released || selected && !manual) pod.Turret.SetManual(false);
            if (released) pod.Turret.SetTarget(PersistentID.None, Station.Number);
            Unit target = pod.Turret.GetTarget();
            if (pod.Laser.GetTarget() == target) continue;
            if (dedicated) pod.Turret.SetTarget(IdOf(target), Station.Number);
            pod.Laser.SetTarget(target);
        }
        if (dedicated && !aircraft.LocalSim && aircraft.NetworkremoteWeaponStates.Get(Station.Number)) Station.RemoteFireAuto(aircraft);
    }

#if PRAETOR_DEV
    int missileKills, farAircraftHits, sharedMissileSteps;

    internal void CountHit(Laser laser, Unit hit, float before, float after)
    {
        if (after >= before) return;
        Pod pod = pods[0]?.Laser == laser ? pods[0]! : pods[1]!;
        if (hit is Missile)
        {
            pod.MissileHits++;
            if (before > 0f && after <= 0f) missileKills++;
        }
        else if (hit is Aircraft)
        {
            pod.AircraftHits++;
            if (!pod.Within(hit, AircraftRange)) farAircraftHits++;
        }
    }

    internal void Read(Dictionary<string, object> state)
    {
        int bound = 0;
        for (int i = 0; i < pods.Length; i++)
        {
            if (pods[i] is not { Live: true } pod) continue;
            bound++;
            string prefix = i == 0 ? "pod_l_" : "pod_r_";
            state[prefix + "missile_hits"] = pod.MissileHits;
            state[prefix + "air_hits"] = pod.AircraftHits;
            state[prefix + "target_pid"] = pod.Turret.GetTarget() is { } target ? (double)target.persistentID.Id : 0d;
        }
        state["pods_bound"] = bound;
        state["pod_missile_kills"] = missileKills;
        state["pod_air_hits_outside_8km"] = farAircraftHits;
        state["pod_shared_missile_steps"] = sharedMissileSteps;
    }
#endif
}
