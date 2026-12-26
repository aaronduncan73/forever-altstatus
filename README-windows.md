# Forever Alt Status for Windows

See every WoW Forever character on your account (levels, rested XP, gold, gear,
professions, reputations, bags, bank and mail) without logging in. It also plans where to
quest next, timed from your own play, finds gear upgrades from quests and dungeons, and
shows what your characters can craft or sell at a profit.

This is the ready-made program: there's no Python or PowerShell to install.

## Getting started

1. With **ForeverAltStatus-Setup.exe**, run it: it installs just for you (no administrator
   rights) and adds a Start menu entry. With the portable zip, unzip it anywhere you like, for
   example `Documents\Forever Alt Status`, and keep the files together (the `_internal`
   folder is part of the program).
   Either way the program saves its settings and caches beside itself.
2. Install the addons below in WoW Forever, then log each character in and out once.
   The program reads what those addons save at logout, so the game doesn't need to be
   running.
3. Open **Forever Alt Status**.

Windows may warn that it "protected your PC", because the program isn't signed.
Click **More info**, then **Run anyway**. You only need to do this once.

Moving from an unzipped copy to the installer? **Data > Bring settings from another
copy...** copies your settings, notes, routes, map pictures and caches across.

**Updates:** the program checks for a new version when it starts (turn it off
in **View > Settings**). When one is out, a line under the toolbar offers **Update now**,
**Not now** or **Skip this version**. In an installed copy, **Update now** updates it and
opens it again; your settings stay. The portable copy opens the download page: unzip the
new one over the old folder.

**Blank or duplicate taskbar button after updating?** Close both copies,
unpin the old button, then open the installed **Forever Alt Status** from its
Start menu folder and pin it again once. If two entries have the same name,
use **Open file location** and check the shortcut targets **Forever Alt Status.exe**.
A shortcut to Python opens the separate source copy.

## Addons

Only Altoholic is required. Each of the others adds detail to part of the window, and the
rest still works without it.

| Addon | Required? | What it adds |
|---|---|---|
| **Altoholic** (includes **DataStore**) | **Required** | Levels, XP, rested, gold, time played, gear, professions and recipes, reputations, bags, bank, mail and quests. |
| **Forever Alt Status** | Recommended | Completed quests from the game, weapon skills, talents, recipes with their reagents, what vendors charge, what profession trainers teach, quests ready to hand in, and the flight points each character knows. It's in the `addon` folder here. |
| **Questie** | For upgrades and Zones | Fallback completion history and quest times, the quest rewards, levels and XP, and where quest givers and monsters are. |
| **AtlasLoot Classic** | For upgrades | Dungeon loot tables and drop chances. |
| **Dungeon Journal** | For the Dungeons and Raids tabs | Each dungeon's bosses, loot, quests and maps, entrance spots, and the walking paths used for directions to an entrance. |
| **OpenMap** | Optional | Its map data already comes with the program; an installed copy is read instead in case it's newer. |
| **SkillUp Forever** | Optional | When recipes can be learned (trainer or recipe item) on the Market tab. Its data already comes with the program. |
| **Skillet** | Optional | Which reagents vendors sell. |
| **AltsForever** | Optional | Another source of weapon skills, recipes and talents. |
| **Baganator** | Optional | Which bag items are soulbound. |
| **Auctionator** | Optional | Auction house prices: the Market tab (crafting profit, what to sell, items listed below what a vendor pays or charges, vendor items that sell for much more, price history), and worth on the Items and Bags & Mail tabs. |

**Help > Setup check** lists each character’s completed quest count and sources.
The companion and Questie histories are combined without counting a quest twice.
QuestieDB still supplies quest definitions. If a log scan is incomplete, What next
labels ready quests as “probably done” until the next clean scan.

The bar above the tabs offers **Install addon** or **Update addon** when needed.
Click to install the bundled copy. Your recorded data stays in place.
**Not now** hides the offer until you next start the program. You can also use
**Data > Install companion addon**. Type `/reload` in game or log in to use the
new version. Log each character in once, open each of their profession windows
once, and visit vendors as you normally would.
Type `/fas` to see what it has recorded. If you have the older VendorPrices
addon, you can remove it: its prices are still read.

