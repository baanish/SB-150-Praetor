using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Blueprinter;
using Praetor;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        private const string PraetorOutlineFolder = PraetorFolder + "/Outline";
        /// <summary>The stores page and the damage diagram show this square, centred on the aircraft's origin.</summary>
        private const float PraetorOutlineM = 82f;
        private const int PraetorOutlinePx = 512;
        private static readonly Rect PraetorOutlineFrame = new Rect(-PraetorOutlineM / 2, -PraetorOutlineM / 2, PraetorOutlineM, PraetorOutlineM);
        /// <summary>The wing's half span reaches as far across the span gauges as the Centurion's does.</summary>
        private const float PraetorGaugeScale = 43.57f / 95.08f;
        private const float PraetorSpanPxPerM = 8f;
        /// <summary>The wing display's top edge, in metres out from the centreline and clear of the wing root fairing, which at 5 ran along that edge as a broken line, and how far forward its page shows the fuselage.</summary>
        private const float PraetorWingPageTop = 5.75f, PraetorWingPageFront = 14f;

        /// <summary>One sliding stage of the span gauges, or the body and inner wing they slide out of. Places are metres from the aircraft's origin.</summary>
        private sealed class PraetorSpanPiece
        {
            public string Name;
            public Sprite Sprite;
            public Rect Metres;
            public Vector2 End, Extended;
        }

        /// <summary>The Praetor from above: its outline, each part the game damages, and the pieces of its span gauges.</summary>
        private sealed class PraetorOutline
        {
            public Sprite Whole;
            public readonly Dictionary<string, (Sprite Sprite, Rect Metres)> Parts = new Dictionary<string, (Sprite, Rect)>();
            public readonly List<PraetorSpanPiece> Span = new List<PraetorSpanPiece>();
        }

        private static PraetorOutline DrawPraetorOutline(GameObject root, List<string> report)
        {
            var view = new PraetorTopView();
            var partType = GameType("UnitPart");
            var gearType = GameType("LandingGear");
            foreach (var renderer in root.GetComponentsInChildren<Renderer>())
            {
                var mesh = RenderedMesh(renderer);
                if (mesh == null || !mesh.isReadable || !renderer.enabled || renderer.gameObject.layer == 3 || renderer.name.EndsWith("_lod1")) continue;
                // The prefab stands on its wheels.
                if (renderer.GetComponentInParent(gearType) != null || renderer.name.StartsWith("geardoor_")) continue;
                view.Add(renderer.GetComponentInParent(partType).name, mesh.vertices.Select(renderer.transform.TransformPoint).ToArray(), mesh.triangles);
            }

            BlueprinterAssets.EnsureFolder(PraetorOutlineFolder);
            var outline = new PraetorOutline();
            Sprite Save(PraetorTopView.Picture picture, string name, bool mipmapped = false)
            {
                var path = PraetorOutlineFolder + "/" + name + ".png";
                picture.Save(path);
                return ImportSprite(path, mipmapped);
            }
            const float pxPerM = PraetorOutlinePx / PraetorOutlineM;
            outline.Whole = Save(view.Lines(PraetorOutlineFrame, pxPerM, _ => true, 3, 2), "praetor_top", mipmapped: true);
            foreach (var part in view.Parts)
            {
                var around = view.Footprint(name => name == part, 1 / pxPerM);
                var picture = view.Filled(around, pxPerM, part);
                outline.Parts[part] = (Save(picture, "praetor_part_" + part), picture.Metres);
            }

            void Span(string name, Rect metres, Func<string, bool> shown, string endOf, Vector2 travel, int inner)
            {
                var picture = view.Lines(metres, PraetorSpanPxPerM, shown, 9, inner);
                var end = view.OutboardEnd(endOf);
                outline.Span.Add(new PraetorSpanPiece { Name = name, Sprite = Save(picture, "praetor_span_" + name), Metres = picture.Metres, End = end, Extended = end + travel });
            }
            bool Fixed(string name) => !name.StartsWith("wing_tele");
            var body = view.Footprint(Fixed, 0.4f);
            body.xMin = 0;
            Span("root", body, Fixed, "wing_outer_R", Vector2.zero, 6);
            var slid = Vector2.zero;
            for (var k = 1; k <= 3; k++)
            {
                var stage = "wing_tele" + k + "_R";
                var travel = FindDeep(root.transform, stage + "_extended").position - FindDeep(root.transform, stage).position;
                slid += new Vector2(travel.x, travel.z);
                Span("stage" + k, view.Footprint(name => name == stage, 0.4f), name => name == stage, stage, slid, 6);
            }
            report.Add($"outline: {outline.Parts.Count} parts from above; span gauge tip {outline.Span.Last().End.x:F1} m folded, {outline.Span.Last().Extended.x:F1} m extended");
            return outline;
        }

        /// <summary>The outline on the stores page, with each hardpoint's marker where the hardpoint is.</summary>
        private static void DrawPraetorStoresPage(GameObject root, PraetorOutline outline)
        {
            var path = AssetDatabase.GetAssetPath(Prop(new SerializedObject(root.GetComponentsInChildren(GameType("Cockpit"), true).Single()), "tacScreenUIPrefab").objectReferenceValue);
            EditPrefab(path, screen =>
            {
                // The game hangs the screen's canvas and camera under the cockpit. Its scale would enlarge the canvas but not
                // what the orthographic camera takes in, so every display would show only the middle of its page.
                screen.transform.localScale /= PraetorNoseScale;
                var profile = (RectTransform)FindDeep(screen.transform, "frontProfile");
                Set(ImageOf(profile), "m_Sprite", outline.Whole);
                var perMetre = profile.sizeDelta.x / PraetorOutlineM;
                var sets = Prop(new SerializedObject(root.GetComponentsInChildren(GameType("WeaponManager"), true).Single()), "hardpointSets");
                var rows = Prop(new SerializedObject(screen.GetComponentsInChildren(GameType("PylonIndicator"), true).Single()), "pylonElementSets");
                for (var i = 0; i < sets.arraySize; i++)
                {
                    var hardpoint = (Transform)sets.GetArrayElementAtIndex(i).FindPropertyRelative("hardpoints").GetArrayElementAtIndex(0).FindPropertyRelative("transform").objectReferenceValue;
                    var images = rows.GetArrayElementAtIndex(i).FindPropertyRelative("pylonImages");
                    var marker = Enumerable.Range(0, images.arraySize).Select(k => (RectTransform)((Component)images.GetArrayElementAtIndex(k).objectReferenceValue).transform).Single(t => t.IsChildOf(profile));
                    marker.anchoredPosition = new Vector2(hardpoint.position.x, hardpoint.position.z) * perMetre;
                }
            });
        }

        /// <summary>The cockpit's wing display (CenturionAuthor.AuthorWingDisplay), its page fitted to the longer wing.</summary>
        private static void DrawPraetorWingDisplay(GameObject root, PraetorOutline outline)
        {
            var canvas = (RectTransform)FindDeep(root.transform, "wing_display");
            var page = (RectTransform)canvas.Find("page");
            var plan = (RectTransform)page.Find("plan");
            const float units = SpanGaugeUnitsPerMetre * PraetorGaugeScale;
            DrawPraetorSpan(plan, outline, units);
            var tip = outline.Span.Last();
            var mmPerMetre = (canvas.sizeDelta.y - WingDisplayTipClear) / (tip.Extended.x + tip.Metres.xMax - tip.End.x - PraetorWingPageTop);
            // Aft, as far as the extended wing reaches back, which leaves the tail out.
            var aft = outline.Span.Skip(1).Min(piece => piece.Extended.y + piece.Metres.yMin - piece.End.y);
            var middle = (PraetorWingPageFront + aft) / 2 * mmPerMetre;
            page.sizeDelta = new Vector2((PraetorWingPageFront - aft) * mmPerMetre, 0);
            page.localPosition = new Vector3(middle, 0, 0);
            plan.localScale = Vector3.one * (mmPerMetre / units);
            plan.localPosition = new Vector3(-middle, canvas.sizeDelta.y / 2 + PraetorWingPageTop * mmPerMetre, 0);
        }

        /// <summary>Puts the outline on the Praetor's copies of the HUD's damage diagram and span gauges, which CopyReferencedPrefabs has made.</summary>
        private static void DrawPraetorHud(PraetorOutline outline, List<string> report)
        {
            string Own(string centurionPath) => centurionPath.Replace(ModFolder + "/Centurion_", PraetorFolder + "/Praetor_");
            EditPrefab(Own(HudExtrasPath), hud => DrawPraetorSpan((RectTransform)FindDeep(hud.transform, "wingPivot"), outline, SpanGaugeUnitsPerMetre * PraetorGaugeScale));
            EditPrefab(Own(PhysicalHudExtrasPath), hud =>
            {
                var gauge = hud.GetComponentsInChildren(GameType("NuclearOption.PhysicalHUD.PhysicalWingAngleGauge"), true).Single();
                DrawPraetorPhysicalSpan((Transform)Prop(new SerializedObject(gauge), "wingIcon").objectReferenceValue, outline);
            });
            EditPrefab(Own(StatusDisplayPath), diagram => DrawPraetorDamage(diagram, outline));
            report.Add($"HUD: damage diagram of {outline.Parts.Count} parts and six fire lights, span gauges of {outline.Span.Count - 1} stages");
        }

        private static void EditPrefab(string path, Action<GameObject> edit)
        {
            var contents = PrefabUtility.LoadPrefabContents(path);
            try
            {
                edit(contents);
                PrefabUtility.SaveAsPrefabAsset(contents, path);
            }
            finally { PrefabUtility.UnloadPrefabContents(contents); }
        }

        /// <summary>The flat gauge's plan (CenturionAuthor.AuthorSpanGaugeHud): every image's pivot is on its piece's outboard end.</summary>
        private static void DrawPraetorSpan(RectTransform plan, PraetorOutline outline, float units)
        {
            foreach (var piece in outline.Span)
            {
                var image = (RectTransform)PraetorSpanNode(plan, piece.Name);
                image.pivot = new Vector2((piece.End.x - piece.Metres.xMin) / piece.Metres.width, (piece.End.y - piece.Metres.yMin) / piece.Metres.height);
                image.sizeDelta = piece.Metres.size * units;
                image.localPosition = piece.End * units;
                Set(ImageOf(image), "m_Sprite", piece.Sprite);
                PlacePraetorSpanEnds(plan, piece, piece.End * units, piece.Extended * units);
            }
        }

        /// <summary>The 3D HUD's plan (CenturionAuthor.AuthorPhysicalSpanPlan): a quad under each piece's outboard end.</summary>
        private static void DrawPraetorPhysicalSpan(Transform plan, PraetorOutline outline)
        {
            const float units = PhysicalSpanUnitsPerMetre * PraetorGaugeScale;
            foreach (var piece in outline.Span)
            {
                var part = PraetorSpanNode(plan, piece.Name);
                part.localPosition = piece.End * units;
                var quad = part.Find("quad");
                quad.localPosition = (piece.Metres.center - piece.End) * units;
                quad.localScale = new Vector3(piece.Metres.width * units, piece.Metres.height * units, 1);
                var renderer = quad.GetComponent<MeshRenderer>();
                var material = new Material(renderer.sharedMaterial) { name = "HUDQuad_praetor_span_" + piece.Name };
                material.SetTexture("_BaseMap", piece.Sprite.texture);
                renderer.sharedMaterial = SaveAsset(material, PraetorOutlineFolder + "/" + material.name + ".mat");
                PlacePraetorSpanEnds(plan, piece, piece.End * units, piece.Extended * units);
            }
        }

        /// <summary>A plan's node, which for the third stage and its ends is a copy of the second's.</summary>
        private static Transform PraetorSpanNode(Transform plan, string name)
        {
            var node = plan.Find(name);
            if (node != null) return node;
            node = Object.Instantiate(plan.Find(name.Replace("stage3", "stage2")).gameObject, plan).transform;
            node.name = name;
            return node;
        }

        private static void PlacePraetorSpanEnds(Transform plan, PraetorSpanPiece piece, Vector3 retracted, Vector3 extended)
        {
            if (piece.Name == "root") return;
            PraetorSpanNode(plan, piece.Name + "_retracted").localPosition = retracted;
            PraetorSpanNode(plan, piece.Name + "_extended").localPosition = extended;
        }

        /// <summary>One image for each part, named as the part, which is how the game finds it (PartStatusDisplay.FindPart), and a fire light on each engine.</summary>
        private static void DrawPraetorDamage(GameObject diagram, PraetorOutline outline)
        {
            var frame = (RectTransform)diagram.transform;
            Set(ImageOf(frame), "m_Sprite", outline.Whole);
            void Place(Transform t, string part)
            {
                var (sprite, metres) = outline.Parts[part];
                var image = (RectTransform)t;
                image.sizeDelta = metres.size / PraetorOutlineM * frame.sizeDelta.x;
                image.anchoredPosition = metres.center / PraetorOutlineM * frame.sizeDelta.x;
                Set(ImageOf(image), "m_Sprite", sprite);
            }

            var display = new SerializedObject(diagram.GetComponent(GameType("StatusDisplay")));
            var entries = Prop(display, "statusDisplays");
            var parts = outline.Parts.Keys.OrderBy(name => name, StringComparer.Ordinal).ToArray();
            var images = Enumerable.Range(0, entries.arraySize)
                .Select(i => (Component)entries.GetArrayElementAtIndex(i).FindPropertyRelative("partImage").objectReferenceValue).ToList();
            while (images.Count < parts.Length)
                images.Add(ImageOf(Object.Instantiate(images[0].gameObject, frame).transform));
            if (images.Count > parts.Length) throw new InvalidDataException($"The Praetor shows {parts.Length} parts from above, the Centurion's diagram {images.Count}");
            entries.arraySize = images.Count;
            for (var i = 0; i < parts.Length; i++)
            {
                images[i].name = parts[i];
                Place(images[i].transform, parts[i]);
                var entry = entries.GetArrayElementAtIndex(i);
                entry.FindPropertyRelative("partImage").objectReferenceValue = images[i];
                entry.FindPropertyRelative("redStatusThreshold").floatValue = entries.GetArrayElementAtIndex(0).FindPropertyRelative("redStatusThreshold").floatValue;
            }

            var lights = Prop(display, "failureIndicators");
            var inner = new[] { frame.Find(PraetorFireMessage(1)), frame.Find(PraetorFireMessage(2)) };
            for (var engine = 1; engine <= 6; engine++)
            {
                var number = PraetorEngineNumber(engine);
                var light = inner[(engine - 1) % 2];
                if (engine > 2)
                {
                    light = Object.Instantiate(light.gameObject, frame).transform;
                    lights.InsertArrayElementAtIndex(lights.arraySize);
                    lights.GetArrayElementAtIndex(lights.arraySize - 1).objectReferenceValue = light.gameObject;
                }
                light.name = PraetorFireMessage(number);
                Place(light, "nacelle_" + engine);
                light.SetAsLastSibling();
                // Captions stand in a column below each wing.
                var caption = (RectTransform)light.GetChild(0);
                caption.name = "ENG " + number + " FIRE";
                caption.anchorMin = caption.anchorMax = caption.pivot = new Vector2(0.5f, 0.5f);
                caption.anchoredPosition = new Vector2(engine % 2 == 1 ? -95 : 95, -40 - 15 * ((number - 1) % 3)) - ((RectTransform)light).anchoredPosition;
                var text = caption.GetComponents<Component>().Single(c => c.GetType().Name.StartsWith("Text"));
                var so = new SerializedObject(text);
                var words = so.FindProperty("m_text") ?? Prop(so, "m_Text");
                words.stringValue = caption.name;
                so.ApplyModifiedPropertiesWithoutUndo();
            }
            display.ApplyModifiedPropertiesWithoutUndo();
        }

        private static string PraetorFireMessage(int number) => "ENGINE " + number + " FIRE";
    }
}
