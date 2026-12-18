#!/usr/bin/env python3
"""Static, vanilla-reference, and SpeedDial-patch test suite for Drukhal's Enclave Additions."""

import argparse
import re
import struct
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
BASE_MOD_DIR = ROOT / "enclave-modules/Enclave Modules Mod"
PATCH_MOD_DIR = ROOT / "enclave-modules-speeddial-patch"
STELLARIS_USER_DIR = Path.home() / ".local/share/Paradox Interactive/Stellaris"
BASE_DEV_MOD = STELLARIS_USER_DIR / "mod/em_enclave_additions_dev.mod"
PATCH_DEV_MOD = STELLARIS_USER_DIR / "mod/em_speeddial_patch_dev.mod"
VANILLA_DIR = Path("/home/dukkokun/Games/SteamLibrary/steamapps/common/Stellaris")
SPEEDDIAL_WORKSHOP_DIR = Path("/home/dukkokun/Games/SteamLibrary/steamapps/workshop/content/281990/1649442597")


def iter_mod_script_files(mod_dir: Path) -> list[Path]:
    files: list[Path] = []
    for ext in ("*.txt", "*.gui", "*.gfx"):
        files.extend(mod_dir.rglob(ext))
    desc = mod_dir / "descriptor.mod"
    if desc.is_file():
        files.append(desc)
    return sorted(set(files))


def top_level_keys(directory: Path, encoding: str = "utf-8") -> set[str]:
    keys: set[str] = set()
    if not directory.is_dir():
        return keys
    for path in sorted(directory.glob("*.txt")):
        text = path.read_text(encoding=encoding, errors="ignore")
        keys.update(re.findall(r"^([A-Za-z0-9_]+)\s*=\s*\{", text, re.M))
    return keys


def parse_loc_dir(mod_dir: Path) -> tuple[set[str], list[Path]]:
    keys: set[str] = set()
    ymls = sorted((mod_dir / "localisation").rglob("*.yml"))
    for yml in ymls:
        text = yml.read_bytes().decode("utf-8-sig")
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s == "l_english:":
                continue
            m = re.match(r'^([A-Za-z0-9_.-]+):[0-9]*\s+"(.*)"$', s)
            if m:
                keys.add(m.group(1))
    return keys, ymls


