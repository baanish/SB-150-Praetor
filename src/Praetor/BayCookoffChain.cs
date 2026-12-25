using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Centurion;
using HarmonyLib;
using UnityEngine;
using static System.FormattableString;

namespace Praetor;

/// <summary>
/// What burning the tank over a loaded bay does. Bays 1 and 2 hang under the forward tank, bays 3 and 4 under the aft one.
/// Once either tank has burned for <see cref="FuseSeconds"/> with a conventional store in one of its bays, every bay that
/// holds one goes off, front to back, each with its own yield. Nuclear stores and drones add nothing. It replaces the
/// Centurion's cook-off, which sees the four bays as two and caps each blast.
/// The server decides and sends the four yields in one Unit.Damage on a damage marker, which reaches every player reliably;
/// each then plays the same chain. The marker's index must match on every peer: it registers right after the
/// Centurion's own, from Aircraft.SetLocalSim, which runs before the loadout spawns.
/// </summary>
sealed class BayCookoffChain : MonoBehaviour
{
    const float FuseSeconds = 10f;
    const float YieldFraction = 0.5f;
    const float ChainDelaySeconds = 0.4f;

    /// <summary>At or under this a blast is stock fragmentation, as a stock warhead's is.</summary>
    const float FragmentationOnlyKg = 200f;
    const float KgToKilotons = 1e-6f;

    /// <summary>The stock explosion for a yield, and the yield it is drawn for.</summary>
    static (string Name, float Kg) EffectFor(float kg) => kg < 500f ? ("explosion_100kg", 100f)
        : kg < 2500f ? ("explosion_1000kg", 1000f) : ("AmmoCookoff10TContainer", 10000f);

    static readonly (string Bay, string Section)[] Tanks = { ("bay_F", "fuselage_F"), ("bay_A", "fuselage_R") };

    static readonly AccessTools.FieldRef<FuelTank, bool> OnFire = AccessTools.FieldRefAccess<FuelTank, bool>("onFire");
    static readonly AccessTools.FieldRef<FuelTank, UnitPart> TankPart = AccessTools.FieldRefAccess<FuelTank, UnitPart>("part");
    static readonly AccessTools.FieldRef<SubmunitionDispenser, GameObject[]> Submunitions =
        AccessTools.FieldRefAccess<SubmunitionDispenser, GameObject[]>("submunitions");
    static readonly AccessTools.FieldRef<SubmunitionDispenser, WeaponInfo> SubmunitionType =
        AccessTools.FieldRefAccess<SubmunitionDispenser, WeaponInfo>("submunitionType");

    sealed class Tank
    {
        public FuelTank Fuel = null!;
        public UnitPart Bay = null!;
        public float BurnedSeconds;
        public bool Decided;
    }

    Aircraft aircraft = null!;
    Hardpoint[] bays = Array.Empty<Hardpoint>();
    Tank[] tanks = Array.Empty<Tank>();
    DamageableIndex marker;
    bool spent;

    [HarmonyPatch(typeof(Aircraft), nameof(Aircraft.SetLocalSim))]
    static class Attach
    {
        [HarmonyAfter(CenturionPlugin.Guid)]
        static void Postfix(Aircraft __instance)
        {
            if (__instance.definition.jsonKey != PraetorSpec.JsonKey || __instance.TryGetComponent<BayCookoffChain>(out _)) return;
            // Its marker stays registered, so the markers after it keep their places.
            if (__instance.GetComponent("BayCookoff") is not Behaviour centurions)
            {
                PraetorPlugin.Log.LogError("The Centurion's bay cook-off is not on this Praetor, so its bays keep whatever the Centurion does with them");
                return;
            }
            centurions.enabled = false;
            __instance.gameObject.AddComponent<BayCookoffChain>();
        }
    }

