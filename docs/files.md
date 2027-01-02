# Every file

[Back to working on the code](../CONTRIBUTING.md)

One line for each module, by area. How the areas work together is in [How it fits together](architecture.md).
A module missing from this page fails `tests/test_docs.py`.

## What you start

These are at the top, with the PowerShell scripts.

| File | What it is |
|---|---|
| `Forever Alt Status.pyw` | Opens the window with no console. The shortcut runs it. |
| `altgui.py` | Starts the window on a folder of saved files, and opens it again for another account. |
| `altstatus.py` | The command line: the window, the table in the console, prices, and a search of the saved files. |
| `ahprice.py` | Auction prices on the command line. |

## The program: `forever_app/`

A folder for each subject. The tabs are the files named `tab_`.

### Starting up: `start/`

From the first question to the open window, and what the program needs from the game's addons.

| File | What it is |
|---|---|
| `start/loadingview.py` | What the window shows while the saved files are being read at the start. |
| `start/mainwindow.py` | Puts the window together: toolbar, menus, tabs, refresh and closing. |
| `start/appcore.py` | `App`: the loaded data and the services that the screens share, each declared with its type. |
| `start/gamefolder.py` | Finds WoW Forever's saved files on this computer. |
| `start/onecopy.py` | One open window for each folder of settings: a second start brings it forward. |
| `start/accountchoice.py` | The questions about the game's folder and the account. |
| `start/gamelist.py` | **Show in the game**: puts the to-do list in the game's AddOns folder, and keeps it in step. |
| `start/firstrun.py` | The window for a first start: three steps that tick themselves off, until there are characters to show. |
| `start/example.py` | **Look around first**: the window on made-up characters, in a folder that goes away again. |
| `start/companion.py` | Installs and updates the companion addon. |
| `start/companionnotice.py` | The notice that offers that. |
| `start/carryover.py` | Brings settings, notes and caches over from another copy of the program. |
| `start/capabilities.py` | What works with the addons and data that were found, and what would help. |
| `start/setupcheck.py` | Setup check: what to do, what works, and what was found of each addon and character. |
| `start/plainfacts.py` | What the program reads, changes and asks the internet for, in the first window and under Help. |
| `start/addonhelp.py` | What to do about an addon that is missing or too old: the same words and button on every page. |

### The program itself: `program/`

Its folders, settings, updates and log, and what every other part leans on.

| File | What it is |
|---|---|
| `program/about.py` | What the program is called, which version it is, and where it lives. Imports nothing of ours. |
| `program/folders.py` | Where the program is, and where it keeps your files. Imports nothing of ours. |
| `program/ownfiles.py` | The folder with the player's own files, and the settings in it. |
| `program/macos.py` | What is different on a Mac. Every function does nothing elsewhere. |
| `program/updater.py` | Checks for a new version, and verifies one before it is installed. |
| `program/macupdate.py` | Puts a newer Mac app in place of the running one and opens it. |
| `program/diagnostics.py` | A problem report without names or folders, and the form on GitHub that it goes with. |
| `program/errlog.py` | The log of problems the window works around. |
| `program/network.py` | The one gate every download passes. |
| `program/safefile.py` | Reads and replaces JSON files safely, with a backup. |
| `program/saving.py` | Saves settings and plans, and offers another try when that fails. |
| `program/background.py` | Slow work on a thread of its own, answered on the window's. |

### Reading saved files: `saved/`

From the game's files to plain facts about each character.

