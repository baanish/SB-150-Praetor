#if PRAETOR_DEV
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using UnityEngine;
using UnityEngine.Rendering;

namespace Praetor;

/// <summary>
/// The least distance between a falling store and its bay's doors over the flight, for the tests: the doors have
/// no colliders, so a store that swept through one would do no damage. Measured across the aircraft, where the doors'
/// outlines and the store's box are both seen end on, so it never reads more than the true gap. Zero is contact.
/// </summary>
sealed class BayDoorGaps : MonoBehaviour
{
    const float BelowBayM = 12f;
    /// <summary>An aircraft that first shows this near the Praetor is a drone it released: the tests fly it alone.</summary>
    const float DroneRangeM = 40f;
    static readonly AccessTools.FieldRef<BayDoor, float> DoorOpenAmount = AccessTools.FieldRefAccess<BayDoor, float>("openAmount");
    static readonly AccessTools.FieldRef<MountedMissile, bool> Fired = AccessTools.FieldRefAccess<MountedMissile, bool>("fired");
    static readonly AccessTools.FieldRef<MountedUnit, bool> DroneFired = AccessTools.FieldRefAccess<MountedUnit, bool>("fired");

    sealed class Leaf
    {
        internal BayDoor Door = null!;
        internal Transform Mesh = null!;
        internal Vector3[] Vertices = null!;
        internal int[] Edges = null!;
        /// <summary>The vertices and their box in the aircraft's frame, taken once a physics step.</summary>
        internal Vector3[] Points = null!;
        internal Bounds Box;
    }

    sealed class Bay
    {
        internal Transform Hardpoint = null!;
        internal Leaf[] Leaves = null!;
        internal float Gap = float.PositiveInfinity;
        /// <summary>The same with the doors at rest, so without the stores that leave while they still open.</summary>
        internal float OpenGap = float.PositiveInfinity;
        internal int Stores;
        internal bool Open;
    }

    Aircraft aircraft = null!;
    Bay[] bays = null!;
    readonly HashSet<Unit> seen = new();
    static readonly Dictionary<Mesh, Vector3[]> StoreVertices = new();
    static int unreadable;

    internal static BayDoorGaps Of(Aircraft aircraft)
    {
        if (aircraft.TryGetComponent(out BayDoorGaps gaps)) return gaps;
        gaps = aircraft.gameObject.AddComponent<BayDoorGaps>();
        gaps.aircraft = aircraft;
        gaps.bays = aircraft.weaponManager.hardpointSets.Take(PraetorSpec.BayCount).Select(set => new Bay
        {
            Hardpoint = set.hardpoints[0].transform,
            Leaves = set.hardpoints[0].bayDoors.SelectMany(door => door.GetComponentsInChildren<MeshFilter>()
                .Where(filter => !filter.name.EndsWith("_lod1")).Select(filter => new Leaf
                {
                    Door = door,
                    Mesh = filter.transform,
                    Vertices = filter.sharedMesh.vertices,
                    Edges = Edges(filter.sharedMesh.triangles),
                    Points = new Vector3[filter.sharedMesh.vertexCount],
                })).ToArray(),
        }).ToArray();
        return gaps;
    }

    internal void Read(Dictionary<string, object> state)
    {
        state["store_meshes_measured_by_box"] = unreadable;
        for (int i = 0; i < bays.Length; i++)
        {
            state[$"bay_{i + 1}_stores_dropped"] = bays[i].Stores;
            if (bays[i].Stores > 0) state[$"bay_{i + 1}_door_gap_m"] = bays[i].Gap;
            if (bays[i].OpenGap < float.PositiveInfinity) state[$"bay_{i + 1}_open_door_gap_m"] = bays[i].OpenGap;
        }
    }

