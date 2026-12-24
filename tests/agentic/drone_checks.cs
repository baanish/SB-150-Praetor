// Checks for released Q-4Ds.
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using NoAgenticFramework.Shared;

public static class DroneChecks
{
    /// <summary>
    /// True once at least args.min game-AI aircraft of type args.type are in truth.ai now and were args.window_s earlier,
    /// each above args.min_alt_m both times and covering ground at args.min_speed_mps or more between them: drones that the
    /// game's AI flies, not wreckage falling or a copy still in the bay.
    /// </summary>
    public static Reading DronesFlying(TraceRecord sample, ConditionScope scope, JsonElement args)
    {
        string type = args.GetProperty("type").GetString() ?? "";
        int min = args.GetProperty("min").GetInt32();
        double minAlt = args.GetProperty("min_alt_m").GetDouble();
        double minSpeed = args.GetProperty("min_speed_mps").GetDouble();
        double window = args.GetProperty("window_s").GetDouble();
        // Truth comes as its own records beside the samples, not in them.
        TraceRecord? latest = null, earlier = null;
        for (int i = scope.Records.Count - 1; i >= 0 && earlier is null; i--)
        {
            var r = scope.Records[i];
            if (r.Kind != RecordKinds.Truth || r.T > sample.T) continue;
            if (latest is null) latest = r;
            else if (r.T <= latest.T - window) earlier = r;
        }

        if (latest is null || earlier is null)
        {
            return new Reading(false, double.NegativeInfinity, $"no truth records {window} s apart yet");
        }

        var now = Drones(latest, type);
        var before = Drones(earlier, type);
        var flying = new List<string>();
        foreach (var (id, item) in now)
        {
            if (!before.TryGetValue(id, out var then)) continue;
            double speed = Distance(item, then) / (latest.T - earlier.T);
            double alt = Num(item, "pos.y");
            bool ok = alt >= minAlt && Num(then, "pos.y") >= minAlt && speed >= minSpeed;
            flying.Add($"{id}: {Text(item, "state")}, {alt:F0} m, {speed:F0} m/s{(ok ? "" : " (not flying)")}");
            if (!ok) flying[^1] = "!" + flying[^1];
        }

        int count = flying.Count(f => !f.StartsWith("!"));
        return new Reading(count >= min, count - min, $"{count} of {now.Count} {type} flying: {string.Join("; ", flying.Select(f => f.TrimStart('!')))}");
    }

    /// <summary>
    /// True while at least args.min aircraft of type args.type are in truth.ai and none is nearer the player's aircraft
    /// than args.min_m, centre to centre. A drone resting against the belly does no damage and still counts as flying.
    /// </summary>
    public static Reading DronesClear(TraceRecord sample, ConditionScope scope, JsonElement args)
    {
        string type = args.GetProperty("type").GetString() ?? "";
        int min = args.GetProperty("min").GetInt32();
        double minRange = args.GetProperty("min_m").GetDouble();
        var latest = scope.Records.LastOrDefault(r => r.Kind == RecordKinds.Truth && r.T <= sample.T);
        if (latest is null) return new Reading(false, double.NegativeInfinity, "no truth records yet");
        var ranges = Drones(latest, type).ToDictionary(d => d.Key, d => Num(d.Value, "range_m"));
        string text = string.Join("; ", ranges.Select(r => $"{r.Key}: {r.Value:F0} m"));
        if (ranges.Count < min) return new Reading(false, ranges.Count - min, $"{ranges.Count} {type}: {text}");
        double nearest = ranges.Values.Min();
        return new Reading(nearest >= minRange, nearest - minRange, $"nearest {type} {nearest:F0} m ({text})");
    }

    static Dictionary<string, IReadOnlyDictionary<string, object>> Drones(TraceRecord record, string type) =>
        record.Lists.TryGetValue("truth.ai", out var list)
            ? list.Where(item => Text(item, "type") == type).GroupBy(item => Text(item, "id")).ToDictionary(g => g.Key, g => g.First())
            : new Dictionary<string, IReadOnlyDictionary<string, object>>();

    static double Distance(IReadOnlyDictionary<string, object> a, IReadOnlyDictionary<string, object> b)
    {
        double dx = Num(a, "pos.x") - Num(b, "pos.x"), dy = Num(a, "pos.y") - Num(b, "pos.y"), dz = Num(a, "pos.z") - Num(b, "pos.z");
        return System.Math.Sqrt(dx * dx + dy * dy + dz * dz);
    }

    static double Num(IReadOnlyDictionary<string, object> item, string path) =>
        item.TryGetValue(path, out var v) && v is double d ? d : double.NaN;

    static string Text(IReadOnlyDictionary<string, object> item, string path) =>
        item.TryGetValue(path, out var v) ? Format.Value(v) : "";
}
