using System;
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
        [Serializable]
        private sealed class PraetorQuadrant
        {
            public float[] axis, x;
            public float travel;
            public int[] engines;
            public PraetorQuadrantMesh housing, lever;
        }

        [Serializable]
        private sealed class PraetorQuadrantMesh
        {
            public float[] vertices, normals, uvs;
            public int[] trim, ink;
        }

        /// <summary>
        /// Six throttle levers, one for each engine, in place of the Centurion's two, on a housing that stands over the
        /// Centurion's. art/cockpit/throttle_quadrant.py makes both. The game turns every lever Cockpit lists with the throttle.
        /// Runs after LetterPraetorCockpit, which makes the lettering the captions wear.
        /// </summary>
        private static void AuthorPraetorQuadrant(GameObject root, List<string> report)
        {
            var quadrant = JsonUtility.FromJson<PraetorQuadrant>(File.ReadAllText(Path.Combine(PraetorBuild.RepositoryRoot, "art/export/throttles.json")));
            var mounts = new[] { FindDeep(root.transform, "throttle_1_mount"), FindDeep(root.transform, "throttle_2_mount") };
            var deck = mounts[0].parent;
            var axis = (mounts[0].localPosition + mounts[1].localPosition) / 2 + Triple(quadrant.axis);
            var old = mounts.Select(m => (Object)m.GetComponentInChildren<Renderer>(true)).ToArray();
            var trim = Load<Material>(SkinFolder + "/Centurion_cockpit_trim.mat");
            var ink = Load<Material>(PraetorFolder + "/" + PraetorMeshPrefix + "cockpit_ink.mat");

            MeshRenderer Place(string name, Transform parent, Mesh mesh)
            {
                var go = new GameObject(name) { layer = old.Cast<Renderer>().First().gameObject.layer };
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterials = mesh.subMeshCount == 2 ? new[] { trim, ink } : new[] { trim };
                renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                renderer.enabled = false; // the camera turns the cockpit's renderers on as it enters
                return renderer;
            }

            var housing = Place("throttle_quadrant", deck, QuadrantMesh("throttle_quadrant", quadrant.housing));
            housing.transform.localPosition = axis;
            var leverMesh = QuadrantMesh("throttle_lever", quadrant.lever);
            var levers = quadrant.engines.Select((engine, i) =>
            {
                var mount = new GameObject("throttle_" + engine + "_mount") { layer = housing.gameObject.layer }.transform;
                mount.SetParent(deck, false);
                mount.localPosition = axis + quadrant.x[i] * Vector3.right;
                mount.localRotation = Quaternion.Euler(-quadrant.travel / 2, 0, 0); // idle; the game turns the lever forward from here
                return Place("throttle_" + engine, mount, leverMesh);
            }).ToArray();

            var cockpit = new SerializedObject(root.GetComponentInChildren(GameType("Cockpit"), true));
            var throttles = Prop(cockpit, "throttles");
            throttles.arraySize = levers.Length;
            for (var i = 0; i < levers.Length; i++)
            {
                var throttle = throttles.GetArrayElementAtIndex(i);
                throttle.FindPropertyRelative("rotation").boolValue = true;
                throttle.FindPropertyRelative("motion").boolValue = false;
                throttle.FindPropertyRelative("transform").objectReferenceValue = levers[i].transform;
                throttle.FindPropertyRelative("range").floatValue = quadrant.travel;
            }
            cockpit.ApplyModifiedPropertiesWithoutUndo();

            var aircraft = new SerializedObject(root.GetComponent(GameType("Aircraft")));
            var listed = Prop(aircraft, "cockpitRenderers");
            var drawn = Enumerable.Range(0, listed.arraySize).Select(i => listed.GetArrayElementAtIndex(i).objectReferenceValue)
                .Except(old).Append(housing).Concat(levers).ToArray();
            if (drawn.Length != listed.arraySize - old.Length + 1 + levers.Length)
                throw new InvalidDataException("The cockpit does not list the Centurion's two throttles");
            listed.arraySize = drawn.Length;
            for (var i = 0; i < drawn.Length; i++)
                listed.GetArrayElementAtIndex(i).objectReferenceValue = drawn[i];
            aircraft.ApplyModifiedPropertiesWithoutUndo();
            foreach (var mount in mounts)
                Object.DestroyImmediate(mount.gameObject);
            report.Add($"throttle quadrant: levers for engines {string.Join(", ", quadrant.engines)} from the left at {axis}, "
                + $"{(housing.GetComponent<MeshFilter>().sharedMesh.triangles.Length + levers.Length * leverMesh.triangles.Length) / 3} triangles");
        }

        private static Mesh QuadrantMesh(string name, PraetorQuadrantMesh source)
        {
            var mesh = new Mesh
            {
                name = PraetorMeshPrefix + name,
                vertices = Enumerable.Range(0, source.vertices.Length / 3).Select(i => Triple(source.vertices, i)).ToArray(),
                normals = Enumerable.Range(0, source.normals.Length / 3).Select(i => Triple(source.normals, i)).ToArray(),
                uv = Enumerable.Range(0, source.uvs.Length / 2).Select(i => new Vector2(source.uvs[2 * i], source.uvs[2 * i + 1])).ToArray(),
                subMeshCount = source.ink.Length > 0 ? 2 : 1,
            };
            mesh.SetTriangles(source.trim, 0);
            if (source.ink.Length > 0) mesh.SetTriangles(source.ink, 1);
            mesh.RecalculateTangents();
            mesh.RecalculateBounds();
            return SaveAsset(mesh, PraetorFolder + "/" + mesh.name + ".asset");
        }
    }
}