| File | What it is |
|---|---|
| `saved/luasv.py` | Parses the game's saved Lua files. Never runs them. |
| `saved/altdata.py` | Reads the addons' files into plain facts: `load_all`, and most of the `collect_` functions. |
| `saved/belongings.py` | What everybody has in their bags, bank and mailbox, from whichever addon saw it last. |
| `saved/addontables.py` | One table out of an addon's saved file, and whose record is whose in DataStore's. |
| `saved/accounts.py` | Loads every account and makes one list of characters from them. |
| `saved/charread.py` | The characters, each from whichever addon saw them last, and what each is called. |
| `saved/addonsource.py` | What other addons keep in their own folders. |
| `saved/inventory.py` | Baganator's bags, bank and mail. |
| `saved/inventoryfacts.py` | Looks up items in what is loaded, once per refresh. |
| `saved/identity.py` | Which character a saved setting belongs to. |
| `saved/levelling.py` | The level-ups the companion recorded. |
| `saved/whereabouts.py` | Where a character is, for a route to start from. |
| `saved/snapshot.py` | How long loaded data, caches and timers live. |
| `saved/questlog.py` | A character's quest log, sorted into hand in, still to do and little left to gain. |
| `saved/questheadway.py` | One character's quest progress, from what is loaded. |
| `saved/swaps.py` | What players swap, such as flight times and quest times: checks what comes in, and keeps it in a private file. |
| `saved/playshare.py` | The play of your characters for other players: time, XP, kills, drops and loot, and nothing that names anybody. |
| `saved/bundle.py` | The one file that **Share** writes, with every kind of recording in it. |

### The internet: `online/`

Every download passes `program/network.py`.

| File | What it is |
|---|---|
| `online/networkui.py` | Work offline, and the switch for each site. |
| `online/weblinks.py` | Addresses of web pages for an item or quest. |
| `online/artworkui.py` | Downloads of icons and pictures, and what happens when they arrive. |
| `online/itemrefresh.py` | Reads old item details from Wowhead again, a few at each start. |
| `online/wowhead.py` | Item names, icons and tooltips, with their cache. |
| `online/armory.py` | Character pictures. |

### The window's shared parts: `window/`

What every tab uses.

| File | What it is |
|---|---|
| `window/emptypages.py` | What a page says while it has nothing to show, with a button for whatever is missing. |
| `window/tabfills.py` | When each tab is drawn again: the one in view at once, the others one by one or as they are opened. |
| `window/refreshview.py` | Tells the player what couldn't be read: one of the game's files, or Questie's quests. |
| `window/theme.py` | Colours, fonts, styles, the icon and the version number. |
| `window/density.py` | Screens that show everything larger, such as Windows at 150%: text stays sharp, and every gap grows with it. |
| `window/widgets.py` | The sortable table, tooltip, menus, map button and other pieces every tab uses. |
| `window/findbox.py` | The box to type in above a list, with how much is left and a cross to clear it. |
| `window/listkeys.py` | The keyboard in a list: a ring and a row to start from when Tab comes to it, Enter, and the menu key. |
| `window/windowlayout.py` | The frame: tabs beside the details panel, dividers, text size. |
| `window/tabpark.py` | Keeps dragging the window smooth on Windows. |
| `window/commands.py` | Menus, shortcuts and what Search can run. |
| `window/navigation.py` | What happens when a tab is visited or a row is opened. |
| `window/characterchoice.py` | Which characters are shown, and the one every tab is on. |
| `window/tablinks.py` | Links from one tab to a dungeon, raid or zone on another. |
| `window/itemlinks.py` | Links from an item, recipe or character to the tab with the rest. |
| `window/search.py` | Matching for the search box. |
| `window/searchui.py` | The list of search results. |
| `window/pictures.py` | Pillow, if it is installed, and item icons as pictures. |
| `window/settingsui.py` | View > Settings, and the caches. |
| `window/swapui.py` | The two windows for that: one shares what is ticked, as text or as a file, and one brings in what others sent. |
| `window/shareui.py` | **Share**, at the top of the window: one file with everything, and importing one. |
| `window/tabchoice.py` | **View > Tabs**: which tabs there are. A link or the search still opens a hidden one. |

### Help: `help/`

| File | What it is |
|---|---|
| `help/helpui.py` | The Help menu: updates and reports. |
| `help/whatsnew.py` | Help > What's new, and the notice after an update. |
| `help/helppanel.py` | Help for the page that is showing. |
| `help/helptopics.py` | The words and tasks for each page. |
| `help/askabout.py` | What's this?: the question pointer. |
| `help/whatsthis.py` | The words for each column, symbol and control. |
| `help/buttontips.py` | The words for each button. |
| `help/tabnotes.py` | The line at the top of a tab the first time. |
| `help/dungeonhelp.py` | Longer help for Dungeons and Raids. |

### The details panel: `panel/`

