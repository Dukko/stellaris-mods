#!/usr/bin/env python3
"""Static, cross-mod, error.log, and local-link test suite for Espionage Operations Overhaul."""

import argparse
import re
import shutil
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
MOD_DIR = ROOT / "espionage_operations_overhaul"
STELLARIS_USER_DIR = Path.home() / ".local/share/Paradox Interactive/Stellaris"
LOCAL_DEV_MOD = STELLARIS_USER_DIR / "mod/espionage_operations_overhaul_dev.mod"
DEFAULT_ERROR_LOG = STELLARIS_USER_DIR / "logs/error.log"
DEFAULT_GAME_LOG = STELLARIS_USER_DIR / "logs/game.log"
VANILLA_DIR = Path("/home/dukkokun/Games/SteamLibrary/steamapps/common/Stellaris")
CCO_DIR = Path("/home/dukkokun/Games/SteamLibrary/steamapps/workshop/content/281990/3496262792")
MASS_TEST_WRAPPER = "eo_mass_test.txt"
MASS_TEST_SCRIPT_FILES = ("eo_mass_test_setup.txt", "eo_mass_test_events.txt")
MASS_TEST_FILES = (MASS_TEST_WRAPPER,) + MASS_TEST_SCRIPT_FILES

LOG_FILTER_RE = re.compile(
    r"\b(?:zz_eo_[a-z0-9_.]+|eo_[a-z0-9_]+|eo_op\.[0-9]+|operation_eo_[a-z0-9_]+|espionage_operations_overhaul|eliminate_key_figure)\b",
    re.I,
)
BENIGN_LIOS_RE = re.compile(
    r"Object with key: .* already exists, using the one at\s+file: .*zz_eo_"
)


def iter_script_files() -> list[Path]:
    return sorted(
        list(MOD_DIR.rglob("*.txt"))
        + [MOD_DIR / "descriptor.mod"]
        + list((MOD_DIR / "interface").rglob("*.gfx"))
    )


def top_level_keys(directory: Path, encoding: str = "utf-8") -> set[str]:
    keys: set[str] = set()
    if not directory.is_dir():
        return keys
    for path in sorted(directory.glob("*.txt")):
        text = path.read_text(encoding=encoding, errors="ignore")
        keys.update(re.findall(r"^([A-Za-z0-9_]+)\s*=\s*\{", text, re.M))
    return keys


def parse_localisation() -> tuple[set[str], list[Path]]:
    loc_keys: set[str] = set()
    yml_files = sorted((MOD_DIR / "localisation").rglob("*.yml"))
    for yml in yml_files:
        text = yml.read_bytes().decode("utf-8-sig")
        for line in text.splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s == "l_english:":
                continue
            m = re.match(r'^([A-Za-z0-9_.]+):[0-9]+\s+"(.*)"$', s)
            if m:
                loc_keys.add(m.group(1))
    return loc_keys, yml_files