class TestEnclaveAdditions(unittest.TestCase):
    def assert_balanced_script(self, path: Path) -> None:
        depth = 0
        in_str = False
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            i = 0
            while i < len(line):
                ch = line[i]
                if ch == '"' and (i == 0 or line[i - 1] != "\\"):
                    in_str = not in_str
                elif ch == "#" and not in_str:
                    break
                elif not in_str:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        self.assertGreaterEqual(depth, 0, f"Extra '}}' in {path}:{lineno}")
                i += 1
        self.assertFalse(in_str, f"Unclosed quote at EOF in {path}")
        self.assertEqual(depth, 0, f"Unbalanced braces ({depth}) in {path}")

    def test_balanced_braces_and_quotes_both_mods(self) -> None:
        for mod_dir in (BASE_MOD_DIR, PATCH_MOD_DIR):
            files = iter_mod_script_files(mod_dir)
            self.assertGreater(len(files), 0, f"No script files found in {mod_dir}")
            for path in files:
                self.assert_balanced_script(path)

    def test_base_mod_no_gui_or_vanilla_overwrites(self) -> None:
        gui_files = list(BASE_MOD_DIR.rglob("*.gui"))
        self.assertEqual(gui_files, [], f"Base mod must not contain .gui files: {gui_files}")
        for rel in (
            "common/starbase_buildings/00_starbase_buildings.txt",
            "common/starbase_modules/00_waystation_modules.txt",
            "common/on_actions/00_on_actions.txt",
            "common/country_types/00_country_types.txt",
            "common/edicts/00_edicts.txt",
        ):
            self.assertFalse((BASE_MOD_DIR / rel).exists(), f"Base mod overwrites vanilla file: {rel}")

    def test_event_and_cross_reference_integrity(self) -> None:
        event_files = sorted((BASE_MOD_DIR / "events").glob("*.txt"))
        self.assertGreater(len(event_files), 0)

        ev_ids: list[str] = []
        for ef in event_files:
            ev_ids.extend(re.findall(r"^\tid\s*=\s*([a-z0-9_.]+)", ef.read_text(encoding="utf-8"), re.M))
        self.assertEqual(len(ev_ids), len(set(ev_ids)), "Duplicate event IDs detected")
        defined_events = set(ev_ids)

        defined_static_mods = top_level_keys(BASE_MOD_DIR / "common/static_modifiers")
        defined_opinions = top_level_keys(BASE_MOD_DIR / "common/opinion_modifiers")
        defined_situations = top_level_keys(BASE_MOD_DIR / "common/situations")
        defined_triggers = top_level_keys(BASE_MOD_DIR / "common/scripted_triggers")
        defined_effects = top_level_keys(BASE_MOD_DIR / "common/scripted_effects")
        proj_txt = (BASE_MOD_DIR / "common/special_projects/em_enclave_projects.txt").read_text(encoding="utf-8")
        defined_projects = set(re.findall(r'key\s*=\s*"([A-Z0-9_]+)"', proj_txt))

        script_files = iter_mod_script_files(BASE_MOD_DIR)
        for path in script_files:
            text = path.read_text(encoding="utf-8")
            for eid in re.findall(r"\b(?:country_event|situation_event|first_contact_event)\s*=\s*\{\s*id\s*=\s*(em_[a-z0-9_.]+)", text):
                self.assertIn(eid, defined_events, f"Undefined event {eid} in {path}")
            for mod_id in re.findall(r"\b(?:add_modifier\s*=\s*\{\s*modifier|remove_modifier|has_modifier)\s*=\s*(em_[a-z0-9_]+)", text):
                self.assertIn(mod_id, defined_static_mods, f"Undefined static modifier {mod_id} in {path}")
            for op_id in re.findall(r"\badd_opinion_modifier\s*=\s*\{\s*modifier\s*=\s*(opinion_em_[a-z0-9_]+)", text):
                self.assertIn(op_id, defined_opinions, f"Undefined opinion modifier {op_id} in {path}")
            for sit_id in re.findall(r"\b(?:start_situation\s*=\s*\{\s*type|is_situation_type)\s*=\s*(situation_em_[a-z0-9_]+)", text):
                self.assertIn(sit_id, defined_situations, f"Undefined situation {sit_id} in {path}")
            for pr_id in re.findall(r'(?:has_special_project\s*=|enable_special_project\s*=\s*\{\s*name\s*=)\s*"?([A-Z0-9_]+)"?', text):
                if pr_id.startswith("EM_"):
                    self.assertIn(pr_id, defined_projects, f"Undefined special project {pr_id} in {path}")
            for trig in re.findall(r"\b(em_[a-z0-9_]+)\s*=\s*(?:yes|no|\{)", text):
                if trig in defined_triggers or trig in defined_effects:
                    continue
                if path.parent.name in ("scripted_triggers", "scripted_effects"):
                    continue
            for ref_eff in re.findall(r"^\s*(em_(?:ensure|sync|grant|apply|enable)_[a-z0-9_]+)\s*=", text, re.M):
                self.assertIn(ref_eff, defined_effects, f"Undefined scripted effect {ref_eff} in {path}")

        oa_text = (BASE_MOD_DIR / "common/on_actions/em_enclave_on_actions.txt").read_text(encoding="utf-8")
        for eid in re.findall(r"\b(em_[a-z0-9_]+\.[0-9]+)\b", oa_text):
            self.assertIn(eid, defined_events, f"Undefined on_action event {eid}")

    def test_localisation_bom_em_dashes_and_keys(self) -> None:
        base_keys, base_ymls = parse_loc_dir(BASE_MOD_DIR)
        patch_keys, patch_ymls = parse_loc_dir(PATCH_MOD_DIR)

        for yml in base_ymls + patch_ymls:
            raw = yml.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), f"Missing UTF-8 BOM in {yml}")
            text = raw.decode("utf-8-sig")
            lines = text.splitlines()
            self.assertEqual(lines[0].strip(), "l_english:", f"Missing l_english header in {yml}")
            for lineno, line in enumerate(lines, 1):
                s = line.strip()
                if not s or s.startswith("#") or s == "l_english:":
                    continue
                m = re.match(r'^([A-Za-z0-9_.-]+):[0-9]*\s+"(.*)"$', s)
                self.assertIsNotNone(m, f"Malformed loc line in {yml}:{lineno}: {line}")
            if yml.name in ("em_hub_l_english.yml", "em_situations_l_english.yml", "em_speeddial_l_english.yml"):
                self.assertNotIn("\u2014", text, f"Em dash found in {yml}")
            elif yml.name == "em_enclave_l_english.yml":
                added_section = "\n".join(lines[244:])
                self.assertNotIn("\u2014", added_section, f"Em dash found in added section of {yml}")

        for path in iter_mod_script_files(BASE_MOD_DIR):
            text = path.read_text(encoding="utf-8")
            for ref in re.findall(r'(?:title|text|name|custom_tooltip|fail_text)\s*=\s*"?([A-Za-z0-9_.]+)"?', text):
                if ref.startswith(("em_", "approach_em_", "situation_em_", "EM_")):
                    if ref in top_level_keys(BASE_MOD_DIR / "common/starbase_buildings"):
                        self.assertIn(ref, base_keys, f"Missing building loc {ref}")
                    elif ref not in top_level_keys(BASE_MOD_DIR / "common/scripted_triggers"):
                        self.assertIn(ref, base_keys, f"Missing loc key {ref!r} referenced in {path}")

        for sm in top_level_keys(BASE_MOD_DIR / "common/static_modifiers"):
            self.assertIn(sm, base_keys, f"Missing modifier loc: {sm}")
            self.assertIn(f"{sm}_desc", base_keys, f"Missing modifier desc loc: {sm}_desc")
        for om in top_level_keys(BASE_MOD_DIR / "common/opinion_modifiers"):
            self.assertIn(om, base_keys, f"Missing opinion loc: {om}")
        for sit in top_level_keys(BASE_MOD_DIR / "common/situations"):
            for suf in ("", "_type", "_desc"):
                self.assertIn(f"{sit}{suf}", base_keys, f"Missing situation loc: {sit}{suf}")
        for bld in top_level_keys(BASE_MOD_DIR / "common/starbase_buildings"):
            self.assertIn(bld, base_keys)
            self.assertIn(f"sm_{bld}", base_keys)
            self.assertIn(f"{bld}_desc", base_keys)
        for mod in top_level_keys(BASE_MOD_DIR / "common/starbase_modules"):
            self.assertIn(mod, base_keys)
            self.assertIn(f"sm_{mod}", base_keys)
            self.assertIn(f"{mod}_desc", base_keys)

        self.assertIn("speeddial_title_em_hub", patch_keys)
        self.assertIn("speeddial_button_contact_em_hub_tooltip", patch_keys)

    def test_vanilla_46_references_and_modifiers(self) -> None:
        if not VANILLA_DIR.is_dir():
            self.skipTest(f"Vanilla Stellaris dir not found: {VANILLA_DIR}")

        van_gfx = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (VANILLA_DIR / "interface").glob("*.gfx"))
        mod_gfx = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (BASE_MOD_DIR / "interface").glob("*.gfx"))
        combined_gfx = van_gfx + "\n" + mod_gfx

        for tex in re.findall(r'texturefile\s*=\s*"([^"]+)"', mod_gfx, re.I):
            self.assertTrue((BASE_MOD_DIR / tex).is_file(), f"Missing mod GFX texture: {tex}")

        ev_text = "\n".join(p.read_text(encoding="utf-8") for p in (BASE_MOD_DIR / "events").glob("*.txt"))
        self.assertNotRegex(ev_text, r"\bis_enclave\s*=", "Use em_is_enclave_country/is_enclave_country instead of invalid is_enclave trigger")
        hub_text = (BASE_MOD_DIR / "events/em_hub_events.txt").read_text(encoding="utf-8")
        for m in re.finditer(r"\ballow\s*=\s*\{", hub_text):
            depth, idx = 0, hub_text.index("{", m.start())
            while idx < len(hub_text):
                if hub_text[idx] == "{":
                    depth += 1
                elif hub_text[idx] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                idx += 1
            allow_blk = hub_text[m.start():idx + 1]
            # Every has_country_flag inside an allow block must be wrapped inside custom_tooltip
            stripped = re.sub(r"custom_tooltip\s*=\s*\{(?:[^{}]|\{[^{}]*\})*\}", "", allow_blk)
            self.assertNotIn("has_country_flag", stripped, f"Raw has_country_flag leaked in allow block: {allow_blk}")
        sit_text = (BASE_MOD_DIR / "common/situations/em_enclave_situations.txt").read_text(encoding="utf-8")
        proj_text = (BASE_MOD_DIR / "common/special_projects/em_enclave_projects.txt").read_text(encoding="utf-8")

        for pic in set(re.findall(r"picture\s*=\s*(GFX_evt_[a-zA-Z0-9_]+)", ev_text + "\n" + sit_text + "\n" + proj_text)):
            self.assertIn(f'"{pic}"', combined_gfx, f"Missing vanilla picture {pic}")

        for room in set(re.findall(r"\broom\s*=\s*([a-z0-9_]+)", ev_text)):
            self.assertTrue((VANILLA_DIR / f"gfx/portraits/city_sets/{room}.dds").is_file(), f"Missing vanilla room {room}")

        for gfx in set(re.findall(r'icon\s*=\s*"(GFX_[^"]+)"', "\n".join(p.read_text(encoding="utf-8") for p in iter_mod_script_files(BASE_MOD_DIR)))):
            self.assertIn(f'"{gfx}"', combined_gfx, f"Missing sprite {gfx}")

        for sit_ico in set(re.findall(r"(?:icon|icon_background|complete_icon|complete_icon_frame)\s*=\s*(GFX_situation_[a-z0-9_]+)", sit_text)):
            self.assertIn(f'"{sit_ico}"', van_gfx, f"Missing situation sprite {sit_ico}")

        sm_txt = (BASE_MOD_DIR / "common/static_modifiers/em_static_modifiers.txt").read_text(encoding="utf-8")
        for ico in set(re.findall(r'icon\s*=\s*"([^"]+)"', sm_txt + "\n" + proj_text)):
            self.assertTrue((VANILLA_DIR / ico).is_file(), f"Missing vanilla icon file: {ico}")

        # Verify hub flag icon and colors exist in vanilla
        self.assertTrue((VANILLA_DIR / "flags/ornate/flag_ornate_12.dds").is_file())
        self.assertTrue((VANILLA_DIR / "flags/backgrounds/00_solid.dds").is_file())
        colors_txt = (VANILLA_DIR / "flags/colors.txt").read_text(encoding="utf-8", errors="ignore")
        self.assertIn("\tturquoise\t", colors_txt)
        self.assertIn("\tblack\t", colors_txt)

        # Verify every modifier key inside static_modifiers exists in vanilla 4.6
        van_mod_corpus = "\n".join(
            p.read_text(encoding="utf-8", errors="ignore")
            for folder in ("common/static_modifiers", "common/edicts", "common/traditions", "common/starbase_buildings", "common/starbase_modules")
            for p in (VANILLA_DIR / folder).glob("*.txt")
        )
        for key in set(re.findall(r"^\t([a-z0-9_]+)\s*=\s*-?[0-9.]+", sm_txt, re.M)):
            self.assertRegex(van_mod_corpus, rf"\b{re.escape(key)}\s*=", f"Unverified 4.6 modifier key: {key}")

        # Verify modifier keys inside starbase buildings and waystation modules
        skip_keys = {"base", "construction_days", "empire_limit", "weight", "factor", "energy", "alloys", "unity", "trade", "physics_research", "society_research", "engineering_research", "exotic_gases", "volatile_motes", "rare_crystals", "sr_zro"}
        for bld_path in list((BASE_MOD_DIR / "common/starbase_buildings").glob("*.txt")) + list((BASE_MOD_DIR / "common/starbase_modules").glob("*.txt")):
            btxt = bld_path.read_text(encoding="utf-8")
            for mblk in re.findall(r"(?:country_modifier|triggered_country_modifier|station_modifier|triggered_station_modifier|orbit_modifier|waystation_network_country_modifier)\s*=\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}", btxt):
                for key in set(re.findall(r"^\t+([a-z0-9_]+)\s*=\s*-?[0-9.]+", mblk, re.M)):
                    if key not in skip_keys:
                        self.assertRegex(van_mod_corpus, rf"\b{re.escape(key)}\s*=", f"Unverified 4.6 modifier key {key} in {bld_path.name}")

    def test_speeddial_sibling_patch(self) -> None:
        base_desc = (BASE_MOD_DIR / "descriptor.mod").read_text(encoding="utf-8")
        patch_desc = (PATCH_MOD_DIR / "descriptor.mod").read_text(encoding="utf-8")
        base_name = re.search(r'^name\s*=\s*"([^"]+)"', base_desc, re.M).group(1)
        self.assertIn(f'"{base_name}"', patch_desc)
        self.assertIn('"UI Overhaul Dynamic - SpeedDial"', patch_desc)
        self.assertIn('picture = "thumbnail.png"', patch_desc)
        self.assertIn('version = "2.0.0"', base_desc)

        thumb_path = PATCH_MOD_DIR / "thumbnail.png"
        self.assertTrue(thumb_path.is_file(), "Missing SpeedDial patch thumbnail.png")
        thumb_bytes = thumb_path.read_bytes()
        self.assertTrue(thumb_bytes.startswith(b"\x89PNG\r\n\x1a\n"), "Thumbnail is not a valid PNG")
        self.assertGreater(len(thumb_bytes), 0)
        self.assertLess(len(thumb_bytes), 1_048_576, "Thumbnail exceeds 1 MiB Steam Workshop limit")

        base_vars = (BASE_MOD_DIR / "common/scripted_variables/em_enclave_vars.txt").read_text(encoding="utf-8")
        patch_vars = (PATCH_MOD_DIR / "common/scripted_variables/~em_speeddial_compat_vars.txt").read_text(encoding="utf-8")
        self.assertIn("@drukhal_enclave_additions = 1", base_vars)
        self.assertIn("@drukhal_enclave_additions = 0", patch_vars)

        gui_path = PATCH_MOD_DIR / "interface/ΩΩ_em_uiod_main_bottom_speeddial.gui"
        self.assertTrue(gui_path.is_file(), "Missing ΩΩ SpeedDial GUI override")
        gui_txt = gui_path.read_text(encoding="utf-8")
        self.assertIn('name = "speeddial_button_em_hub"', gui_txt)
        self.assertIn('quadTextureSprite = "GFX_button_speeddial_em_hub_animated"', gui_txt)
        self.assertIn('effect = "speeddial_button_em_hub_effect"', gui_txt)

        eff_txt = (PATCH_MOD_DIR / "common/button_effects/em_speeddial_button_effects.txt").read_text(encoding="utf-8")
        self.assertIn("speeddial_button_em_hub_effect = {", eff_txt)
        self.assertIn("toggle = @drukhal_enclave_additions", eff_txt)
        self.assertIn("event_target:em_enclave_hub_country", eff_txt)
        self.assertIn("id = em_hub.100", eff_txt)

        gfx_txt = (PATCH_MOD_DIR / "interface/em_speeddial_icons.gfx").read_text(encoding="utf-8")
        self.assertIn('name = "GFX_button_speeddial_em_hub_animated"', gfx_txt)
        dds_path = PATCH_MOD_DIR / "gfx/speeddial/buttons/em/button_speeddial_em_hub_animated.dds"
        self.assertTrue(dds_path.is_file(), "Missing SpeedDial DDS icon")
        data = dds_path.read_bytes()
        self.assertEqual(data[:4], b"DDS ")
        h, w, pitch, _ = struct.unpack_from("<IIII", data, 12)
        _, _, bpp = struct.unpack_from("<I4sI", data, 80)
        self.assertEqual((w, h, bpp), (159, 53, 32))
        self.assertGreaterEqual(len(data), 128 + w * h * 4)