    void Awake()
    {
        aircraft = GetComponent<Aircraft>();
        marker = aircraft.RegisterDamageable(new Marker(this));
        bays = aircraft.weaponManager.hardpointSets.Take(PraetorSpec.BayCount).Select(set => set.hardpoints[0]).ToArray();
        tanks = Tanks.Select(names => new Tank
        {
            Bay = aircraft.partLookup.First(part => part.name == names.Bay),
            Fuel = aircraft.GetFuelTanks().First(tank => TankPart(tank).name == names.Section),
        }).ToArray();
        PraetorPlugin.Log.LogInfo($"bay cook-off on {aircraft.name}: marker {marker.Index}, {(aircraft.IsServer ? "server" : "client")}, bays under {string.Join(", ", bays.Select(bay => bay.part.name))}");
    }

    void Update()
    {
        if (spent || !aircraft.IsServer) return;
        foreach (Tank tank in tanks)
        {
            if (tank.Decided || !OnFire(tank.Fuel) || tank.Bay.IsDetached()) continue;
            tank.BurnedSeconds += Time.deltaTime;
            if (tank.BurnedSeconds < FuseSeconds) continue;
            tank.Decided = true;
            Decide(tank);
            if (spent) return;
        }
    }

    void Decide(Tank tank)
    {
        float[] kg = bays.Select(YieldKg).ToArray();
        PraetorPlugin.Log.LogInfo(Invariant($"bay cook-off on {aircraft.name}: {tank.Bay.name} burned {tank.BurnedSeconds:0.00} s; {string.Join("; ", bays.Select((bay, i) => Invariant($"bay {i + 1} {Contents(bay)} = {kg[i]:0} kg TNT")))}"));
        if (!bays.Where((bay, i) => bay.part == tank.Bay && kg[i] > 0f).Any()) return;
        // In kg: the message rounds to half precision, which keeps FragmentationOnlyKg exact and holds up to 65 t.
        var yields = new DamageInfo(kg[0], kg[1], kg[2], kg[3]);
        aircraft.Damage(marker, yields);
        // A host has just run it as it sent it. A dedicated server has no player of its own, and its blasts do the damage.
        Receive(yields.pierceDamage.Decompress(), yields.blastDamage.Decompress(), yields.fireDamage.Decompress(), yields.impactDamage.Decompress());
    }

    void Receive(params float[] kg)
    {
        if (spent) return;
        spent = true;
        // Not on the aircraft, which the first blast can remove.
        var chain = new GameObject("PraetorCookoff").AddComponent<Chain>();
        chain.transform.SetParent(Datum.origin);
        chain.Begin(aircraft, bays.Select((bay, i) => (i + 1, bay.transform, kg[i])).Where(blast => blast.Item3 > 0f).ToArray());
    }

    static IEnumerable<IGrouping<WeaponInfo, MountedMissile>> Stores(Hardpoint bay) => bay.part.IsDetached() || bay.transform == null
        ? Enumerable.Empty<IGrouping<WeaponInfo, MountedMissile>>()
        : bay.transform.GetComponentsInChildren<MountedMissile>().Where(store => store.ammo > 0).GroupBy(store => store.info);

    static float YieldKg(Hardpoint bay) => YieldFraction * Stores(bay).Where(stores => !stores.Key.nuclear).Sum(stores => stores.Count() * WarheadKg(stores.Key));

