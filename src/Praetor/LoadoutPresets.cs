using System;
using System.Collections.Generic;
using System.Linq;
using HarmonyLib;
using NuclearOption.Networking;
using NuclearOption.SavedMission;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace Praetor;

/// <summary>
/// The Loadout row on the aircraft selection menu: the Praetor's standard loadouts, which the game itself gives only to
/// AI aircraft. It is a copy of the Livery row above it. Picking one sets every bay as if by hand, keeping the livery, and
/// the fuel unless the loadout is too heavy for that much; the next pick gives that fuel back. The row reads Custom while the
/// bays match none. It offers disabled loadouts too: the AI never draws those, so they are the players' own. It leaves out
/// one the player could not fly from this airbase by picking its weapons by hand.
/// </summary>
[HarmonyPatch(typeof(LoadoutSelector), nameof(LoadoutSelector.AssignAircraft))]
sealed class LoadoutPresets : MonoBehaviour
{
    const string CustomOption = "Custom";

    LoadoutSelector menu = null!;
    TMP_Dropdown liveries = null!, dropdown = null!;
    Slider fuel = null!;
    Aircraft aircraft = null!;
    StandardLoadout[] presets = Array.Empty<StandardLoadout>();
    // Static, because the game keeps the fuel level too when the menu closes.
    static float playerFuel, pickedFuel;
    bool fuelMoved;

    static void Postfix(LoadoutSelector __instance, Aircraft aircraft, FactionHQ hq, Airbase airbase, TMP_Dropdown ___liveryDropdown, Slider ___fuelLevel)
    {
        Transform liveryRow = ___liveryDropdown.transform.parent;
        var row = liveryRow.parent.GetComponentInChildren<LoadoutPresets>(true);
        bool praetor = aircraft.definition.jsonKey == PraetorSpec.JsonKey;
        if (row == null)
        {
            if (!praetor) return;
            row = AddRow((RectTransform)liveryRow);
            row.menu = __instance;
            row.liveries = ___liveryDropdown;
            row.fuel = ___fuelLevel;
            // Only the player's own moves come here: the game sets the slider without telling.
            row.fuel.onValueChanged.AddListener(_ => row.fuelMoved = true);
            __instance.onLoadoutChange += row.ShowCurrent;
        }
        row.gameObject.SetActive(praetor);
        if (praetor) row.Offer(aircraft, hq, airbase);
    }

    static LoadoutPresets AddRow(RectTransform liveryRow)
    {
        RectTransform copy = Instantiate(liveryRow, liveryRow.parent);
        copy.name = "PresetSelector";
        copy.anchoredPosition += Vector2.down * liveryRow.rect.height;
        var row = copy.gameObject.AddComponent<LoadoutPresets>();
        row.dropdown = copy.GetComponentInChildren<TMP_Dropdown>(true);
        row.dropdown.name = "PresetDropdown";
        copy.GetComponentsInChildren<TMP_Text>(true).First(text => text.transform.parent == copy).text = "Loadout";
        // The copied event still calls the livery's handlers.
        row.dropdown.onValueChanged = new TMP_Dropdown.DropdownEvent();
        row.dropdown.onValueChanged.AddListener(row.Pick);
        return row;
    }

    void Offer(Aircraft preview, FactionHQ hq, Airbase airbase)
    {
        aircraft = preview;
        fuelMoved = false; // the menu has just put the slider back where it was last saved
        presets = aircraft.definition.aircraftParameters.StandardLoadouts
            .Where(preset => Allowed(preset.loadout, hq, airbase)).ToArray();
        dropdown.ClearOptions();
        dropdown.AddOptions(presets.Select(preset => preset.Name).Prepend(CustomOption).ToList());
        ShowCurrent();
    }

    // StandardLoadout.AllowedByHQ is the AI's rule: it knows neither the player's rank nor the airbase's own warheads.
    bool Allowed(Loadout loadout, FactionHQ hq, Airbase airbase)
    {
        GameManager.GetLocalPlayer(out Player player);
        int warheads = 0;
        for (int bay = 0; bay < PraetorSpec.BayCount; bay++)
        {
            HardpointSet set = aircraft.weaponManager.hardpointSets[bay];
            WeaponMount mount = loadout.mounts[bay].WeaponMount;
            if (!WeaponChecker.MountAllowedHQ(mount, hq) || !WeaponChecker.MountAllowedAirbase(mount, airbase)
                || !WeaponChecker.MountAllowedNuclear(mount, set, airbase, player, hq)) return false;
            warheads += WeaponChecker.GetMountWarheads(mount, set);
        }
        return warheads == 0 || warheads <= airbase.GetWarheads();
    }

    void Pick(int option)
    {
        if (option > 0)
        {
            StandardLoadout preset = presets[option - 1];
            // A slider still at the last pick's level is the player's own only if they moved it there.
            if (fuelMoved || fuel.value != pickedFuel) playerFuel = fuel.value;
            fuelMoved = false;
            pickedFuel = Mathf.Min(playerFuel, preset.FuelRatio);
            // The game's own way back to the loadout a player last left the menu with.
            GameManager.aircraftCustomization[aircraft.definition] =
                new AircraftCustomization(preset.loadout.Clone(), pickedFuel, liveries.value);
            menu.LoadDefaults();
        }
        ShowCurrent();
    }

    void ShowCurrent()
    {
        if (!gameObject.activeSelf || aircraft == null) return;
        List<Loadout.Mount> fitted = menu.GenerateLoadoutFromDropdowns().mounts;
        // Only the bays: the pods come with every loadout.
        dropdown.SetValueWithoutNotify(1 + Array.FindIndex(presets, preset => Enumerable.Range(0, PraetorSpec.BayCount)
            .All(bay => preset.loadout.mounts[bay].WeaponMount == fitted[bay].WeaponMount)));
    }
}
