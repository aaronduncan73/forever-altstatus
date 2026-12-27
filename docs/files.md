# Every file

[Back to working on the code](../CONTRIBUTING.md)

One line for each module, by area. How the areas work together is in [How it fits together](architecture.md).
A module missing from this page fails `tests/test_docs.py`.

## Starting and finding things

| File | What it is |
|---|---|
| `altstatus.py` | The command line: the window, the table in the console, prices, and a search of the saved files. |
| `altgui.py` | Starts the window on a folder of saved files, and opens it again for another account. |
| `loadingview.py` | What the window shows while the saved files are being read at the start. |
| `mainwindow.py` | Puts the window together: toolbar, menus, tabs, refresh and closing. |
| `appcore.py` | `App`: the loaded data and the services that the screens share, each declared with its type. |
| `gamefolder.py` | Finds WoW Forever's saved files on this computer. |
| `onecopy.py` | One open window for each folder of settings: a second start brings it forward. |
| `accountchoice.py` | The questions about the game's folder and the account. |
| `gamelist.py` | **Show in the game**: puts the to-do list in the game's AddOns folder, and keeps it in step. |
| `firstrun.py` | The window for a first start: three steps that tick themselves off, until there are characters to show. |
| `example.py` | **Look around first**: the window on made-up characters, in a folder that goes away again. |
| `about.py` | What the program is called, which version it is, and where it lives. Imports nothing of ours. |
| `folders.py` | Where the program is, and where it keeps your files. Imports nothing of ours. |
| `ownfiles.py` | The folder with the player's own files, and the settings in it. |
| `macos.py` | What is different on a Mac. Every function does nothing elsewhere. |
| `updater.py` | Checks for a new version, and verifies one before it is installed. |
| `macupdate.py` | Puts a newer Mac app in place of the running one and opens it. |
| `companion.py` | Installs and updates the companion addon. |
| `companionnotice.py` | The notice that offers that. |
| `carryover.py` | Brings settings, notes and caches over from another copy of the program. |
| `capabilities.py` | What works with the addons and data that were found, and what would help. |
| `setupcheck.py` | Setup check: what to do, what works, and what was found of each addon and character. |
| `plainfacts.py` | What the program reads, changes and asks the internet for, in the first window and under Help. |
| `addonhelp.py` | What to do about an addon that is missing or too old: the same words and button on every page. |
| `emptypages.py` | What a page says while it has nothing to show, with a button for whatever is missing. |
| `diagnostics.py` | A problem report without names or folders, and the form on GitHub that it goes with. |
| `errlog.py` | The log of problems the window works around. |
| `network.py` | The one gate every download passes. |
| `networkui.py` | Work offline, and the switch for each site. |

## Reading saved files

| File | What it is |
|---|---|
| `luasv.py` | Parses the game's saved Lua files. Never runs them. |
| `altdata.py` | Reads the addons' files into plain facts: `load_all`, and most of the `collect_` functions. |
| `belongings.py` | What everybody has in their bags, bank and mailbox, from whichever addon saw it last. |
| `addontables.py` | One table out of an addon's saved file, and whose record is whose in DataStore's. |
| `accounts.py` | Loads every account and makes one list of characters from them. |
| `charread.py` | The characters, each from whichever addon saw them last, and what each is called. |
| `addonsource.py` | What other addons keep in their own folders. |
| `inventory.py` | Baganator's bags, bank and mail. |
| `inventoryfacts.py` | Looks up items in what is loaded, once per refresh. |
| `identity.py` | Which character a saved setting belongs to. |
| `levelling.py` | The level-ups the companion recorded. |
| `whereabouts.py` | Where a character is, for a route to start from. |
| `snapshot.py` | How long loaded data, caches and timers live. |
| `tabfills.py` | When each tab is drawn again: the one in view at once, the others one by one or as they are opened. |
| `refreshview.py` | Tells the player what couldn't be read: one of the game's files, or Questie's quests. |
| `questlog.py` | A character's quest log, sorted into hand in, still to do and little left to gain. |
| `questheadway.py` | One character's quest progress, from what is loaded. |

