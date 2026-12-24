// Scenario-local checks for the load_* scenarios.
using System.Text.Json;
using NoAgenticFramework.Shared;

public static class LoadChecks
{
    public static Reading LaunchFrame(TraceRecord sample, ConditionScope scope, JsonElement args)
    {
        int wanted = args.GetProperty("count").GetInt32();
        double frame = -1;
        int count = 0;
        foreach (TraceRecord entry in scope.Records)
        {
            if (!entry.AtOrBefore(sample)) break;
            if (entry.Kind != RecordKinds.Event || entry.Text(RecordFields.Name) != "own_launch"
                || !Number(entry, RecordFields.Frame, out double next)) continue;
            if (next != frame)
            {
                if (count == wanted) break;
                frame = next;
                count = 0;
            }

            count++;
        }

        return new Reading(count == wanted, -System.Math.Abs(count - wanted), $"{count} launches on frame {frame}, wanted {wanted}");
    }

    /// <summary>
    /// True once at least args.min events named args.event follow the latest mark labelled args.mark: every store of a rack
    /// finished its rail travel and spawned as a missile, so none hung in the bay.
    /// </summary>
    public static Reading EventsSinceMark(TraceRecord sample, ConditionScope scope, JsonElement args)
    {
        string name = args.GetProperty("event").GetString() ?? "";
        string mark = args.GetProperty("mark").GetString() ?? "";
        int min = args.GetProperty("min").GetInt32();
        int? from = scope.Since(mark, sample.T);
        if (from is null)
        {
            return new Reading(false, double.NegativeInfinity, $"no mark {mark} yet");
        }

        int count = 0;
        for (int i = from.Value; i < scope.Records.Count && scope.Records[i].T <= sample.T; i++)
        {
            if (scope.Records[i].Kind == RecordKinds.Event && scope.Records[i].Text(RecordFields.Name) == name)
            {
                count++;
            }
        }

        return new Reading(count >= min, count - min, $"{count} {name} events since {mark}, at least {min} wanted");
    }

    /// <summary>
    /// True while own.hp_frac is no lower than on the first sample after the latest mark labelled args.mark: the release
    /// did no damage, whatever the airframe took before it.
    /// </summary>
    public static Reading HpHeldSinceMark(TraceRecord sample, ConditionScope scope, JsonElement args)
    {
        string mark = args.GetProperty("mark").GetString() ?? "";
        int? from = scope.Since(mark, sample.T);
        if (from is null || !Number(sample, "own.hp_frac", out double now))
        {
            return new Reading(false, double.NegativeInfinity, from is null ? $"no mark {mark} yet" : "no own.hp_frac now");
        }

        for (int i = from.Value; i < scope.Records.Count && scope.Records[i].T <= sample.T; i++)
        {
            if (scope.Records[i].Kind == RecordKinds.Sample && Number(scope.Records[i], "own.hp_frac", out double then))
            {
                return new Reading(now >= then - 1e-6, now - then, $"own.hp_frac {Format.Number(now)} now, {Format.Number(then)} at {mark}");
            }
        }

        return new Reading(false, double.NegativeInfinity, $"no own.hp_frac sample after {mark}");
    }

    static bool Number(TraceRecord record, string path, out double value)
    {
        value = 0;
        if (!record.Fields.TryGetValue(path, out var raw)) return false;
        switch (raw)
        {
            case double d: value = d; return true;
            case long l: value = l; return true;
            case int n: value = n; return true;
            default: return false;
        }
    }
}