class TestEspionageOverhaul(unittest.TestCase):
    def assert_balanced_script(self, path: Path) -> None:
        depth = 0
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            in_str = False
            for ch in line:
                if ch == '"':
                    in_str = not in_str
                elif ch == "#" and not in_str:
                    break
                elif not in_str:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        self.assertGreaterEqual(depth, 0, f"Extra '}}' in {path}:{lineno}")
            self.assertFalse(in_str, f"Unclosed quote in {path}:{lineno}")
        self.assertEqual(depth, 0, f"Unbalanced braces ({depth}) in {path}")

    def test_balanced_braces_and_quotes(self) -> None:
        files = iter_script_files()
        self.assertGreater(len(files), 0)
        for path in files:
            self.assert_balanced_script(path)

    def test_no_stray_files_and_valid_thumbnail(self) -> None:
        stray = [
            p
            for p in MOD_DIR.rglob("*")
            if p.is_file()
            and (p.suffix in {".py", ".md", ".vdf"} or "TODO" in p.name.upper())
        ]
        self.assertEqual(stray, [], f"Stray files inside mod directory: {stray}")
        thumb = MOD_DIR / "thumbnail.png"
        self.assertTrue(thumb.is_file(), "Missing thumbnail.png")
        data = thumb.read_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"), "thumbnail.png is not PNG")
        self.assertLess(len(data), 1_000_000, "thumbnail.png exceeds 1 MB Workshop limit")

    def test_event_and_operation_integrity(self) -> None:
        ev_file = MOD_DIR / "events/eo_operation_events.txt"
        ev_text = ev_file.read_text(encoding="utf-8")
        ev_ids = re.findall(r"^\tid\s*=\s*(eo_op\.[0-9]+)", ev_text, re.M)
        self.assertGreater(len(ev_ids), 0)
        self.assertEqual(len(ev_ids), len(set(ev_ids)), "Duplicate eo_op event IDs")
        defined_events = set(ev_ids)

        # All referenced eo_op.* IDs must exist.
        ref_sources = [
            MOD_DIR / "common/espionage_operation_types/eo_new_operations.txt",
            MOD_DIR / "common/on_actions/zz_eo_on_actions.txt",
            MOD_DIR / "common/scripted_effects/zz_eo_scripted_effects.txt",
            ev_file,
        ]
        for src in ref_sources:
            text = src.read_text(encoding="utf-8")
            for ref in re.findall(r"\b(?:event|id|events)\s*=?\s*(?:\{\s*)?(eo_op\.[0-9]+)", text):
                self.assertIn(ref, defined_events, f"Undefined event {ref} referenced in {src}")

        # Scripted triggers & effects used in scripts must exist.
        defined_triggers = top_level_keys(MOD_DIR / "common/scripted_triggers")
        defined_effects = top_level_keys(MOD_DIR / "common/scripted_effects")
        all_script_text = "\n".join(p.read_text(encoding="utf-8") for p in iter_script_files())

        defined_static_mods = top_level_keys(MOD_DIR / "common/static_modifiers")
        defined_opinions = top_level_keys(MOD_DIR / "common/opinion_modifiers")
        defined_wgs = top_level_keys(MOD_DIR / "common/war_goals")

        for mod_id in re.findall(r"\bmodifier\s*=\s*(eo_[a-z0-9_]+)", ev_text):
            self.assertIn(mod_id, defined_static_mods, f"Undefined static modifier {mod_id}")
        for op_id in re.findall(r"\bmodifier\s*=\s*(opinion_eo_[a-z0-9_]+)", ev_text):
            self.assertIn(op_id, defined_opinions, f"Undefined opinion modifier {op_id}")
        for wg_id in re.findall(r"\b(?:attacker_war_goal|set_defender_wargoal|type)\s*=\s*(eo_wg_[a-z0-9_]+)", ev_text):
            self.assertIn(wg_id, defined_wgs, f"Undefined war goal {wg_id}")

        for trig in defined_triggers:
            self.assertIn(trig, all_script_text)
        for ref_trig in re.findall(r"\b(eo_(?:has|is)_[a-z0-9_]+)\s*=\s*(?:yes|no)", all_script_text):
            self.assertIn(ref_trig, defined_triggers, f"Undefined trigger {ref_trig}")
        for ref_eff in re.findall(r"\b(eo_(?:try|spawn)_[a-z0-9_]+)\s*=", all_script_text):
            self.assertIn(ref_eff, defined_effects, f"Undefined effect {ref_eff}")

    def test_localisation_integrity(self) -> None:
        loc_keys, yml_files = parse_localisation()
        self.assertGreater(len(yml_files), 0)
        for yml in yml_files:
            raw = yml.read_bytes()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), f"Missing UTF-8 BOM in {yml}")
            text = raw.decode("utf-8-sig")
            self.assertNotIn("\u2014", text, f"Em dash found in {yml}")
            for lineno, line in enumerate(text.splitlines(), 1):
                s = line.strip()
                if not s or s.startswith("#") or s == "l_english:":
                    continue
                m_loc = re.match(r'^([A-Za-z0-9_.]+):[0-9]+\s+"(.*)"$', s)
                self.assertIsNotNone(m_loc, f"Malformed loc {yml}:{lineno}")
                if re.fullmatch(r"eo_op\.[0-9]+\.name", m_loc.group(1)):
                    val = m_loc.group(2)
                    self.assertFalse(
                        "[" in val or "]" in val,
                        f"Event title {m_loc.group(1)} must not use dynamic [...] brackets in {yml}:{lineno}",
                    )

        # Scripted loc keys & placeholders
        sl_text = (MOD_DIR / "common/scripted_loc/eo_scripted_loc.txt").read_text(encoding="utf-8")
        for key in re.findall(r"(?:localization_key|default)\s*=\s*(eo_loc_[a-z0-9_]+)", sl_text):
            self.assertIn(key, loc_keys, f"Missing scripted_loc key {key}")
        sl_names = set(re.findall(r"^\tname\s*=\s*(GetEO[A-Za-z0-9_]+)", sl_text, re.M))
        sl_blocks = re.split(r"(?=^defined_text\s*=\s*\{)", sl_text, flags=re.M)
        sl_blocks = [b for b in sl_blocks if b.strip().startswith("defined_text")]
        self.assertEqual(len(sl_blocks), 17, "Expected 17 defined_text blocks in eo_scripted_loc.txt")
        for blk in sl_blocks:
            self.assertIn("is_nomadic = yes", blk, "Missing is_nomadic branch in scripted_loc block")
            self.assertIn("is_absolute = yes", blk, "Missing is_absolute branch in scripted_loc block")
            self.assertLess(
                blk.index("is_absolute = yes"),
                blk.index("is_fanatic_authoritarian = yes"),
                "is_absolute = yes must appear before is_fanatic_* in scripted_loc block",
            )
        all_yml_text = "\n".join(p.read_bytes().decode("utf-8-sig") for p in yml_files)
        for placeholder in re.findall(r"\[Root\.(GetEO[A-Za-z0-9_]+)\]", all_yml_text):
            self.assertIn(placeholder, sl_names, f"Undefined placeholder [Root.{placeholder}]")

        # Keys referenced by script files
        for path in iter_script_files():
            text = path.read_text(encoding="utf-8")
            for pattern in (
                r"(?:title|desc|name|custom_tooltip|fail_text)\s*=\s*([a-zA-Z0-9_.]+)",
                r"\btext\s*=\s*(eo_[a-zA-Z0-9_.]+)",
                r"custom_description\s*=\s*([a-zA-Z0-9_.]+)",
            ):
                for key in re.findall(pattern, text):
                    if key.startswith(("eo_", "operation_eo_", "NAME_EO_")) and not key.startswith("eo_wg_"):
                        self.assertIn(key, loc_keys, f"Missing loc key {key!r} from {path}")

        new_ops = top_level_keys(MOD_DIR / "common/espionage_operation_types").intersection(
            set(re.findall(r"^(operation_eo_[a-z0-9_]+)\s*=\s*\{", (MOD_DIR / "common/espionage_operation_types/eo_new_operations.txt").read_text(encoding="utf-8"), re.M))
        )
        for op in new_ops:
            self.assertIn(f"{op}_on_success", loc_keys, f"Missing _on_success loc for {op}")

        for sm in top_level_keys(MOD_DIR / "common/static_modifiers"):
            if sm.startswith("eo_"):
                self.assertIn(sm, loc_keys)
                self.assertIn(f"{sm}_desc", loc_keys)
        for om in top_level_keys(MOD_DIR / "common/opinion_modifiers"):
            if om.startswith("opinion_eo_"):
                self.assertIn(om, loc_keys)
        for wg in top_level_keys(MOD_DIR / "common/war_goals"):
            self.assertIn(f"war_goal_{wg}", loc_keys)
            self.assertIn(f"war_goal_{wg}_desc", loc_keys)

    def test_vanilla_references(self) -> None:
        if not VANILLA_DIR.is_dir():
            self.skipTest(f"Vanilla Stellaris dir not found: {VANILLA_DIR}")

        van_gfx = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in (VANILLA_DIR / "interface").glob("*.gfx"))
        pics = set(
            re.findall(
                r"picture\s*=\s*(GFX_evt_[a-zA-Z0-9_]+)",
                (MOD_DIR / "events/eo_operation_events.txt").read_text(encoding="utf-8")
                + "\n"
                + (MOD_DIR / "common/espionage_operation_types/eo_new_operations.txt").read_text(encoding="utf-8"),
            )
        )
        for pic in pics:
            self.assertIn(f'"{pic}"', van_gfx, f"Missing vanilla picture {pic}")

        mod_txt = (MOD_DIR / "common/static_modifiers/zz_eo_static_modifiers.txt").read_text(encoding="utf-8")
        for icon in re.findall(r'icon\s*=\s*"([^"]+)"', mod_txt):
            self.assertTrue((VANILLA_DIR / icon).is_file(), f"Missing vanilla modifier icon: {icon}")

        ep_eff = (VANILLA_DIR / "common/scripted_effects/espionage_event_effects.txt").read_text(encoding="utf-8", errors="ignore")
        ev_text = (MOD_DIR / "events/eo_operation_events.txt").read_text(encoding="utf-8")
        for eff in set(re.findall(r"\b(destroy_espionage_asset_[a-z_]+)\b", ev_text)):
            self.assertIn(f"{eff} = {{", ep_eff, f"Missing vanilla effect {eff}")

        self.assertIn("cb_humiliation = {", (VANILLA_DIR / "common/casus_belli/00_casus_belli.txt").read_text(encoding="utf-8", errors="ignore"))
        self.assertIn("wg_humiliation = {", (VANILLA_DIR / "common/war_goals/00_war_goals.txt").read_text(encoding="utf-8", errors="ignore"))

        # Check every op and policy in eo_strategies.txt resolves across vanilla + mod + CCO (if present)
        known_ops = top_level_keys(VANILLA_DIR / "common/espionage_operation_types", "latin-1") | top_level_keys(
            MOD_DIR / "common/espionage_operation_types"
        )
        known_pols = top_level_keys(VANILLA_DIR / "common/ai_espionage/operations", "latin-1") | top_level_keys(
            MOD_DIR / "common/ai_espionage/operations"
        )
        if CCO_DIR.is_dir():
            known_ops |= top_level_keys(CCO_DIR / "common/espionage_operation_types")
            known_pols |= top_level_keys(CCO_DIR / "common/ai_espionage/operations")

        strat_txt = (MOD_DIR / "common/ai_espionage/spynetworks/eo_strategies.txt").read_text(encoding="utf-8")
        for op in re.findall(r"^\t\t([a-zA-Z0-9_]+)\s*=\s*\{", strat_txt, re.M):
            if op != "modifier":
                self.assertIn(op, known_ops, f"Unknown strategy op {op}")
        for pol in re.findall(r"operation_policy\s*=\s*([a-zA-Z0-9_]+)", strat_txt):
            self.assertIn(pol, known_pols, f"Unknown strategy policy {pol}")

        van_override_ops = set(
            re.findall(
                r"^(operation_[a-z0-9_]+)\s*=\s*\{",
                (MOD_DIR / "common/espionage_operation_types/zz_eo_vanilla_operations.txt").read_text(encoding="utf-8"),
                re.M,
            )
        )
        strat_ops = {op for op in re.findall(r"^\t\t([a-zA-Z0-9_]+)\s*=\s*\{", strat_txt, re.M) if op != "modifier"}
        for dlc_op in (
            "operation_information_manipulation",
            "operation_sow_ideological_doubt",
            "operation_incite_ideological_revolt",
            "operation_seize_waystation",
        ):
            self.assertIn(dlc_op, van_override_ops, f"Missing DLC vanilla op override {dlc_op}")
            self.assertIn(dlc_op, strat_ops, f"Missing DLC vanilla op in eo_strategies.txt: {dlc_op}")

    def test_cco_compatibility(self) -> None:
        if not CCO_DIR.is_dir():
            self.skipTest(f"Chris' Covert Operations dir not found: {CCO_DIR}")

        cco_desc = (CCO_DIR / "descriptor.mod").read_text(encoding="utf-8")
        cco_name_match = re.search(r'^name="([^"]+)"', cco_desc, re.M)
        self.assertIsNotNone(cco_name_match)
        cco_name = cco_name_match.group(1)
        eo_desc = (MOD_DIR / "descriptor.mod").read_text(encoding="utf-8")
        self.assertIn(f'"{cco_name}"', eo_desc, f"descriptor.mod dependency must match {cco_name!r}")

        cco_ops = top_level_keys(CCO_DIR / "common/espionage_operation_types")
        cco_pols = top_level_keys(CCO_DIR / "common/ai_espionage/operations")
        cco_mods = top_level_keys(CCO_DIR / "common/static_modifiers")
        cco_opins = top_level_keys(CCO_DIR / "common/opinion_modifiers")
        cco_wgs = top_level_keys(CCO_DIR / "common/war_goals")

        self.assertIn("operation_eliminate_key_figure", cco_ops)
        self.assertIn("operation_eliminate_key_figure_ai", cco_ops)
        self.assertIn("eliminate_key_figure_target_penalty", cco_mods)
        self.assertIn("operation_smuggle_predators", cco_ops)
        self.assertIn("operation_smuggle_predators_ai", cco_ops)
        self.assertIn("operation_infiltrate_fleet_command", cco_ops)
        self.assertIn("operation_infiltrate_fleet_command_ai", cco_ops)
        self.assertIn("sabotage_empire_debuff", cco_mods)
        self.assertIn("corporate_purge_operations", cco_ops)
        self.assertIn("corporate_purge_operations_ai", cco_ops)
        self.assertIn("corporate_purge_failed_op_penalty", cco_mods)

        strat_txt = (MOD_DIR / "common/ai_espionage/spynetworks/eo_strategies.txt").read_text(encoding="utf-8")
        strat_ops = {op for op in re.findall(r"^\t\t([a-zA-Z0-9_]+)\s*=\s*\{", strat_txt, re.M) if op != "modifier"}
        for ai_op in cco_ops:
            if ai_op.endswith("_ai"):
                self.assertIn(ai_op, strat_ops, f"CCO AI op {ai_op} missing from eo_strategies.txt")
        for pol in re.findall(r"operation_policy\s*=\s*([a-zA-Z0-9_]+)", strat_txt):
            if not pol.startswith("eo_") and pol in cco_pols:
                self.assertIn(pol, cco_pols)

        # Ensure zero custom ID collisions between our new IDs and CCO
        eo_new_ops = set(re.findall(r"^(operation_eo_[a-z0-9_]+)\s*=\s*\{", (MOD_DIR / "common/espionage_operation_types/eo_new_operations.txt").read_text(encoding="utf-8"), re.M))
        eo_mods = {m for m in top_level_keys(MOD_DIR / "common/static_modifiers") if m.startswith("eo_")}
        eo_opins = {o for o in top_level_keys(MOD_DIR / "common/opinion_modifiers") if o.startswith("opinion_eo_")}
        eo_wgs = top_level_keys(MOD_DIR / "common/war_goals")
        self.assertEqual(eo_new_ops & cco_ops, set())
        self.assertEqual(eo_mods & cco_mods, set())
        self.assertEqual(eo_opins & cco_opins, set())
        self.assertEqual(eo_wgs & cco_wgs, set())

    def test_mass_test_scripts_valid(self) -> None:
        ev_text = (MOD_DIR / "events/eo_operation_events.txt").read_text(encoding="utf-8")
        defined_events = set(re.findall(r"^\tid\s*=\s*(eo_op\.[0-9]+)", ev_text, re.M))
        defined_triggers = top_level_keys(MOD_DIR / "common/scripted_triggers")
        all_static_mods = top_level_keys(MOD_DIR / "common/static_modifiers")
        defined_static_mods = all_static_mods | {"eliminate_key_figure_target_penalty"}
        defined_opinions = top_level_keys(MOD_DIR / "common/opinion_modifiers")
        custom_static_mods = {m for m in all_static_mods if m.startswith("eo_")}
        custom_opinions = {o for o in defined_opinions if o.startswith("opinion_eo_")}

        for filename in MASS_TEST_FILES:
            self.assertFalse((MOD_DIR / filename).exists(), f"Mass test file leaked into mod dir: {filename}")
            self.assertTrue((TESTS_DIR / filename).is_file(), f"Missing mass test file: {TESTS_DIR / filename}")

        wrapper_lines = (TESTS_DIR / MASS_TEST_WRAPPER).read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(wrapper_lines), 0)
        for line in wrapper_lines:
            self.assertTrue(line.strip(), f"Blank line in {MASS_TEST_WRAPPER}")
            self.assertNotIn("#", line, f"Comment '#' not allowed in {MASS_TEST_WRAPPER}")
        wrapper_text = "\n".join(wrapper_lines)
        for script_name in MASS_TEST_SCRIPT_FILES:
            self.assertIn(f"effect_file {script_name}", wrapper_text)

        for filename in MASS_TEST_SCRIPT_FILES:
            path = TESTS_DIR / filename
            self.assert_balanced_script(path)
            text = path.read_text(encoding="utf-8")
            self.assertIn("is_scope_type = country", text, f"Missing scope resolver in {path}")
            self.assertNotIn("[EO_MASS_TEST]", text, f"Bracketed [EO_MASS_TEST] tag not allowed in {path}")
            self.assertIn("EO_MASS_TEST:", text, f"Missing EO_MASS_TEST: markers in {path}")
            for ev_id in re.findall(r"\bid\s*=\s*(eo_op\.[0-9]+)", text):
                self.assertIn(ev_id, defined_events, f"Undefined event {ev_id} in {path}")
            for trig in re.findall(r"\b(eo_(?:has|is)_[a-z0-9_]+)\s*=", text):
                self.assertIn(trig, defined_triggers, f"Undefined trigger {trig} in {path}")
            for mod_id in re.findall(r"\b(?:modifier|remove_modifier|has_modifier)\s*=\s*(eo_[a-z0-9_]+|eliminate_key_figure_target_penalty)", text):
                self.assertIn(mod_id, defined_static_mods, f"Undefined static modifier {mod_id} in {path}")
            for op_id in re.findall(r"\bmodifier\s*=\s*(opinion_eo_[a-z0-9_]+)", text):
                self.assertIn(op_id, defined_opinions, f"Undefined opinion modifier {op_id} in {path}")

        setup_text = (TESTS_DIR / "eo_mass_test_setup.txt").read_text(encoding="utf-8")
        for mod_id in custom_static_mods:
            self.assertIn(mod_id, setup_text, f"Static modifier {mod_id} missing from eo_mass_test_setup.txt")
        for op_id in custom_opinions:
            self.assertIn(op_id, setup_text, f"Opinion modifier {op_id} missing from eo_mass_test_setup.txt")


