#!/usr/bin/env python3
"""Safely link or unlink the local dev copy of Space Fauna Overhaul and console test scripts."""

import argparse
import filecmp
import os
import shutil
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
MOD_DIR = os.environ.get(
    "SFO_MOD_DIR",
    "/home/dukkokun/Projects/stellaris-mods/space_fauna_overhaul",
)
STELLARIS_USER_DIR = os.environ.get(
    "STELLARIS_USER_DIR",
    "/home/dukkokun/.local/share/Paradox Interactive/Stellaris",
)
USER_MOD_DIR = os.path.join(STELLARIS_USER_DIR, "mod")
DEV_MOD_FILE = os.path.join(USER_MOD_DIR, "space_fauna_overhaul_dev.mod")
UGC_MOD_FILE = os.path.join(USER_MOD_DIR, "ugc_3856730203.mod")
UNEXPECTED_LOCAL_MOD = os.path.join(USER_MOD_DIR, "space_fauna_overhaul.mod")
UNEXPECTED_LOCAL_DIR = os.path.join(USER_MOD_DIR, "space_fauna_overhaul")
CONSOLE_SCRIPTS = ("sfo_mass_test.txt", "sfo_mass_popups.txt")

DEV_DESCRIPTOR_TEMPLATE = """version="1.1.0-dev"
tags={
\t"Gameplay"
\t"Events"
\t"Balance"
\t"Spaceships"
}
name="Space Fauna Overhaul [LOCAL DEV]"
picture="thumbnail.png"
supported_version="v4.6.*"
path="__MOD_PATH__"
"""


def _script_link_paths(name):
    return os.path.join(TESTS_DIR, name), os.path.join(STELLARIS_USER_DIR, name)


def cmd_status():
    print(f"User mod dir: {USER_MOD_DIR}")
    print(f"Dev descriptor ({os.path.basename(DEV_MOD_FILE)}): {'LINKED' if os.path.exists(DEV_MOD_FILE) else 'NOT LINKED'}")
    print(f"Workshop descriptor ({os.path.basename(UGC_MOD_FILE)}): {'PRESENT' if os.path.exists(UGC_MOD_FILE) else 'ABSENT'}")
    for name in CONSOLE_SCRIPTS:
        src, dst = _script_link_paths(name)
        if os.path.islink(dst):
            state = "SYMLINK (incompatible with Stellaris PhysFS — re-run link)"
        elif os.path.isfile(dst):
            in_sync = os.path.isfile(src) and filecmp.cmp(src, dst, shallow=False)
            state = "INSTALLED (in sync)" if in_sync else "INSTALLED (out of sync — re-run link)"
        else:
            state = "NOT INSTALLED"
        print(f"Console script ({name}): {state}")

    unexpected = []
    if os.path.exists(UNEXPECTED_LOCAL_MOD):
        unexpected.append(UNEXPECTED_LOCAL_MOD)
    if os.path.exists(UNEXPECTED_LOCAL_DIR):
        unexpected.append(UNEXPECTED_LOCAL_DIR)
    if unexpected:
        print(f"WARNING: Unexpected local duplicate(s) found: {', '.join(unexpected)}")
    else:
        print("Duplicate local mod check: clean")
    return 0


def cmd_link():
    if not os.path.isdir(MOD_DIR):
        print(f"ERROR: Mod source directory not found: {MOD_DIR}", file=sys.stderr)
        return 1
    os.makedirs(USER_MOD_DIR, exist_ok=True)
    abs_mod_dir = os.path.abspath(MOD_DIR)
    content = DEV_DESCRIPTOR_TEMPLATE.replace("__MOD_PATH__", abs_mod_dir)
    with open(DEV_MOD_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"Linked: {DEV_MOD_FILE} -> {abs_mod_dir}")

    for name in CONSOLE_SCRIPTS:
        src, dst = _script_link_paths(name)
        if os.path.islink(dst):
            os.remove(dst)
        shutil.copy2(src, dst)
        print(f"Copied console script: {dst}")

    print("Next: in your Stellaris playset, disable the Steam Workshop 'Space Fauna Overhaul' mod and enable 'Space Fauna Overhaul [LOCAL DEV]'.")
    return 0


def cmd_unlink():
    if os.path.isfile(DEV_MOD_FILE):
        os.remove(DEV_MOD_FILE)
        print(f"Removed: {DEV_MOD_FILE}")
    else:
        print(f"Already unlinked (not present): {DEV_MOD_FILE}")

    for name in CONSOLE_SCRIPTS:
        _, dst = _script_link_paths(name)
        if os.path.islink(dst) or os.path.isfile(dst):
            os.remove(dst)
            print(f"Removed console script: {dst}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "link", "unlink"), help="Link management action")
    args = parser.parse_args()

    if args.action == "status":
        return cmd_status()
    if args.action == "link":
        return cmd_link()
    return cmd_unlink()


if __name__ == "__main__":
    raise SystemExit(main())
