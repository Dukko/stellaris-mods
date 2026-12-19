#!/usr/bin/env python3
import glob
import os
import re
import unittest

MOD_DIR = os.environ.get(
    "SFO_MOD_DIR",
    "/home/dukkokun/Projects/stellaris-mods/space_fauna_overhaul",
)
STELLARIS_DIR = os.environ.get(
    "STELLARIS_DIR",
    "/home/dukkokun/Games/SteamLibrary/steamapps/common/Stellaris",
)
STELLARIS_USER_DIR = os.environ.get(
    "STELLARIS_USER_DIR",
    "/home/dukkokun/.local/share/Paradox Interactive/Stellaris",
)
SCRIPT_DOCS_DIR = os.path.join(STELLARIS_USER_DIR, "logs", "script_documentation")

BANNED_PHRASES = (
    "delve",
    "tapestry",
    "testament",
    "beacon of",
    "unprecedented",
    "chilling truth",
    "blinding flash",
    "in the wake of",
    "astonishingly",
    "unimaginable",
    "not merely",
    "not just ",
    "symphony",
    "whispers of",
    "looms large",
    "ever-shifting",
    "stark reminder",
    "harness the power",
    "unlock the secrets",
    "amidst the chaos",
    "incredible",
)

VANILLA_KNOWN_LOC = {"relic_triumph_cooldown"}

SCOPE_REFS = {
    "root",
    "this",
    "prev",
    "prevprev",
    "prevprevprev",
    "from",
    "fromfrom",
    "fromfromfrom",
    "owner",
    "controller",
    "capital_scope",
    "solar_system",
    "system",
    "planet",
    "star",
    "orbit",
    "target",
    "leader",
    "fleet",
    "ship",
    "starbase",
    "situation",
    "ideology",
}

EFFECT_CONTROL_KEYS = {
    "if",
    "else_if",
    "else",
    "while",
    "limit",
    "switch",
    "trigger",
    "default",
    "random_list",
    "locked_random_list",
    "hidden_effect",
    "tooltip",
    "custom_tooltip",
    "custom_tooltip_with_params",
}

TRIGGER_CONTROL_KEYS = {
    "and",
    "or",
    "not",
    "nor",
    "nand",
    "AND",
    "OR",
    "NOT",
    "NOR",
    "NAND",
    "if",
    "else_if",
    "else",
    "limit",
    "calc_true_if",
    "switch",
    "trigger",
    "default",
    "hidden_trigger",
    "custom_tooltip",
    "always",
    "exists",
    "count",
    "text",
    "fail_text",
    "success_text",
}

# Effects that accept an inner sub-block in effect or trigger context
EFFECT_SUBBLOCK_HANDLERS = {
    "create_fleet": {"effect"},
    "create_country": {"effect"},
    "create_ship": {"effect"},
    "create_leader": {"effect"},
    "if": {"limit", "__effect__"},
    "else_if": {"limit", "__effect__"},
    "else": {"__effect__"},
    "while": {"__while__"},
    "hidden_effect": {"__effect__"},
    "tooltip": {"__effect__"},
    "random_list": {"__weights__"},
    "locked_random_list": {"__weights__"},
    "switch": {"__switch__"},
    "custom_tooltip_with_params": set(),
    "country_event": set(),
    "planet_event": set(),
    "system_event": set(),
    "starbase_event": set(),
    "ship_event": set(),
    "fleet_event": set(),
    "situation_event": set(),
    "add_modifier": set(),
    "add_deposit": set(),
    "remove_modifier": set(),
    "add_resource": set(),
    "add_favors": set(),
    "add_opinion_modifier": set(),
    "remove_opinion_modifier": set(),
    "give_specimen": set(),
    "add_to_vivarium": set(),
    "start_situation": set(),
    "enable_special_project": set(),
    "abort_special_project": set(),
    "set_variable": set(),
    "change_variable": set(),
    "multiply_variable": set(),
    "auto_move_to_planet": set(),
    "set_name": set(),
    "set_timed_country_flag": set(),
    "set_timed_planet_flag": set(),
    "set_timed_situation_flag": set(),
    "add_tech_progress": set(),
    "add_research_option": set(),
    "give_technology": set(),
    "create_ambient_object": set(),
    "destroy_ambient_object": set(),
    "set_situation_approach": set(),
    "set_situation_locked": set(),
    "modify_species": {"effect"},
    "change_dominant_species": set(),
}


def strip_comments(text):
    out = []
    in_q = False
    esc = False
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if esc:
            out.append(c)
            esc = False
        elif c == "\\" and in_q:
            out.append(c)
            esc = True
        elif c == '"':
            in_q = not in_q
            out.append(c)
        elif c == "#" and not in_q:
            while i < n and text[i] != "\n":
                i += 1
            if i < n:
                out.append("\n")
        else:
            out.append(c)
        i += 1
    return "".join(out)


