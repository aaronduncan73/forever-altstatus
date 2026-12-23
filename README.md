# Forever Alt Status

See every WoW Forever character on your account (levels, rested XP, gold, gear,
professions, reputations, bags, bank and mail) without logging in. It also plans where to
quest next, timed from your own play, finds gear upgrades from quests and dungeons, and
shows what your characters can craft or sell at a profit.

Everything is read from the files your addons write when a character logs out, so the
game doesn't have to be running. Log each character in and out once after installing
the addons below, and they'll show up.

![Characters tab: every character's level, rested XP, gold and where they're parked](docs/characters.png)

| Equipment: gear and upgrades | Zones: where to quest next, with the What next? route |
|---|---|
| ![Equipment tab](docs/equipment.png) | ![Zones tab with the What next? route](docs/zones-what-next.png) |
| **Professions: a levelling plan, step by step** | **Reputation & skills** |
| ![Professions tab with a levelling plan](docs/professions.png) | ![Reputation & skills tab](docs/reputation.png) |
| **Dungeons: strategy with map, bosses and boss cards** | **Raids: run notes for the whole raid** |
| ![Dungeons tab, Strategy page with map and boss cards](docs/dungeons.png) | ![Raids tab, Strategy run notes](docs/raid-notes.png) |
| **A dungeon's map with a suggested route** | **Entrance map with directions** |
| ![Dungeon map page with a route](docs/dungeon-map.png) | ![Entrance map with directions for a character](docs/entrance-map.png) |
| **World map: continents and zone levels** | **Bags, bank and mail** |
| ![World map](docs/world-map.png) | ![Bags & Mail tab](docs/bags.png) |
| **Items: everything, everywhere** | **Market: crafting profit and prices** |
| ![Items tab](docs/items.png) | ![Market tab](docs/market.png) |
| **A character's summary: alerts, professions and mail** | |
| ![Character summary with alerts and mail](docs/quest-log.png) | |

Click a picture to see it full size. (The characters in these pictures are made up.) What changed in each version is in
[CHANGELOG.md](CHANGELOG.md).

## Download (Windows, nothing else to install)

