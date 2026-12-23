# Running from source

[Back to the Read Me](../README.md)

For anyone who wants to change the code, or would rather run the Python scripts than the
.exe. The [.exe download](../README.md#download-windows-nothing-else-to-install) is the same program, so you don't need any of this to use
it.

## 1. Python and PowerShell

| Need | Why | Notes |
|---|---|---|
| **Windows PowerShell 5.1** or PowerShell 7 | runs `Get-AltStatus.ps1` | Built into Windows 10 and 11. |
| **Python 3.12** | the scripts themselves | Install from [python.org](https://www.python.org/downloads/windows/). Leave **tcl/tk and IDLE** ticked (it's on by default), because the window needs `tkinter`. The Microsoft Store "python" shortcut doesn't count; the script skips it. |
| **Pillow** (optional) | item icons on the Equipment and Bags & Mail tabs | `py -m pip install pillow`. Without it you get lettered boxes instead of icons; everything else works. |

Nothing else needs installing: the scripts use only Python's standard library, apart from
Pillow.

## 2. Setting up

1. Install Python and the [addons](addons.md), and log each character in and out once.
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
does in the download (see [From a command prompt](command-line.md)):

```powershell
.\Get-AltStatus.ps1               # the window
.\Get-AltStatus.ps1 -Table        # the table in the console (or -Sort, -Csv, ...)
.\Get-AHPrice.ps1 -Args 'linen'   # auction prices
```

The repository doesn't include the .exe files: like most projects, it keeps only the
source, and each [release](https://github.com/aaronduncan73/forever-altstatus/releases)
builds them.

- Tests: `py -m unittest discover tests` checks the file readers against small made-up
  saved files in `tests\sample-sv`. `py tools\run_tests.py --part 1/3` runs one part of them, which is how
  the release build shares them between machines.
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
| `.github\workflows\release.yml` | Builds the Windows .exe and the Mac app for each release, once every test has passed on both. |
| `.github\workflows\mac-silicon.yml` | Tries the finished Mac app on Apple silicon, when GitHub has a machine free. |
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
| `forever_altstatus/`, `forever_ui/` | The rules behind the tabs (no window code), and window pieces the tabs share. See [MAINTAINABILITY.md](../MAINTAINABILITY.md). |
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
| `askabout.py`, `whatsthis.py`, `tabnotes.py` | What's this?: the question pointer and the words for each control, column and symbol. The line about each tab. |
| `dungeonadvice.py` | Dungeon or questing: the Advice column, its reasons and the comparison in What next? |
| `forever_altstatus/professions/preferred.py`, `forever_ui/preferred_crafts.py` | The crafts you would rather level a profession with. |
| `tools/make_citystreets.py`, `tools/citystreets.md` | Builds city street maps from recorded walks. |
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
