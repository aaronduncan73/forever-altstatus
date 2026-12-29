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
| `Walks.lua` | Recording a walk with `/fas walk`. |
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