def tokenize_pdx(clean_text):
    tokens = []
    i = 0
    n = len(clean_text)
    line = 1
    while i < n:
        c = clean_text[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c.isspace():
            i += 1
            continue
        if c in ("{", "}"):
            tokens.append((c, c, line))
            i += 1
            continue
        if c in ("<", ">", "!") and i + 1 < n and clean_text[i + 1] == "=":
            tokens.append(("OP", c + "=", line))
            i += 2
            continue
        if c in ("=", "<", ">"):
            tokens.append(("OP", c, line))
            i += 1
            continue
        if c == '"':
            start_line = line
            i += 1
            buf = []
            esc = False
            while i < n:
                ch = clean_text[i]
                if ch == "\n":
                    line += 1
                if esc:
                    buf.append(ch)
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    i += 1
                    break
                else:
                    buf.append(ch)
                i += 1
            tokens.append(("STR", "".join(buf), start_line))
            continue
        start = i
        while i < n and not clean_text[i].isspace() and clean_text[i] not in '{}="< >!':
            i += 1
        tokens.append(("WORD", clean_text[start:i], line))
    return tokens


def parse_block_items(tokens, idx=0):
    """Parse statements inside the current brace scope. Returns (items, next_idx).
    Each item is (key, op, kind, value, line) where kind is 'block' or 'scalar'.
    """
    items = []
    n = len(tokens)
    while idx < n:
        ttype, tval, tline = tokens[idx]
        if tval == "}":
            return items, idx + 1
        if tval == "{":
            # Bare anonymous block
            sub, idx = parse_block_items(tokens, idx + 1)
            items.append((None, None, "block", sub, tline))
            continue
        if idx + 1 < n and tokens[idx + 1][0] == "OP":
            key = tval
            op = tokens[idx + 1][1]
            idx += 2
            if idx < n and tokens[idx][1] == "{":
                sub, idx = parse_block_items(tokens, idx + 1)
                items.append((key, op, "block", sub, tline))
            elif idx < n:
                val = tokens[idx][1]
                idx += 1
                items.append((key, op, "scalar", val, tline))
            else:
                items.append((key, op, "scalar", "", tline))
        else:
            # Bare scalar in list
            items.append((None, None, "scalar", tval, tline))
            idx += 1
    return items, idx


def parse_file_ast(path):
    with open(path, "r", encoding="utf-8") as f:
        clean = strip_comments(f.read())
    tokens = tokenize_pdx(clean)
    items, _ = parse_block_items(tokens, 0)
    return items, clean


def load_mod_loc():
    loc_path = os.path.join(MOD_DIR, "localisation", "english", "sfo_l_english.yml")
    with open(loc_path, "rb") as f:
        raw = f.read()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    lines = text.splitlines()
    loc = {}
    errors = []
    if not lines or lines[0].strip() != "l_english:":
        errors.append(f"Header mismatch: {lines[0] if lines else '<empty>'!r}")
    line_re = re.compile(r'^\s+([A-Za-z0-9_.\-]+):(\d*)\s+"((?:[^"\\]|\\.)*)"(?:\s*#.*)?$')
    for idx, line in enumerate(lines[1:], start=2):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = line_re.match(line)
        if not m:
            errors.append(f"Invalid YML line {idx}: {line!r}")
            continue
        key, val = m.group(1), m.group(3)
        if key in loc:
            errors.append(f"Duplicate loc key line {idx}: {key}")
        loc[key] = (idx, val)
    return has_bom, loc, errors


class TestSyntaxAndMetadata(unittest.TestCase):
    def test_brace_and_quote_balance(self):
        files = sorted(
            glob.glob(os.path.join(MOD_DIR, "**", "*.txt"), recursive=True)
            + glob.glob(os.path.join(MOD_DIR, "*.mod"))
            + glob.glob(os.path.join(MOD_DIR, "interface", "**", "*.gfx"), recursive=True)
        )
        self.assertGreater(len(files), 15)
        for fp in files:
            rel = os.path.relpath(fp, MOD_DIR)
            with open(fp, "r", encoding="utf-8") as f:
                clean = strip_comments(f.read())
            depth = 0
            in_q = False
            esc = False
            for ch in clean:
                if esc:
                    esc = False
                elif ch == "\\" and in_q:
                    esc = True
                elif ch == '"':
                    in_q = not in_q
                elif not in_q:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        self.assertGreaterEqual(depth, 0, f"{rel}: negative brace depth")
            self.assertFalse(in_q, f"{rel}: unclosed string literal")
            self.assertEqual(depth, 0, f"{rel}: unbalanced braces (depth={depth})")

    def test_descriptor_and_thumbnail(self):
        desc_path = os.path.join(MOD_DIR, "descriptor.mod")
        self.assertTrue(os.path.isfile(desc_path))
        items, _ = parse_file_ast(desc_path)
        kv = {k: v for k, _, _, v, _ in items if k}
        self.assertEqual(kv.get("name"), "Space Fauna Overhaul")
        self.assertEqual(kv.get("supported_version"), "v4.6.*")
        self.assertEqual(kv.get("picture"), "thumbnail.png")
        self.assertEqual(kv.get("remote_file_id"), "3856730203")
        self.assertTrue(kv.get("version"), "descriptor.mod missing version")
        thumb = os.path.join(MOD_DIR, "thumbnail.png")
        self.assertTrue(os.path.isfile(thumb))
        self.assertGreater(os.path.getsize(thumb), 1000)

    def test_workshop_folder_clean(self):
        forbidden_ext = (".py", ".sh", ".md", ".vdf", ".pyc")
        for root, dirs, files in os.walk(MOD_DIR):
            self.assertNotIn("__pycache__", dirs, f"Unexpected __pycache__ in {root}")
            for fn in files:
                self.assertFalse(
                    fn.endswith(forbidden_ext),
                    f"Unexpected non-mod file inside Workshop folder: {os.path.join(root, fn)}",
                )

    def test_unique_top_level_keys_and_event_ids(self):
        def_files = sorted(
            glob.glob(os.path.join(MOD_DIR, "common", "*", "*.txt"))
            + glob.glob(os.path.join(MOD_DIR, "common", "ideologies", "tenets", "*.txt"))
        )
        for fp in def_files:
            subdir = os.path.basename(os.path.dirname(fp))
            if subdir == "on_actions":
                continue
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            seen = set()
            for key, _, kind, val, line in items:
                if not key or key.startswith("@") or kind != "block":
                    continue
                if subdir == "special_projects" and key == "special_project":
                    inner = {ik: iv for ik, _, _, iv, _ in val if ik}
                    key = inner.get("key", f"__missing_{line}")
                self.assertNotIn(key, seen, f"{rel}:{line}: duplicate key {key}")
                seen.add(key)

        seen_events = {}
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, val, line in items:
                if not key or kind != "block":
                    continue
                if key == "event" or key.endswith("_event"):
                    eid = next((iv for ik, _, _, iv, _ in val if ik == "id"), None)
                    self.assertIsNotNone(eid, f"{rel}:{line}: {key} missing id")
                    self.assertNotIn(eid, seen_events, f"Duplicate event id {eid} in {rel}")
                    seen_events[eid] = rel

    def test_country_types_disable_first_contact_sites(self):
        fp = os.path.join(MOD_DIR, "common", "country_types", "sfo_country_types.txt")
        items, _ = parse_file_ast(fp)
        checked = 0
        for key, _, kind, body, _ in items:
            if not key or kind != "block":
                continue
            checked += 1
            modules = next((iv for ik, _, ikind, iv, _ in body if ik == "modules" and ikind == "block"), None)
            self.assertIsNotNone(modules, f"Country type {key} missing modules block")
            diplo = next(
                (mv for mk, _, mkind, mv, _ in modules if mk == "exclusive_diplomacy_module" and mkind == "block"),
                None,
            )
            self.assertIsNotNone(diplo, f"Country type {key} missing exclusive_diplomacy_module")
            rule = next((dv for dk, _, dkind, dv, _ in diplo if dk == "contact_rule" and dkind == "scalar"), None)
            self.assertIn(
                rule,
                ("always", "on_action_only", "never"),
                f"Country type {key} must set contact_rule to always/on_action_only/never to prevent stuck First Contact sites (got {rule!r})",
            )
        self.assertEqual(checked, 6)


class TestLocalizationAndProse(unittest.TestCase):
    def test_yml_bom_header_and_format(self):
        has_bom, loc, errors = load_mod_loc()
        self.assertTrue(has_bom, "sfo_l_english.yml must begin with UTF-8 BOM (\\xef\\xbb\\xbf)")
        self.assertEqual(errors, [], "\n".join(errors))
        self.assertGreater(len(loc), 450)

    def test_complete_loc_coverage(self):
        _, loc, errors = load_mod_loc()
        self.assertEqual(errors, [])

        # Events
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if not key or kind != "block":
                    continue
                if key != "event" and not key.endswith("_event"):
                    continue
                eid = next((iv for ik, _, _, iv, _ in body if ik == "id"), "?")
                hidden = any(ik == "hide_window" and iv == "yes" for ik, _, _, iv, _ in body)
                if hidden:
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ik == "title" and ikind == "scalar":
                        self.assertIn(iv, loc, f"{rel} ({eid}): missing title {iv}")
                    elif ik == "desc":
                        if ikind == "scalar":
                            self.assertIn(iv, loc, f"{rel} ({eid}): missing desc {iv}")
                        else:
                            for dk, _, dkind, dv, _ in iv:
                                if dk == "text" and dkind == "scalar":
                                    self.assertIn(dv, loc, f"{rel} ({eid}): missing triggered desc {dv}")
                    elif ik == "option" and ikind == "block":
                        opt_name = next((ok for ok_k, _, okind, ok, _ in iv if ok_k == "name" and okind == "scalar"), None)
                        if opt_name:
                            self.assertIn(opt_name, loc, f"{rel} ({eid}): missing option {opt_name}")

        # Common definitions
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "*", "*.txt"))):
            subdir = os.path.basename(os.path.dirname(fp))
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if not key or key.startswith("@") or kind != "block":
                    continue
                if subdir == "specimens":
                    for req in (key, f"{key}_desc_short", f"{key}_desc_details"):
                        self.assertIn(req, loc, f"{rel}: missing specimen loc {req}")
                    orig = next((iv for ik, _, _, iv, _ in body if ik == "origin"), None)
                    if orig:
                        self.assertIn(orig, loc, f"{rel}: missing origin loc {orig}")
                elif subdir in ("relics", "decisions", "buildings", "technology", "traits"):
                    for req in (key, f"{key}_desc"):
                        self.assertIn(req, loc, f"{rel}: missing {subdir} loc {req}")
                elif subdir in ("starbase_buildings", "starbase_modules"):
                    for req in (f"sm_{key}", f"sm_{key}_desc"):
                        self.assertIn(req, loc, f"{rel}: missing {subdir} loc {req}")
                elif subdir in ("opinion_modifiers", "static_modifiers"):
                    self.assertIn(key, loc, f"{rel}: missing {subdir} loc {key}")
                elif subdir == "special_projects" and key == "special_project":
                    pkey = next((iv for ik, _, _, iv, _ in body if ik == "key"), None)
                    self.assertIsNotNone(pkey, f"{rel}: special_project missing key")
                    for req in (pkey, f"{pkey}_DESC"):
                        self.assertIn(req, loc, f"{rel}: missing special_project loc {req}")
                elif subdir == "situations":
                    for req in (key, f"{key}_type", f"{key}_desc", f"{key}_monthly_change_tooltip"):
                        self.assertIn(req, loc, f"{rel}: missing situation loc {req}")
                    for sk, _, skind, sval, _ in body:
                        if sk == "stages" and skind == "block":
                            for stg, _, _, _, _ in sval:
                                if stg and stg.startswith("stage_"):
                                    self.assertIn(stg, loc, f"{rel}: missing stage loc {stg}")
                        elif sk == "approach" and skind == "block":
                            aname = next((av for ak, _, _, av, _ in sval if ak == "name"), None)
                            if aname:
                                self.assertIn(aname, loc, f"{rel}: missing approach loc {aname}")

        # Tenet definitions
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "ideologies", "tenets", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if not key or key.startswith("@") or kind != "block":
                    continue
                for req in (key, f"{key}_desc"):
                    self.assertIn(req, loc, f"{rel}: missing tenet loc {req}")
                for ik, _, ikind, iv, _ in body:
                    if ik == "swappable_data" and ikind == "block":
                        for sk, _, skind, sv, _ in iv:
                            if sk == "swap_type" and skind == "block":
                                for tk, _, tkind, tv, _ in sv:
                                    if tk in ("name", "desc") and tkind == "scalar":
                                        self.assertIn(tv, loc, f"{rel}: missing tenet swap loc {tv}")

        # Tooltips and NAME_SFO_* across all files
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "**", "*.txt"), recursive=True)):
            rel = os.path.relpath(fp, MOD_DIR)
            _, clean = parse_file_ast(fp)
            for m in re.finditer(r'\bcustom_tooltip\s*=\s*"?([A-Za-z0-9_.]+)"?', clean):
                tk = m.group(1)
                if tk != "{" and tk not in VANILLA_KNOWN_LOC:
                    self.assertIn(tk, loc, f"{rel}: missing custom_tooltip loc {tk}")
            for m in re.finditer(r'\bdescription\s*=\s*"?(sfo_[A-Za-z0-9_.]+)"?', clean):
                self.assertIn(m.group(1), loc, f"{rel}: missing description loc {m.group(1)}")
            for m in re.finditer(r'\b(NAME_SFO_[A-Za-z0-9_]+)\b', clean):
                self.assertIn(m.group(1), loc, f"{rel}: missing NAME loc {m.group(1)}")

    def test_prose_lint(self):
        _, loc, _ = load_mod_loc()
        for key, (ln, val) in loc.items():
            self.assertNotIn("\u2014", val, f"Em-dash forbidden in {key} (line {ln}): {val!r}")
            self.assertNotIn("\u2013", val, f"En-dash forbidden in {key} (line {ln}): {val!r}")
            low = val.lower()
            for phrase in BANNED_PHRASES:
                self.assertNotIn(phrase, low, f"Banned AI cliché {phrase!r} in {key} (line {ln})")