## The player's own files

| File | What it is |
|---|---|
| `safefile.py` | Reads and replaces JSON files safely, with a backup. |
| `saving.py` | Saves settings and plans, and offers another try when that fails. |
| `flightlog.py` | Flights timed by the companion, kept and summed up. |
| `flighttimes.py` | The measured flight times the planner uses. |
| `flightsui.py` | Data > Flight times. |

## The window's shared parts

| File | What it is |
|---|---|
| `theme.py` | Colours, fonts, styles, the icon and the version number. |
| `widgets.py` | The sortable table, tooltip, menus, map button and other pieces every tab uses. |
| `findbox.py` | The box to type in above a list, with how much is left and a cross to clear it. |
| `listkeys.py` | The keyboard in a list: a ring and a row to start from when Tab comes to it, Enter, and the menu key. |
| `windowlayout.py` | The frame: tabs beside the details panel, dividers, text size. |
| `tabpark.py` | Keeps dragging the window smooth on Windows. |
| `commands.py` | Menus, shortcuts and what Search can run. |
| `navigation.py` | What happens when a tab is visited or a row is opened. |
| `characterchoice.py` | Which characters are shown, and the one every tab is on. |
| `tablinks.py` | Links from one tab to a dungeon, raid or zone on another. |
| `itemlinks.py` | Links from an item, recipe or character to the tab with the rest. |
| `weblinks.py` | Addresses of web pages for an item or quest. |
| `search.py` | Matching for the search box. |
| `searchui.py` | The list of search results. |
| `background.py` | Slow work on a thread of its own, answered on the window's. |
| `pictures.py` | Pillow, if it is installed, and item icons as pictures. |
| `artworkui.py` | Downloads of icons and pictures, and what happens when they arrive. |
| `settingsui.py` | View > Settings, and the caches. |
| `itemrefresh.py` | Reads old item details from Wowhead again, a few at each start. |

## Help

| File | What it is |
|---|---|
| `helpui.py` | The Help menu: updates and reports. |
| `whatsnew.py` | Help > What's new, and the notice after an update. |
| `helppanel.py` | Help for the page that is showing. |
| `helptopics.py` | The words and tasks for each page. |
| `askabout.py` | What's this?: the question pointer. |
| `whatsthis.py` | The words for each column, symbol and control. |
| `buttontips.py` | The words for each button. |
| `tabchoice.py` | **View > Tabs**: which tabs there are. A link or the search still opens a hidden one. |
| `tabnotes.py` | The line at the top of a tab the first time. |
| `dungeonhelp.py` | Longer help for Dungeons and Raids. |

## The details panel

| File | What it is |
|---|---|
| `detailspanel.py` | The panel beside the tabs: opening pages, Back, items, quests and characters. |
| `details.py` | Text, links and pictures for its pages, usable without a window. |
| `panelpages.py` | What each page does when the data or the character changes. |
| `questdetails.py` | A quest's page. |
| `trainerdetails.py` | Trainers and what they teach. |
| `questcard.py` | The next stop of a quest, with its map. |
| `questchecklist.py` | What a quest in the log still asks for, in words: done, left, and how to get each. |
| `questmap.py` | One leg of a quest's journey on a small map. |
| `itemsources.py` | Who sells, gives or drops an item. |

## Characters, Equipment, Professions and the other lists

