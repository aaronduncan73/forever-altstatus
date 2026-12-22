# VoidQuest data for WoW Forever

The [aaronduncan73 fork](https://github.com/aaronduncan73/voidquest/tree/2990f8caa7ff40ef63df23dcef992b9be804341b)
provided ForeverRep.lua (vendor tooltip scan, 2026-11-09 17:03) and
ForeverTrainer.lua (class spells and trainer positions from the same revision).
See LICENSE (GPL-3.0) and NOTICE.txt for upstream credits.

From the project root run `python tools/make_voidquest.py path/to/voidquest`
with that revision checked out. Review changes and update the revision and
scan date here when refreshing. What next reads the generated rules.json from ForeverRules.lua. An installed
VoidQuest literal rule table takes priority per quest. See ForeverZone.lua
F:Rule and undonePrev for eligibility (pa requires all, py requires one).

Raid rewards use ForeverRaidQuests.lua from the same revision. Run
`python tools/make_raidquests.py path/to/voidquest/ForeverRaidQuests.lua`.
Each raidquests.json row records the raid expression and any explicit
"after quest" link in the generated comment. Installed rows take priority.
A plus requires every group and a slash allows any raid within that group.
The desktop reads active companion raidLockouts (raid name to Unix reset)
and completed ancestors for the same character only. Refresh after a reset.

## Fast level paths

Run `python tools/make_fastlevel.py path/to/voidquest/FastLevelData.lua`
at the pinned revision above. Add `--check` to verify without writing.
The source fingerprint and byte comparison both normalise CRLF to LF.
The 56 paths are stored as ordered step strings. The app reads literal routes
from the installed VoidQuest first, then uses the bundled data for missing keys
or an unreadable installation. Quest names and quest locations come from the
existing local quest reader. No installed files enter the build.

When updating this snapshot, compare all quest and pickup IDs with the numeric
keys of the same revision's ForeverQuests.lua. At 2990f8c only 1149 and 1150
are absent. The levelling resolver records that difference by path date so that
these quests are not offered as new pickups. Logged quests still take priority.

## Quests

Run `python tools/make_questdata.py path/to/voidquest` at the pinned revision above, after
make_voidquest.py because it reads rules.json. Add `--check` to compare without writing.
questdata.py serves quests.json in the same rows as an installed QuestieDB, and is used only
when QuestieDB isn't installed. No installed files enter the build.

- Quests VoidQuest marks as hidden (X in ForeverFaction) are left out.
- Zones use the game's area numbers. Places without one here are 100000 plus their VoidQuest or map number.
- Quest givers known only by name are numbered -100000 downwards. Spots to reach are minus their event number.
- An item's name comes from the reward text, or from ForeverHow when only one item fits. Some have none.
- A level 60 quest is listed with what a level 60 earns, a ninth of what it gives below 60.
- Not in the source: vendors' stock, NPC titles, services and levels, quest text, and item types.