def check_error_log(log_path: Path, require_mass_test: bool = False) -> int:
    if not log_path.is_file():
        print(f"error.log not found: {log_path}", file=sys.stderr)
        return 1
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    benign = 0
    errors: list[tuple[int, str]] = []
    for lineno, line in enumerate(lines, 1):
        if LOG_FILTER_RE.search(line):
            if BENIGN_LIOS_RE.search(line):
                benign += 1
            else:
                errors.append((lineno, line))
    print(f"Checked {log_path} ({len(lines)} lines): {benign} expected LIOS override notices, {len(errors)} relevant errors.")
    for lineno, line in errors:
        print(f"  L{lineno}: {line}")

    mass_test_ok = True
    if DEFAULT_GAME_LOG.is_file():
        game_lines = DEFAULT_GAME_LOG.read_text(encoding="utf-8", errors="replace").splitlines()
        markers = [ln[ln.find("EO_MASS_TEST:"):] for ln in game_lines if "EO_MASS_TEST:" in ln]
        print(f"Checked {DEFAULT_GAME_LOG} ({len(game_lines)} lines): {len(markers)} EO_MASS_TEST entries.")
        if not markers:
            print("No EO_MASS_TEST: entries found. Run 'run eo_mass_test.txt' (or 'effect_file eo_mass_test_setup.txt') in the Stellaris console.")
            if require_mass_test:
                mass_test_ok = False
        else:
            setup_starts = [i for i, m in enumerate(markers) if "=== SETUP START ===" in m]
            events_starts = [i for i, m in enumerate(markers) if "=== EVENTS START ===" in m]
            if setup_starts:
                latest = markers[setup_starts[-1]:]
            elif events_starts:
                latest = markers[events_starts[-1]:]
            else:
                latest = markers
            for m in latest:
                print(f"  {m}")
            passes = sum(1 for m in latest if "EO_MASS_TEST: PASS:" in m)
            skips = sum(1 for m in latest if "EO_MASS_TEST: SKIP:" in m)
            fails = sum(1 for m in latest if "EO_MASS_TEST: FAIL:" in m)
            completed = any("=== COMPLETE ===" in m for m in latest)
            print(f"Mass test summary: PASS={passes} | SKIP={skips} | FAIL={fails} | COMPLETE={completed}")
            if fails > 0 or not completed:
                mass_test_ok = False
    else:
        print(f"game.log not found: {DEFAULT_GAME_LOG}")
        if require_mass_test:
            mass_test_ok = False

    if errors or (require_mass_test and not mass_test_ok):
        return 1
    return 0


