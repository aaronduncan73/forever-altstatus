# Saved files and the companion addon

[Back to working on the code](../CONTRIBUTING.md)

Everything about the characters comes from `<WoW>\_forever_\WTF\Account\<ACCOUNT>\SavedVariables`. What each addon
gives the player is in [Addons](addons.md). This page is about the code that reads it.

## Which file is read where

| File | Read by | Gives |
|---|---|---|
| `DataStore.lua` | `altdata`, `charread` | Which number in the other DataStore files is which character. |
| `DataStore_Characters.lua` | `forever_altstatus/saved/characters.py` | Level, XP, rested, gold, time played, where they logged out. |
| `DataStore_Inventory.lua` | `altdata.collect_equipment` | What they wear. |
| `DataStore_Containers.lua` | `belongings`, `forever_altstatus/saved/datastore.py` | Bags and bank, each slot packed into one number. |
| `DataStore_Mails.lua` | `belongings`, `forever_altstatus/saved/mail.py` | Mail, and when it runs out. |
| `DataStore_Quests.lua` | `altdata.collect_quest_logs` | The quest log. |
| `DataStore_Crafts.lua`, `DataStore_Reputations.lua`, `DataStore_Spells.lua` | `altdata`, `charread` | Professions, standings and known spells. |
| `ForeverAltStatus.lua` | `forever_altstatus/saved/companion.py` and `people.py`, `flightlog`, `legacy` | What our companion records, see below. |
| `Syndicator.lua` | `inventory` | Baganator's bags, bank and mail. |
| `Questie.lua` | `altdata`, `charread` | When quests were taken and handed in. |
| `Auctionator.lua` | `forever_altstatus/market/auctionator.py` | Auction scans, as CBOR inside a Lua string. Gear "of the Bear" has a price for each ending, see below. |
| `AltsForever.lua` | `forever_altstatus/saved/people.py`, `altdata` | Whole characters, and everyone's gold for each day. |
| `Skillet.lua`, `VendorPrices.lua` | `altdata` | Fallbacks for characters the companion hasn't seen. |

Some addons also have useful files in their own folders under `Interface\AddOns`, such as quest and loot tables.
`addonsource.py` finds those, and `questiedb`, `atlasloot`, `journal` and `skillup` read them.

One of `DataStore_Characters.lua`, `ForeverAltStatus.lua` and `AltsForever.lua` has to have characters in it. The last two
become a `people.Person` each, which holds everything that addon knew when it last saw the character. `people.joined`
decides whose copy counts: the newest one, or Altoholic's where they were saved at the same logout. The other readers get
the `Person` handed to them and put its part in the shape that Altoholic's file gives, so nothing after them has to know
where a character came from.

For what only the companion records, such as recipes, it comes first, because we know when and how that was recorded.

## Gear with a random ending

"Archer's Boots of the Bear" and "of the Owl" have the same item number. What tells them apart is a bonus in the item's
link, so the number and that bonus together are the piece's **kind** (`forever_altstatus/saved/endings.py`). Anything else
has its item number for a kind. Rows, prices and tables of the pages go by the kind.

Auctionator keeps the cheapest ending's price under the item number, and each ending's under `gr:<item>:<number>`. Which
number stands for which bonus is in its own `Data_Forever\Suffixes.lua`. Most of a scan is such records, so only those of
endings that somebody has are read.

## How a file is read

- `luasv.py` parses table literals and nothing else. A function call in a file is an error, not something to run.
- `FolderReader` parses each file once per load, and notices when the game changes one meanwhile.
- A table from a reader is shared. Never change it.
- Lua lists count from 1 and arrive as dictionaries. `reader.array_values` gives them in order.
- Times are seconds since 1970, from the game's `time()`.

## The companion addon

`addon/ForeverAltStatus/ForeverAltStatus.lua` begins with the exact layout of what it saves. **That comment is the
contract**: change it together with the code on both sides.

