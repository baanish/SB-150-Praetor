using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;

namespace Centurion.Editor
{
    /// <summary>
    /// The aircraft seen from above, drawn from its own prefab in the line style of the Centurion's
    /// art/blender/status_silhouette.py: light grey on transparent, which the game tints. Places are metres in the aircraft's
    /// frame, x to the right wing and y to the nose.
    /// </summary>
    internal sealed class PraetorTopView
    {
        private const int Supersample = 4;
        private const byte Grey = 207;

        private sealed class Piece
        {
            public int Part;
            public Vector3[] Points;
            public int[] Triangles;
        }

        private readonly List<string> names = new List<string>();
        private readonly List<Piece> pieces = new List<Piece>();

        public IEnumerable<string> Parts => names;

        /// <summary>One visible mesh of a part, its points in the aircraft's frame.</summary>
        public void Add(string part, Vector3[] points, int[] triangles)
        {
            if (!names.Contains(part)) names.Add(part);
            pieces.Add(new Piece { Part = names.IndexOf(part), Points = points, Triangles = triangles });
        }

        public Rect Footprint(Func<string, bool> shown, float margin = 0)
        {
            var points = pieces.Where(p => shown(names[p.Part])).SelectMany(p => p.Points).ToArray();
            return Rect.MinMaxRect(points.Min(v => v.x) - margin, points.Min(v => v.z) - margin, points.Max(v => v.x) + margin, points.Max(v => v.z) + margin);
        }

        /// <summary>A part's outboard end on the right: its largest x, and the middle of what lies within 1 cm of it.</summary>
        public Vector2 OutboardEnd(string part)
        {
            var points = pieces.Where(p => names[p.Part] == part).SelectMany(p => p.Points).ToArray();
            var x = points.Max(v => v.x);
            return new Vector2(x, points.Where(v => v.x > x - 0.01f).Average(v => v.z));
        }

        /// <summary>The outline and the lines between parts. Radii are in quarter pixels.</summary>
        public Picture Lines(Rect metres, float pxPerM, Func<string, bool> shown, int outline, int inner)
        {
            var picture = new Picture(metres, pxPerM);
            Edges(Ids(picture, shown), picture, out var silhouette, out var seams);
            picture.Stroke(seams, inner, 0.8f);
            picture.Stroke(silhouette, outline, 1f);
            return picture;
        }

        /// <summary>A part's whole shape, filled, with nothing in front of it.</summary>
        public Picture Filled(Rect metres, float pxPerM, string part)
        {
            var picture = new Picture(metres, pxPerM);
            var ids = Ids(picture, name => name == part);
            for (var i = 0; i < ids.Length; i++) picture.Cover[i] = ids[i] < 0 ? 0 : 1;
            return picture;
        }

        /// <summary>The topmost part at each fine pixel, -1 where there is none; row 0 is the tail end.</summary>
        private int[] Ids(Picture picture, Func<string, bool> shown)
        {
            int wide = picture.Wide, high = picture.High;
            var scale = picture.PxPerM * Supersample;
            var ids = Enumerable.Repeat(-1, wide * high).ToArray();
            var heights = Enumerable.Repeat(float.NegativeInfinity, wide * high).ToArray();
            foreach (var piece in pieces.Where(p => shown(names[p.Part])))
                for (var t = 0; t < piece.Triangles.Length; t += 3)
                {
                    Vector3 At(int corner)
                    {
                        var v = piece.Points[piece.Triangles[t + corner]];
                        return new Vector3((v.x - picture.Metres.xMin) * scale - 0.5f, (v.z - picture.Metres.yMin) * scale - 0.5f, v.y);
                    }
                    Vector3 a = At(0), b = At(1), c = At(2);
                    var area = (b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y);
                    if (Mathf.Abs(area) < 1e-6f) continue;
                    var x1 = Mathf.Min(wide - 1, Mathf.FloorToInt(Mathf.Max(a.x, b.x, c.x)));
                    var y1 = Mathf.Min(high - 1, Mathf.FloorToInt(Mathf.Max(a.y, b.y, c.y)));
                    for (var y = Mathf.Max(0, Mathf.CeilToInt(Mathf.Min(a.y, b.y, c.y))); y <= y1; y++)
                        for (var x = Mathf.Max(0, Mathf.CeilToInt(Mathf.Min(a.x, b.x, c.x))); x <= x1; x++)
                        {
                            var u = ((x - a.x) * (c.y - a.y) - (c.x - a.x) * (y - a.y)) / area;
                            var v = ((b.x - a.x) * (y - a.y) - (x - a.x) * (b.y - a.y)) / area;
                            if (u < 0 || v < 0 || u + v > 1) continue;
                            var height = a.z + u * (b.z - a.z) + v * (c.z - a.z);
                            var i = y * wide + x;
                            if (height <= heights[i]) continue;
                            heights[i] = height;
                            ids[i] = piece.Part;
                        }
                }
            return ids;
        }

