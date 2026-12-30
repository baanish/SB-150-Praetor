using System;
using System.Reflection;
using BepInEx;
using BepInEx.Logging;
using Centurion;
using HarmonyLib;
#if PRAETOR_DEV
using System.Collections.Generic;
using System.Linq;
using BepInEx.Configuration;
#endif

namespace Praetor;

/// <summary>
/// The SB-150 Praetor plugin. The aircraft flies on the Centurion's telescoping wing, bays, radars and AI rules, which
/// this registers it with; the plugin adds its laser pods and the livery of the parts it shares with the Centurion. The
/// aircraft's bundle is a resource of this DLL, and Blueprinter reads those only from plugins that loaded, so without the
/// Centurion nothing of the Praetor reaches the game.
/// </summary>
[BepInPlugin(PraetorSpec.Guid, PraetorSpec.Name, PraetorSpec.Version)]
[BepInDependency(CenturionPlugin.Guid, CenturionVersion)]
[BepInDependency("com.nikkorap.blueprinter", "2.2.1")]
public sealed class PraetorPlugin : BaseUnityPlugin
{
    /// <summary>The first Centurion release that stops a bomb salvo when the pilot ejects, which the Praetor shares.</summary>
    const string CenturionVersion = "0.5.4";

    internal static ManualLogSource Log { get; private set; } = null!;

    void Awake()
    {
        Log = Logger;
#if PRAETOR_DEV
        respawnWeapons = Config.Bind("Debug", "RespawnWeapons", 0, "Each new value spawns the local Praetor's weapons again, as a joining client's game does.");
        respawnWeapons.SettingChanged += (_, _) =>
        {
            if (GameManager.GetLocalAircraft(out Aircraft aircraft) && aircraft.definition.jsonKey == PraetorSpec.JsonKey)
                aircraft.weaponManager.SpawnWeapons();
        };
#endif
        CenturionVariant.Register(new CenturionVariant(PraetorSpec.JsonKey)
        {
            AreaScale = PraetorSpec.AreaScale,
            WingReachScale = 2.2f, // 190.16 m of extended span over the Centurion's 87.14 m
            LandingExtension = 0.3f,
            BayCount = PraetorSpec.BayCount,
            ReleasesDoubleRows = true,
            HangarKeys = new[] { PraetorSpec.HangarKey },
            FitLoadout = LaserPods.Fit,
            CreateLasers = aircraft => new LaserPods(aircraft),
        });
        try
        {
            new Harmony(PraetorSpec.Guid).PatchAll(typeof(PraetorPlugin).Assembly);
        }
        catch (Exception e)
        {
            Log.LogError($"Patching failed, so the laser pods, the loadout presets and the nose livery may misbehave: {e}");
        }
        var build = typeof(PraetorPlugin).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>();
        Log.LogInfo($"{PraetorSpec.Name} {build?.InformationalVersion ?? PraetorSpec.Version} ({PraetorSpec.Guid})");
    }

#if PRAETOR_DEV
    ConfigEntry<int> respawnWeapons = null!;
    static readonly AccessTools.FieldRef<BayDoor, float> DoorOpenAmount = AccessTools.FieldRefAccess<BayDoor, float>("openAmount");

    /// <summary>Read by the test framework into every sample as mods.baanish.praetor.&lt;key&gt;.</summary>
    public Dictionary<string, object> AgenticState()
    {
        var state = new Dictionary<string, object>();
        if (!GameManager.GetLocalAircraft(out Aircraft aircraft) || aircraft.definition.jsonKey != PraetorSpec.JsonKey) return state;
        state["bays_open"] = aircraft.weaponManager.hardpointSets.Sum(set => set.hardpoints.Count(point =>
            point.bayDoors != null && point.bayDoors.Any(door => door != null && DoorOpenAmount(door) > 0.5f)));
        state["bays_shown_loaded"] = aircraft.weaponManager.HardpointsIndexes.Count(point =>
            point.Key < PraetorSpec.BayCount && point.Value.Sum(weapon => weapon.ammo) > 0);
        BayDoorGaps.Of(aircraft).Read(state);
        EnginePage.Read(aircraft, state);
        LaserPods.Of(aircraft)?.Read(state);
        return state;
    }
#endif
}