class TestEventsAndScopes(unittest.TestCase):
    def test_referenced_events_declared(self):
        declared = set()
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if key and kind == "block" and (key == "event" or key.endswith("_event")):
                    eid = next((iv for ik, _, _, iv, _ in body if ik == "id"), None)
                    if eid:
                        declared.add(eid)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "**", "*.txt"), recursive=True)):
            rel = os.path.relpath(fp, MOD_DIR)
            _, clean = parse_file_ast(fp)
            for m in re.finditer(r'\b(sfo(?:_[a-z]+)?\.\d+)\b', clean):
                if clean[m.end():m.end() + 1] == ".":
                    continue
                self.assertIn(m.group(1), declared, f"{rel}: undeclared event {m.group(1)}")

    def test_scripted_effects_and_triggers_defined(self):
        defined_effects = set()
        for fp in glob.glob(os.path.join(MOD_DIR, "common", "scripted_effects", "*.txt")):
            items, _ = parse_file_ast(fp)
            defined_effects.update(k for k, _, kind, _, _ in items if k and kind == "block")

        defined_triggers = set()
        for fp in glob.glob(os.path.join(MOD_DIR, "common", "scripted_triggers", "*.txt")):
            items, _ = parse_file_ast(fp)
            defined_triggers.update(k for k, _, kind, _, _ in items if k and kind == "block")

        called_effects = set()
        called_triggers = set()

        def walk_eff(block, rel):
            for k, _, kind, val, line in block:
                if not k:
                    if kind == "block":
                        walk_eff(val, rel)
                    continue
                if k.startswith("sfo_"):
                    self.assertIn(k, defined_effects, f"{rel}:{line}: undefined scripted effect {k}")
                    called_effects.add(k)
                elif kind == "block" and k in ("limit", "trigger"):
                    walk_trig(val, rel)
                elif kind == "block" and k not in EFFECT_SUBBLOCK_HANDLERS:
                    walk_eff(val, rel)
                elif kind == "block" and k in EFFECT_SUBBLOCK_HANDLERS:
                    sub_modes = EFFECT_SUBBLOCK_HANDLERS[k]
                    if "__effect__" in sub_modes:
                        walk_eff(val, rel)
                    elif "__weights__" in sub_modes:
                        for wk, _, wkind, wval, _ in val:
                            if wkind == "block":
                                for sk, _, skind, sval, _ in wval:
                                    if sk == "modifier" and skind == "block":
                                        walk_trig(sval, rel)
                                    else:
                                        walk_eff([(sk, "=", skind, sval, 0)], rel)
                    elif "__switch__" in sub_modes:
                        for sk, _, skind, sval, _ in val:
                            if skind == "block" and sk != "trigger":
                                walk_eff(sval, rel)
                    else:
                        for sk, _, skind, sval, _ in val:
                            if sk in sub_modes and skind == "block":
                                walk_eff(sval, rel)

        def walk_trig(block, rel):
            for k, _, kind, val, line in block:
                if not k:
                    if kind == "block":
                        walk_trig(val, rel)
                    continue
                if k.startswith("sfo_"):
                    self.assertIn(k, defined_triggers, f"{rel}:{line}: undefined scripted trigger {k}")
                    called_triggers.add(k)
                elif kind == "block":
                    walk_trig(val, rel)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if key and kind == "block" and (key == "event" or key.endswith("_event")):
                    for ik, _, ikind, iv, _ in body:
                        if ikind == "block":
                            if ik in ("trigger", "abort_trigger"):
                                walk_trig(iv, rel)
                            elif ik in ("immediate", "after"):
                                walk_eff(iv, rel)
                            elif ik == "option":
                                for ok, _, okind, ov, _ in iv:
                                    if okind == "block":
                                        if ok in ("trigger", "allow"):
                                            walk_trig(ov, rel)
                                        elif ok == "ai_chance":
                                            for ak, _, akind, av, _ in ov:
                                                if ak == "modifier" and akind == "block":
                                                    walk_trig(av, rel)
                                        elif ok not in ("name",):
                                            walk_eff([(ok, "=", okind, ov, 0)], rel)
                                    elif ok and ok.startswith("sfo_"):
                                        self.assertIn(ok, defined_effects, f"{rel}: undefined scripted effect {ok}")

        self.assertGreater(len(called_effects), 0)
        self.assertGreater(len(called_triggers), 0)

    def test_no_scopeless_root_in_event_blocks(self):
        def walk_check(block, rel):
            for k, _, kind, val, line in block:
                if kind != "block":
                    continue
                if k == "scopes":
                    for sk, _, _, sv, sline in val:
                        if sv == "root":
                            self.fail(f"{rel}:{sline}: scopeless `event` block passes `from = root`")
                else:
                    walk_check(val, rel)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for key, _, kind, body, _ in items:
                if key == "event" and kind == "block":
                    walk_check(body, rel)

    def test_debug_events_isolated(self):
        dbg_path = os.path.join(MOD_DIR, "events", "sfo_debug_events.txt")
        self.assertTrue(os.path.isfile(dbg_path))
        items, _ = parse_file_ast(dbg_path)
        for key, _, kind, body, line in items:
            if key and kind == "block" and (key == "event" or key.endswith("_event")):
                eid = next((iv for ik, _, _, iv, _ in body if ik == "id"), "?")
                self.assertTrue(
                    any(ik == "is_triggered_only" and iv == "yes" for ik, _, _, iv, _ in body),
                    f"Debug event {eid} (line {line}) must set is_triggered_only = yes",
                )

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "**", "*.txt"), recursive=True)):
            if os.path.abspath(fp) == os.path.abspath(dbg_path):
                continue
            rel = os.path.relpath(fp, MOD_DIR)
            _, clean = parse_file_ast(fp)
            self.assertNotRegex(clean, r'\bsfo_debug\.\d+', f"{rel} must not reference sfo_debug events")


