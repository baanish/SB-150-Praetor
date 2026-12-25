namespace Praetor
{
    /// <summary>
    /// The mod's names and the numbers its plugin and its Unity author share. This file compiles into both, so each is
    /// written once.
    /// </summary>
    public static class PraetorSpec
    {
        public const string Name = "SB-150 Praetor";
        public const string Code = "SB-150";
        public const string Version = "0.1.1";

        /// <summary>The mod folder, the bundle and the BepInEx id's last part.</summary>
        public const string ModName = "praetor";
        public const string Guid = "baanish." + ModName;

        /// <summary>AircraftDefinition.jsonKey. Saved missions hold it, and every rack key starts with it: it never changes after a release.</summary>
        public const string JsonKey = "baanish_" + ModName;
        public const string LeftLaserKey = JsonKey + "_laser_l";
        public const string RightLaserKey = JsonKey + "_laser_r";

        /// <summary>What the key of every PAB-80LR rack starts with. Only players carry them (see PlayersOnlyRacks).</summary>
        public const string PlayersOnlyRackKey = JsonKey + "_pab80lr_";

        /// <summary>UnitDefinition.jsonKey of the one stock hangar the folded wing fits.</summary>
        public const string HangarKey = "hangar_large1";

        /// <summary>Lifting and drag areas, masses and strengths over the Centurion's.</summary>
        public const float AreaScale = 2.925f;
        public const int BayCount = 4;

        /// <summary>A pod's reach against missiles, the longer of its two, in metres.</summary>
        public const float LaserRange = 15000f;

        /// <summary>The prefab child whose materials pair each livery with the Centurion's (see NoseLivery).</summary>
        public const string LiveryPairsNode = "livery_pairs";
        public const string CenturionSkin = "Centurion_skin";
    }
}
