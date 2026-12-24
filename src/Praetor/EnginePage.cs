#if PRAETOR_DEV
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;

namespace Praetor;

/// <summary>What the cockpit's engine page shows for each engine, beside that engine's own thrust and RPM, for the tests.</summary>
static class EnginePage
{
    internal static void Read(Aircraft aircraft, Dictionary<string, object> state)
    {
        // In flight the cockpit and the nacelles are bodies of their own, no longer under the aircraft.
        foreach (EngineTelemetry gauge in Object.FindObjectsByType<EngineTelemetry>(FindObjectsSortMode.None))
        {
            Traverse shown = Traverse.Create(gauge);
            string Text(string gaugeName) => shown.Field(gaugeName).Field("reading").Property("text").GetValue<string>();
            string engine = shown.Field("engineName").GetValue<string>();
            state[engine + "_shown_thrust_kn"] = double.Parse(Text("thrustGauge"));
            state[engine + "_shown_rpm_pct"] = double.Parse(Text("rpmGauge").TrimEnd('%'));
            state[engine + "_shown_title"] = Traverse.Create(gauge.transform.Find("Title").GetComponent("TextMeshProUGUI")).Property("text").GetValue<string>();
            state[engine + "_shown_status"] = shown.Field("statusDisplay").Property("text").GetValue<string>();
        }
        foreach (Turbofan fan in aircraft.engineStates.OfType<Turbofan>().Where(fan => fan != null))
        {
            state[fan.name + "_thrust_kn"] = fan.GetThrust() * 0.001;
            state[fan.name + "_fire_warning"] = Traverse.Create(fan).Field("failureMessage").GetValue<string>();
            state[fan.name + "_rpm_pct"] = fan.GetRPMRatio() * 100.0;
        }
    }
}
#endif
