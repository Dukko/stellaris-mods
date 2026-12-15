
# TO-DO
- Approximate minimum/maximum potential nanite/ship yield info for Nanite Harvester sites
- New search: Which of your colonies will add the most rare resource production to miners
- Habitat search variant: Most rare resource districts

# 1.10 (4.6.1)
## Updates
- Updated `supported_version` to `v4.6.*` for Stellaris 4.6.1 compliance.
- Updated Dyson Swarm placement trigger to exclude `red_giant_unstable` stars, use `is_multiple_star = no`, and check `has_planet_flag` instead of `has_carrier_flag` for existing megastructures.
- Updated Quantum Catapult / Stellar Cannon placement trigger to use `is_multiple_star = no`.
- Updated Habitat system trigger to also exclude systems with a ruined Ring World (`ring_world_ruined`).
- Updated Arc Furnace / Dyson Swarm / Pyroclastic Resonator menu conditions (`has_machine_age_dlc`, `has_shroud_dlc`, `is_nomadic = no`).
- Prevented duplicate megastructure built/upgraded alerts in 4.6.1 (vanilla `utopia.4006` and `utopia.4007` now natively notify for Hyper Relays, Arc Furnaces, and Dyson Swarms).
## Bugfix
- Excluded Gestalt empires (`is_gestalt = no`) and Fallen/Awakened Empires from Branch Office colony search results.

# 1.09
## Improvements
- Dyson Swarm search distance now rounds to one decimal place.
## Bugfix
- Fixed unlocalized non-English strings in Waystation and Dyson Swarm search results.
- Translated some text that hadn't been translated from English into other languages, mainly in habitat search.

# 1.08
## Improvements
- Added Waystation system search for nomadic empires.
- Added Branch Office colony search for corporate empires.
- Expanded all searches with options to include systems you don't own that neighbor you (or your existing wayline), or all systems you've surveyed.
- Dyson Swarm search will now find stars that somehow manage to get trade value deposits.
## Updates
- Quantum Catapult search renamed to also include Stellar Cannon, since they have the same build location requirements.
- Updated habitat search for rare resource deposits now increasing max energy/mining districts.
- Searches now account for the special star deposits from the Red Giant origin.
## Known Issues
- (base game bug) Dyson Swarm search floods error.log with false `Unknown promotion `carrier` in text: ` errors.

# 1.07
## Improvement
- Added Pyroclastic Resonator search option, which will find your top 5 systems with the most molten worlds.

# 1.06
## Bugfix
- Fixed Arc Furnace search returning the 1st, 3rd, 6th, 10th, and 15th best systems instead of the top 5.

# 1.05
## Bugfix
- Fixed event option localizations to again properly display correct deposit and habitat district amounts. (Thanks to Walshicus for the solution!)
- Arc Furnace search should no longer return invalid or duplicate systems when you own less than 5 valid systems.

# 1.04
## Improvements
- Habitat search now color codes max district counts red if 0 and green if 6+, to make them easier to read at a glance.
## Bugfix
- Fixed an logic error causing the 2nd best habitat system for a district type to sometimes be overlooked

# 1.03 (4.0)
## Improvements
- Removed some restrictions on using the decision. Having the required DLC enabled will now also enable associated options, so you can plan ahead.
## Updates
- Updated habitat search for how habitats now work in 4.0
- Accounts for new orbital deposits in 4.0: d_food_4, d_food_5

# 1.02
## Improvements
- Base Ideal System Locator decision now always available, though each specific search still only unlocks when relevent.
- (Requested by @Benedictus) Arc Furnace search is now automatically unlocked if the Gigastructural Engineering mod is active, for use in placing kilostructures that function similarly.
## Updates
- Updated habitat search function for new restriction on habitat placement in 3.13

# 1.01
## Bugfix
- Ideal System Locator decision now also unlocked by Hyper Relays tech, so you can enable notifications

# 1.0
## Improvements
- Added Ice Mining Station starbase building site search
- Added Quantum Catapult site search
- Added toggleable notifications for building/upgrading Hyper Relays, Arc Furnaces, and Dyson Swarms
## Updates
- Updated Arc Furnace search rules to match 3.12.4 placement rules
- Ideal System Locator decision now also unlocked by Quantum Catapult tech and Hydrocentric AP
## Compatability
- Dyson Swarm search now uses the is_binary_star and is_trinary_star scripted triggers instead of directly checking the 14 vanilla binary/trinary system variants. This should make the mod properly exclude system variants added by other mods, assuming they update those triggers.

# 0.4
# 0.3
# 0.2
# 0.1