@unittest.skipUnless(os.path.isdir(STELLARIS_DIR), f"Stellaris install not found: {STELLARIS_DIR}")
class TestVanillaAssets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gfx_names = set()
        for fp in glob.glob(os.path.join(STELLARIS_DIR, "interface", "**", "*.gfx"), recursive=True):
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                cls.gfx_names.update(re.findall(r'name\s*=\s*"(GFX_[^"]+)"', f.read()))
        for fp in glob.glob(os.path.join(MOD_DIR, "interface", "**", "*.gfx"), recursive=True):
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                cls.gfx_names.update(re.findall(r'name\s*=\s*"(GFX_[^"]+)"', f.read()))

        cls.vanilla_loc = set()
        for fp in glob.glob(os.path.join(STELLARIS_DIR, "localisation", "english", "*.yml")):
            with open(fp, "r", encoding="utf-8-sig", errors="ignore") as f:
                cls.vanilla_loc.update(re.findall(r'^\s+([A-Za-z0-9_.\-]+):\d*\s+"', f.read(), re.M))

        cls.ship_designs = set()
        for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", "global_ship_designs", "*.txt")):
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                cls.ship_designs.update(re.findall(r'name\s*=\s*"([^"]+)"', f.read()))

        cls.sounds = set()
        for fp in glob.glob(os.path.join(STELLARIS_DIR, "sound", "**", "*.asset"), recursive=True):
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                cls.sounds.update(re.findall(r'name\s*=\s*"?([A-Za-z0-9_]+)"?', f.read()))

        cls.common_keys = set()
        for sub in ("traits", "resolutions", "deposits", "governments", "religions"):
            for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", sub, "**", "*.txt"), recursive=True):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    items, _ = parse_block_items(tokenize_pdx(strip_comments(f.read())), 0)
                    cls.common_keys.update(k for k, _, kind, _, _ in items if k and kind == "block")

    def test_gfx_sounds_designs_and_decision_icons(self):
        gfx_refs = set()
        sound_refs = set()
        design_refs = set()
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "**", "*.txt"), recursive=True)):
            with open(fp, "r", encoding="utf-8") as f:
                clean = strip_comments(f.read())
            gfx_refs.update(re.findall(r'\b(GFX_[A-Za-z0-9_]+)\b', clean))
            sound_refs.update(re.findall(r'(?:show_sound|sound)\s*=\s*"?([A-Za-z0-9_]+)"?', clean))
            design_refs.update(re.findall(r'\bdesign\s*=\s*"?([A-Za-z0-9_]+)"?', clean))

        for g in sorted(gfx_refs):
            self.assertIn(g, self.gfx_names, f"Missing vanilla GFX: {g}")
        for s in sorted(sound_refs):
            self.assertIn(s, self.sounds, f"Missing vanilla sound: {s}")
        for d in sorted(design_refs):
            if d.startswith("$"):
                continue
            self.assertIn(d, self.ship_designs, f"Missing vanilla ship design: {d}")

        for fp in glob.glob(os.path.join(MOD_DIR, "common", "decisions", "*.txt")):
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if kind == "block":
                    icon = next((iv for ik, _, _, iv, _ in body if ik == "icon"), None)
                    if icon:
                        dds = os.path.join(STELLARIS_DIR, "gfx", "interface", "icons", "decisions", f"{icon}.dds")
                        self.assertTrue(
                            os.path.isfile(dds) or f"GFX_{icon}" in self.gfx_names,
                            f"Decision {k}: missing icon {icon}",
                        )

        for fp in glob.glob(os.path.join(MOD_DIR, "common", "ideologies", "tenets", "*.txt")):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, _, _ in items:
                if k and not k.startswith("@") and kind == "block":
                    self.assertIn(f"GFX_{k}", self.gfx_names, f"{rel}: missing GFX_{k}")

        for fp in glob.glob(os.path.join(MOD_DIR, "interface", "**", "*.gfx"), recursive=True):
            rel = os.path.relpath(fp, MOD_DIR)
            with open(fp, "r", encoding="utf-8") as f:
                clean = strip_comments(f.read())
            for tex in re.findall(r'texturefile\s*=\s*"([^"]+)"', clean):
                self.assertTrue(
                    os.path.isfile(os.path.join(STELLARIS_DIR, tex))
                    or os.path.isfile(os.path.join(MOD_DIR, tex)),
                    f"{rel}: missing texturefile {tex}",
                )

    def test_loc_dollar_macros_and_vanilla_ids(self):
        _, mod_loc, _ = load_mod_loc()
        for key, (ln, val) in mod_loc.items():
            for m in re.finditer(r'\$([A-Za-z0-9_.\-]+)(?:\|[A-Za-z0-9_%+=.\-]+)?\$', val):
                ref = m.group(1)
                self.assertTrue(
                    ref in mod_loc or ref in self.vanilla_loc,
                    f"Missing loc $ref$ '{ref}' in {key} (line {ln})",
                )

        required_vanilla = [
            "relic_triumph_cooldown",
        ]
        for k in required_vanilla:
            self.assertIn(k, self.vanilla_loc, f"Missing vanilla loc {k}")

        required_common = [
            "leader_trait_resilient",
            "leader_trait_meticulous",
            "resolution_tiyanki_conservation_act",
            "resolution_tiyanki_pest_control",
            "origin_primal_calling",
            "civic_beastmasters",
            "d_energy_1",
            "d_energy_2",
            "d_energy_3",
            "d_physics_2",
            "d_physics_3",
            "d_rare_crystals_1",
        ]
        for k in required_common:
            self.assertIn(k, self.common_keys, f"Missing vanilla common key: {k}")