| File | What it is |
|---|---|
| `tab_characters.py` | The Characters tab. |
| `alerts.py` | What needs doing for a character. |
| `progressui.py` | The Progress page, and the file with how each character was at every logout. |
| `sharedstock.py` | Materials across characters: the From everyone column on Professions. |
| `trainingcost.py` | What the training in the to-do list costs, and the words for who pays for it. |
| `comingup.py` | The Next levels page: spells, dungeons, ranks and gear for the next ten levels. |
| `learnlist.py` | Professions, **Can learn now**: recipes to learn, where and for how much. |
| `reminderui.py` | Your own reminders in the to-do list. |
| `sending.py` | What your characters could send each other: quest items and recipes. |
| `questfinds.py` | Quests to hand in, and items that start a quest, for the to-do list. |
| `lockboxes.py` | Locked boxes, and the rogue who could open them. |
| `savepage.py` | Data > Save as a web page: what goes in, where it goes, and writing it again. |
| `savingup.py` | Gold to save up for something. |
| `shoppinglist.py` | The shopping list, and the line to paste into Auctionator. |
| `practiceplan.py` | Professions: what to make next to level Cooking and First Aid. |
| `rankquests.py` | The quest that earns a profession's rank, and how far it is. |
| `recipefind.py` | The Find box on Professions, and which profession to open there. |
| `marketsalvage.py` | Market, **Sell or disenchant**. |
| `recentpages.py` | The pages of the details panel you looked at last. |
| `supplies.py` | Reagents, ammunition and tools: what is running out, and what a character has to keep. |
| `itemuses.py` | Who has a use for an item, and why, for Make room and for an item's page. |
| `worthkeeping.py` | **Worth keeping?** on an item's page. |
| `pricewatch.py` | Prices to watch, set on an item's page. |
| `flightgaps.py` | Flight points a character hasn't learned yet. |
| `biggerbags.py` | Bags & Mail, **Bigger bags**: what each character could carry instead. |
| `todolist.py` | The to-do list for all characters, under the table on the Characters tab. |
| `nextsteps.py` | The next quest stops in that list, with **Done** and **Skip** in their menu. |
| `talentpoints.py` | Talent and Legacy points still to spend: a line in the to-do list, and a page with everyone's. |
| `errands.py` | Errands: everything a character has to do in town, as one trip. |
| `tab_equipment.py` | The Equipment tab. |
| `dollfit.py` | The worn gear on it, fitted to the room there is. |
| `heldgear.py` | Gear in somebody's bags, bank or mail that would be an upgrade. |
| `gearresults.py` | The upgrade list on it. |
| `upgradenote.py` | The line above that list, and **About this list**. |
| `upgradeoptions.py` | **More** beside it: the second role, the levels ahead and the rest. |
| `gearcompare.py` | Comparing two items on it. |
| `gearsearch.py` | What the two upgrade searches share. |
| `gearstate.py` | What the upgrade searches have worked out, forgotten together at a refresh. |
| `gearplan.py` | Finds upgrades, and which quests and zones suit a character. |
| `gearprefs.py` | Items and slots the player rules out. |
| `gearsets.py` | Forever's gear sets. |
| `itemstats.py` | What an item gives, from its tooltip or the item database. |
| `wowhead.py` | Item names, icons and tooltips, with their cache. |
| `armory.py` | Character pictures. |
| `tab_professions.py` | The Professions tab. |
| `profplan.py` | The levelling plan for a profession. |
| `profroutes.py` | The usual route for each profession. |
| `skillup.py` | SkillUp Forever's recipe data. |
| `whatstraining.py` | What class trainers charge. |
| `tab_reputation.py` | The Reputation & skills tab. |
| `tab_bags.py` | The Bags & Mail tab. |
| `roomui.py` | Make room: what to sell, send, bank or keep. |
| `tab_items.py` | The Items tab. |
| `disenchant.py` | What an item may disenchant into. |
| `tab_market.py` | The Market tab. |
| `marketchart.py` | The price chart on it. |
| `auctions.py` | What things sell for on a character's side, and how old those prices are. |
| `ahprice.py` | Auction prices on the command line. |
| `tab_legacy.py` | The Legacy tab. |
| `legacy.py` | Legacy progress and what is quickest next. |
| `legacydata.py` | Reads the catalogue of Legacy rewards. |
| `legacyui.py` | The page the tab shows. |

## Zones and quests

