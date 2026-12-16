# Espionage Operations Overhaul - Future Work Notes

Ideas deferred from `v1.3.0` while keeping the mod as a compatible companion to **Chris’ Covert Operations** (`3496262792`):

## Additional Cross-Hooks onto CCO Operations (via `on_operation_finished` / `eo_op.900`)
- **Hook *Smuggle Predators* (`operation_smuggle_predators` / `_ai`)**:
  - Small chance your smuggling team keeps a live apex specimen instead of releasing the whole batch.
  - Follow-up event with government/ethic flavor: tame it into a unique planetary/assault army, harvest a Society research windfall, or trigger a brief containment breach on your own frontier colony.
- **Hook *Infiltrate Fleet Command* (`operation_infiltrate_fleet_command` / `_ai`)**:
  - Small chance to exfiltrate live naval IFF/targeting keys, granting a temporary combat damage/tracking modifier specifically against that target or flipping a disgruntled squadron commander.
- **Hook *Branch Shutdown* (`corporate_purge_operations` / `_ai`)**:
  - Small chance to skim liquidated MegaCorp escrow vaults for Energy/Trade or poach a bitter corporate executive when a branch office collapses.

## Existing Operation & Counter-Espionage Upgrades
- **Branching Twist for `Siphon Resources` (`eo_op.115`)**:
  - Small chance the clearinghouse heist uncovers an unindexed black-budget slush fund (extra rare resource cache) or flips a panicked enemy auditor into an ongoing Asset / intel leak.
- **Counter-Espionage "Turn the Spy" Chain**:
  - When holding a strong Encryption advantage over an empire running a hostile Spy Network against you, fire a narrative intercept event allowing you to feed poisoned telemetry, ransom the operative, or flip them into a free Asset + Spy Network boost against their own home empire (with government/ethic flavor).