## If it can't find your characters

The program looks for WoW Forever in the folder it's in, the WoW folder Battle.net
recorded, and the usual install folders on every drive. If it can't find it, it asks
you to choose your World of Warcraft folder (the one with `_forever_` inside it). It
remembers your choice.

To change it later, use **Data > Choose WoW folder...**. If you have more than one WoW
account, **Data > Account** switches between them. **Help > Setup check** shows which
addons were found and which characters have saved data.

## Internet use

All of this is optional. Offline, the window still opens; you just won't get icons,
pictures or stats for items it hasn't downloaded before.

- **foreverbuilds.io**: item stats for the upgrade finder, downloaded the first time you
  press **Find upgrades**.
- **worldofwarcraft.blizzard.com**: character pictures on the Equipment tab, from each
  character's armory page. The armory only lists characters from level 10. Untick
  **Data > Show character pictures from the armory** to turn this off.
- **wowhead.com**: item icons, names and tooltips, and spell names for Spells to train. Untick
  **Data > Download icons and names automatically** to fetch them only when you ask.

## Legacy

Install or update the companion addon (above), log in and then log out or use `/reload`.
Press F5 in the app. The Legacy tab lists account rewards and shows which
ones have the fewest criteria left. Tick **Show unlisted** to see alternate
versions. Click a destination and use Back to return. Without a scan the
catalogue still shows challenge IDs. The bundled catalogue comes from
Legacy Forever by cjber and contributors (see `data/legacy/NOTICE.txt`).

## Good to know

- **? Help** beside Refresh (or F1) explains the page you're on. **Help > What's this?**
  (Shift+F1) explains any button, column or symbol you click. If a tab is empty, it says
  which addon it needs.
- On the **Zones** tab, **Hours** and **XP/hr** show how long each zone's quests should
  take, from how long quests really took your own characters, and **What next?** plans
  the next couple of hours as a route of quest stops close together, picked for XP per
  hour.
- Keys: F5 re-reads the saved files, Ctrl+1 to Ctrl+9 switch tabs, Ctrl+K searches everything, Ctrl+F searches items,
  Ctrl+plus and Ctrl+minus change the text size, Ctrl+C copies the selected rows, and
  Escape closes the details panel.
- **View > Settings...** (Ctrl+,) has every setting in one window. On the Market tab, hover
  over an item, a profession or How to learn for a tooltip; Settings turns them off.
- **Help > Check for updates** tells you when a newer version is out and shows the update
  line under the toolbar. An installed copy updates itself with **Update now**; with the
  portable zip, unzip the new one over this folder. Your settings stay either way. What changed is in `CHANGELOG.md`.
- If something goes wrong, **Help > Open the error log** shows `altstatus-error.log`, and
  **Help > Report a problem...** opens a problem report on GitHub with your version filled
  in (you need a free GitHub account to send it).
- The stat weights the upgrade finder uses can be changed with **More > Stat weights...** on the
  Equipment tab.
- **altstatus-cmdline.exe** is the same program for a command prompt. On its own it opens the
  window; `altstatus-cmdline.exe --table` prints every character as a table (`--sort gold`,
  `--csv` and the rest: `altstatus-cmdline.exe --help` lists them), and
  `altstatus-cmdline.exe price linen` shows Auctionator's prices for matching items.

The source code, and the PowerShell and Python version, are at
[github.com/aaronduncan73/forever-altstatus](https://github.com/aaronduncan73/forever-altstatus)

Forever Alt Status is free to use, change and share under the MIT licence (see the `LICENSE` file).
The dungeon maps in `data\atlasmaps` are by the Atlas Team, under the GPL (see the
`LICENSE.txt` and `README.md` beside them).

## Travel and nearest services

Open a character and choose **Nearest services**, then **Map** for directions.
Estimates use the last quest position or an approximate logout location, known
flights, scheduled crossings with an average wait, and recorded movement spells.
A known teleport needs its reagent in that character's bags. Check cooldowns
in game. The local app cannot see live departures or changes since logout.

The optional Shortest Path Forever snapshot and its credits are in
`data/shortestpath`. Routes keep using the existing walking maps. Class and
profession trainers also appear under **Spells to train** and **Show plan**.
