# PyInstaller build of the Windows download: two programs sharing one folder.
#   Forever Alt Status.exe  the window, no console (double-click it)
#   altstatus-cmdline.exe   the same program for a command prompt: the console
#                           table, CSV/JSON and auction prices; no options opens
#                           the window, like the other one
# Built by .github/workflows/release.yml:  pyinstaller --noconfirm .github/ForeverAltStatus.spec
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
ICON = os.path.join(ROOT, "ForeverAltStatus.ico")
HIDDEN = ["buttontips", "forever_altstatus.quests.danger", "stopjourneys", "forever_altstatus.professions.trainers", "refreshview", "itemrefresh", "helppanel", "helptopics", "tablinks", "itemlinks", "itemsources", "questheadway", "forever_altstatus.quests.headway", "recordedwalks", "bundledjourneys", "forever_altstatus.journeys.recorded", "forever_altstatus.journeys.tracks", "forever_ui.recorded_walks", "flightlog", "exploration", "network", "networkui", "diagnostics", "disenchant", "bossreview", "inventoryfacts", "itemquests", "forever_altstatus.quests.leftovers",
          "atlasloot", "forever_ui", "forever_ui.jobs", "forever_ui.visits", "forever_ui.notetext",
          "forever_ui.boss_card", "forever_ui.route_edit", "forever_altstatus.journeys.edits", "forever_altstatus.journeys.hazards",
          "forever_altstatus.journeys.book", "forever_ui.hazard_edit", "forever_ui.saved_journeys", "maprules", "journeyshare", "forever_altstatus.journeys.exchange", "forever_ui.journey_share", "flighttimes", "zonestory", "forever_altstatus.quests.stories", "flightsui", "forever_altstatus.maps", "forever_altstatus.maps.request", "zoneart", "zoneborders", "citystreets",
          "recommended",
          "floorpath",
          "fastguide",
          "forever_altstatus.quests.levelling",
          "forever_altstatus.quests.paths",
          "forever_altstatus.equipment.scoring",
          "forever_altstatus.quests.groups",
          "forever_altstatus.quests.eligibility",
          "forever_altstatus.market.profit",
          "forever_altstatus.market",
          "forever_altstatus.market.auctionator",
          "forever_altstatus.market.scan",
          "forever_altstatus.market.prices",
          "forever_altstatus.professions",
          "forever_altstatus.professions.recipes",
          "forever_altstatus.professions.catalogue",
          "forever_altstatus.saved", "forever_altstatus.saved.reader",
          "forever_altstatus.saved.characters", "forever_altstatus.saved.roster",
          "briefui", "mainwindow", "detailspanel", "routepanel", "floorrender", "dungeonloot",
          "dungeonquests", "dungeonroutes", "dungeonindex", "gearcompare",
          "gearresults", "marketchart", "zonemaps", "questdetails", "questcard", "questjourney", "questmap", "questplanner", "queststops", "questiedb", "questdata", "forever_altstatus.quests.destination",
          "forever_altstatus.quests.itinerary",
          "worldview", "outdoorview",
          "trainerdetails",
          "appcore", "tab_market", "tab_reputation", "tab_bags", "tab_items",
          "tab_professions", "tab_characters", "tab_equipment", "details", "tab_zones",
          "tab_dungeons", "tab_legacy", "navigation", "helpui", "artworkui",
          "settingsui", "searchui",
          "commands", "snapshot", "raidquests", "hearth", "preparation", "routeui", "gearsets", "gathering", "levelling", "maplayers", "accounts", "altgui", "altdata", "gearplan", "wowhead", "armory", "ahprice", "altstatus",
          "voidquest", "travel", "outdoor", "carryover", "companion", "gamecasc", "mapdb", "gamemaps",
          "strategies", "strategyui", "worldmap", "defaultstrategies", "tabpark", "routeorder", "notemarkup",
          "legacy", "legacydata", "legacyui", "safefile", "gearprefs", "capabilities", "updater", "mapview", "shortestpath", "services", "skillup", "whatstraining", "questnotes", "questnotesui",
          "PIL._tkinter_finder"]   # Pillow pictures in tkinter (not found by itself)


def analyse(script):
    return Analysis([os.path.join(ROOT, script)], pathex=[ROOT], hiddenimports=HIDDEN)


window = analyse("Forever Alt Status.pyw")
console = analyse("altstatus.py")

window_exe = EXE(PYZ(window.pure), window.scripts, [], exclude_binaries=True,
                 name="Forever Alt Status", icon=ICON, console=False)
console_exe = EXE(PYZ(console.pure), console.scripts, [], exclude_binaries=True,
                  name="altstatus-cmdline", icon=ICON, console=True)

COLLECT(window_exe, window.binaries, window.datas,
        console_exe, console.binaries, console.datas,
        name="Forever Alt Status")