@unittest.skipUnless(
    os.path.isdir(SCRIPT_DOCS_DIR),
    f"Stellaris script_documentation not found: {SCRIPT_DOCS_DIR}",
)
class TestEngineScriptDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def parse_doc(filename, rx):
            path = os.path.join(SCRIPT_DOCS_DIR, filename)
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read().replace("\r\n", "\n")
            return set(re.findall(rx, txt, re.M))

        cls.effects = parse_doc("effects.log", r"^([A-Za-z0-9_]+) - ")
        cls.triggers = parse_doc("triggers.log", r"^([A-Za-z0-9_]+) - ")
        cls.scopes = parse_doc("scopes.log", r"^([A-Za-z0-9_]+) - ")
        cls.modifiers = parse_doc("modifiers.log", r"^- ([A-Za-z0-9_]+), Category:")

        cls.scripted_effects = set()
        for fp in glob.glob(os.path.join(MOD_DIR, "common", "scripted_effects", "*.txt")):
            items, _ = parse_file_ast(fp)
            cls.scripted_effects.update(k for k, _, kind, _, _ in items if k and kind == "block")

        cls.scripted_triggers = set()
        for fp in glob.glob(os.path.join(MOD_DIR, "common", "scripted_triggers", "*.txt")):
            items, _ = parse_file_ast(fp)
            cls.scripted_triggers.update(k for k, _, kind, _, _ in items if k and kind == "block")

        if os.path.isdir(STELLARIS_DIR):
            top_block_re = re.compile(r"^([A-Za-z0-9_]+)\s*=\s*\{", re.M)
            for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", "scripted_effects", "**", "*.txt"), recursive=True):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    cls.scripted_effects.update(top_block_re.findall(f.read()))
            for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", "scripted_triggers", "**", "*.txt"), recursive=True):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    cls.scripted_triggers.update(top_block_re.findall(f.read()))

            mod_assign_re = re.compile(r"^\s*([a-z][a-z0-9_]+)\s*=\s*-?\d", re.M)
            for sub in ("traits", "static_modifiers", "specimens", "relics", "buildings", "starbase_buildings", "starbase_modules", "technology"):
                for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", sub, "**", "*.txt"), recursive=True):
                    with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                        cls.modifiers.update(mod_assign_re.findall(f.read()))
            for fp in glob.glob(os.path.join(STELLARIS_DIR, "common", "scripted_modifiers", "**", "*.txt"), recursive=True):
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    cls.modifiers.update(top_block_re.findall(f.read()))

    def _is_scope_or_param(self, key):
        for raw_seg in key.split("."):
            seg = raw_seg.rstrip("?")
            if not (
                seg in self.scopes
                or seg in SCOPE_REFS
                or seg.startswith("event_target:")
                or seg.startswith("$")
                or seg.startswith("@")
            ):
                return False
        return True

    def _validate_effect_block(self, block, rel, errs):
        for k, _, kind, val, line in block:
            if not k:
                if kind == "block":
                    self._validate_effect_block(val, rel, errs)
                continue
            if k in EFFECT_CONTROL_KEYS:
                if kind == "block":
                    if k in ("limit", "trigger"):
                        self._validate_trigger_block(val, rel, errs)
                    elif k == "while":
                        for wk, wop, wkind, wval, wline in val:
                            if wk == "limit" and wkind == "block":
                                self._validate_trigger_block(wval, rel, errs)
                            elif wk == "count" and wkind == "scalar":
                                continue
                            else:
                                self._validate_effect_block([(wk, wop, wkind, wval, wline)], rel, errs)
                    elif k in ("random_list", "locked_random_list"):
                        for wk, _, wkind, wval, wline in val:
                            if wkind != "block":
                                continue
                            for sk, sop, skind, sval, sline in wval:
                                if sk == "modifier" and skind == "block":
                                    filtered = [item for item in sval if not (item[0] in ("factor", "add") and item[2] == "scalar")]
                                    self._validate_trigger_block(filtered, rel, errs)
                                else:
                                    self._validate_effect_block([(sk, sop, skind, sval, sline)], rel, errs)
                    elif k == "switch":
                        for sk, sop, skind, sval, sline in val:
                            if skind == "block" and sk != "trigger":
                                self._validate_effect_block(sval, rel, errs)
                    elif k != "custom_tooltip_with_params":
                        self._validate_effect_block(val, rel, errs)
                continue

            if self._is_scope_or_param(k):
                if kind == "block":
                    self._validate_effect_block(val, rel, errs)
                continue

            if k not in self.effects and k not in self.scripted_effects:
                errs.append(f"{rel}:{line}: unknown effect or scope {k!r}")
                continue

            if k in self.scripted_effects:
                continue

            if kind == "block":
                sub_modes = EFFECT_SUBBLOCK_HANDLERS.get(k)
                if sub_modes is None:
                    # Scope/iteration effect like every_* / random_* / ordered_* or effect with inner effects
                    for sk, sop, skind, sval, sline in val:
                        if sk == "limit" and skind == "block":
                            self._validate_trigger_block(sval, rel, errs)
                        elif sk in ("position", "count", "max", "min") and skind == "scalar":
                            continue
                        else:
                            self._validate_effect_block([(sk, sop, skind, sval, sline)], rel, errs)
                else:
                    for sk, sop, skind, sval, sline in val:
                        if sk in sub_modes and skind == "block":
                            self._validate_effect_block(sval, rel, errs)

    def _validate_trigger_block(self, block, rel, errs):
        for k, _, kind, val, line in block:
            if not k:
                if kind == "block":
                    self._validate_trigger_block(val, rel, errs)
                continue
            if k in TRIGGER_CONTROL_KEYS:
                if kind == "block" and k != "custom_tooltip":
                    self._validate_trigger_block(val, rel, errs)
                elif k == "custom_tooltip" and kind == "block":
                    self._validate_trigger_block(val, rel, errs)
                continue

            if self._is_scope_or_param(k):
                if kind == "block":
                    self._validate_trigger_block(val, rel, errs)
                continue

            if k not in self.triggers and k not in self.scripted_triggers:
                errs.append(f"{rel}:{line}: unknown trigger or scope {k!r}")
                continue

            if k in self.scripted_triggers:
                continue

            if kind == "block":
                if k in ("check_variable", "resource_stockpile_compare", "has_opinion_modifier", "count_owned_pop"):
                    # Trigger with parameter keys
                    for sk, sop, skind, sval, sline in val:
                        if sk == "limit" and skind == "block":
                            self._validate_trigger_block(sval, rel, errs)
                elif k == "switch":
                    for sk, sop, skind, sval, sline in val:
                        if skind == "block":
                            self._validate_trigger_block(sval, rel, errs)
                else:
                    self._validate_trigger_block(val, rel, errs)

    def _validate_modifier_block(self, block, rel, errs, allow_structural=True):
        skip_keys = {
            "potential",
            "custom_tooltip",
            "show_only_custom_tooltip",
            "desc",
            "icon",
            "icon_frame",
            "important",
            "hide_if_no_modifier",
            "mult",
            "factor",
            "add",
        }
        for k, _, kind, val, line in block:
            if not k:
                continue
            if k == "potential" and kind == "block":
                self._validate_trigger_block(val, rel, errs)
                continue
            if allow_structural and k in skip_keys:
                continue
            if kind == "scalar":
                if k not in self.modifiers:
                    errs.append(f"{rel}:{line}: unknown modifier key {k!r}")

    def test_modifiers_exist_in_modifiers_log(self):
        errs = []
        mod_block_keys = {
            "modifier",
            "triggered_country_modifier",
            "triggered_planet_modifier",
            "triggered_station_modifier",
            "triggered_system_modifier",
            "country_modifier",
            "ship_modifier",
            "starbase_modifier",
            "system_modifier",
            "planet_modifier",
            "waystation_network_system_modifier",
            "waystation_network_country_modifier",
            "triggered_waystation_network_system_modifier",
            "triggered_waystation_network_country_modifier",
        }

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "static_modifiers", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if k and kind == "block":
                    self._validate_modifier_block(body, rel, errs)

        for subdir in ("specimens", "relics", "buildings", "starbase_buildings", "starbase_modules", "traits", "technology"):
            for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", subdir, "*.txt"))):
                rel = os.path.relpath(fp, MOD_DIR)
                items, _ = parse_file_ast(fp)
                for k, _, kind, body, _ in items:
                    if not k or kind != "block":
                        continue
                    for ik, _, ikind, iv, _ in body:
                        if ik in mod_block_keys and ikind == "block":
                            self._validate_modifier_block(iv, rel, errs)
                        elif subdir == "technology" and ik == "technology_swap" and ikind == "block":
                            for sk, _, skind, sv, _ in iv:
                                if sk in mod_block_keys and skind == "block":
                                    self._validate_modifier_block(sv, rel, errs)

        tenet_mod_blocks = {
            "triggered_country_modifier",
            "triggered_colony_modifier",
            "triggered_system_modifier",
            "triggered_pop_group_modifier",
        }
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "ideologies", "tenets", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ik == "tier" and ikind == "block":
                        for tk, _, tkind, tv, _ in iv:
                            if tk in tenet_mod_blocks and tkind == "block":
                                self._validate_modifier_block(tv, rel, errs)

        self.assertEqual(errs, [], "\n".join(errs))

    def test_effects_and_triggers_exist_in_engine_logs(self):
        errs = []

        # Scripted effects & triggers
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "scripted_effects", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if k and kind == "block":
                    self._validate_effect_block(body, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "scripted_triggers", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if k and kind == "block":
                    self._validate_trigger_block(body, rel, errs)

        # Events
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "events", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block" or (k != "event" and not k.endswith("_event")):
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ikind != "block":
                        continue
                    if ik in ("trigger", "abort_trigger"):
                        self._validate_trigger_block(iv, rel, errs)
                    elif ik in ("immediate", "after"):
                        self._validate_effect_block(iv, rel, errs)
                    elif ik == "desc":
                        for dk, _, dkind, dv, _ in iv:
                            if dk == "trigger" and dkind == "block":
                                self._validate_trigger_block(dv, rel, errs)
                    elif ik == "option":
                        for ok, sop, okind, ov, oline in iv:
                            if ok in ("trigger", "allow") and okind == "block":
                                self._validate_trigger_block(ov, rel, errs)
                            elif ok == "ai_chance" and okind == "block":
                                for ak, _, akind, av, _ in ov:
                                    if ak == "modifier" and akind == "block":
                                        for mk, _, mkind, mv, _ in av:
                                            if mk not in ("factor", "add"):
                                                self._validate_trigger_block([(mk, "=", mkind, mv, 0)], rel, errs)
                            elif ok != "name":
                                self._validate_effect_block([(ok, sop, okind, ov, oline)], rel, errs)

        # Situations, decisions, special_projects, buildings, starbase_buildings, relics
        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "situations", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ikind != "block":
                        continue
                    if ik in ("abort_trigger",):
                        self._validate_trigger_block(iv, rel, errs)
                    elif ik in ("on_start", "on_progress_complete", "on_fail", "on_abort"):
                        self._validate_effect_block(iv, rel, errs)
                    elif ik == "approach":
                        for ak, _, akind, av, _ in iv:
                            if akind != "block":
                                continue
                            if ak in ("potential", "allow"):
                                self._validate_trigger_block(av, rel, errs)
                            elif ak == "active_effect":
                                self._validate_effect_block(av, rel, errs)
                            elif ak == "ai_weight":
                                for mk, _, mkind, mv, _ in av:
                                    if mk == "modifier" and mkind == "block":
                                        for tk, _, tkind, tv, _ in mv:
                                            if tk not in ("factor", "add"):
                                                self._validate_trigger_block([(tk, "=", tkind, tv, 0)], rel, errs)
                    elif ik == "monthly_progress":
                        for mk, _, mkind, mv, _ in iv:
                            if mk == "modifier" and mkind == "block":
                                for tk, _, tkind, tv, _ in mv:
                                    if tk not in ("add", "desc", "potential", "factor"):
                                        self._validate_trigger_block([(tk, "=", tkind, tv, 0)], rel, errs)
                                    elif tk == "potential" and tkind == "block":
                                        self._validate_trigger_block(tv, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "decisions", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ikind != "block":
                        continue
                    if ik in ("potential", "allow"):
                        self._validate_trigger_block(iv, rel, errs)
                    elif ik == "effect":
                        self._validate_effect_block(iv, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "relics", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ik in ("potential", "active_effect"):
                        if ik == "potential":
                            self._validate_trigger_block(iv, rel, errs)
                        else:
                            self._validate_effect_block(iv, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "special_projects", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if k == "special_project" and kind == "block":
                    for ik, _, ikind, iv, _ in body:
                        if ik in ("on_success", "on_fail") and ikind == "block":
                            self._validate_effect_block(iv, rel, errs)
                        elif ik == "abort_trigger" and ikind == "block":
                            self._validate_trigger_block(iv, rel, errs)

        for subdir in ("starbase_modules", "starbase_buildings"):
            for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", subdir, "*.txt"))):
                rel = os.path.relpath(fp, MOD_DIR)
                items, _ = parse_file_ast(fp)
                for k, _, kind, body, _ in items:
                    if not k or kind != "block":
                        continue
                    for ik, _, ikind, iv, _ in body:
                        if ik in ("potential", "possible") and ikind == "block":
                            self._validate_trigger_block(iv, rel, errs)
                        elif ik in (
                            "triggered_station_modifier",
                            "triggered_planet_modifier",
                            "triggered_country_modifier",
                            "triggered_system_modifier",
                        ) and ikind == "block":
                            for mk, _, mkind, mv, _ in iv:
                                if mk in ("potential", "possible") and mkind == "block":
                                    self._validate_trigger_block(mv, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "ideologies", "tenets", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ik == "potential" and ikind == "block":
                        self._validate_trigger_block(iv, rel, errs)
                    elif ik in ("on_unlock", "on_lock") and ikind == "block":
                        self._validate_effect_block(iv, rel, errs)
                    elif ik == "swappable_data" and ikind == "block":
                        for sk, _, skind, sv, _ in iv:
                            if sk == "swap_type" and skind == "block":
                                for tk, _, tkind, tv, _ in sv:
                                    if tk == "trigger" and tkind == "block":
                                        self._validate_trigger_block(tv, rel, errs)
                    elif ik == "tier" and ikind == "block":
                        for tk, _, tkind, tv, _ in iv:
                            if tk and tk.startswith("triggered_") and tk.endswith("_modifier") and tkind == "block":
                                for mk, _, mkind, mv, _ in tv:
                                    if mk in ("potential", "possible") and mkind == "block":
                                        self._validate_trigger_block(mv, rel, errs)

        for fp in sorted(glob.glob(os.path.join(MOD_DIR, "common", "technology", "*.txt"))):
            rel = os.path.relpath(fp, MOD_DIR)
            items, _ = parse_file_ast(fp)
            for k, _, kind, body, _ in items:
                if not k or kind != "block":
                    continue
                for ik, _, ikind, iv, _ in body:
                    if ik == "technology_swap" and ikind == "block":
                        for sk, _, skind, sv, _ in iv:
                            if sk == "trigger" and skind == "block":
                                self._validate_trigger_block(sv, rel, errs)

        self.assertEqual(errs, [], "\n".join(errs))

    def test_mass_test_scripts_valid(self):
        tests_dir = os.path.dirname(os.path.abspath(__file__))
        errs = []
        for name in ("sfo_mass_test.txt", "sfo_mass_popups.txt"):
            path = os.path.join(tests_dir, name)
            self.assertTrue(os.path.isfile(path), f"Missing mass test script: {path}")
            with open(path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertGreater(len(lines), 0, f"{name}: empty script")

            for lineno, line in enumerate(lines, start=1):
                self.assertTrue(line.strip(), f"{name}:{lineno}: blank lines are rejected by console `run`")
                self.assertFalse(line.lstrip().startswith("#"), f"{name}:{lineno}: comment lines are rejected by console `run`")
                self.assertLessEqual(len(line), 1024, f"{name}:{lineno}: line length {len(line)} exceeds 1024 chars")
                self.assertTrue(
                    line.startswith("effect ") or line.startswith("event "),
                    f"{name}:{lineno}: console `run` line must start with `effect ` or `event `",
                )
                if line.startswith("effect "):
                    body = line[len("effect "):]
                    depth = 0
                    in_q = False
                    esc = False
                    for ch in body:
                        if esc:
                            esc = False
                        elif ch == "\\" and in_q:
                            esc = True
                        elif ch == '"':
                            in_q = not in_q
                        elif not in_q:
                            if ch == "{":
                                depth += 1
                            elif ch == "}":
                                depth -= 1
                                self.assertGreaterEqual(depth, 0, f"{name}:{lineno}: negative brace depth")
                    self.assertFalse(in_q, f"{name}:{lineno}: unclosed string literal")
                    self.assertEqual(depth, 0, f"{name}:{lineno}: unbalanced braces (depth={depth})")

                    items, _ = parse_block_items(tokenize_pdx(body), 0)
                    self._validate_effect_block(items, f"{name}:{lineno}", errs)
                    for m in re.finditer(r'\blog\s*=\s*"([^"]*)"', body):
                        msg = m.group(1)
                        self.assertFalse(
                            "[" in msg or "]" in msg,
                            f"{name}:{lineno}: log text must not contain '[' or ']' (Stellaris parses them as loc commands): {msg!r}",
                        )

        self.assertEqual(errs, [], "\n".join(errs))


if __name__ == "__main__":
    unittest.main()