        private static void Edges(int[] ids, Picture picture, out bool[] silhouette, out bool[] seams)
        {
            silhouette = new bool[ids.Length];
            seams = new bool[ids.Length];
            for (var y = 0; y < picture.High - 1; y++)
                for (var x = 0; x < picture.Wide - 1; x++)
                {
                    var i = y * picture.Wide + x;
                    foreach (var j in new[] { i + 1, i + picture.Wide })
                    {
                        if (ids[i] == ids[j]) continue;
                        if (ids[i] < 0 || ids[j] < 0) silhouette[i] = true;
                        else seams[i] = true;
                    }
                }
        }

        internal sealed class Picture
        {
            /// <summary>What the picture covers, grown to whole pixels.</summary>
            public readonly Rect Metres;
            public readonly float PxPerM;
            /// <summary>Pixels at four times the picture's own.</summary>
            public readonly int Wide, High;
            public readonly float[] Cover;

            public Picture(Rect metres, float pxPerM)
            {
                PxPerM = pxPerM;
                int w = Mathf.CeilToInt(metres.width * pxPerM - 1e-3f), h = Mathf.CeilToInt(metres.height * pxPerM - 1e-3f);
                Metres = new Rect(metres.position, new Vector2(w, h) / pxPerM);
                Wide = w * Supersample;
                High = h * Supersample;
                Cover = new float[Wide * High];
            }

            public void Stroke(bool[] line, int radius, float alpha)
            {
                for (var i = 0; i < line.Length; i++)
                {
                    if (!line[i]) continue;
                    int x = i % Wide, y = i / Wide;
                    for (var v = Mathf.Max(0, y - radius); v <= Mathf.Min(High - 1, y + radius); v++)
                        for (var u = Mathf.Max(0, x - radius); u <= Mathf.Min(Wide - 1, x + radius); u++)
                            if ((u - x) * (u - x) + (v - y) * (v - y) <= radius * radius) Cover[v * Wide + u] = Mathf.Max(Cover[v * Wide + u], alpha);
                }
            }

            public void Save(string path)
            {
                int w = Wide / Supersample, h = High / Supersample;
                var pixels = new Color32[w * h];
                for (var i = 0; i < pixels.Length; i++)
                {
                    float sum = 0;
                    for (var y = 0; y < Supersample; y++)
                        for (var x = 0; x < Supersample; x++)
                            sum += Cover[(i / w * Supersample + y) * Wide + i % w * Supersample + x];
                    pixels[i] = new Color32(Grey, Grey, Grey, (byte)Mathf.RoundToInt(255 * sum / (Supersample * Supersample)));
                }
                var texture = new Texture2D(w, h, TextureFormat.RGBA32, false);
                try
                {
                    texture.SetPixels32(pixels);
                    File.WriteAllBytes(path, texture.EncodeToPNG());
                }
                finally { UnityEngine.Object.DestroyImmediate(texture); }
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport);
            }
        }
    }
}