| File | What it is |
|---|---|
| `panel/detailspanel.py` | The panel beside the tabs: opening pages, Back, items, quests and characters. |
| `panel/details.py` | Text, links and pictures for its pages, usable without a window. |
| `panel/panelpages.py` | What each page does when the data or the character changes. |
| `panel/questdetails.py` | A quest's page. |
| `panel/trainerdetails.py` | Trainers and what they teach. |
| `panel/questcard.py` | The next stop of a quest, with its map. |
| `panel/questchecklist.py` | What a quest in the log still asks for, in words: done, left, and how to get each. |
| `panel/questmap.py` | One leg of a quest's journey on a small map. |
| `panel/itemsources.py` | Who sells, gives or drops an item. |
| `panel/recentpages.py` | The pages of the details panel you looked at last. |

### Characters and the to-do list: `characters/`

| File | What it is |
|---|---|
| `characters/tab_characters.py` | The Characters tab. |
| `characters/session.py` | Last session, including active time, XP and wallet changes by source. |
| `characters/alerts.py` | What needs doing for a character. |
| `characters/progressui.py` | The Progress page, and the file with how each character was at every logout. |
| `characters/trainingcost.py` | What the training in the to-do list costs, and the words for who pays for it. |
| `characters/classquests.py` | Class quests that unlock something: what is open, who has the next step, and the pages. |
| `characters/comingup.py` | The Next levels page: spells, dungeons, ranks and gear for the next ten levels. |
| `characters/reminderui.py` | Your own reminders in the to-do list. |
| `characters/sending.py` | What your characters could send each other: quest items and recipes. |
| `characters/questfinds.py` | Quests to hand in, and items that start a quest, for the to-do list. |
| `characters/lockboxes.py` | Locked boxes, and the rogue who could open them. |
| `characters/savepage.py` | Data > Save as a web page: what goes in, where it goes, and writing it again. |
| `characters/savingup.py` | Gold to save up for something. |
| `characters/supplies.py` | Reagents, ammunition and tools: what is running out, and what a character has to keep. |
| `characters/flightgaps.py` | Flight points a character hasn't learned yet. |
| `characters/todolist.py` | The to-do list for all characters, under the table on the Characters tab. |
| `characters/nextsteps.py` | The next quest stops in that list, with **Done** and **Skip** in their menu. |
| `characters/talentpoints.py` | Talent and Legacy points still to spend: a line in the to-do list, and a page with everyone's. |
| `characters/errands.py` | Errands: everything a character has to do in town, as one trip. |
| `characters/tab_reputation.py` | The Reputation & skills tab. |

### Equipment: `equipment/`

| File | What it is |
|---|---|
| `equipment/tab_equipment.py` | The Equipment tab. |
| `equipment/dollfit.py` | The worn gear on it, fitted to the room there is. |
| `equipment/heldgear.py` | Gear in somebody's bags, bank or mail that would be an upgrade. |
| `equipment/gearresults.py` | The upgrade list on it. |
| `equipment/upgradenote.py` | The line above that list, and **About this list**. |
| `equipment/upgradeoptions.py` | **More** beside it: the second role, the levels ahead and the rest. |
| `equipment/gearcompare.py` | Comparing two items on it. |
| `equipment/gearsearch.py` | What the two upgrade searches share. |
| `equipment/gearstate.py` | What the upgrade searches have worked out, forgotten together at a refresh. |
| `equipment/gearplan.py` | Finds upgrades, and which quests and zones suit a character. |
| `equipment/gearprefs.py` | Items and slots the player rules out. |
| `equipment/gearsets.py` | Forever's gear sets. |
| `equipment/itemstats.py` | What an item gives, from its tooltip or the item database. |

### Professions: `professions/`

| File | What it is |
|---|---|
| `professions/sharedstock.py` | Materials across characters: the From everyone column on Professions. |
| `professions/learnlist.py` | Professions, **Can learn now**: recipes to learn, where and for how much. |
| `professions/lessonways.py` | Who teaches each lesson of a profession plan, and the way there. |
| `professions/practiceplan.py` | Professions: what to make next to level Cooking and First Aid. |
| `professions/rankquests.py` | The quest that earns a profession's rank, and how far it is. |
| `professions/recipefind.py` | The Find box on Professions, and which profession to open there. |
| `professions/tab_professions.py` | The Professions tab. |
| `professions/heldplan.py` | Price and check a plan against available stock before using a known craft. |
| `professions/profplan.py` | The levelling plan for a profession. |
| `professions/profroutes.py` | The usual route for each profession. |
| `professions/skillup.py` | SkillUp Forever's recipe data. |
| `professions/whatstraining.py` | What class trainers charge. |