    static string Contents(Hardpoint bay) => string.Join(" + ", Stores(bay).Select(stores =>
        Invariant($"{stores.Count()} {stores.Key.weaponName} ({(stores.Key.nuclear ? "nuclear, not counted" : Invariant($"{WarheadKg(stores.Key):0.#} kg each"))})")).DefaultIfEmpty("empty"));

    /// <summary>A dispenser's warhead is its submunitions' together.</summary>
    static float WarheadKg(WeaponInfo info)
    {
        if (info.weaponPrefab == null || !info.weaponPrefab.TryGetComponent(out Missile missile)) return 0f;
        var dispenser = info.weaponPrefab.GetComponentInChildren<SubmunitionDispenser>(true);
        return dispenser == null ? missile.GetYield()
            : Submunitions(dispenser).Length * SubmunitionType(dispenser).weaponPrefab.GetComponent<Missile>().GetYield();
    }

    sealed class Chain : MonoBehaviour
    {
        public void Begin(Aircraft aircraft, (int Bay, Transform Point, float Kg)[] blasts) => StartCoroutine(Run(aircraft, blasts));

        IEnumerator Run(Aircraft aircraft, (int Bay, Transform Point, float Kg)[] blasts)
        {
            string name = aircraft.name;
            Vector3 velocity = aircraft.rb.linearVelocity;
            GlobalPosition[] from = blasts.Select(blast => blast.Point.GlobalPosition()).ToArray();
            // Stock fragmentation traces against the colliders where physics last put them.
            yield return new WaitForFixedUpdate();
            float start = Time.time;
            for (int i = 0; i < blasts.Length; i++)
            {
                while (Time.time < start + i * ChainDelaySeconds) yield return new WaitForFixedUpdate();
                float elapsed = Time.time - start;
                (int bay, Transform point, float kg) = blasts[i];
                // A bay on a wreck that is already gone goes off where it would have been.
                Vector3 at = point != null ? point.position : (from[i] + velocity * elapsed).ToLocalPosition();
                Blast(at, kg);
                PraetorPlugin.Log.LogInfo(Invariant($"bay cook-off on {name}: bay {bay} blast {kg:0} kg TNT at +{elapsed:0.00} s, {EffectFor(kg).Name}"));
            }
            Destroy(gameObject);
        }
    }

    static void Blast(Vector3 at, float kg)
    {
        (string name, float drawnForKg) = EffectFor(kg);
        bool fragmentation = kg <= FragmentationOnlyKg;
        Shockwave? prefab = Resources.FindObjectsOfTypeAll<Shockwave>().FirstOrDefault(s => s.name == name && !s.gameObject.scene.IsValid());
        if (prefab == null) PraetorPlugin.Log.LogError($"bay cook-off: the game has no {name}, so this blast does nothing");
        else
        {
            Shockwave wave = Instantiate(prefab, Datum.origin);
            wave.transform.SetPositionAndRotation(at, Quaternion.identity);
            // The game draws each explosion at one size whatever its yield.
            wave.transform.localScale = Vector3.one * Mathf.Pow(kg / drawnForKg, 1f / 3f);
            foreach (ParticleSystem particles in wave.GetComponentsInChildren<ParticleSystem>(true))
            {
                ParticleSystem.MainModule main = particles.main;
                main.scalingMode = ParticleSystemScalingMode.Hierarchy;
            }
            if (wave.GetComponent<MushroomCloud>() is { } cloud) cloud.yield = kg;
            // Under 0.0002 kt the game's shockwave does no damage, so fragmentation is the only source of it.
            wave.SetOwner(PersistentID.None, (fragmentation ? Mathf.Min(kg, FragmentationOnlyKg * 0.999f) : kg) * KgToKilotons);
            if (fragmentation) Destroy(wave.gameObject, 30f);
        }
        if (fragmentation) DamageEffects.BlastFrag(kg, at, PersistentID.None, PersistentID.None);
    }

    /// <summary>Only the cook-off message ever hits it: it has no collider.</summary>
    sealed class Marker : IDamageable
    {
        readonly BayCookoffChain owner;

        public Marker(BayCookoffChain owner) => this.owner = owner;

        public void ApplyDamage(float pierceDamage, float blastDamage, float fireDamage, float impactDamage) =>
            owner.Receive(pierceDamage, blastDamage, fireDamage, impactDamage);

        public void TakeDamage(float pierceDamage, float blastDamage, float amountAffected, float fireDamage, float ImpactDamage, PersistentID dealerID) { }
        public void TakeShockwave(Vector3 origin, float overpressure, float blastPower) { }
        public void Break(Vector3 velocity, Vector3 relativePos) { }
        public ArmorProperties GetArmorProperties() => owner.aircraft.partLookup[0].GetArmorProperties();
        public Unit GetUnit() => owner.aircraft;
        public float GetMass() => 0f;
        public Transform GetTransform() => owner.aircraft.transform;
    }
}