| File | What it is |
|---|---|
| `tab_zones.py` | The Zones tab. |
| `zonemaps.py` | The maps opened from it. |
| `zonestory.py` | Story and camps. |
| `routepanel.py` | What next? and the levelling route in the details panel. |
| `routeplans.py` | Works out each character's route once, for the page and for the to-do list. |
| `whatnext.py` | The time there is for What next?, and the stops ticked off or skipped. |
| `routeui.py` | The text those pages share. |
| `fastguide.py` | The bundled levelling path, joined to a character. |
| `stopjourneys.py` | The way between the stops of a route. |
| `queststops.py` | Turns quests into stops. |
| `questjourney.py` | Travel and maps for one quest's remaining visits. |
| `questplanner.py` | The planner where the order of stops can be changed. |
| `hearth.py` | Which inn to set a hearthstone to. |
| `questiedb.py` | Quests, people and places, from QuestieDB or the bundled data. |
| `questdata.py` | The bundled quest data in QuestieDB's shape. |
| `referencedata.py` | What other addons know about quests, loot and dungeons: read at the start, and again when one of them changes. |
| `voidquest.py` | Reputation unlocks and class trainers from the bundled data. |
| `itemquests.py` | Which items start, need or come from a quest. |
| `questnotes.py` | Community and personal quest notes. |
| `questnotesui.py` | Editing them. |

## Dungeons and Raids

| File | What it is |
|---|---|
| `tab_dungeons.py` | Both tabs, and what other tabs may ask of them. |
| `dungeonindex.py` | The list on the left. |
| `dungeonnotes.py` | The player's notes and routes. |
| `dungeonloot.py` | What drops, and for whom it is an upgrade. |
| `dungeonquests.py` | A dungeon's quests. |
| `dungeonadvice.py` | Dungeon or questing. |
| `dungeonstrategy.py` | Boss cards and run notes. |
| `dungeonroutes.py` | The floors, and the routes drawn on them. |
| `floorrender.py` | Paints a floor. |
| `floorpath.py` | The lines of a route on a floor. |
| `dungeonshare.py` | Sharing notes and routes as a file. |
| `bossreview.py` | Comparing a shared strategy with one's own. |
| `briefui.py` | The short text to paste into chat. |
| `strategies.py` | Named sets of notes. |
| `strategyui.py` | The Strategy page. |
| `defaultstrategies.py` | The Default strategy for each dungeon, in our own words. |
| `notemarkup.py` | The marks for role, danger and links in notes. |
| `preparation.py` | What to finish or bring before a run. |
| `recommended.py` | The walks that come with the program. |
| `routeorder.py` | The order of bosses behind each default route. |
| `instanceref.py` | The list of raids, and short guides to them. |
| `raidquests.py` | The quests that open a raid. |
| `journal.py` | Reads the Dungeon Journal addon. |
| `atlasloot.py` | What each dungeon and raid drops: AtlasLoot's tables, or the list that comes with the program. |

## Maps and travel

| File | What it is |
|---|---|
| `travel.py` | Directions to a place, and the landmarks on the way. |
| `whoserves.py` | Everyone who trains, sells or keeps an inn, in one list for every page. |
| `services.py` | The nearest vendor, trainer, inn and so on. |
| `shortestpath.py` | Portals, trams and vendors from the bundled travel data. |
| `citystreets.py` | Streets of the capitals. |
| `outdoor.py` | Zones, entrances and terrain tiles. |
| `outdoorview.py` | The zone map's page. |
| `zoneart.py` | Where each map style gets its picture, and what is painted on it. |
| `zoneborders.py` | Which zone owns each spot. |
| `exploration.py` | Which areas a character has explored. |
| `gathering.py` | Herb and ore spots. |
| `maplayers.py` | What can be switched on over a map. |
| `mapview.py` | Zooming and moving a map. |
| `maprules.py` | Hazards and saved journeys on the outdoor maps. |
| `journeyshare.py` | Sharing them. |
| `recordedwalks.py` | Walks recorded in the game. |
| `bundledjourneys.py` | Walked journeys that come with the program. |
| `worldmap.py` | Draws the world map. |
| `worldview.py` | The world map's page. |
| `gamecasc.py` | Reads the game's own archives. |
| `mapdb.py` | Reads the map tables in them. |
| `gamemaps.py` | Map pictures made from both. |

