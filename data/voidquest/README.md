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