def link_local_mod() -> int:
    STELLARIS_USER_DIR.joinpath("mod").mkdir(parents=True, exist_ok=True)
    desc = (MOD_DIR / "descriptor.mod").read_text(encoding="utf-8")
    out_lines: list[str] = []
    for line in desc.splitlines():
        if line.startswith("remote_file_id="):
            continue
        if line.startswith("name="):
            out_lines.append('name="Espionage Operations Overhaul [LOCAL DEV]"')
        else:
            out_lines.append(line)
    out_lines.append(f'path="{MOD_DIR}"')
    LOCAL_DEV_MOD.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    print(f"Linked local dev mod: {LOCAL_DEV_MOD}")
    print('In Paradox Launcher: disable Workshop "Espionage Operations Overhaul", enable "Espionage Operations Overhaul [LOCAL DEV]" below "Chris’ Covert Operations".')
    return 0


def unlink_local_mod() -> int:
    if LOCAL_DEV_MOD.exists():
        LOCAL_DEV_MOD.unlink()
        print(f"Removed local dev mod link: {LOCAL_DEV_MOD}")
    else:
        print(f"No local dev mod link present at: {LOCAL_DEV_MOD}")
    return 0


def install_mass_test() -> int:
    link_local_mod()
    STELLARIS_USER_DIR.mkdir(parents=True, exist_ok=True)
    for filename in MASS_TEST_FILES:
        src = TESTS_DIR / filename
        dst = STELLARIS_USER_DIR / filename
        if dst.is_symlink():
            dst.unlink()
        shutil.copy2(src, dst)
        print(f"Copied mass test script: {dst}")
    print("In Stellaris console (~), run:")
    print("  run eo_mass_test.txt")
    print("Or individually:")
    print("  effect_file eo_mass_test_setup.txt")
    print("  effect_file eo_mass_test_events.txt")
    return 0


