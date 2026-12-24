using System.Collections.Generic;
using System.IO;
using System.Linq;
using Blueprinter;
using UnityEditor;
using UnityEngine;
using UnityEngine.Video;
using Object = UnityEngine.Object;

namespace Centurion.Editor
{
    public static partial class CenturionAuthor
    {
        private const string PraetorBootFolder = PraetorFolder + "/Boot";
        private const string PraetorBootVideoPath = PraetorBootFolder + "/Praetor_BootVideo.webm";
        // Written out: the game's {platform_name} turns the spaces and hyphens of the aircraft's name into underscores. The boot
        // column is as wide as its title, so a shorter one would cut off the lines below it.
        private const string PraetorBootTitle = "PRAETOR/OS 1.0 // <b>SB-150 PRAETOR</b>";
        private const string PraetorBootChecks =
            "SPAN DRIVE  OK     BAYS 1-4   OK\nENG 1-6     OK     NOSE RADAR {radar_status}\nLASERS      OK     ECM        {jammer_status}";

        /// <summary>
        /// The Centurion's boot screen (CenturionAuthor.Boot.cs) with the Praetor's title, checks and clip. The clip is
        /// art/export/boot, drawn by art/textures/boot_video.py. Runs once AuthorPraetorLasers has saved the tac screen.
        /// </summary>
        private static void AuthorPraetorBoot(List<string> report)
        {
            var sequence = PraetorCopy(Load<Object>(BootSequencePath), PraetorFolder + "/Praetor_BootSequence.asset");
            var so = new SerializedObject(sequence);
            Prop(so, "bootTitleText").stringValue = PraetorBootTitle;
            var steps = Prop(so, "sequence");
            var checks = Enumerable.Range(0, steps.arraySize).Select(i => steps.GetArrayElementAtIndex(i).FindPropertyRelative("text"))
                .Single(text => text.stringValue.Contains("{radar_status}"));
            checks.stringValue = PraetorBootChecks;
            so.ApplyModifiedPropertiesWithoutUndo();

            BlueprinterAssets.EnsureFolder(PraetorBootFolder);
            File.Copy(Path.Combine(PraetorBuild.RepositoryRoot, "art/export/boot", Path.GetFileName(PraetorBootVideoPath)), PraetorBootVideoPath, true);
            AssetDatabase.ImportAsset(PraetorBootVideoPath, ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate);
            var importer = (VideoClipImporter)AssetImporter.GetAtPath(PraetorBootVideoPath);
            var settings = importer.defaultTargetSettings;
            if (settings.enableTranscoding)
            {
                settings.enableTranscoding = false;
                importer.defaultTargetSettings = settings;
                importer.SaveAndReimport();
            }

            var screen = Load<GameObject>(TacScreenPath.Replace(ModFolder + "/Centurion_", PraetorFolder + "/Praetor_"));
            Set(screen.GetComponentsInChildren(GameType("BootHandler"), true).Single(), "bootSequence", sequence);
            Set(screen.GetComponentsInChildren<VideoPlayer>(true).Single(), "m_VideoClip", Load<VideoClip>(PraetorBootVideoPath));
            PrefabUtility.SavePrefabAsset(screen);
            report.Add($"boot: {sequence.name} and {Path.GetFileName(PraetorBootVideoPath)} on {screen.name}");
        }
    }
}