### Bags & Mail, and Items: `items/`

| File | What it is |
|---|---|
| `items/itemuses.py` | Who has a use for an item, and why, for Make room and for an item's page. |
| `items/worthkeeping.py` | **Worth keeping?** on an item's page. |
| `items/biggerbags.py` | Bags & Mail, **Bigger bags**: what each character could carry instead. |
| `items/tab_bags.py` | The Bags & Mail tab. |
| `items/roomui.py` | Make room: what to sell, send, bank or keep. |
| `items/tab_items.py` | The Items tab. |
| `items/disenchant.py` | What an item may disenchant into. |

### Market: `market/`

| File | What it is |
|---|---|
| `market/shoppinglist.py` | The shopping list, and the line to paste into Auctionator. |
| `market/marketsalvage.py` | Market, **Sell or disenchant**. |
| `market/pricewatch.py` | Prices to watch, set on an item's page. |
| `market/tab_market.py` | The Market tab. |
| `market/marketchart.py` | The price chart on it. |
| `market/auctions.py` | What things sell for on a character's side, and how old those prices are. |

### Legacy: `legacy/`

| File | What it is |
|---|---|
| `legacy/tab_legacy.py` | The Legacy tab. |
| `legacy/legacy.py` | Legacy progress and what is quickest next. |
| `legacy/legacydata.py` | Reads the catalogue of Legacy rewards. |
| `legacy/legacyui.py` | The page the tab shows. |

### Zones and quests: `quests/`

| File | What it is |
|---|---|
| `quests/tab_zones.py` | The Zones tab. |
| `quests/zonemaps.py` | The maps opened from it. |
| `quests/zonestory.py` | Story and camps. |
| `quests/routepanel.py` | What next? and the levelling route in the details panel. |
| `quests/routeplans.py` | Works out each character's route once, for the page and for the to-do list. |
| `quests/whatnext.py` | The time there is for What next?, and the stops ticked off or skipped. |
| `quests/routeui.py` | The text those pages share. |
| `quests/killwords.py` | The XP of a quest's kills and how long it takes, in words. |
| `quests/questwork.py` | What a quest or a whole zone takes and gives a character, for Zones and a quest's own page. |
| `quests/droplines.py` | Which quests to abandon when the log is nearly full: what the files say about each, and the advice in words. |
| `quests/chainlines.py` | What next?'s answer for a quest chain, in words. |
| `quests/fastguide.py` | The bundled levelling path, joined to a character. |
| `quests/stopjourneys.py` | The way between the stops of a route. |
| `quests/queststops.py` | Turns quests into stops. |
| `quests/questjourney.py` | Travel and maps for one quest's remaining visits. |
| `quests/questplanner.py` | The planner where the order of stops can be changed. |
| `quests/hearth.py` | Which inn to set a hearthstone to. |
| `quests/questiedb.py` | Quests, people and places, from QuestieDB or the bundled data. |
| `quests/questplaces.py` | Where a quest is done: nearest vendor or source of what it asks for. |
| `quests/questdata.py` | The bundled quest data in QuestieDB's shape. |
| `quests/referencedata.py` | What other addons know about quests, loot and dungeons: read at the start, and again when one of them changes. |
| `quests/voidquest.py` | Reputation unlocks and class trainers from the bundled data. |
| `quests/itemquests.py` | Which items start, need or come from a quest. |
| `quests/questnotes.py` | Community and personal quest notes. |
| `quests/questnotesui.py` | Editing them. |
| `quests/questshare.py` | Quest times that players swap: your own, what others sent, and what they add up to. |
| `quests/questshareui.py` | Data > Quest times. |
| `quests/bundledtimes.py` | Quest times from other players that come with the program. |

### Dungeons and Raids: `dungeons/`

