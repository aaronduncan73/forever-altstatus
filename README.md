# Forever Alt Status

See every WoW Forever character on your account (levels, rested XP, gold, gear,
professions, reputations, bags, bank and mail) without logging in. One to-do list covers
them all, and says who to log in on next. It also plans where to quest next, timed from
your own play, finds gear upgrades from quests, dungeons, crafting and the auction house,
and shows what your characters can craft or sell at a profit.

Everything is read from the files your addons write when a character logs out, so the
game doesn't have to be running. Log each character in and out once after installing
the addons below, and they'll show up.

![Characters tab: every character's level, rested XP, gold and where they're parked, with one to-do list for them all](docs/characters.png)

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
| **A character's summary: alerts, professions and mail** | **Errands: one trip for all a character has to do** |
| ![Character summary with alerts and mail](docs/quest-log.png) | ![Errands page with the stops of one trip](docs/errands.png) |

Click a picture to see it full size. (The characters in these pictures are made up.) What changed in each version is in
[CHANGELOG.md](CHANGELOG.md).

## Download (Windows, nothing else to install)

**[Download the installer](https://github.com/aaronduncan73/forever-altstatus/releases/latest/download/ForeverAltStatus-Setup.exe)**
(`ForeverAltStatus-Setup.exe`, from the
[releases page](https://github.com/aaronduncan73/forever-altstatus/releases/latest)).
You don't need Python, administrator rights or anything else. Prefer no installer?
`ForeverAltStatus-portable.zip` on the same page is the same program to unzip and run.

1. Run the installer. It installs just for you (in `AppData\Local\Programs\Forever Alt Status`),
   with a Start menu entry and a desktop shortcut unless you untick them. If Windows SmartScreen warns
   about an unrecognised app, choose **More info > Run anyway**.
2. Open **Forever Alt Status**. The first time, it shows three steps and ticks them off by itself: it finds the game (or
   asks for its folder), offers the download page of the [Altoholic](#addons-you-need-in-game) addon, and waits until you
   have logged a character in and out.
3. Click **Install addon** when a line at the top offers the program's own companion addon (see
   [below](#installing-the-forever-alt-status-addon)). **Help > Setup check** says what else would help, and for what.

Moving from an unzipped copy? **Data > Bring settings from another copy...** copies your
settings, notes, routes, map pictures and caches across.

**Updates:** it checks for a new version when it starts (turn that off in
**View > Settings**), or use **Help > Check for updates**. When one is out, a line under the
toolbar offers **Update now**, **Not now** or **Skip this version**, with a **What's new**
link. In an installed copy, **Update now** downloads the new installer, closes the program,
updates it and opens it again; your settings and notes stay. The Mac app does the same when it
is in **Applications**, and puts the old one back if the new one doesn't open. The portable copy
opens the download page instead: unzip the new one over the old folder.

(On the releases page, ignore the "Source code" zips: they're the developer files
described under [Running from source](docs/source.md).)

## Download (Mac)

From the [latest release](https://github.com/aaronduncan73/forever-altstatus/releases/latest), take
**ForeverAltStatus-Mac.dmg**, for Apple silicon and Intel. Open it and drag the app to **Applications**. The app isn't
registered with Apple, so the first start may need **System Settings > Privacy & Security > Open Anyway**. The steps are
in [README-mac.md](README-mac.md).

## Addons you need in game

The program reads what your addons save when a character logs out. Only **Altoholic** is required. The rest each add
something, and everything else works without them. **Help > Setup check** says which ones are missing and what each is for.

| Addon | Required? | What it adds |
|---|---|---|
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) (includes **DataStore**) | **Required** | Levels, XP, gold, gear, professions, reputations, bags, bank, mail and the quest log. |
| **Forever Alt Status** | Recommended | The companion addon, which comes with the program: completed quests and quest progress, recipes, weapon skills, talents, what vendors and trainers charge, known flight points and Legacy progress. |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | For upgrades | What drops in dungeons and raids. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) | For the Dungeons tab | Bosses, loot, quests and maps, and the walking paths to entrances. |
| [**Auctionator**](https://www.curseforge.com/wow/addons/auctionator) | For the Market tab | Auction house prices. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) | Optional | How long your quests really took, and more detail about quests. |

[More about the addons](docs/addons.md) has the full list and what each one is used for.

### Installing the Forever Alt Status addon

When the companion is missing or out of date, the bar above the tabs offers **Install addon** or **Update addon**. Click
it, then type `/reload` in game or log in. In game, log each character in once, open each of their profession windows once,
and open a flight master's map once on each continent. [By hand, and what it records](docs/addons.md#installing-the-forever-alt-status-addon).

## Using it

Open **Forever Alt Status** and choose a character with the picker at the top. Every tab follows it.

| Tab | What it's for |
|---|---|
| [Characters](docs/tabs.md#characters) | Everyone's level, rested XP and gold, and one **to-do list** for them all: quests to hand in, training, mail running out, things to send each other, and who to log in on next. |
| [Equipment](docs/tabs.md#equipment) | What a character wears, and the upgrades worth going for. |
| [Zones](docs/tabs.md#zones) | Where to quest next. **What next?** plans a route of quest stops. |
| [Dungeons and Raids](docs/dungeons.md) | Bosses, loot, quests, maps with routes, a strategy for each boss that you can make your own, what to bring, and whether a run beats questing. |
| [Professions](docs/tabs.md#professions) | Ranks and recipes, and a levelling plan that can favour the crafts you want. |
| [Reputation & skills](docs/tabs.md#reputation--skills) | Standings, what each unlocks, and weapon skills. |
| [Bags & Mail](docs/tabs.md#bags--mail) and [Items](docs/tabs.md#items) | What everyone holds, which mail runs out soon, and what to sell, bank or send when bags fill up (**Make room**). |
| [Market](docs/tabs.md#market) | What to craft, sell or buy, from your auction house scans. |
| [Legacy](docs/tabs.md#legacy) | Account challenges and the quickest points next. |

- **Help:** press **F1** or **? Help** for the page you're on. **What's this?** (Shift+F1) explains any button, column or
  symbol you click.
- **Search:** Ctrl+K finds items, quests, people, zones, characters, dungeons, features and help as you type.
- **Up to date:** the window refreshes by itself when the game saves new data (at logout or `/reload`). F5 reads it again.
- **Keyboard:** Tab and the arrow keys reach every list, Enter opens a row, and F6 goes into the details panel.
- **Settings:** **View > Settings...** (Ctrl+,) has them all in one window. Ctrl+plus and Ctrl+minus change the text size.

More: [every tab](docs/tabs.md), [dungeons and raids](docs/dungeons.md), [maps and journeys](docs/maps.md) and
[from a command prompt](docs/command-line.md).

## Internet (optional)

The program downloads item names, icons, item stats and character pictures when it needs them. **Data > Work offline** stops
every download, and it still works without them. [Which sites, when, and how to turn each one
off](docs/internet-and-files.md#internet).

## If something is wrong

- **It can't find your characters:** choose the folder with **Data > Choose WoW folder...**, and see what was found in
  **Help > Setup check**. [Where it looks](docs/internet-and-files.md#where-it-looks-for-your-saved-data).
- **A tab is empty:** it says which addon fills it, and has a button to get it. Log the character in and out once afterwards.
- **Two buttons on the Windows taskbar, or a blank one:** unpin the old one, open the program from the Start menu, and pin
  that.
- **Something doesn't work:** **Help > Open the error log** shows what happened, and **Help > Report a problem...** makes a
  report without your names to send with it, and opens the form.

## Removing it

- **Windows:** uninstall **Forever Alt Status** under **Settings > Apps > Installed apps**. Your settings and notes stay in
  `%LOCALAPPDATA%\Programs\Forever Alt Status` until you delete that folder. The portable copy is only its own folder.
- **Mac:** move the app to the Trash. Your settings and notes stay in `~/Library/Application Support/Forever Alt Status`.
- **Its addon:** delete the folder `_forever_\Interface\AddOns\ForeverAltStatus` in your World of Warcraft folder. What it
  recorded is in `ForeverAltStatus.lua`, in your account's `SavedVariables` folder.

## Running from source

It needs **Python 3.12**. [How to set it up](docs/source.md). To change the code, start with
[Working on Forever Alt Status](CONTRIBUTING.md).

## Licence

MIT: use, change and share it freely. See [LICENSE](LICENSE). The bundled map, quest, dungeon and travel data comes from
other projects under their own licences, some of them the GPL. [Licences and credits](docs/credits.md) names each one.