**[Download the installer](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Setup.exe)**
(`ForeverAltStatus-Setup.exe`, from the
[releases page](https://github.com/aaronduncan73/forever-altstatus/releases/latest)).
You don't need Python, administrator rights or anything else. Prefer no installer?
`ForeverAltStatus-portable.zip` on the same page is the same program to unzip and run.

1. Run the installer. It installs just for you (in `AppData\Local\Programs\Forever Alt Status`)
   and adds a Start menu entry, and a desktop shortcut if you tick it.
2. Install the addons you want from the table under
   [Addons you need in game](#addons-you-need-in-game), and log each character in and
   out once, so the addons save their data.
3. Open **Forever Alt Status**. It finds your WoW folder by itself (or asks), offers to
   install its companion addon there (see [below](#installing-the-forever-alt-status-addon)),
   and **Help > Setup check** shows which addons and characters it found.

Moving from an unzipped copy? **Data > Bring settings from another copy...** copies your
settings, notes, routes, map pictures and caches across.

**Blank or duplicate taskbar button after updating?** Close both copies,
unpin the old button, then open the installed **Forever Alt Status** from its
Start menu folder and pin it again once. If two entries have the same name,
use **Open file location** and check the shortcut targets **Forever Alt Status.exe**.
A shortcut to Python opens the separate source copy.

**Updates:** it checks for a new version when it starts (turn that off in
**View > Settings**), or use **Help > Check for updates**. When one is out, a line under the
toolbar offers **Update now**, **Not now** or **Skip this version**, with a **What's new**
link. In an installed copy, **Update now** downloads the new installer, closes the program,
updates it and opens it again; your settings and notes stay. The portable copy opens the
download page instead: unzip the new one over the old folder. If Windows SmartScreen warns about an unrecognised app, choose
**More info > Run anyway**.

(On the releases page, ignore the "Source code" zips: they're the developer files
described under [Running from source](#running-from-source).)

## Download (Mac)

From the [latest release](https://github.com/aaronduncan73/forever-altstatus/releases/latest), take
**ForeverAltStatus-Mac.dmg**, for Apple silicon and Intel. Open it and drag the app to **Applications**. The app isn't registered with Apple, so the first start may need **System Settings >
Privacy & Security > Open Anyway**. The steps are in [README-mac.md](README-mac.md).

## Addons you need in game

The window reads what these addons save. Only Altoholic is required; each of the others
adds detail to part of the window, and the rest still works without it. **Help > Setup
check** in the window shows which were found.

| Addon | Required? | What it gives the tools |
|---|---|---|
| **Altoholic** (includes **DataStore**) | **Required** | Levels, XP, rested, gold, time played, where each character is parked (`DataStore_Characters`); equipped gear (`DataStore_Inventory`); professions, ranks and known recipes (`DataStore_Crafts`); reputations (`DataStore_Reputations`); bags and bank (`DataStore_Containers`); mail (`DataStore_Mails`); the quest log (`DataStore_Quests`). |
| **Forever Alt Status** | Recommended | The companion addon, in the `addon` folder of the download (and of this repository), see below. Completed quests from the game (1.11.0), weapon and Defense skills, every learned recipe with its reagents, colour and what it makes, what vendors charge, what profession trainers teach, which quests in the log are ready to hand in, which flight points each character has learned, and time played up to the moment you log out (DataStore keeps it only from the last `/played`). Its professions and recipes are used ahead of every other addon's. |
| **Questie** | Optional | When each quest was taken and handed in (its journey, for quest times), and fallback completion history. Its quest database (`QuestieDB`) is used ahead of the bundled one, and adds quest texts, monster levels, item types, and where recipe items are sold or drop, for the Market tab. Quest names, levels, zones, XP, rewards, givers and places come with the program (`data/voidquest`, GPL-3.0). |
| **AtlasLoot Classic** | For upgrades | Dungeon loot tables and drop chances (`AtlasLootClassic_DungeonsAndRaids`). |
| **Dungeon Journal** (ForeverDungeonJournal) | For the Dungeons tab | Each dungeon's bosses, loot, quests (where they start and end) and maps with boss positions, and the walking paths to entrances. Read from your copy each time; nothing of it is copied or bundled. Without it the Dungeons tab uses AtlasLoot and the quest data, with no maps. |
| **Legacy Forever** | Optional | Reward IDs and locations are bundled. A newer compatible snapshot can replace them at runtime. The companion addon records progress. |
| **OpenMap** | Optional | Flight points, boats, place names and terrain for entrance and outdoor maps. Its data comes with the program (`data/openmap`); an installed copy is read instead in case it's newer. |
| **SkillUp Forever** | Optional | When each recipe can be learned (trainer and fee, or recipe item) and its skill-up colours, from Forever's own game data. A reduced copy comes with the program (`data/skillup`, GPL-3.0). |
| **Skillet** | Optional | Which reagents vendors sell, and recipe names, reagents and colour levels for characters the companion addon hasn't seen yet. |
| **AltsForever** | Optional | Another source of weapon skills, professions, recipes and reputations, for characters the companion addon hasn't seen. |
| **Baganator** (includes **Syndicator**) | Optional | Which bag items are soulbound. Where it's installed, its bags, bank and mail are used ahead of Altoholic's. |
| **Auctionator** | Optional | Auction house prices: the Market tab, worth on the Items and Bags & Mail tabs, and `altstatus-cmdline.exe price`. |

**Help > Setup check** lists each character’s completed quest count and sources.
The companion and Questie histories are combined without counting a quest twice.
Quest definitions come from QuestieDB when it's installed, else from the bundled quest data. If a log scan is incomplete, What next
labels ready quests as “probably done” until the next clean scan. Quests that need items show how many are
held in bags and the bank, and which other characters hold more. The companion addon (1.16.0) adds the game's
own count for every objective.

### Installing the Forever Alt Status addon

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

## Internet (optional)

| Site | Used for | When |
|---|---|---|
| `foreverbuilds.io` | WoW Forever item stats for the upgrade finder | Downloaded once into `foreverbuilds-db.json.gz` the first time you press **Find upgrades**, refreshed every 14 days. |
| `worldofwarcraft.blizzard.com`, `render.worldofwarcraft.com` | The character pictures on the Equipment tab, from each character's public armory page | Downloaded when you pick a character, saved in `portraits\`, and downloaded again only after that character has logged out. Untick **Data > Show character pictures from the armory** to turn them off. |
| `wow-forever.gg` | Where an item or its recipe comes from, on **WoW Forever (wow-forever.gg)** | Only opened in your browser when you click **Look it up on wow-forever.gg** on the Market tab. The window never downloads from it. |
| `nether.wowhead.com`, `wow.zamimg.com` | Item tooltips, names of reagents nobody carries, spell names for Spells to train, and icons | Fetched in the background and cached in `wowhead-cache.json`, `wowhead-spells-cache.json` and `icons\`. **Data > Fetch icons and tooltips** fills the cache in one go. |

Icons and item names download automatically: when you pick a character on the Bags & Mail tab, pick a
character on the Equipment tab, or start the window. To stop that, untick
**Data > Download icons and names automatically**, or put
`{"auto_download": false}` in `altstatus-settings.json` beside the scripts. Downloads then
happen only when you ask (**Data > Fetch icons and tooltips**, the **Fetch icons** button,
or **Find upgrades**).

**Data > Work offline** stops every download, including the update check, until you untick
it. The **Internet** part of **View > Settings** can also switch off item names and icons, item
stats or shared quest notes on their own. Links you click still open in your browser.

Offline, the window still opens. You just won't get icons or stats for items the caches
don't have yet.

## Where it looks for your saved data

The tools need WoW Forever's SavedVariables folder:
`<WoW>\_forever_\WTF\Account\<ACCOUNT NAME>\SavedVariables`. They look, in this order:

1. the `ALTSTATUS_SV` environment variable,
2. the folder chosen in the window (saved in `altstatus-settings.json`), then
   `sv-path.txt` beside the scripts (see below),
3. a World of Warcraft folder the scripts are inside (if you unzip them into your WoW
   folder, for example),
4. the WoW folder Battle.net recorded in the registry,
5. `World of Warcraft`, `Program Files (x86)\World of Warcraft`,
   `Program Files\World of Warcraft`, `Games\World of Warcraft` and
   `Blizzard\World of Warcraft` on every drive.

With more than one account, the one played most recently wins. In the window,
**Data > Choose WoW folder...** picks another folder (any folder from the WoW folder down to
`SavedVariables`), **Data > Account** switches accounts, and **Help > Setup check** lists
which addons and characters were found. The window asks for the folder itself when it can't
find one, and remembers what you pick (the command line uses the same folder). For one run
from a command prompt, `--sv "D:\...\SavedVariables"` reads another folder.

## Using it

Double-click **Forever Alt Status.exe** for the window. The window has these tabs:

- **Legacy** shows account challenges. With the companion addon installed, log in,
  log out or `/reload`, then press F5. Until a scan, the catalogue uses IDs
  for missing titles. The client supplies names, criteria and Legacy currency.
  **Show unlisted** adds variants outside the game's list. The account totals
  exclude those variants regardless of the filters. A plus indicates an incomplete
  read. Sort within a group by clicking a heading. **Quickest points next**
  ranks open challenges with complete criteria by fewest left, then most points.
  A criterion can still take a long time. Character hints use visible alts.
  Follow a link, then use Back or Alt+Left to return.
- **Characters**: level, XP and XP to the next level, rested (stored, estimated now, and how
  long until it is full), gold, played, where they're parked, in class colours. The **alerts**
  strip on top is for the character you pick, and the Alerts column has everyone's. It lists mail running out within 3 days, bags with 3 or fewer free slots, a
  profession rank ready to learn (with the nearest trainer who teaches it, or for
  Cooking, First Aid and Fishing the book's vendors and auction price, or the quest),
  class spells ready to train, and full rested XP. Click a character for a summary in the
  details panel: XP, professions and their next rank, **Spells to train** (the spells
  they can learn now and over the next ten levels, with a map to the nearest class
  trainer), bags, mail with days left, and their
  **quest log** by zone with each quest's step in its chain and who to hand it in to (the
  **Quest log** under **More** on the Zones tab opens the same; a quest's **Full journey planner** orders
  its remaining stops, hand-in included, and lets you reorder or leave out any of them).
- **Equipment**: a paper doll for any character, with the character's picture from
  Blizzard's armory in the middle (click it for their armory page; the armory only lists characters from level 10). Click a worn item for
  its details: its stats, the random bonus it rolled ("of the Monkey"), its enchant, and
  the best upgrades found for that slot. **Find upgrades**, which lists quest
  rewards, dungeon drops and craftable items near the character's level that beat what
  they're wearing, grouped by zone or dungeon. Pick the character's role in the box beside it,
  and a second role if they play two (the 2nd role column shows each item's gain for it).
  Click an upgrade for its stats and where it comes from, double-click it for its Wowhead
  page, or Ctrl-click several and press **Compare** for a side-by-side table against what
  each would replace (in the details panel for one or two, a window of its own for more). Click a place under **Where to go** to see why it's worth the trip:
  each upgrade there with the boss that drops it or the quest that gives it, and for quest
  zones the quest XP on offer, all in the details panel, where each item and quest can be
  clicked for its details. Click a dungeon or zone name there, or double-click its row, to open it on its
  own tab, on the right page; **Back** returns you to where you were. Drag the divider beside the paper doll to give the lists
  more room.
- **Zones**: where to quest next.
  - **The zone list** ranks each zone by the XP of the quests the character hasn't done
    yet, up to a few levels above them (follow-up quests in a chain count too), the way
    the Zone Finder addon does it, with how many levels that XP is worth.
  - **Hours** and **XP/hr** show how long a zone's quests should take and how fast they
    level you, from how long quests really took your own characters. Questie notes when
    each quest is taken and handed in; the time between is shared among the quests in
    the log, and breaks of 20 minutes or more are left out. Each quest in the list below
    shows its usual **Time** and **XP/hr** too ("~" means none of your characters has
    done it yet, so it's your average for the zone).
  - **What next?** plans the next couple of hours as a route of stops, starting where
    the character last took or handed in a quest. A stop is a group of quests close
    together in one zone: the ones in the log, and ones the character can take now.
    Stops are picked for the most XP per hour including travel, with extra credit for
    quests that lead on to more and for rewards that beat their gear. Each quest says
    who gives it or who to hand it in to, and quests with mobs more than 2 levels up are marked
    harder. Quests in the log with mobs more than 3 levels up are listed below the route, as too hard for now.
    Quests whose objectives are done (seen by the companion addon) send you to
    hand them in. Quests done inside a dungeon are listed separately, not routed.
    Travel between zones follows the same flights, boats and roads as the entrance
    directions, using only the flight points the character has learned, and each stop
    shows the walks, flights and crossings behind its travel time, with a **Map** link
    to see the route. A few other good places to start are listed at the end.
  - **Upgrades** counts the quest rewards in each zone that beat their gear. They are looked for by themselves when
    item details may be downloaded or are already saved; **More > Check upgrades** looks again.
  - **More** also has the quest log, saved journeys, the levelling route, and how many levels above the character
    the quests listed may be.
  - Click a zone to list its quests, and click a quest for its details: who gives it,
    objectives, rewards (hover one for its stats) and reputation. If the quest is part of
    a chain, the details show the whole chain with where the character is up to (done, in
    the quest log, can take now, or needs a level) and what to do next: who to hand the
    current quest in to, or who to see to pick the chain up.
  - The quest log comes from DataStore_Quests or Questie's journey, whichever is newer.
    Dungeon, repeatable and profession quests, and the other faction's quests, are left
    out.
- **Search** (top right, Ctrl+K): items, quests, recipes, spells, dungeons, raids and
  characters by name or ID. Search for a tab or feature such as **Gear sets**,
  **Preferences** (equipment), **World map** or **What next?**. **Preparation**
  and **Large map** use the current dungeon or raid. Try **lockout** for Raids. An item's details say who holds it and how to get it, and an item can be
  pinned as a goal for a character.
- **Professions**: every character's ranks in one grid (▲ marks a next rank they can learn now). The first character's recipes show straight away; click a rank to list another's,
  and click a recipe for its reagents (what they have of each, and vendor prices) and what
  it makes. **Levelling plan** walks a profession's route (Alchemy, Blacksmithing,
  Enchanting, Engineering, Leatherworking, Tailoring, from the wow-professions.com Forever
  guides) from a character's rank. **Steps** comes first: for each skill range, what to
  craft and how many, the reagents for each, and what's short. Below that: how far their
  own materials go, how far the whole account's go, what to mail them and from whom
  (soulbound items and what the route crafts itself never move), what to buy, and what's
  still missing. Materials can be kept for one character so other plans leave
  them alone; plans are saved in profession-plan.json.
- **Dungeons**: a journal of every dungeon. Pick a dungeon from the searchable list
  on the left (tick **Compare everyone shown** to see it for all your characters), with its level range
  and how well it fits. The header shows the recommended levels as a green band with the
  character's level marked. Six pages: **Overview** (entrance, who can go by role, and the
  top three upgrades), **Upgrades** (every drop and quest reward that's an upgrade, sortable),
  **Strategy** (the plan, route, boss cards and assignments), **Loot** (portraits,
  drops and upgrade scores), **Quests** (where each starts and ends, its rewards, each
  character's status, and the numbered chain of quests that leads to it, with who to talk to
  at each step), **Map** (floor pictures, suggested routes where the stops are known,
  and personal or guild routes). Your notes and routes are kept in `dungeon-notes.json`.
  Each instance can have several maps including Game, the Journal, Atlas (bundled, with
  its numbered spots named under it) and a picture of your own (**Use a picture…**, kept in
  `dungeon-maps` beside the program). **Map** on the Map page switches between them for that
  instance, and **View > Settings > Dungeon maps** picks which comes first everywhere.
  Routes you draw belong to the map you drew them on. Select **Default** to see the suggested path, or select **New route** to draw a named
  alternative. The Map page's **Export route** and **Import route** share one personal
  route across its floors.
  **Strategy** switches the general, trash and individual boss notes
  together. Every dungeon and raid has a read-only **Default** set, written from several
  credited guides, with a card for each boss: abilities to watch and advice for Tank,
  Melee, Ranged and Healer. Existing notes of your own open as **Personal**. Choose
  **New set…** for a guild plan, **Add source…** for an optional credit and web link, or
  **Copy to a new set** to edit a copy of Default. Choose the starting set for new
  instances in **View > Settings**.
  The page has two views. **Run notes** gives The way through and Trash a full page,
  with **Jump to Trash** when the notes are long and a link to each boss in route
  order. **Map & bosses** shows the map with the route, the boss list and the chosen
  boss's card. An empty plan starts there with **Add run notes**. Use **Edit notes** to
  change an existing plan. Notes save as you type. **Source** opens the credited link.
  Select text in a run note or boss card and use the toolbar or Ctrl+B/I/U.
  You can also type `**bold**`, `*italic*` or `_italic_`, `__underline__`, `~small~`,
  a line starting with `# ` for a heading or `- ` for a bullet, and
  `[plan](https://example.org)` or a bare web address. Formatting stays on one line.
  Hover over a link to check its address. Brief removes formatting and includes a
  labelled link's address when it fits. Exports keep the original text.
  Choose a boss on the map or list. **Learn** opens on your role.
  **Lead** shows all four roles and shared assignment slots. The last five nights
  of names stay local to the instance, separated by set. **Brief** includes names
  when you copy the selected boss or the whole run. **Copy line 1 of N** copies
  one chat message (up to 255 UTF-8 bytes) and highlights its source. Paste it
  into chat, then click again for the next piece. Long boss summaries repeat
  the boss name in chat. **Copy** and **Select All** keep the full Brief.
  Legacy text stays under **Other notes**. Structured cards use version 3 exports.
  Enter a file path inline to import or export. **Export notes + route** shares
  only the selected strategy, slots and credit, plus a
  selected personal route on the main map. Choose the map's **Default** route to
  share just the notes. **Import notes + route** previews older and current files.
  Add a new set to keep both versions, or explicitly replace all notes and credit
  in a chosen set. Compatible routes can be added separately. Changing strategy
  never switches routes.
  **Entrance map** opens the outdoor location in the detail panel, with directions for the
  selected character from where they last logged out or quested: flights, boats or
  zeppelins, and the walk in, drawn in cyan on a labelled map (zones, places, flight points,
  docks and other entrances). Directions land only at flight points the character has
  learned (the companion addon records them when a flight master's map opens; until then
  every flight point of their faction counts as known), and the map draws the ones they
  haven't learned as hollow rings. Where Atlas has an entrance map (Blackrock Mountain,
  Dire Maul, Scarlet Monastery and seven more), **Map source** switches to it, with its
  numbered legend, and each instance remembers the choice. **Zone map** on Zones opens
  the selected zone's labelled map (Stonewrought Dam and Ashenvale Instance open their
  surrounding zone). Game is the default. View > Settings also offers Clean and painted terrain. Flight
  points, boats, place names and terrain come bundled from OpenMap, the walk in from the
  Dungeon Journal's walking network. The panel also links to the interactive world map.
- **Raids**: Forever's three raids (Barrow Deeps, Hyjal Summit, Onyxia's Lair) from the
  Dungeon Journal, on the same pages as Dungeons. **Readiness** shows each character's level
  and, for Onyxia, whether the Drakefire Amulet was seen worn, in the bags or in the bank.
  Each raid has a sourced **Default** strategy; write your own boss notes in another set.
- **Reputation & skills**: reputations, colour-coded by standing, and weapon skills. Untick
  **Compare everyone shown** (or click a name at the top of the grid) for just one character, with how
  far each faction is from the next standing. Select a faction to see what its vendors
  sell at each standing, what the character has unlocked and how far away the next
  rewards are. Click a character in the skills list for the
  weapon skills they can still learn and the nearest weapon master who teaches each.
- **Bags & Mail** shows each character's bags, bank free space, mail count and item
  worth at the last Auctionator scan. Click a character to see their inventory.
  Click a mail count, an expiring mail alert or the **Mail** heading in a character's
  summary to jump to their mailbox. Open it in game with Altoholic loaded and log
  out to update the estimates. Each letter or attachment has a cell, soonest first.
  Red means less than 3 days, amber less than 7. Hover for the sender and details.
  **R** marks returned mail, which is deleted at expiry. Letter money is shown
  separately and excluded from item worth.
  Search by item or sender. **Highlight** fades other slots. A gold corner means
  soulbound. **Sort by quality and name** applies to all three panels. Click an
  item for its details or right-click for Wowhead.
- **Items**: search every bag, bank and mailbox at once. Pick Bags, Bank or Mail to see one
  place, tick **Group by item** for one row per item with totals across characters, and see
  how many days each piece of mail has left (red under 3).
- **Market** (needs Auctionator): **Crafting profit** lists everything your characters can
  make that sells at the auction house, with what one craft sells for, what its reagents
  cost (vendor price where a vendor sells them) and the profit, with each maker's
  skill-up colour, plus recipes your characters could learn now and how to learn them
  (from SkillUp Forever and AtlasLoot's recipe data). How to learn says "trainer" when a
  profession trainer teaches it (seen by the companion addon or SkillUp Forever), or
  which recipe item to get, with who sells it, which quest gives it or what drops it and
  where, from Questie. The names in **Made by** are in each maker's skill-up colour; hover
  them when there are too many to fit. **Selling** lists what your characters hold that
  has an auction price, most valuable first, with what a vendor pays for it. Click any row
  for its details panel: prices, vendors and, for crafts, the recipe and your skill. **Below
  sell-to-vendor price** lists items whose cheapest listing at the last scan was less than
  a vendor pays for them (buy and sell to a vendor); those rows are green in every Market
  view. **Below buy-from-vendor price** lists items a vendor sells that are cheaper at the
  auction house, so if you need one you know to buy it there. What a
  vendor pays is known once the item's tooltip has been downloaded. **Above vendor price** is
  the reverse: items a vendor sells that usually sell at the auction house for well over
  the vendor's price, with the profit each and which vendor sells them where. Set the
  smallest markup and profit worth the trip in **View > Settings**. **Selling?** guesses from
  the last week of scans whether the listings actually sell, and a tick box hides white items. Click a row for its price history and a
  **Look it up on wow-forever.gg** link. Prices are each item's usual price over the last
  week of scans, so one odd scan doesn't throw them. **Find** matches every word you type
  against the item, recipe, profession, how to learn it and who makes it ("tailoring
  vendor"). Hover the Item, Profession or How to learn column for a tooltip: the item,
  the recipe with each character's skill, or how to get the recipe (turn them off in
  Settings).

Click an upgrade, a place, a quest or an item and its details open in a panel on the
right of the window. Follow
the links in it, use **‹** to go back, and **✕** or Escape to close it. Right-click a row
in any table for what you can do with it (and to copy it).

Press **? Help** beside Refresh, or F1, for help with the page you're on. It says what the page
is for and lists a few things to do there. Press one and it opens, or a gold outline shows you
the control to use. The help changes as you move between tabs and pages. **More about this tab**
has the full description. Press F1 again or Escape to close it.

Choose a character with the picker at the top of the window, beside the program's name. Every tab
follows it, and **Alt+Page Up** and **Alt+Page Down** step through the list. Clicking a character in a table
chooses them too. Dungeons, Raids and Reputation & skills have **Compare everyone shown** to see all of them
together. The **Characters** menu decides who is listed. The program remembers who you picked when it closes;
double-click a character on the Characters
tab to jump to their equipment.

Dungeon maps and the bag pictures work from the keyboard. Press Tab until a blue ring shows, then use the arrow keys
to go from boss to boss or item to item, and Enter to open one. Shift+F10 or the menu key opens an item's menu.

The window opens where you left it, at the same size, on the same tab and with the dividers inside each tab where you left them (saved in
`altstatus-settings.json`). If that spot is no longer on a screen, it opens centred instead.

F5 re-reads everything, so you can leave the window open while you play. When the game saves
new data (at logout or /reload) the window refreshes by itself a few seconds later; untick
**Data > Refresh when the game saves new data** and the Refresh button lights up instead.

**View** sets the text size (Ctrl+plus, Ctrl+minus, Ctrl+0 for normal), and it's remembered.
**View > Settings...** (Ctrl+,) has every setting in one window, including the Market tab's
hover tooltips and the ones that say what each button does.

### From a command prompt

The download also has **altstatus-cmdline.exe**, the same program for a command prompt (cmd or
PowerShell) or a script. With no options it opens the window too; any table option prints
the table instead:

```powershell
.\altstatus-cmdline.exe                          # the window
.\altstatus-cmdline.exe --table                  # every character, highest level first
.\altstatus-cmdline.exe --sort rest              # most rested first (also gold, xp, played, full, ...)
.\altstatus-cmdline.exe --sort full --min-level 10
.\altstatus-cmdline.exe --class mage --class rogue
.\altstatus-cmdline.exe --name "thor*"
.\altstatus-cmdline.exe --csv > alts.csv         # for a spreadsheet (--json too)
.\altstatus-cmdline.exe price linen              # Auctionator's prices for matching items
.\altstatus-cmdline.exe price --top 25           # the 25 dearest items scanned
.\altstatus-cmdline.exe price --holdings         # what everything you hold is worth
.\altstatus-cmdline.exe --help                   # every option (and: price --help)
```

Running from source, `.\Get-AltStatus.ps1` takes the same options in PowerShell style
(`-Table`, `-Sort rest`, `-MinLevel 10`, `-Class Mage, Rogue`, `-Csv`; `Get-Help
.\Get-AltStatus.ps1 -Full` lists them) and `.\Get-AHPrice.ps1 -Args '--top','25'` does the
prices.

## World map

Select **World map** on Zones or **View > World map**. Choose a continent,
then click a zone or its label to open its Zone map. Use Back (Alt+Left)
or the links beside the title to go up. Purple diamonds open Dungeons, gold
diamonds open Raids. A numbered marker highlights a choice of entrances in
the list below the map.

The browser starts with the Zones character. Choose **Everyone shown** for
static levels. Each zone's label shows its busiest quest levels (at most ten
levels wide); hover over it, or read the list, for the full estimate (the middle
80% of its quest levels, filtered by faction where possible).
Cities show **City**, and zones with under ten quests show **Sparse**. These are
estimates, not entry requirements. Zephras Isle opens from the link under the
continents.

Hover over a zone or read the list below the map for eligible quests and XP.
The same level limit and completion records apply as on Zones. Green covers
your level, amber means there is still XP outside the band, red means the band
starts above the limit with no eligible XP, and grey means no other XP is
available within the limit. A zone may offer more quests later.

Clean uses bundled outlines and coastline. Terrain uses OpenMap tiles where
they cover the land. Game reads continent art from your local installation
and shares the existing map cache. Missing artwork falls back to Clean.

## In-game maps

New installations use **Game** for outdoor maps, entrances, dungeons and raids.
Existing choices stay in effect. Change **Outdoor maps** and **Dungeon maps**
independently in **View > Settings**. The Map selector on an instance overrides
the general preference, even when you select the picture shown while Game loads.

Outdoor maps show the whole zone. Areas the character hasn't explored are greyed out, once the
companion addon has recorded that character. Turn it off with **Layers > Unexplored areas**. A walk beyond the zone adds room around
the start, bends and entrance. Each zone's own map fills that zone up to its border,
so a place looks the same from either side. A capital's map appears when the journey
starts or ends there. Clean fills gaps and takes over if the destination cannot be read.
A thin line marks where zones meet. Turn it off with **Layers > Zone borders**.
**Enlarge map** opens a map over the whole window. This **Large map** has **Fit to route** and **Fit to zone** when there is a walk to show.

Drag the cyan walk onto another road or path to go that way instead, on the zone map or in
**Large map**. The rest of the walk is worked out again from the known paths, with its new
distance and time. Drag a waypoint to move it, or click one and press **Remove waypoint**.
**Add waypoint** places one where you click next. **Prefer roads** keeps to the roads unless
a shortcut is much shorter. **Undo** goes back a step and **Reset journey** to the suggested
walk. Changes last until you close the program. Flights, boats and earlier walks stay as
planned, and a walk drawn as a straight line is a guess that can't be dragged.

**Hazards** marks ground to stay away from, and **Save journey** keeps a walk. **Saved journeys**
also has **Recorded walks…**. In game, type `/fas walk start`, walk, then `/fas walk stop`
(`pause`, `resume` and `discard` work too) and `/reload`. The window shows the walk beside the
way the directions would take. Trim it, then save it as a journey that keeps to your walk.
Parts that follow no known path can be kept as new paths, which all directions then use.
**Share…** and **Import…** swap journeys, paths and hazards with other players as a `.maproutes.json` file. The
window shows exactly what a file will hold, without your account, character or realm names. An
import shows each item on a map and changes nothing until you press **Import**. Journeys you
let others share on are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
credited to the name you type.

With **Game maps first**, the next choices are Dungeon Journal, Atlas and your
picture, in that order. While the local files are checked, the next available map
opens. Game appears once every floor is ready. A short message explains a fallback.

On a matching Game floor the app reads the Journal's entrance, boss and transition
positions and estimates a path from the Game picture. This is a guide. Dashed
lines join stops where the app could not trace a path. Switch to Dungeon Journal
for authored steps. When there is no reliable match or fewer than two stops, use
**New route** to draw. On an empty personal picture, tick **Draw my own route**
to start **My route** directly. Each source keeps its own routes. Switching
pictures never copies points from one to another.

This runs offline. The app reads the local game archives and caches pictures
beside the program in `cache/gamemaps`, separately for each build and language.
In **View > Settings > Outdoor maps**, **Clear old versions** keeps only the current
build and language, while **Clear all** asks first and rebuilds pictures on next view.
Saved routes live in the notes file.

## Good to know

- Rested XP is a snapshot from logout. The "est." column projects it forward at vanilla
  rates.
- The upgrade finder's stat weights are rough vanilla rules of thumb for levelling, in
  `ROLE_WEIGHTS` in `gearplan.py`. Change them to taste with **Weights...** on the
  Equipment tab: your changes are saved in `stat-weights.json` beside the scripts, and
  **Back to defaults** undoes them. Mages pick Frost, Fire or
  Arcane, with weights taken from the WoW Forever guides, so their own school's damage
  ("+Frost damage" for Frost) counts as fully as spell damage. Dungeon drops are chance-based,
  and quest chains aren't checked, only whether the quest itself is done.
- Keys: F5 re-reads the saved files, Ctrl+1 to Ctrl+9 switch tabs, Ctrl+K searches everything, Ctrl+F searches items,
  Ctrl+plus and Ctrl+minus change the text size,
  Ctrl+C copies the selected rows, Escape closes the details panel and Alt+Left goes back
  in it.
- If the shortcut's window doesn't open, the reason is shown in a message box and saved in
  `altstatus-error.log`. Smaller problems the window works around (an icon that won't
  open, a site that's offline) are written there too; **Help > Open the error log** shows it.
- **Help > Check for updates** compares your version with the latest release on GitHub
  (also checked each time it starts, unless turned off in View > Settings) and
  shows the update line under the toolbar, and **Help > Open the download page** goes
  there. **Skip this version** only quietens the startup check. **Help > Report a problem...** opens a
  new GitHub issue with the version filled in. **Help > Diagnostic report…** lists versions,
  addons, download switches and the newest errors to copy or save. Folders and your account,
  character and realm names are taken out of both.
- The files these tools create (`sv-path.txt`, `altstatus-settings.json`, `gear-roles.json`, `wowhead-cache.json`,
  `foreverbuilds-db.json.gz`, `wowhead-spells-cache.json`, `icons\`, `ForeverAltStatus.ico`, `altstatus-error.log`, `stat-weights.json`,
  `dungeon-notes.json`, `profession-plan.json`, `flight-times.json`, `flight-log.json`, `dungeon-maps\`) are personal or caches, and `.gitignore` keeps
  them out of git.

## Running from source

For anyone who wants to change the code, or would rather run the Python scripts than the
.exe. The .exe download above is the same program, so you don't need any of this to use
it.

### 1. Python and PowerShell

| Need | Why | Notes |
|---|---|---|
| **Windows PowerShell 5.1** or PowerShell 7 | runs `Get-AltStatus.ps1` | Built into Windows 10 and 11. |
| **Python 3.12** | the scripts themselves | Install from [python.org](https://www.python.org/downloads/windows/). Leave **tcl/tk and IDLE** ticked (it's on by default), because the window needs `tkinter`. The Microsoft Store "python" shortcut doesn't count; the script skips it. |
| **Pillow** (optional) | item icons on the Equipment and Bags & Mail tabs | `py -m pip install pillow`. Without it you get lettered boxes instead of icons; everything else works. |

Nothing else needs installing: the scripts use only Python's standard library, apart from
Pillow.

### 2. Setting up

1. Install Python and the addons above, and log each character in and out once.
2. Download this repository (**Code > Download ZIP** on GitHub, or `git clone`) and unzip
   it anywhere.
3. Open PowerShell in that folder and run `.\Get-AltStatus.ps1`.
4. Optional: run `.\Install-Shortcut.ps1` once for a **Forever Alt Status (Source)** shortcut in
   the Start menu and on the desktop. It opens the window straight away, with its own
   icon and no PowerShell window behind it. (`-NoDesktop` for the Start menu only,
   `-Remove` to take them away. Run it again if you move the folder.)
   If you used the older source helper, run it with `-Remove` from that checkout,
   then run it again without switches. Re-pin **Forever Alt Status (Source)** if
   needed. The source shortcut has its own taskbar group and a local copy of the
   crest. Its source folder must still be available to launch the program.

If PowerShell says running scripts is disabled, run this once (it only affects your own
account):

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

If the files came from a downloaded ZIP, Windows may also block them. Unblock them with:

```powershell
Get-ChildItem -Recurse | Unblock-File
```

From PowerShell in the repository folder, `Get-AltStatus.ps1` does what `altstatus-cmdline.exe`
does in the download (see [From a command prompt](#from-a-command-prompt)):

```powershell
.\Get-AltStatus.ps1               # the window
.\Get-AltStatus.ps1 -Table        # the table in the console (or -Sort, -Csv, ...)
.\Get-AHPrice.ps1 -Args 'linen'   # auction prices
```

The repository doesn't include the .exe files: like most projects, it keeps only the
source, and each [release](https://github.com/aaronduncan73/forever-altstatus/releases)
builds them.

- Tests: `py -m unittest discover tests` checks the file readers against small made-up
  saved files in `tests\sample-sv`.
- The Windows download is built by `.github\workflows\release.yml` with PyInstaller
  (`.github\ForeverAltStatus.spec`: both .exe files share one `_internal` folder) each
  time a version tag (such as `v1.7.0`) is pushed. The same workflow builds the Mac app and
  puts it in a disk image; it runs on Apple silicon and Intel.

## Files

| File | What it is |
|---|---|
| `Get-AltStatus.ps1` | The entry point from PowerShell. Finds Python and runs `altstatus.py`. |
| `Forever Alt Status.pyw` | Opens the window with no console (what the shortcut runs). |
| `Install-Shortcut.ps1` | Makes the Start menu and desktop shortcuts. |
| `altstatus.py` | The command line (`altstatus-cmdline.exe` in the download): the window, the console table, `price`, and the SavedVariables search. |
| `altgui.py` | Starts the window. `mainwindow.py` puts it together, and each `tab_*.py` is one tab. |
| `gamefolder.py`, `accountchoice.py`, `ownfiles.py` | Finding the game's saved files, choosing an account, and where the program keeps its own settings. |
| `charread.py`, `addonsource.py` | Characters from Altoholic's files, and the tables and files of other addons. |
| `alerts.py`, `companionnotice.py`, `weblinks.py`, `itemstats.py` | Alerts for a character, the companion addon's notice, addresses of websites, and the stats in an item's tooltip. |
| `altdata.py` | Reads every addon's saved file for the window (no tkinter, so it can be tested). |
| `errlog.py` | Writes the problems the window works around to `altstatus-error.log`. |
| `tests\` | Tests, with made-up sample saved files. |
| `.github\workflows\release.yml` | Builds the Windows .exe and the Mac app for each release. |
| `folders.py`, `macos.py` | Where the program and your files are, and what the window does differently on a Mac. `README-mac.md` is the Mac download's Read Me. |
| `README-windows.md`, `.github\readme_pdf.py` | The Read Me for the .exe download, and the script that turns it into `Read Me.pdf`. |
| `theme.py` | The window's look: a dark, WoW-style palette with the game's gold, quality and class colours, fonts and widget styles. Restyle the app here. |
| `appcore.py`, `characterchoice.py`, `saving.py`, `windowlayout.py` | What the tabs share: the loaded data, the character every tab is on, saving, and the window's frame and text size. |
| `panelpages.py`, `background.py`, `gearsearch.py` | How a side panel page is refreshed, how slow work is done without holding up the window, and what the two gear searches share. |
| `dungeonindex.py`, `dungeonnotes.py`, `dungeonloot.py`, `dungeonstrategy.py`, `dungeonroutes.py`, `dungeonhelp.py` | The parts of the Dungeons and Raids tabs: the list, notes, loot and upgrades, strategy, routes and help. |
| `widgets.py` | Pieces every tab shares: the sortable striped table and the game-style tooltip. |
| `gearplan.py` | The upgrade finder, and the Zones tab's quest data and What next? route. |
| `wowhead.py` | Icon and tooltip cache. |
| `armory.py` | Character pictures from Blizzard's armory. |
| `ahprice.py`, `Get-AHPrice.ps1` | Auctionator prices. |
| `luasv.py` | Reads the addons' saved `.lua` files. |
| `journal.py` | Reads the Dungeon Journal addon (bosses, loot, quests, maps, routes). |
| `instanceref.py` | The Raids tab's list of raids and the short, sourced encounter guides. |
| `outdoor.py` | Entrance and outdoor maps: zone bounds, entrance pins and terrain tiles. |
| `data/` | Bundled map data from OpenMap (MIT): flight points, boats and places (`openmap`), terrain tiles (`terrain`) the coastline (`landmask`) and which zone owns each spot (`zoneborders`); the Atlas Team's dungeon maps (`atlasmaps`, GPL); and quests, reputation rewards and class trainers from VoidQuest (`voidquest`, GPL); and herb and ore spots from VoidGather (`voidgather`, MIT). `tools/` rebuilds them. |
| `travel.py` | Directions to an entrance (flights, boats, the walk in over the Dungeon Journal's walking network) and the labelled outdoor map. |
| `zoneborders.py` | Which zone each spot belongs to, for map joins and border lines. |
| `exploration.py` | Which named areas a character has explored, and the shade over the rest. |
| `zoneart.py` | Where each outdoor map style gets its picture, and the layers drawn on it. |
| `forever_altstatus/`, `forever_ui/` | The rules behind the tabs (no window code), and window pieces the tabs share. See [MAINTAINABILITY.md](MAINTAINABILITY.md). |
| `dungeonshare.py` | Strategy export and import, and named routes. |
| `strategies.py`, `strategyui.py`, `notemarkup.py` | Named note sets, boss cards, Run notes and Map & bosses views for dungeons and raids. |
| `defaultstrategies.py` | The Default strategy for every dungeon and raid, in our own words with credits. |
| `routeorder.py` | The boss order behind each Default route. |
| `gamecasc.py`, `mapdb.py`, `gamemaps.py` | Game maps: read the local game archives and map tables, and build the cached pictures. |
| `worldmap.py` | The World map. |
| `legacy.py`, `legacyui.py`, `legacydata.py` | Account Legacy, suggestions, display and offline catalogue reader. |
| `tools/make_legacy.py`, `data/legacy/` | Generates the reward catalogue and companion ID lists. See NOTICE.txt for the pinned source. |
| `recordedwalks.py`, `bundledjourneys.py`, `tools/make_journeys.py` | Walks recorded in game, the walked journeys that come with the program, and the review that lets them in. |
| `helppanel.py`, `helptopics.py` | Help for the page on show: the panel, and the words and tasks for each page. |
| `flightlog.py` | Your own flights from the companion addon, kept in a private file, and what they add up to. |
| `flighttimes.py`, `flightsui.py`, `tools/update_flights.py` | Flight times from your own flights or an installed InFlight, compared, chosen and kept in a private file. |
| `zonestory.py` | Story and camps: why a zone fits, its quest chains and its monsters' levels, from the quest data. |
| `questiedb.py` | Reads quests, NPCs and items from an installed QuestieDB, or picks the bundled data. |
| `questdata.py` | The bundled quest data (VoidQuest) in QuestieDB's rows. |
| `voidquest.py` | Reputation unlocks and Spells to train, from the bundled VoidQuest data. |
| `companion.py` | Installs and updates the companion addon. |
| `identity.py`, `inventory.py`, `search.py`, `profplan.py`, `profroutes.py`, `carryover.py` | Character keys, bags and bank, search, the profession planner and its routes, and Bring settings from another copy. |
| `tabpark.py` | Keeps dragging the window smooth on Windows. |
| `addon\ForeverAltStatus\` | The companion addon. |

## Licence

MIT: use, change and share it freely. See [LICENSE](LICENSE).

The map data in `data/` comes from [OpenMap](https://github.com/openmap-world/openmap)
(© 2026 OpenMap contributors, MIT; see `data/openmap/LICENSE.txt`). Its authors note that
the terrain art is Blizzard's.

The dungeon maps in `data/atlasmaps` are by the Atlas Team, from
[Atlas Kalimdor & Eastern Kingdoms](https://github.com/arithmandar/Atlas-Kalimdor-and-Eastern-Kingdoms)
as shipped in [VoidMap](https://github.com/bughatti/voidmap) (GPL-2.0-or-later, passed on
under the GPL v3; see `data/atlasmaps/LICENSE.txt` and `README.md` there).

The quests, reputation rewards and class trainer data in `data/voidquest` come from VoidQuest's
VoidDB (GPL-3.0; see `data/voidquest/LICENSE` and `NOTICE.txt` for its own sources and
credits).

The catalogue in `data/legacy` and `addon/ForeverAltStatus/LegacyIDs.lua` are derived
from [Legacy Forever](https://github.com/cjber/legacy-forever) by cjber and contributors
(GPL-3.0-or-later). The client tables come from Blizzard Entertainment via
[wago.tools](https://wago.tools/). See `data/legacy/LICENSE` and `NOTICE.txt`.

Zone stories, chapters and the reasons a zone fits are an idea from
[Adventure Guide Forever](https://github.com/cjber/adventure-guide-forever) by cjber
(GPL-3.0-or-later). They are worked out here from the quest data, with none of its code or data.

The base gathering locations and skill requirements in `data/voidgather` come from
[VoidGather](https://github.com/bughatti/voidgather) by Vede (MIT; see
`data/voidgather/LICENSE` and `NOTICE.txt`).
Players can [export their own gathers](docs/voidgather-export.md) without sharing account files.
[Maintainer instructions](docs/voidgather-maintainer.md) cover review, approval and offline regeneration.

The community quest notes in `data/questnotes` are shared under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): reuse them freely, with credit
(see `data/questnotes/LICENSE`). Send your own with Data > Share my notes. Put an alias in
Public credit on a note to be credited, or leave it empty to stay anonymous.

These are separate data files. The program itself stays MIT.

## Travel data

[Shortest Path Forever v1.59.4](https://github.com/cjber/shortest-path-forever/tree/8748362)
by cjber supplies optional travel data. See [data/shortestpath/NOTICE.txt](data/shortestpath/NOTICE.txt)
for sources, the GPL licence and regeneration inputs. A newer installed release
overrides the snapshot's compatible tables. NPC locations remain pinned to classic-db.
The walking network is unchanged.