def clean_mass_test() -> int:
    unlink_local_mod()
    for filename in MASS_TEST_FILES:
        dst = STELLARIS_USER_DIR / filename
        if dst.exists() or dst.is_symlink():
            dst.unlink()
            print(f"Removed mass test script: {dst}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Test and debug helper for Espionage Operations Overhaul.",
        add_help=True,
    )
    parser.add_argument(
        "--check-log",
        nargs="?",
        const=str(DEFAULT_ERROR_LOG),
        metavar="PATH",
        help="Scan Stellaris error.log and game.log for mod-related errors and EO_MASS_TEST markers",
    )
    parser.add_argument(
        "--mass-test",
        action="store_true",
        help="Require passing EO_MASS_TEST completion (0 FAIL, COMPLETE=True) when checking logs",
    )
    parser.add_argument(
        "--link-local",
        action="store_true",
        help="Create temporary local dev .mod descriptor in Stellaris user mod directory",
    )
    parser.add_argument(
        "--unlink-local",
        action="store_true",
        help="Remove temporary local dev .mod descriptor from Stellaris user mod directory",
    )
    parser.add_argument(
        "--install-mass-test",
        action="store_true",
        help="Link local dev mod and copy console mass-test scripts into Stellaris user directory",
    )
    parser.add_argument(
        "--clean-mass-test",
        action="store_true",
        help="Unlink local dev mod and remove copied console mass-test scripts",
    )
    args, remaining = parser.parse_known_args()

    if args.install_mass_test:
        return install_mass_test()
    if args.clean_mass_test:
        return clean_mass_test()
    if args.link_local:
        return link_local_mod()
    if args.unlink_local:
        return unlink_local_mod()
    if args.check_log is not None or args.mass_test:
        log_path = Path(args.check_log) if args.check_log is not None else DEFAULT_ERROR_LOG
        return check_error_log(log_path, require_mass_test=args.mass_test)

    unittest.main(argv=[sys.argv[0]] + remaining)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