| File | What it is |
|---|---|
| `ForeverAltStatus.lua` | Skills, recipes, vendors, quests, flights, Legacy, positions, and what the other files share. |
| `Status.lua` | What the window needs to show a character: level, gold, gear, bags, bank, mail, reputations and spells. |
| `Todo.lua` | The window behind `/fas`, with the to-do list and what was ticked off. |
| `Storage.lua` | Layout 2, the three cheapest quotes for each item, error counts and size limits. |
| `Ledger.lua` | Per-character time in each state, the XP bar, hearth readiness and the most recent session. |
| `Encounters.lua` | Kills, with their XP, and samples of fights. |
| `DungeonBossIDs.lua` | Creature IDs for known dungeon bosses from the bundled AtlasLoot data. |
| `DungeonRuns.lua` | Party-instance visits, bosses and anonymous level breakdowns. |
| `QuestTimes.lua` | How much play each quest took, from being taken to the hand-in, and which creatures dropped its items. |
| `Rewards.lua` | Money by source and recognised loot receipts, without auction prices. |
| `Walks.lua` | Recording a walk with `/fas walk`. |
| `Options.lua` | The switches for what is recorded, their page in the game's options, and `/fas help`. |
| `LICENSE*.txt`, `NOTICE.txt` | The licences of the addon and of the two lists from other addons. Copies, kept the same by `tests/test_addon_licences.py`. |
| `LegacyIDs.lua` | Built by `tools/make_legacy.py`. Don't edit it. |
| `ForeverAltStatus.toc` | The addon's name, version and files. |

The list itself comes the other way. `gamelist.py` writes it into an addon of its own, `ForeverAltStatus_List`, as one table
that `Todo.lua` describes at its top (`forever_altstatus/ingame.py` makes it). It is a folder of its own because the
companion's can be a link to this repository, where names of characters don't belong, and because taking it away is all it
takes to switch the list off. What was ticked off comes back in `ForeverAltStatusDB.ticked`.

To change the companion:

1. Only add fields. Older files stay around for months, so the reader must cope without the new one, and an older
   program must cope with it.
2. Never remove what was recorded when a new reading fails or is incomplete. The game often answers nothing at first.
3. Forever can hide a value from addons (`issecretvalue`). Pass everything from the game through `Num` or `Str`.
4. Raise `## Version` in the `.toc`. The program compares it with the installed one and offers the update.
5. Write a check in `tests/check_*.lua`. Each builds a small pretend game around the real addon and needs only
   `lua5.1`. Run one with `lua5.1 tests/check_vendor.lua`.
6. Read the new field in `forever_altstatus/saved/companion.py`, or in `people.py` if Altoholic has it too, and add it to
   `tests/realistic.py`.
7. Try it in the game before a release. The pretend game only knows what we taught it.

## Recording layout 2

The optional `addon` and `game` fields describe the last login. An addon version change drops earlier diagnostics.
`errors` keeps 50 jobs with the first message and date (`at`), last version (`addon`), last date (`last`)
and count. A problem never opens a window. Use `/fas status` in the game, or Help → Setup check after logout.
Open Characters → a character → Last session for the most recent saved breakdown.

`off` = { play, items, shops, spots, boxes = true } names what somebody switched off on the addon's page in the game's options.
Flights have `flights.off`, and the line at login `quiet`. Switching `play` off ends the session, forgets how long the open quests
took so far, and marks an open dungeon run as partial, because nobody knows what happens in between.

Each character owns a `ledger`. `L.LIMITS` at the top of `Ledger.lua` has the most rows of each list. Its `rows` and
`session.rows` use map and level as keys, and `areas` has the subzone added. While `session` is shorter than five minutes without
breaks, `kept` holds the last one that was longer, and the program shows that. At logout every fraction is rounded to
hundredths. A UI reload resumes the session. A new login starts a new session but keeps
the time, kills and drop observations already attributed to up to 40 open quests. Play and kills
since the last progress carry forward to the next progress or hand-in, limited to the interval
since acceptance. They do not increase the new session's totals. Taking a quest cuts the play since the last
progress into `pending.pieces`. The new quest has no part in the earlier pieces, which wait for an older quest. So
every second of play goes to one quest while a followed quest is open. Quests handed in on one map with no more than a minute of
play in between share the way there, also in the rows that were saved a moment before. AFK seconds
are part of the clock but excluded from play. Kill XP includes rested and group bonuses.
The chat of this client never names the rested amount. A kill takes its whole XP off the rested pool, or what is left
there, and half of that counts as rested. Unnamed XP chat needs a
corroborating party kill, since quest hand-ins can produce the same message. The bar decides the total.
`mobs` keeps creature aggregates. `samples` keeps groups of up to 20 timed single-target
fights. A death with the same creature ID as the target can be another spawn.
Credit requires a party kill, matching kill XP, or an unambiguous solo loot confirmation.
Unresolved deaths stay separate. `quests` has the last hand-ins.
The time between progress observations is shared between advancing quests.
For an item objective, only a matching item or quest ID and observed progress establish a
creature as a drop source. Up to 16 source IDs per open quest survive a reload. The last 64
corpse observations stay in memory to include earlier misses. Unmatched sources remain unknown. No pause while offline is charged.
Only hand-ins marked `complete = true` were observed from acceptance. Older and partial rows remain
available for diagnostics but cannot displace Questie times or enter a quest-time export.
The planner blends one or two complete observations with the work estimate. At four or more it
uses the median of the faster half, rounded down to a whole sample count. A measured time counts
as at least 30 seconds for planning. What **Share…** sends of a ledger is listed field by field in `playshare.py`: a new field
stays on the computer until it is added there.

