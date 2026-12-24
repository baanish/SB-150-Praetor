using System;
using System.IO;
using System.Linq;
using Praetor;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        /// <summary>
        /// The cockpit's engine page with all six engines: the Centurion's two gauges and four copies, in two columns, one
        /// for each wing, numbered down them. The page is only 215 x 252 pixels of the screen's texture, which
        /// leaves no room for the dials' captions: thrust is on the left, and RPM, in percent, on the right.
        /// </summary>
        private static void DrawPraetorEnginePage(GameObject root)
        {
            var path = AssetDatabase.GetAssetPath(Prop(new SerializedObject(root.GetComponentsInChildren(GameType("Cockpit"), true).Single()), "tacScreenUIPrefab").objectReferenceValue);
            if (!path.StartsWith(PraetorFolder + "/", StringComparison.Ordinal)) throw new InvalidDataException("The engine page is not the Praetor's own: " + path);
            EditPrefab(path, screen =>
            {
                var gauges = screen.GetComponentsInChildren(GameType("EngineTelemetry"), true)
                    .OrderBy(g => Prop(new SerializedObject(g), "engineName").stringValue, StringComparer.Ordinal).ToArray();
                if (gauges.Length != 2) throw new InvalidDataException($"The Centurion's engine page has {gauges.Length} gauges, not 2");
                var page = (RectTransform)gauges[0].transform.parent;
                RemoveLayout(page);
                // All copies first, while the gauge they copy still has the Centurion's layout.
                gauges = gauges.Concat(Enumerable.Range(3, 4).Select(_ => Object.Instantiate(gauges[0].gameObject, page).GetComponent(gauges[0].GetType())).ToArray()).ToArray();
                for (var engine = 1; engine <= 6; engine++)
                {
                    var gauge = gauges[engine - 1];
                    gauge.name = "eng" + engine;
                    var so = new SerializedObject(gauge);
                    Prop(so, "engineName").stringValue = "engine" + engine;
                    so.ApplyModifiedPropertiesWithoutUndo();
                    var number = PraetorEngineNumber(engine);
                    int column = (number - 1) / 3, row = (number - 1) % 3;
                    var cell = (RectTransform)gauge.transform;
                    cell.anchorMin = new Vector2(column / 2f, (2 - row) / 3f);
                    cell.anchorMax = new Vector2((column + 1) / 2f, (3 - row) / 3f);
                    cell.anchoredPosition = Vector2.zero;
                    cell.sizeDelta = -Vector2.one;
                    DrawPraetorEngine(cell, so, number);
                }
            });
        }

        /// <summary>Places are in the page's units from the middle of the engine's 94 x 76 cell.</summary>
        private static void DrawPraetorEngine(RectTransform cell, SerializedObject gauge, int number)
        {
            RemoveLayout(cell);
            Component Part(string field) => (Component)Prop(gauge, field).objectReferenceValue;
            void Place(Transform t, float x, float y, float width, float height)
            {
                var rect = (RectTransform)t;
                rect.SetParent(cell, false);
                rect.anchorMin = rect.anchorMax = rect.pivot = new Vector2(0.5f, 0.5f);
                rect.localScale = Vector3.one;
                rect.anchoredPosition = new Vector2(x, y);
                rect.sizeDelta = new Vector2(width, height);
            }
            void Text(Component text, float x, float y, float width, float size)
            {
                Place(text.transform, x, y, width, size);
                var so = new SerializedObject(text);
                Prop(so, "m_fontSize").floatValue = Prop(so, "m_fontSizeBase").floatValue = size;
                Prop(so, "m_HorizontalAlignment").intValue = 2; // centred
                Prop(so, "m_TextWrappingMode").intValue = 0;
                so.ApplyModifiedPropertiesWithoutUndo();
            }

            void Dial(string needle, float x)
            {
                var dial = Part(needle).transform.parent;
                var size = ((RectTransform)dial).sizeDelta;
                Place(dial, x, 5, size.x, size.y);
                dial.localScale = Vector3.one * (42 / size.x);
            }

            var status = Part("statusDisplay");
            var title = status.transform.parent.GetComponent(status.GetType());
            SetText(title, "ENG " + number);
            Text(title, 0, 31, 92, 14);
            Text(Part("thrustGauge.reading"), -23, -21, 46, 13);
            Text(Part("rpmGauge.reading"), 23, -21, 46, 13);
            Text(status, 0, -32.5f, 92, 11);
            Dial("thrustGauge.needle", -23);
            Dial("rpmGauge.needle", 23);
            Part("thrustGauge.title").gameObject.SetActive(false);
            Part("rpmGauge.title").gameObject.SetActive(false);
        }

        private static void RemoveLayout(Transform t) => Object.DestroyImmediate(t.GetComponents<Component>().Single(c => c.GetType().Name.EndsWith("LayoutGroup")));
    }
}