    /// <summary>
    /// A mesh's own points, from the graphics card where the game keeps no copy, or its box's corners where that fails too,
    /// which only widens the store.
    /// </summary>
    static Vector3[] Vertices(Mesh mesh)
    {
        if (StoreVertices.TryGetValue(mesh, out Vector3[] vertices)) return vertices;
        Bounds box = mesh.bounds;
        Vector3[]? shape = mesh.isReadable ? mesh.vertices : FromGraphicsCard(mesh);
        vertices = shape ?? Enumerable.Range(0, 8).Select(corner => box.center + Vector3.Scale(box.extents, new Vector3((corner & 1) * 2 - 1, (corner & 2) - 1, (corner & 4) / 2 - 1))).ToArray();
        if (shape == null) unreadable++;
        return StoreVertices[mesh] = vertices;
    }

    static Vector3[]? FromGraphicsCard(Mesh mesh)
    {
        if (mesh.GetVertexAttributeFormat(VertexAttribute.Position) != VertexAttributeFormat.Float32) return null;
        int stream = mesh.GetVertexAttributeStream(VertexAttribute.Position), offset = mesh.GetVertexAttributeOffset(VertexAttribute.Position);
        using GraphicsBuffer buffer = mesh.GetVertexBuffer(stream);
        var bytes = new byte[buffer.count * buffer.stride];
        buffer.GetData(bytes);
        var points = Enumerable.Range(0, mesh.vertexCount).Select(i => i * buffer.stride + offset)
            .Select(at => new Vector3(System.BitConverter.ToSingle(bytes, at), System.BitConverter.ToSingle(bytes, at + 4), System.BitConverter.ToSingle(bytes, at + 8))).ToArray();
        // An unfilled buffer reads as zeros, which would pass for a store with no size.
        Bounds read = GeometryUtility.CalculateBounds(points, Matrix4x4.identity);
        return (read.size - mesh.bounds.size).magnitude < 0.01f + 0.01f * mesh.bounds.size.magnitude ? points : null;
    }

    static int[] Edges(int[] triangles)
    {
        var edges = new HashSet<(int, int)>();
        for (int i = 0; i < triangles.Length; i += 3)
            for (int k = 0; k < 3; k++)
            {
                int a = triangles[i + k], b = triangles[i + (k + 1) % 3];
                edges.Add(a < b ? (a, b) : (b, a));
            }
        return edges.SelectMany(edge => new[] { edge.Item1, edge.Item2 }).ToArray();
    }

    void FixedUpdate()
    {
        foreach (Bay bay in bays)
        {
            bay.Open = bay.Leaves.Any(leaf => DoorOpenAmount(leaf.Door) > 0f);
            if (!bay.Open) continue;
            foreach (Leaf leaf in bay.Leaves) Place(leaf);
            foreach (MountedMissile store in bay.Hardpoint.GetComponentsInChildren<MountedMissile>())
                if (Fired(store)) Measure(bay, store.transform);
            foreach (MountedUnit drone in bay.Hardpoint.GetComponentsInChildren<MountedUnit>())
                if (DroneFired(drone)) Measure(bay, drone.transform);
        }
        if (!bays.Any(bay => bay.Open)) return;
        IEnumerable<Unit> missiles = FindObjectsByType<Missile>(FindObjectsSortMode.None).Where(missile => missile.owner == aircraft);
        IEnumerable<Unit> drones = UnitRegistry.allAircraft.Where(other => other != null && other != aircraft &&
            (seen.Contains(other) || FastMath.InRange(other.transform.position, aircraft.transform.position, DroneRangeM)));
        foreach (Unit store in missiles.Concat(drones))
        {
            Vector3 place = aircraft.transform.InverseTransformPoint(store.transform.position);
            Bay bay = bays.OrderBy(b => Mathf.Abs(aircraft.transform.InverseTransformPoint(b.Hardpoint.position).z - place.z)).First();
            if (seen.Add(store)) bay.Stores++;
            if (bay.Open && aircraft.transform.InverseTransformPoint(bay.Hardpoint.position).y - place.y < BelowBayM) Measure(bay, store.transform);
        }
    }