When a profession gains a skill point, the addon reads the known recipes' difficulty while the
window is available. Full schematic scans after crafting stay batched at 30 seconds.

### Dungeon runs

The companion records up to 100 party-instance visits per character in `ledger.runs`
([#66](https://github.com/aaronduncan73/forever-altstatus/issues/66)). It is a list, the oldest first:

| Field | What it is |
|---|---|
| `map`, `name`, `difficulty` | The instance's ID, its name as the game says it, and its difficulty. |
| `start`, `at` | `time()` at the first entry, and at the last moment inside. |
| `outside` | Seconds outside between entry and the last exit. |
| `partial` | True when a stretch wasn't seen, or it isn't certain that it was one run. |
| `bosses` | Creature IDs of the bosses that died. The program knows which one is last. |
| `encounters` | The boss fights that were won, each `id` (the fight's, not the creature's) and `name` as the game says it. |
| `parts` | A new one whenever the character's level or the party changes: `level`, `party` (the others' levels, 0 when unknown), `s` and `xp` as in `rows`, `kills`, `deaths`, and `mobs` = { [creature level] = { n, xp } }. |

The last row may have a `resume` checkpoint for the next login. Logging out inside pauses the clock.
A login outside after logging out inside keeps the previous visit available for 30 minutes from its last moment
inside. Offline time counts towards that deadline but never towards active, away or outside seconds.
A matching reset confirmation ends the visit. A first observation already inside without a matching checkpoint is partial.

While outside, the checkpoint holds the online seconds until the character returns. A corpse run adds ghost time
to the previous part's `dead`, and AFK during it to `away`. Neither is also counted in `outside`. A repair trip
counts as outside. A portal trip of at most two minutes within the first two minutes of assembly can resume the
visit without making it partial if there has been no combat, kill, death, boss or XP. Other ambiguous returns are
partial. A creature GUID alone does not establish that the dungeon reset.

The recorder compares player identities only when both rosters are readable. It retains known levels through
temporary missing readings and updates an empty part in place. Only sorted levels are saved.

The recorder reuses the ledger's time and XP categories. Rested and group bonuses are included in kill XP.
A part holds up to four other levels, sorted with duplicates, and up to 80 mob level buckets. A missing spawn match
uses level 0. Up to 20 parts and 50 unique boss IDs are saved. Reaching a limit and losing detail marks the run
partial. Boss IDs come from credited kills matched to observed boss units or the [bundled dungeon IDs](../data/atlasloot/NOTICE.txt).
Encounter numbers are not creature IDs. A missing boss signal may leave a real clear unconfirmed.

Inside a dungeon this client hides which creature died: both GUIDs of `PARTY_KILL` and `UNIT_DIED` are secret values. Each
`PARTY_KILL` is then a kill at level 0, and XP chat that names a creature is kill XP. Some kills give XP without a `PARTY_KILL`,
and count too. XP for discovering the dungeon comes with the loading screen and isn't part of the run. A boss counts when the character opens its
loot, or by `ENCOUNTER_END`. The difficulty is 0 for about a second after the loading screen, which says nothing.

It holds no names of players. `dungeonruns.py` divides all the XP by all the active time. It takes two whole runs at a similar
level before they may change advice.

For a reversible diagnostic check, use `/fas test error`, then `/fas status`. After saving and
checking Setup, `/fas clear test` removes just that test. Other recorded problems are preserved.

`money` uses signed copper. Mail and auctions reconcile the wallet separately. Only loot and quest money
contribute to area income. Grey sales value is potential value only. Each zone keeps its
distinct items, and the subzones of each. A loot offer alone gives no receipt. Solo loot can use a cleared
slot plus a matching item message when inventory counts lag. Group loot needs a confirmed inventory
increase. Unidentified sources remain separate from kills. Older readers can continue reading the earlier fields.