## The rules: `forever_altstatus/`

No window code and no imports from the top level, so all of it can be tested by itself.

| File | What it is |
|---|---|
| `equipment/forsale.py` | Gear at the auction house: listed lately, and within what the characters can pay. |
| `equipment/behind.py` | Which worn pieces are furthest behind the character's level. |
| `equipment/droprates.py` | How often a boss drops an item: Wowhead's count for Forever, or else Classic's rate from AtlasLoot. |
| `bagsize.py` | The size of a bag, which ones hold only one kind of thing, and which better ones are worth getting. |
| `parcels.py` | Who should mail what to whom. |
| `spread.py` | The slots one place for an item would free. |
| `locks.py` | How much Lockpicking a box takes, and who could open it. |
| `savings.py` | What characters save up for, and how long the rest should take. |
| `purses.py` | Whose gold pays for training and savings, with each coin counted once. |
| `stocks.py` | Reagents, tools and ammunition: who uses them up, and when they are low. |
| `equipment/held.py` | Gear the characters already hold: who can get each piece, and who gains most. |
| `equipment/scoring.py` | Equipment defaults, proficiencies and slot-aware scoring. |
| `equipment/slots.py` | Equipment positions, unknown slots and valid weapon swaps. |
| `equipment/upgrades.py` | Score an equipment search, given the character's read and scoring policies. |
| `makeroom.py` | Full bags: the advice for each item, and why. |
| `todo.py` | The to-do list: what comes first, what was hidden and who to log in on. |
| `talents.py` | What talents say about a character's gear role, and how many points are still to spend. |
| `facts.py` | What the game never saves: names and orders for the numbers in the saved files. |
| `journeys/book.py` | The player's hazards and saved journeys as one checked JSON document. |
| `journeys/edits.py` | Send the last walk of a journey through chosen points, or along the roads. |
| `journeys/errands.py` | Several errands in one trip: which place to use for each, and in which order. |
| `journeys/exchange.py` | Hazards and saved journeys as a file for another player, and what importing one would change. |
| `journeys/hazards.py` | Areas and barriers the player marked on the map, and what they mean for one character. |
| `journeys/network.py` | Build one journey graph with explicit movement and transport rules. |
| `journeys/recorded.py` | Walks recorded by the companion addon: reading, trimming and turning them into journeys. |
| `journeys/search.py` | Settle travel costs and turn the chosen path into directions. |
| `journeys/tracks.py` | Ground someone has walked where the walking network knows no path, and how it joins in. |
| `maps/canvas.py` | Coordinate projection, marker placement and label collision handling. |
| `maps/geometry.py` | Zone extents in world yards, including the approach to a destination. |
| `maps/landmarks.py` | Draw one layer at a time, preserving the marker priority of the map. |
| `maps/request.py` | The inputs of one map picture. |
| `market/auctionator.py` | Auctionator's Lua strings and CBOR blocks. |
| `market/salvage.py` | What disenchanting an item brings on average. |
| `market/shopping.py` | What is on the shopping list, and Auctionator's text for it. |
| `market/watch.py` | Prices you asked to be told about. |
| `market/prices.py` | Keep the current ask, scan-window basis and CLI history distinct. |
| `market/profit.py` | Net sale proceeds, vendor thresholds and per-definition craft projections. |
| `market/scan.py` | The newest usable Auctionator scan of one account. |
| `professions/addons.py` | Recipes from the data files of AtlasLoot, SkillUp Forever and Skillet, read as text. |
| `professions/catalogue.py` | Build one catalogue per installation. |
| `professions/learnable.py` | Recipes a character has the skill for and doesn't know yet. |
| `professions/pooled.py` | How many of a recipe could be made with what several characters hold. |
| `professions/practice.py` | The cheapest way up for a profession that no guide covers. |
| `professions/preferred.py` | Crafts a player would rather level with: how long each stays in a plan, and where it fits. |
| `professions/recipes.py` | Rules for choosing current ranks and learned recipes from decoded observations. |
| `professions/trainers.py` | Which rank a profession trainer teaches, from their title. |
| `professions/training.py` | Where to learn a profession's next rank or a weapon skill, and when. |
| `quests/checklist.py` | One row for each thing a quest asks for: how much is done, and what is left. |
| `quests/danger.py` | How hard a quest's fights are, from the levels and ranks of what it asks you to kill. |
| `quests/destination.py` | Select the next quest visit from explicit chain states, places and journey times. |
| `ingame.py` | The to-do list in the shape in which the companion addon shows it. |
| `quests/dungeonworth.py` | Is a dungeon worth a run for one character, or is questing the better use of the time?. |
| `quests/eligibility.py` | Character gates and quest progress. |
| `quests/experience.py` | Quest XP, and how long quests really took. |
| `quests/groups.py` | Shared stop grouping for journeys, preparation and hearth suggestions. |
| `quests/headway.py` | How far a quest in the log is: its objectives, and the items held for it. |
| `quests/itinerary.py` | Order the remaining visits of one quest by estimated travel time. |
| `quests/leftovers.py` | Only permanent exclusions constitute positive evidence for disposal. |
| `quests/levelling.py` | Evaluate ordered Fast level steps against one character snapshot, without Tk. |
| `quests/paths.py` | Literal VoidQuest Fast level data. |
| `quests/ranking.py` | Selection and scoring rules for one stop, independent of saved files and Tk. |
| `quests/sitting.py` | One evening with What next?: its length, and the stops done or skipped. |
| `quests/parts.py` | Tells quests of one name in a chain apart. |
| `quests/routes.py` | One What next calculation. |
| `webpage.py` | The page itself, as one file of HTML. |
| `wording.py` | How money, times, counts and lists of names are written. |
| `quests/stories.py` | Which stories a zone holds for one character, and why its quests fit. |
| `saved/apart.py` | Finds whose record can't be read, and reads everyone else's. |
| `saved/cbor.py` | The one CBOR reader, and the little that is written in it. |
| `saved/characters.py` | Character observations shared by the narrow command line and full account reads. |
| `saved/companion.py` | What the companion addon saves about each character, checked before use. |
| `saved/datastore.py` | Altoholic's DataStore packs a bag slot, and a bag, into one number each. |
| `saved/golddays.py` | Everyone's gold together on each day, as AltsForever keeps it. |
| `saved/luatext.py` | Values written the way the game writes an addon's saved file. |
| `saved/mail.py` | What is in a mailbox, when each letter runs out, and what it is worth. |
| `saved/people.py` | Whole characters as the companion addon and Alts Forever save them, in one shape. |
| `saved/progress.py` | What a character gained since a given day, from the records of their logouts. |
| `saved/reader.py` | One account load. |
| `saved/roster.py` | Presentation of full character names in one known roster. |
| `saved/talents.py` | Talent and Legacy points, as the companion addon and AltsForever save them. |

