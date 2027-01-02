# Addons

[Back to the Read Me](../README.md)

The window shows what addons have saved about your characters. **You need one: Forever Alt Status, the program's own
addon**, which comes with the download. Each of the others adds something to a part of the window, and everything else
works without it. **Help > Setup check** says what works, which ones are missing and what each is for. The CurseForge app
also installs what an addon needs. By hand, get the build for WoW Forever, and unzip its folders straight into
`_forever_\Interface\AddOns`.

| Addon | Needed? | What it gives |
|---|---|---|
| **Forever Alt Status** | **The one you need** | The companion addon, in the `addon` folder of the download (and of this repository), see below. Everything the window shows of a character: level, experience and rest, gold, time played, gear, bags, bank, mail, reputations, spells, professions with every recipe, its reagents and colour, weapon and Defense skills, talents and Legacy points left to spend, the quest log with how far each quest is, finished quests, raid lockouts, known flight points and where everyone logged out. For all of them together: what vendors charge, what profession trainers teach, how long your flights take and Legacy progress. From 1.21.0 it also records where the time, XP and gold of your play go, what you kill and loot, and how long each quest took. It also shows your to-do list in the game. |
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) (includes **DataStore**) | Optional | Another source of characters, gear, bags, bank, mail, professions, reputations and quest logs. For each character, whichever addon saw them last counts, so characters that only Altoholic has seen show as well. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) (needs **QuestieDB**) | Optional | When each quest was taken and handed in (its journey, for the times of quests that the companion addon didn't follow from the start), and fallback completion history. Its quest database (`QuestieDB`) is used ahead of the bundled one, and adds quest texts, monster levels, item types, and where recipe items are sold or drop, for the Market tab. If it can't be read, the bundled one takes its place and a line at the top of the window says so. Quest names, levels, zones, XP, rewards, givers and places come with the program (`data/voidquest`, GPL-3.0). |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | Optional | What drops in dungeons and raids (`AtlasLootClassic_DungeonsAndRaids`), ahead of the list that comes with the program, which was made from it (`data/atlasloot`, GPL-2.0). How often comes from Wowhead, which counts it in Forever. Where Wowhead has no count, AtlasLoot's own chance is shown with "in Classic", because that is where it comes from. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) (ForeverDungeonJournal) | Optional | More about each dungeon: what its bosses do, their portraits, where its quests start and end, more detailed maps, and the walking paths to entrances. Read from your copy each time; nothing of it is copied or bundled. Without it, the Dungeons and Raids tabs use the drops, quests, strategies and Atlas's maps that come with the program. |
| [**Legacy Forever**](https://www.curseforge.com/wow/addons/legacy-forever) | Optional | Reward IDs and locations are bundled. A newer compatible snapshot can replace them at runtime. The companion addon records progress. |
| [**OpenMap**](https://www.curseforge.com/wow/addons/openmap) | Optional | Flight points, boats, place names and terrain for entrance and outdoor maps. Its data comes with the program (`data/openmap`); an installed copy is read instead in case it's newer. |
| [**SkillUp Forever**](https://www.curseforge.com/wow/addons/skillup-forever) | Optional | When each recipe can be learned (trainer and fee, or recipe item) and its skill-up colours, from Forever's own game data. A reduced copy comes with the program (`data/skillup`, GPL-3.0). |
| [**Skillet**](https://www.curseforge.com/wow/addons/skillet) | Optional | Which reagents vendors sell, and recipe names, reagents and colour levels for characters the companion addon hasn't seen yet. |
| [**Alts Forever**](https://www.curseforge.com/wow/addons/alts-forever) | Optional | One more source of the same as Altoholic, and of everyone's gold for each day. |
| [**Baganator**](https://www.curseforge.com/wow/addons/baganator) (needs **Syndicator**) | Optional | One more source of bags, bank and mail, with more item names. |
| [**Auctionator**](https://www.curseforge.com/wow/addons/auctionator) | Optional | Auction house prices: the Market tab, worth on the Items and Bags & Mail tabs, and `altstatus-cmdline.exe price`. |

Five more are read when they are there: **What's Training?** (class trainers), **Shortest Path Forever** (travel),
**VoidQuest** (quests), **VoidGather** (the herbs and ore you gathered) and **InFlight** (flight times). You don't need
them: the program comes with data of its own for all five.

**Help > Setup check** starts with what to do, and lists each character's completed quest count and sources. The
companion and Questie histories are combined without counting a quest twice. Quest definitions come from QuestieDB when
it's installed, else from the bundled quest data. If a log scan is incomplete, What next labels ready quests as
“probably done” until the next clean scan. Quests that need items show how many are held in bags and the bank, and which
other characters hold more. The companion addon adds the game's own count for every objective (from 1.17.0), and keeps a
finished quest finished at logout (from 1.18.0). A quest that only has to be handed in counts as ready when QuestieDB
says so: the bundled quest data can't tell those apart.

## Installing the Forever Alt Status addon

On a first start, **Add the addon** puts it in the game. Later, when it is missing or out of date, the bar above the tabs
offers **Install addon** or **Update addon**. Either copies the files that came with the program to the game folder this
account uses, and leaves linked folders and saved character data alone. Type `/reload` in the game afterwards, or log in.
**Not now** hides the offer until the next start. **Data > Install companion addon** is always there.

To put it in by hand, unzip `ForeverAltStatus-Addon.zip` from the [newest
release](https://github.com/aaronduncan73/forever-altstatus/releases/latest) into `<WoW>\_forever_\Interface\AddOns\`, so
that you end up with `...\Interface\AddOns\ForeverAltStatus\ForeverAltStatus.toc`.

In the game there's little to do. Log each character in once. When you pass by, open the bank, the mailbox and each
profession's window once, and a flight master's map once on each continent. Visit vendors and trainers as you normally
would. It also times each whole flight you take: **Data > Flight times** shows them, and which routes still need one.
**Other players** on that page saves your times as a file for guildmates, and adds theirs.

The companion addon
replaces the older VendorPrices addon, whose saved prices are still read, so VendorPrices can be removed.

## What to type in the game

| Type | What it does |
|---|---|
| `/fas` | Opens your to-do list. The addon's line in the menu of addons beside the minimap does the same. |
| `/fas help` | Lists what you can type, and so does anything that it doesn't know. |
| `/fas options` | Opens [the addon's page](#choosing-what-is-recorded) in the game's options. |
| `/fas quiet` | Stops the line in the chat at login that says how much there is to do, or brings it back. |
| `/fas status` | Reads this character now, and says what is recorded, what went wrong, and how much time the addon takes. |
| `/fas flights off` | Stops timing your flights. `/fas flights on` starts it again. |
| `/fas walk start` | Records a walk. `/fas walk stop` keeps it, and `/fas walk discard` forgets it. |

## Choosing what is recorded

The game's **Options > AddOns > Forever Alt Status** has a switch for each part that you can leave out. `/fas options` opens that
page, and so does a right-click on the addon's line in the menu of addons beside the minimap. It doesn't open during a fight.

| Switch | What goes without it |
|---|---|
| **Where your play goes** | Last session, your own quest times, kills, loot and dungeon runs. Switched on again, it starts after `/reload`. |
| **Bags, bank and mail** | What is in them. The program goes on showing what was there before. |
| **Vendors and trainers** | New vendor prices, and what profession trainers teach. |
| **Flight times** | The same as `/fas flights off`. |
| **Places of quests** | Where you took quests, handed them in and found things for them. |
| **Mailboxes** | New places of mailboxes. |
| **Say at login how much there is to do** | The same as `/fas quiet`. |

The switches count for all your characters. What was recorded before stays. Level, gear, gold, quests and professions are always
noted, as nothing in the program works without them. `/fas status` and **Help > Setup check** name what is switched off.

## Your to-do list in the game

**Show in the game**, under the characters in the window, puts the list there, and so does the tick for it under **View >
Settings**. If you added the addon from the program, that is done already. In the game, `/fas` shows it: first what the
character you are playing can do next, then what waits for the others. Click a line to tick it off. The program knows about
it once the game has saved, and takes a reminder that you ticked off there from its own list as well.

The program writes the list into a small addon of its own, `ForeverAltStatus_List`, whenever something on it changes. The
game reads it when you log in or type `/reload`. Leave the program open while you play, and each `/reload` shows the
newest. **Take it out of the game** on the same page removes that folder.