| File | What it is |
|---|---|
| `dungeons/tab_dungeons.py` | Both tabs, and what other tabs may ask of them. |
| `dungeons/dungeonindex.py` | The list on the left. |
| `dungeons/dungeonnotes.py` | The player's notes and routes. |
| `dungeons/dungeonloot.py` | What drops, and for whom it is an upgrade. |
| `dungeons/dungeonquests.py` | A dungeon's quests. |
| `dungeons/dungeonadvice.py` | Dungeon or questing. |
| `dungeons/dungeonstrategy.py` | Boss cards and run notes. |
| `dungeons/dungeonroutes.py` | The floors, and the routes drawn on them. |
| `dungeons/floorrender.py` | Paints a floor. |
| `dungeons/floorpath.py` | The lines of a route on a floor. |
| `dungeons/dungeonshare.py` | Sharing notes and routes as a file. |
| `dungeons/bossreview.py` | Comparing a shared strategy with one's own. |
| `dungeons/briefui.py` | The short text to paste into chat. |
| `dungeons/strategies.py` | Named sets of notes. |
| `dungeons/strategyui.py` | The Strategy page. |
| `dungeons/defaultstrategies.py` | The Default strategy for each dungeon, in our own words. |
| `dungeons/notemarkup.py` | The marks for role, danger and links in notes. |
| `dungeons/preparation.py` | What to finish or bring before a run. |
| `dungeons/recommended.py` | The walks that come with the program. |
| `dungeons/routeorder.py` | The order of bosses behind each default route. |
| `dungeons/instanceref.py` | The list of raids, and short guides to them. |
| `dungeons/raidquests.py` | The quests that open a raid. |
| `dungeons/journal.py` | Reads the Dungeon Journal addon. |
| `dungeons/atlasloot.py` | What each dungeon and raid drops: AtlasLoot's tables, or the list that comes with the program. |

### Maps and travel: `maps/`

| File | What it is |
|---|---|
| `maps/flightlog.py` | Flights timed by the companion, kept and summed up. |
| `maps/flighttimes.py` | The measured flight times the planner uses. |
| `maps/flightsui.py` | Data > Flight times. |
| `maps/flightshare.py` | Flight times that players swap: your own, what others sent, and what they add up to. |
| `maps/flightshareui.py` | The page for that. |
| `maps/bundledflights.py` | Reviewed flight times that come with the program. |
| `maps/travel.py` | Directions to a place, and the landmarks on the way. |
| `maps/walknet.py` | The Dungeon Journal's paths, and the best way along them. |
| `maps/creatures.py` | Where hostile creatures would notice a character on the way. |
| `maps/mailboxes.py` | Where the mailboxes stand, and whose they are. |
| `maps/whoserves.py` | Everyone who trains, sells or keeps an inn, in one list for every page. |
| `maps/services.py` | The nearest vendor, trainer, inn and so on. |
| `maps/shortestpath.py` | Portals, trams and vendors from the bundled travel data. |
| `maps/citystreets.py` | Streets of the capitals. |
| `maps/outdoor.py` | Zones, entrances, the coastline and terrain tiles. |
| `maps/outdoorview.py` | The zone map's page. |
| `maps/zoneart.py` | Where each map style gets its picture, and what is painted on it. |
| `maps/zoneborders.py` | Which zone owns each spot. |
| `maps/exploration.py` | Which areas a character has explored. |
| `maps/gathering.py` | Herb and ore spots. |
| `maps/maplayers.py` | What can be switched on over a map. |
| `maps/mapview.py` | Zooming and moving a map. |
| `maps/maprules.py` | Hazards and saved journeys on the outdoor maps. |
| `maps/journeyshare.py` | Sharing them. |
| `maps/recordedwalks.py` | Walks recorded in the game. |
| `maps/bundledjourneys.py` | Walked journeys that come with the program. |
| `maps/worldmap.py` | Draws the world map. |
| `maps/worldview.py` | The world map's page. |
| `maps/gamecasc.py` | Reads the game's own archives. |
| `maps/mapdb.py` | Reads the map tables in them. |
| `maps/gamemaps.py` | Map pictures made from both. |

## The rules: `forever_altstatus/`

No window code and no imports from `forever_app`, so all of it can be tested by itself.