## Window pieces: `forever_ui/`

| File | What it is |
|---|---|
| `boss_card.py` | The boss card editor: Learn, Lead and Brief views of one boss in one strategy set. |
| `canvaskeys.py` | Arrow keys, Enter and the menu key for things drawn on a canvas. |
| `hazard_edit.py` | Draw and change hazards on a map. |
| `jobs.py` | Window-scoped scheduling primitives. |
| `journey_share.py` | The windows that share hazards and saved journeys, and that bring in another player's. |
| `notetext.py` | Render player notes in a Text widget, and the buttons that format them. |
| `preferred_crafts.py` | Crafts a character would rather level with: choosing them, and what the choice costs. |
| `recorded_walks.py` | The window that turns a walk recorded in game into a saved journey and new paths. |
| `route_edit.py` | Change a walk by dragging it. |
| `saved_journeys.py` | The list of saved journeys, and the form that names one. |
| `scrollarea.py` | A frame whose contents scroll while they are taller than the room they get. |
| `textlinks.py` | Links in a text, for the mouse and the keyboard: Tab stops once at the text, the arrows go from link to link. |
| `visits.py` | One opening of a map or drawer page, and everything that must stop with it. |

## Tools: `tools/`

| File | What it is |
|---|---|
| `check.py` | Every check that GitHub runs, with one command. |
| `companionwalks.py` | Walks recorded by the companion addon, as paths for the city streets. |
| `demo.py` | Open the window on invented characters. |
| `export_voidgather.py` | Export only personally gathered Forever nodes, without running any Lua. |
| `fetch_worn.py` | Fills the item cache for everything the characters wear. |
| `maintainability.py` | Measures the code against its limits. |
| `make_atlasloot.py` | Builds the list of what dungeons and raids drop. |
| `make_atlasmaps.py` | Builds the Atlas dungeon maps. |
| `make_citystreets.py` | Builds the streets of the capitals from recorded walks. |
| `make_disenchant.py` | Builds the disenchanting estimates. |
| `make_elites.py` | Builds the list of quests that need an elite. |
| `make_fastlevel.py` | Builds the levelling path. |
| `make_icns.py` | Draws the Mac icon. |
| `make_itemquests.py` | Builds the item and quest links. |
| `make_journeys.py` | Review shared walks, and build the ones that come with the program. |
| `make_landmask.py` | Builds the coastline. |
| `make_legacy.py` | Builds the Legacy catalogue. |
| `make_questdata.py` | Builds the bundled quest data. |
| `make_questnotes.py` | Checks the community quest notes and builds their descriptor. |
| `make_raidquests.py` | Builds the quests that open raids. |
| `make_routes.py` | Exports a named walk as a recommended one. |
| `make_shortestpath.py` | Builds the travel data. |
| `make_skillup.py` | Builds the recipe data. |
| `make_terrain.py` | Builds the terrain tiles. |
| `make_voidgather.py` | Builds the herb and ore spots. |
| `make_voidquest.py` | Builds the reputation and trainer data. |
| `make_whatstraining.py` | Builds the class trainers' prices. |
| `make_world_bands.py` | Prints the level bands of the world map from a game folder. |
| `make_zoneborders.py` | Builds which zone owns each spot. |
| `release_notes.py` | Do a release's tag, program, addon and changelog agree? Then it writes the notes. |
| `run_tests.py` | Run the tests, or one part of them, so that several machines can share the work. |
| `smoke_package.py` | Opens the programs from the finished download, the zip or the Mac app, on invented characters. |
| `smoke_mac_update.py` | Updates a copy of the built Mac app from the built disk image. |
| `streetfill.py` | Streets from positions the recorder noted without a trail running. |
| `update_flights.py` | Compare the flight times in use with an installed InFlight addon, and store the better ones. |
| `whole.py` | Is everything in a download that the program needs beside it? |

## The rest

| File or folder | What it is |
|---|---|
| `Forever Alt Status.pyw` | Opens the window with no console. The shortcut runs it. |
| `Get-AltStatus.ps1`, `Get-AHPrice.ps1` | The same from PowerShell. They find Python first. |
| `Install-Shortcut.ps1` | Makes the Start menu and desktop shortcuts for the source. |
| `addon/ForeverAltStatus/` | The [companion addon](saved-files.md#the-companion-addon). |
| `data/` | [Bundled data](bundled-data.md). |
| `tests/` | [Tests](testing.md), with invented saved files in `sample-sv`. |
| `kits/` | A download for players who want to share their gathering spots. |
| `.github/workflows/` | `maintainability.yml` checks each push, with the tests on Linux and Windows, `release.yml` builds the downloads, `mac-silicon.yml` tries the Mac app on Apple silicon. |
| `.github/` | The build recipe, the installer, the pinned packages, and the script that makes `Read Me.pdf`. |
| `README-windows.md`, `README-mac.md` | The Read Me inside each download. |
| `pyproject.toml`, `.basedpyright/` | Settings for the type checker and what it already knows about. |
| `tools/maintainability.json` | Old excesses that are allowed to stay. |