    void Place(Leaf leaf)
    {
        Matrix4x4 place = aircraft.transform.worldToLocalMatrix * leaf.Mesh.localToWorldMatrix;
        for (int i = 0; i < leaf.Points.Length; i++) leaf.Points[i] = place.MultiplyPoint3x4(leaf.Vertices[i]);
        leaf.Box = GeometryUtility.CalculateBounds(leaf.Points, Matrix4x4.identity);
    }

    void Measure(Bay bay, Transform store)
    {
        Bounds? box = null;
        foreach (MeshFilter filter in store.GetComponentsInChildren<MeshFilter>())
        {
            if (filter.sharedMesh == null) continue;
            Matrix4x4 toAircraft = aircraft.transform.worldToLocalMatrix * filter.transform.localToWorldMatrix;
            foreach (Vector3 vertex in Vertices(filter.sharedMesh))
            {
                Vector3 point = toAircraft.MultiplyPoint3x4(vertex);
                if (box is { } grown)
                {
                    grown.Encapsulate(point);
                    box = grown;
                }
                else box = new Bounds(point, Vector3.zero);
            }
        }
        if (box is not { } bounds) return;
        foreach (Leaf leaf in bay.Leaves)
        {
            bool open = DoorOpenAmount(leaf.Door) >= 1f;
            // A door farther off than the least gap so far cannot lower it.
            if (Apart(leaf.Box.min, leaf.Box.max, bounds) >= (open ? Mathf.Max(bay.Gap, bay.OpenGap) : bay.Gap)) continue;
            Vector3[] points = leaf.Points;
            for (int i = 0; i < leaf.Edges.Length; i += 2)
            {
                Vector3 a = points[leaf.Edges[i]], b = points[leaf.Edges[i + 1]];
                if (Mathf.Max(a.z, b.z) < bounds.min.z || Mathf.Min(a.z, b.z) > bounds.max.z) continue;
                if (Apart(Vector2.Min(a, b), Vector2.Max(a, b), bounds) >= (open ? Mathf.Max(bay.Gap, bay.OpenGap) : bay.Gap)) continue;
                float gap = Distance(a, b, bounds);
                bay.Gap = Mathf.Min(bay.Gap, gap);
                if (open) bay.OpenGap = Mathf.Min(bay.OpenGap, gap);
            }
        }
    }

    /// <summary>Between two boxes seen from ahead: never more than between anything inside them.</summary>
    static float Apart(Vector2 min, Vector2 max, Bounds box) =>
        Vector2.Max(Vector2.Max(min - (Vector2)box.max, (Vector2)box.min - max), Vector2.zero).magnitude;

    /// <summary>Between a door's edge and the store's box, both seen from ahead.</summary>
    static float Distance(Vector2 a, Vector2 b, Bounds box)
    {
        float enter = 0f, leave = 1f;
        Vector2 along = b - a, min = box.min, max = box.max;
        for (int axis = 0; axis < 2; axis++)
        {
            if (Mathf.Abs(along[axis]) < 1e-6f)
            {
                if (a[axis] < min[axis] || a[axis] > max[axis]) leave = -1f;
                continue;
            }
            float s = (min[axis] - a[axis]) / along[axis], t = (max[axis] - a[axis]) / along[axis];
            enter = Mathf.Max(enter, Mathf.Min(s, t));
            leave = Mathf.Min(leave, Mathf.Max(s, t));
        }
        if (enter <= leave) return 0f;
        float nearest = Mathf.Min(ToBox(a), ToBox(b));
        for (int corner = 0; corner < 4; corner++)
        {
            var point = new Vector2((corner & 1) == 0 ? min.x : max.x, (corner & 2) == 0 ? min.y : max.y);
            float share = along.sqrMagnitude < 1e-12f ? 0f : Mathf.Clamp01(Vector2.Dot(point - a, along) / along.sqrMagnitude);
            nearest = Mathf.Min(nearest, Vector2.Distance(point, a + along * share));
        }
        return nearest;

        float ToBox(Vector2 point) => Vector2.Distance(point, Vector2.Min(Vector2.Max(point, min), max));
    }
}
#endif