| File | What it is |
|---|---|
| `equipment/forsale.py` | Gear at the auction house: listed lately, and within what the characters can pay. |
| `equipment/behind.py` | Which worn pieces are furthest behind the character's level. |
| `equipment/droprates.py` | How often a boss drops an item: Wowhead's count for Forever, or else Classic's rate from AtlasLoot. |
| `bagsize.py` | The size of a bag, which ones hold only one kind of thing, and which better ones are worth getting. |
| `parcels.py` | Who should mail what to whom. |
| `spread.py` | The slots one place for an item would free. |
| `locks.py` | How much Lockpicking a box takes, and who could open it. |
| `messages.py` | What players send each other as text for a chat: a document in numbered parts, and back. |
| `savings.py` | What characters save up for, and how long the rest should take. |
| `screen.py` | How much larger this screen shows everything. Every distance in a window or a map picture goes through its `dense()`. |
| `purses.py` | Whose gold pays for training and savings, with each coin counted once. |
| `stocks.py` | Reagents, tools and ammunition: who uses them up, and when they are low. |
| `turns.py` | Short rests for long work beside the window, so that the window gets its turn. |
| `usedup.py` | Food, potions and scrolls: when a character has outgrown one, and who can use it. |
| `equipment/held.py` | Gear the characters already hold: who can get each piece, and who gains most. |
| `equipment/places.py` | What one place is worth: which of its upgrades go together, and which help today. |
| `equipment/scoring.py` | Equipment defaults, proficiencies and slot-aware scoring. |
| `equipment/slots.py` | Equipment positions, unknown slots and valid weapon swaps. |
| `equipment/upgrades.py` | Score an equipment search, given the character's read and scoring policies. |
| `makeroom.py` | Full bags: the advice for each item, and why. |
| `todo.py` | The to-do list: what comes first, what was hidden and who to log in on. |
| `talents.py` | What talents say about a character's gear role, and how many points are still to spend. |
| `facts.py` | What the game never saves: names and orders for the numbers in the saved files. |
| `journeys/book.py` | The player's hazards and saved journeys as one checked JSON document. |
| `journeys/casts.py` | The hearthstone and other casts that bring somebody somewhere: when each is ready again. |
| `journeys/creatures.py` | Walking within sight of hostile creatures, and what that costs. |
| `journeys/edits.py` | Send the last walk of a journey through chosen points, or along the roads. |
| `journeys/errands.py` | Several errands in one trip: which place to use for each, and in which order. |
| `journeys/exchange.py` | Hazards and saved journeys as a file for another player, and what importing one would change. |
| `journeys/hazards.py` | Areas and barriers the player marked on the map, and what they mean for one character. |
| `journeys/network.py` | Build one journey graph with explicit movement and transport rules. |
| `journeys/recorded.py` | Walks recorded by the companion addon: reading, trimming and turning them into journeys. |
| `journeys/search.py` | Settle travel costs and turn the chosen path into directions. |
| `journeys/tracks.py` | Ground someone has walked where the walking network knows no path, and how it joins in. |
| `journeys/water.py` | Where a walk has to cross water into the next zone. |
| `maps/towns.py` | Cities without a map of their own, such as Dalaran: their edge, and what to call a spot inside. |
| `maps/canvas.py` | Coordinate projection, marker placement and label collision handling. |
| `maps/geometry.py` | Zone extents in world yards, including the approach to a destination. |
| `maps/landmarks.py` | Draw one layer at a time, preserving the marker priority of the map. |
| `maps/request.py` | The inputs of one map picture. |
| `market/auctionator.py` | Auctionator's Lua strings and CBOR blocks. |
| `market/salvage.py` | What disenchanting an item brings on average. |
| `market/selling.py` | How to sell a craft: the price to list at, the lowest that still pays, and how many to start with. |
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
| `professions/heldcrafts.py` | Which known crafts can use spare materials before the guide resumes. |
| `professions/preferred.py` | Crafts a player would rather level with: how long each stays in a plan, and where it fits. |
| `professions/recipes.py` | Rules for choosing current ranks and learned recipes from decoded observations. |
| `professions/trainers.py` | Which rank a profession trainer teaches, from their title. |
| `professions/training.py` | Where to learn a profession's next rank or a weapon skill, and when. |
| `quests/chains.py` | Whether to carry on with a quest chain that a stop opens up, or to move on. |
| `quests/classquests.py` | Class quests that unlock something, such as poisons or a pet: the list, and how far a character is. |
| `quests/checklist.py` | One row for each thing a quest asks for: how much is done, and what is left. |
| `quests/danger.py` | How hard a quest's fights are, from the levels and ranks of what it asks you to kill. |
| `quests/destination.py` | Select the next quest visit from explicit chain states, places and journey times. |
| `ingame.py` | The to-do list in the shape in which the companion addon shows it. |
| `quests/dropping.py` | In which order quests can go when the log is nearly full, and the route that there would be room for. |
| `quests/dungeonruns.py` | What a character's own runs of a dungeon gave: the time they took and their XP an hour. |
| `quests/dungeonworth.py` | Is a dungeon worth a run for one character, or is questing the better use of the time?. |
| `quests/dungeonxp.py` | XP for the quests of Forever's new dungeons: what is known, and an estimate for the rest. |
| `quests/eligibility.py` | Character gates and quest progress. |
| `quests/effort.py` | How long a quest should take: what it asks for, evened out with your characters' own times and other players'. |
| `quests/evenings.py` | What next? weighs whole evenings: several routes side by side, and the best of them is kept. |
| `quests/experience.py` | Quest XP, and how long quests really took. |
| `quests/groups.py` | Shared stop grouping for journeys, preparation and hearth suggestions. |
| `quests/handins.py` | What a route's quests pay, counted where they are handed in. |
| `quests/headway.py` | How far a quest in the log is: its objectives, and the items held for it. |
| `quests/itinerary.py` | Order the remaining visits of one quest by estimated travel time. |
| `quests/kills.py` | What a quest asks for, and the XP and the minutes of the creatures to kill for it. |
| `quests/leftovers.py` | Only permanent exclusions constitute positive evidence for disposal. |
| `quests/levelling.py` | Evaluate ordered Fast level steps against one character snapshot, without Tk. |
| `quests/logroom.py` | The room in the quest log along a route. |
| `quests/paths.py` | Literal VoidQuest Fast level data. |
| `quests/ranking.py` | Selection and scoring rules for one stop, independent of saved files and Tk. |
| `quests/sitting.py` | One evening with What next?: its length, the stops done or skipped, and what was cast on the way. |
| `quests/parts.py` | Tells quests of one name in a chain apart. |
| `quests/refine.py` | A finished route made better piece by piece: quests taken along early, stops moved, added or dropped. |
| `quests/rounds.py` | The walk inside a stop, through every place its quests lead to. |
| `quests/routes.py` | One What next calculation. |
| `quests/zoneworth.py` | Which zone to quest in: its XP less the way there, with other races' starting zones last. |
| `webpage.py` | The page itself, as one file of HTML. |
| `wording.py` | How money, times, counts and lists of names are written. |
| `quests/stories.py` | Which stories a zone holds for one character, and why its quests fit. |
| `saved/apart.py` | Finds whose record can't be read, and reads everyone else's. |
| `saved/cbor.py` | The one CBOR reader, and the little that is written in it. |
| `saved/characters.py` | Character observations shared by the narrow command line and full account reads. |
| `saved/companion.py` | What the companion addon saves about each character, checked before use. |
| `saved/datastore.py` | Altoholic's DataStore packs a bag slot, and a bag, into one number each. |
| `saved/endings.py` | Green gear with a random ending such as "of the Bear": which one a piece has, by its link. |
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
| `make_creatures.py` | Builds where hostile creatures notice a character. |
| `make_disenchant.py` | Builds the disenchanting estimates. |
| `make_elites.py` | Builds the lists of quests that need an elite, and of what each quest asks for. |
| `make_fastlevel.py` | Builds the levelling path. |
| `make_flights.py` | Review shared flight times, and build the ones that come with the program. |
| `make_icns.py` | Draws the Mac icon. |
| `make_itemquests.py` | Builds the item and quest links. |
| `make_journeys.py` | Review shared walks, and build the ones that come with the program. |
| `make_landmask.py` | Builds the coastline. |
| `make_legacy.py` | Builds the Legacy catalogue. |
| `make_questdata.py` | Builds the bundled quest data. |
| `make_questnotes.py` | Checks the community quest notes and builds their descriptor. |
| `make_questtimes.py` | Collects the quest times that players sent, and builds the ones that come with the program. |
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
