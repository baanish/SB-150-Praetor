using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using Blueprinter;
using Praetor;
using UnityEditor;
using UnityEngine;

namespace Centurion.Editor
{
    /// <summary>
    /// Batch entry point for tools/Build-Praetor.ps1. These files join the Centurion's editor assembly (Praetor.Editor.asmref),
    /// because the author is more of its CenturionAuthor and the build uses its workarounds for the pinned Blueprinter.
    /// </summary>
    public static class PraetorBuild
    {
        /// <summary>Unity names a manifest bundle after this folder, so it cannot share a name with a bundle.</summary>
        private const string BundleCache = "BlueprinterCache/PraetorBundles";
        private const string CenturionBundle = "centurion";
        private const string CenturionFolder = BlueprinterSettings.ModRootFolder + "/" + CenturionBundle;

        /// <summary>The Praetor's checkout: its exports are read from there and the bundle is written there.</summary>
        internal static string RepositoryRoot => Environment.GetEnvironmentVariable("PRAETOR_ROOT")
            ?? throw new InvalidOperationException("Run tools/Build-Praetor.ps1, which sets PRAETOR_ROOT.");

        public static void Build()
        {
            // Blueprinter's build methods log an error and return.
            var errors = new List<string>();
            Application.LogCallback capture = (message, stack, type) =>
            {
                if (type == LogType.Error || type == LogType.Exception || type == LogType.Assert)
                    errors.Add(message + "\n" + stack);
            };
            Application.logMessageReceived += capture;
            try
            {
                Call<object>(typeof(CenturionBuild), "InitializeGameTasks");
                CenturionAuthor.AuthorPraetor();
                AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
                BuildBundle();
            }
            finally
            {
                Application.logMessageReceived -= capture;
            }
            if (errors.Count > 0)
                throw new InvalidOperationException("The build logged " + errors.Count + " errors:\n" + string.Join("\n", errors));
        }

        /// <summary>
        /// Builds the Praetor's bundle beside a Centurion bundle holding the Centurion assets it uses, which makes Unity
        /// store them as references into the bundle named "centurion". That second bundle is thrown away: in the game the
        /// installed Centurion's answers to the name.
        /// </summary>
        private static void BuildBundle()
        {
            var assets = BlueprinterAssets.GetModAssetPaths(PraetorSpec.ModName);
            var included = Call<HashSet<string>>(typeof(ModBuilder), "GetIncludedAssetPaths", (object)assets);
            if (included == null || !PrefabHashWriter.Write(assets))
                throw new InvalidDataException("Blueprinter could not prepare the mod's assets.");
            // Blueprinter fills in the Centurion's stock references from the Centurion's own manifest.
            included.RemoveWhere(IsCenturionAsset);
            var manifest = Call<PatchManifest>(typeof(ModBuilder), "BuildPatchManifest", PraetorSpec.ModName, PraetorSpec.Version, assets, included)
                ?? throw new InvalidDataException("Blueprinter could not resolve the game references.");
            Call<object>(typeof(CenturionBuild), "UseLoaderMemberPaths", manifest);
            const string manifestPath = BlueprinterSettings.GeneratedFolder + "/patch_manifest.json";
            BlueprinterAssets.EnsureFolder(BlueprinterSettings.GeneratedFolder);
            File.WriteAllText(manifestPath, JsonUtility.ToJson(manifest, true), Encoding.UTF8);
            AssetDatabase.ImportAsset(manifestPath, ImportAssetOptions.ForceUpdate);

            var targets = assets.Append(manifestPath).OrderBy(path => path, StringComparer.Ordinal).ToArray();
            var dependencies = AssetDatabase.GetDependencies(targets, true).OrderBy(path => path, StringComparer.Ordinal).ToArray();
            var shared = dependencies.Where(path => IsCenturionAsset(path) && !BlueprinterAssets.IsCodeOrAssemblyFile(path)).ToArray();
            var stock = dependencies.Where(BlueprinterAssets.IsGameAssetPath).ToArray();
            var builds = new[]
            {
                new AssetBundleBuild { assetBundleName = PraetorSpec.ModName, assetNames = targets },
                new AssetBundleBuild { assetBundleName = CenturionBundle, assetNames = shared },
                new AssetBundleBuild { assetBundleName = BlueprinterSettings.GameAssetBundleName, assetNames = stock },
            };
            if (Directory.Exists(BundleCache)) Directory.Delete(BundleCache, true);
            Directory.CreateDirectory(BundleCache);
            if (BuildPipeline.BuildAssetBundles(BundleCache, builds, BuildAssetBundleOptions.None, BuildTarget.StandaloneWindows64) == null)
                throw new InvalidDataException("Unity could not build the bundles.");
            var output = Path.Combine(RepositoryRoot, "build", PraetorSpec.ModName + "_" + PraetorSpec.Version + ".nobp");
            File.Copy(Path.Combine(BundleCache, PraetorSpec.ModName), output, true);
            Debug.Log($"[Praetor] {targets.Length} assets, {shared.Length} used from the Centurion's bundle, {stock.Length} from the game");
            Debug.Log("[Praetor] Build complete: " + output);
        }

        private static bool IsCenturionAsset(string path) => BlueprinterAssets.IsPathUnder(path, CenturionFolder);

        private static T Call<T>(Type owner, string name, params object[] arguments)
        {
            var method = owner.GetMethod(name, BindingFlags.Static | BindingFlags.NonPublic, null, arguments.Select(a => a.GetType()).ToArray(), null)
                ?? throw new MissingMethodException(owner.Name, name);
            return (T)method.Invoke(null, arguments);
        }
    }
}