def _write_dev_descriptor(src_dir: Path, dst_path: Path, suffix: str) -> None:
    STELLARIS_USER_DIR.mkdir(parents=True, exist_ok=True)
    desc = (src_dir / "descriptor.mod").read_text(encoding="utf-8")
    out_lines = []
    for line in desc.splitlines():
        if line.strip().startswith(("remote_file_id", "path=")):
            continue
        m = re.match(r'^name\s*=\s*"(.*)"$', line.strip())
        if m:
            out_lines.append(f'name = "{m.group(1)} {suffix}"')
        else:
            out_lines.append(line)
    out_lines.append(f'path = "{src_dir}"')
    dst_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")


def link_local() -> int:
    _write_dev_descriptor(BASE_MOD_DIR, BASE_DEV_MOD, "[LOCAL DEV]")
    _write_dev_descriptor(PATCH_MOD_DIR, PATCH_DEV_MOD, "[LOCAL DEV]")
    print(f"Linked base dev mod: {BASE_DEV_MOD}")
    print(f"Linked patch dev mod: {PATCH_DEV_MOD}")
    return 0


def unlink_local() -> int:
    for p in (BASE_DEV_MOD, PATCH_DEV_MOD):
        if p.exists():
            p.unlink()
            print(f"Removed dev mod link: {p}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validator for Drukhal's Enclave Additions and UIOD SpeedDial Patch.")
    parser.add_argument("--link-local", action="store_true", help="Link both local dev mods into Stellaris user mod directory")
    parser.add_argument("--unlink-local", action="store_true", help="Remove temporary local dev links")
    args, remaining = parser.parse_known_args()
    if args.link_local:
        return link_local()
    if args.unlink_local:
        return unlink_local()
    unittest.main(argv=[sys.argv[0]] + remaining)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
