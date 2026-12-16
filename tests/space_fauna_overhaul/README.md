# Space Fauna Overhaul — Testing Guide

All testing utilities live here outside `space_fauna_overhaul/` so Steam Workshop builds stay clean.

## 1. Automated Static & Engine Validation
Runs syntax/metadata checks, localization & prose lint, scope/debug isolation checks, vanilla v4.6.* asset verification, and Stellaris `script_documentation` (`effects.log`, `triggers.log`, `modifiers.log`, `scopes.log`) checks across both the mod and the console mass test scripts:

```bash
python3 -m unittest discover -s tests/space_fauna_overhaul -v
```

Paths default to the local setup and can be overridden via `SFO_MOD_DIR`, `STELLARIS_DIR`, and `STELLARIS_USER_DIR`.

## 2. Local Dev Linking (No Duplicate Leftovers)
Creates `space_fauna_overhaul_dev.mod` in Stellaris's `mod/` directory under `"Space Fauna Overhaul [LOCAL DEV]"` (without `remote_file_id`) and copies `sfo_mass_test.txt` & `sfo_mass_popups.txt` into the Stellaris user folder (PhysFS blocks symlinks by default):

```bash
python3 tests/space_fauna_overhaul/dev_link.py status
python3 tests/space_fauna_overhaul/dev_link.py link
# Disable Workshop "Space Fauna Overhaul" and enable "Space Fauna Overhaul [LOCAL DEV]" in your playset
python3 tests/space_fauna_overhaul/dev_link.py unlink
```

## 3. In-Game Mass Test & Console QA Menu
Open the in-game console (`~`) after loading a save:

- **Headless mass assertion sweep** (tests all 6 spawners, cleanup, reanimated fleets, star dimming/restoration, all 6 situations, specimens, mastery counter, Living Astrolabe relic, static modifiers, technologies, unlock flags, orbital hazard seeding, special project, and opinion modifiers):
  ```text
  run sfo_mass_test.txt
  ```
- **Staggered popup UI tour** (schedules the 6 initial outbreak popups, pre-hatch warning, Capstone Relic, and Neighbor Aid offer cleanly over Days 0–18 when unpaused):
  ```text
  run sfo_mass_popups.txt
  ```
- **Interactive menu** (pick specific chains, dilemmas, failure states, Devourer incubation/hatch, or Neighbor Aid):
  ```text
  event sfo_debug.1
  ```

## 4. Post-Run Verification (`game.log` + `error.log`)
After running `run sfo_mass_test.txt`, check both `SFO_MASS_TEST:` assertions in `game.log` and zero Space Fauna Overhaul errors in `error.log`:

```bash
python3 tests/space_fauna_overhaul/check_error_log.py --mass-test
```
