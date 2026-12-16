# Testing Espionage Operations Overhaul

## 1. Automated Static & Cross-Mod Suite

Run from repo root (`/home/dukkokun/Projects/stellaris-mods`):

```bash
python3 tests/test_espionage_overhaul.py -v
```

Checks script braces/quotes, thumbnail PNG size (`< 1 MB`), event/modifier/opinion/war-goal/trigger/effect cross-references, UTF-8 BOM & localisation completeness (0 em dashes), vanilla icon/sprite/CB existence, and compatibility with **Chris’ Covert Operations** (`3496262792`).

## 2. Testing Unreleased Changes in Stellaris

Link the repo working copy temporarily into the Paradox Launcher without affecting Workshop `ugc_3856489131.mod`:

```bash
python3 tests/test_espionage_overhaul.py --link-local
```

In Paradox Launcher:
1. Disable the Workshop `Espionage Operations Overhaul` entry.
2. Enable `Espionage Operations Overhaul [LOCAL DEV]` and keep it ordered **below** `Chris’ Covert Operations`.

When done testing, remove the local dev descriptor:

```bash
python3 tests/test_espionage_overhaul.py --unlink-local
```

## 3. Scripted Mass Test (Recommended)

Install the local dev mod link and copy the console scripts (`eo_mass_test.txt`, `eo_mass_test_setup.txt`, and `eo_mass_test_events.txt`) into `~/.local/share/Paradox Interactive/Stellaris/` (PhysFS blocks symlinks by default, so regular files are copied):

```bash
python3 tests/test_espionage_overhaul.py --install-mass-test
```

Launch a test galaxy with **Chris’ Covert Operations** + **Espionage Operations Overhaul [LOCAL DEV]** (ordered after CCO), open the console (`~`), and run:

```text
run eo_mass_test.txt
```

Or run each effect script individually:

```text
effect_file eo_mass_test_setup.txt
effect_file eo_mass_test_events.txt
```

- `eo_mass_test.txt` invokes `effect_file` for both PDX effect scripts in sequence (Stellaris console `run` executes single console commands line-by-line, while `effect_file` executes Clausewitz script blocks).
- `eo_mass_test_setup.txt` resolves your country scope even with a planet/star/fleet selected, grants QA resources, establishes galactic comms, creates an overlord + subject pair, ensures a 2+ member AI federation, seeds stealable Relics + an upgrading megastructure, boosts active spy networks + Assets, smoke-tests all 15 static modifiers and 10 opinion modifiers, and logs `EO_MASS_TEST:` assertions.
- `eo_mass_test_events.txt` fires all 7 branching chains (`eo_op.420`, `eo_op.518`+`520`, `eo_op.620`, `eo_op.670`, `eo_op.716`+`717`, `eo_op.767`+`768`, `eo_op.816`) and logs `EO_MASS_TEST:` `PASS`/`SKIP` markers to `game.log`.

After quitting Stellaris, check logs and remove the temporary local files:

```bash
python3 tests/test_espionage_overhaul.py --check-log --mass-test
python3 tests/test_espionage_overhaul.py --clean-mass-test
```

## 4. Check Logs Manually

```bash
python3 tests/test_espionage_overhaul.py --check-log
python3 tests/test_espionage_overhaul.py --check-log --mass-test
```

- `--check-log` scans `error.log` (exits `0` if only expected `zz_eo_*` LIOS override notices appear) and prints `EO_MASS_TEST:` output from `game.log`.
- `--mass-test` also requires `EO_MASS_TEST:` entries with `FAIL=0` and `COMPLETE=True`.
