# Addons

[Back to the Read Me](../README.md)

The window reads what these addons save. Only Altoholic is required; each of the others
adds detail to part of the window, and the rest still works without it. **Help > Setup
check** in the window says which ones are missing and what each is for. The CurseForge app also installs
what an addon needs. By hand, get the build for WoW Forever, and unzip its folders straight into
`_forever_\Interface\AddOns`.

| Addon | Required? | What it gives the tools |
|---|---|---|
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) (includes **DataStore**) | **Required** | Levels, XP, rested, gold, time played, where each character is parked (`DataStore_Characters`); equipped gear (`DataStore_Inventory`); professions, ranks and known recipes (`DataStore_Crafts`); reputations (`DataStore_Reputations`); bags and bank (`DataStore_Containers`); mail (`DataStore_Mails`); the quest log (`DataStore_Quests`). |
| **Forever Alt Status** | Recommended | The companion addon, in the `addon` folder of the download (and of this repository), see below. Completed quests from the game and how far each quest in the log is, weapon and Defense skills, talents and Legacy points left to spend, every learned recipe with its reagents, colour and what it makes, what vendors charge, what profession trainers teach, which flight points each character has learned and how long your flights take, where everyone logged out, raid lockouts, Legacy progress and explored areas, and time played up to the moment you log out (DataStore keeps it only from the last `/played`). Its professions and recipes are used ahead of every other addon's. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) (needs **QuestieDB**) | Optional | When each quest was taken and handed in (its journey, for quest times), and fallback completion history. Its quest database (`QuestieDB`) is used ahead of the bundled one, and adds quest texts, monster levels, item types, and where recipe items are sold or drop, for the Market tab. If it can't be read, the bundled one takes its place and a line at the top of the window says so. Quest names, levels, zones, XP, rewards, givers and places come with the program (`data/voidquest`, GPL-3.0). |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | For upgrades | What drops in dungeons and raids (`AtlasLootClassic_DungeonsAndRaids`). How often comes from Wowhead, which counts it in Forever. Where Wowhead has no count, AtlasLoot's own chance is shown with "in Classic", because that is where it comes from. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) (ForeverDungeonJournal) | For the Dungeons and Raids tabs | Each dungeon's bosses, loot, quests (where they start and end) and maps with boss positions, and the walking paths to entrances. Read from your copy each time; nothing of it is copied or bundled. Without it those tabs use AtlasLoot and the quest data, with no maps. |
| [**Legacy Forever**](https://www.curseforge.com/wow/addons/legacy-forever) | Optional | Reward IDs and locations are bundled. A newer compatible snapshot can replace them at runtime. The companion addon records progress. |
| [**OpenMap**](https://www.curseforge.com/wow/addons/openmap) | Optional | Flight points, boats, place names and terrain for entrance and outdoor maps. Its data comes with the program (`data/openmap`); an installed copy is read instead in case it's newer. |
| [**SkillUp Forever**](https://www.curseforge.com/wow/addons/skillup-forever) | Optional | When each recipe can be learned (trainer and fee, or recipe item) and its skill-up colours, from Forever's own game data. A reduced copy comes with the program (`data/skillup`, GPL-3.0). |
| [**Skillet**](https://www.curseforge.com/wow/addons/skillet) | Optional | Which reagents vendors sell, and recipe names, reagents and colour levels for characters the companion addon hasn't seen yet. |
| [**Alts Forever**](https://www.curseforge.com/wow/addons/alts-forever) | Optional | Another source of weapon skills, professions, recipes and reputations, for characters the companion addon hasn't seen, and of talents, Legacy points and everyone's gold for each day. |
| [**Baganator**](https://www.curseforge.com/wow/addons/baganator) (needs **Syndicator**) | Optional | Which bag items are soulbound. Where it's installed, its bags, bank and mail are used ahead of Altoholic's. |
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

When the companion is missing or out of date, the bar above the tabs offers
**Install addon** or **Update addon**. Click to copy the bundled files to the
game folder this account uses. The program leaves linked folders and saved
character data alone. Type `/reload` in game or log in after installation.
**Not now** hides the offer until the next start. **Data > Install companion
addon** stays available.

To install it by hand, copy `addon\ForeverAltStatus` into
`<WoW>\_forever_\Interface\AddOns\` so that you end up with
`...\Interface\AddOns\ForeverAltStatus\ForeverAltStatus.toc`. In game there's little to
do: log each character in once (for weapon skills), open each of their profession windows
once (for recipes), open a flight master's map once on each continent (for the flight
points they know), and visit vendors as you normally would (for prices). It also times each
whole flight you take. **Data > Flight times** shows them and which routes still need one;
`/fas flights off` stops the timing. `/fas walk start` records a walk. `/fas` says what it has recorded. It replaces the older VendorPrices addon, whose saved prices are still
read, so VendorPrices can be removed.
