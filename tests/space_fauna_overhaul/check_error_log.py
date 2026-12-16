#!/usr/bin/env python3
"""Filter Stellaris error.log and optionally parse `SFO_MASS_TEST:` results in game.log."""

import argparse
from collections import Counter
from datetime import datetime
import os
import re
import sys

USER_DIR = os.environ.get("STELLARIS_USER_DIR", "/home/dukkokun/.local/share/Paradox Interactive/Stellaris")
DEFAULT_ERROR_LOG = os.path.join(USER_DIR, "logs", "error.log")
DEFAULT_GAME_LOG = os.path.join(USER_DIR, "logs", "game.log")

SFO_PATTERN = re.compile(
    r"(?:space_fauna_overhaul|SFO_|NAME_SFO_|"
    r"(?:r_|decision_|sm_|building_|tech_|trait_|situation_|approach_|stage_|opinion_)?sfo_|"
    r"\bsfo\.\d+)"
)

QA_CHECKLIST = """Space Fauna Overhaul In-Game QA Checklist
1. Link local dev copy & console test scripts (if not already linked):
   python3 tests/space_fauna_overhaul/dev_link.py link
2. In Paradox Launcher / Playset:
   Disable Workshop 'Space Fauna Overhaul', enable 'Space Fauna Overhaul [LOCAL DEV]'.
3. Launch Stellaris, start/load a game, open console (~), and run automated assertions:
   run sfo_mass_test.txt
4. Optionally run the interactive QA menu or staggered UI popup tour:
   event sfo_debug.1
   run sfo_mass_popups.txt
5. Verify mass test assertions + error.log:
   python3 tests/space_fauna_overhaul/check_error_log.py --mass-test
6. Unlink local dev mod and symlinks when finished:
   python3 tests/space_fauna_overhaul/dev_link.py unlink
"""


def check_error_log(path):
    if not os.path.isfile(path):
        print(f"ERROR: Log file not found: {path}", file=sys.stderr)
        return False

    st = os.stat(path)
    mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    print(f"Log: {path}")
    print(f"Modified: {mtime} | Size: {st.st_size:,} bytes")

    counts = Counter()
    order = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = raw_line.rstrip("\r\n")
            if SFO_PATTERN.search(line):
                norm = re.sub(r"^\[\d{2}:\d{2}:\d{2}\]", "", line)
                if norm not in counts:
                    order.append(norm)
                counts[norm] += 1

    if not order:
        print("PASS: 0 Space Fauna Overhaul entries in error.log")
        return True

    total_hits = sum(counts.values())
    print(f"FAIL: {total_hits} matching line(s) ({len(order)} unique):")
    for entry in order:
        suffix = f" (x{counts[entry]})" if counts[entry] > 1 else ""
        print(f"  {entry}{suffix}")
    return False


def check_mass_test_log(path):
    if not os.path.isfile(path):
        print(f"ERROR: game.log not found: {path}", file=sys.stderr)
        return False

    markers = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            idx = raw_line.find("SFO_MASS_TEST:")
            if idx != -1:
                markers.append(raw_line[idx:].rstrip("\r\n"))

    if not markers:
        print(f"FAIL: No SFO_MASS_TEST: output found in {path}")
        print("Run `run sfo_mass_test.txt` in the Stellaris console first.")
        return False

    start_indices = [i for i, m in enumerate(markers) if "=== START ===" in m]
    if start_indices:
        latest = markers[start_indices[-1]:]
    else:
        latest = markers

    completed = any("=== COMPLETE ===" in m for m in latest)
    passes = [m for m in latest if "SFO_MASS_TEST: PASS:" in m]
    skips = [m for m in latest if "SFO_MASS_TEST: SKIP:" in m]
    fails = [m for m in latest if "SFO_MASS_TEST: FAIL:" in m]

    print(f"Game log: {path}")
    for line in latest:
        print(f"  {line}")
    print(f"Mass test summary: PASS={len(passes)} | SKIP={len(skips)} | FAIL={len(fails)} | COMPLETE={completed}")
    return completed and len(fails) == 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", default=DEFAULT_ERROR_LOG, help="Path to Stellaris error.log")
    parser.add_argument("--game-log", default=DEFAULT_GAME_LOG, help="Path to Stellaris game.log")
    parser.add_argument("--mass-test", action="store_true", help="Parse latest SFO_MASS_TEST: run in game.log alongside error.log")
    parser.add_argument("--checklist", action="store_true", help="Print in-game QA checklist and exit")
    args = parser.parse_args()

    if args.checklist:
        print(QA_CHECKLIST.rstrip())
        return 0

    ok = True
    if args.mass_test:
        ok = check_mass_test_log(args.game_log) and ok
        print()
    ok = check_error_log(args.log) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
