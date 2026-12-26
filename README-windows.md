# Forever Alt Status for Windows

See every WoW Forever character on your account (levels, rested XP, gold, gear, professions, reputations, bags, bank and
mail) without logging in. It also plans where to quest next, finds better gear, and shows what your characters can craft
or sell at a profit.

## Getting started

1. Run **ForeverAltStatus-Setup.exe**. It installs just for you, so it doesn't ask for administrator rights. With the
   portable zip, unzip it anywhere you like and keep the files together.
2. Open **Forever Alt Status** and follow its three steps: find the game, install the **Altoholic** addon, and log one
   character in and out.
3. Click **Install addon** when a line at the top offers the program's own companion addon. Then log each character in
   and out once. While you're there, open each profession window, the bank, a mailbox, and a flight master's map on each
   continent.

The program only reads what your addons save when a character logs out, so the game doesn't have to be running, and
your characters are never touched.

Windows may say that it "protected your PC", because the program isn't signed. Click **More info**, then
**Run anyway**. You only need to do this once.

## Addons

Only Altoholic is required. **Help > Setup check** in the program says which ones are missing and what each is for.

| Addon | Needed? | What it adds |
|---|---|---|
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) | **Required** | Levels, XP, gold, time played, gear, professions, reputations, bags, bank, mail and the quest log. |
| **Forever Alt Status** | Recommended | The companion addon, which comes with the program: completed quests, weapon skills, talents, recipes, what vendors charge, trainers and flight points. |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | For upgrades | What drops in dungeons and raids. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) | For the Dungeons and Raids tabs | Bosses, loot, quests and maps, and the walking paths to entrances. |
| [**Auctionator**](https://www.curseforge.com/wow/addons/auctionator) | For the Market tab | Auction house prices. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) | Optional | How long your quests really took, and more about each quest. |

[A few more](https://github.com/aaronduncan73/forever-altstatus/blob/main/docs/addons.md) add small extras.

## If something is wrong

- **It can't find your characters:** click **Choose folder…** in the first window, or later
  **Data > Choose WoW folder...**, and pick your World of Warcraft folder, the one with `_forever_` in it.
- **A character is missing:** log it in and out once. **Data > Account** has your other WoW accounts.
- **A page is empty:** it says which addon fills it, and what to do in the game.
- **Anything else:** **Help > Report a problem...** opens a form with your version filled in, and a report to paste into it.
  You need a free GitHub account to send it.

## Good to know

- **F1** or **? Help** explains the page you are on. **Help > What's this?** (Shift+F1) explains any button, column or symbol
  that you click.
- **Ctrl+K** searches everything. **F5** reads the saved files again. **Ctrl+plus** and **Ctrl+minus** change the text
  size. **View > Settings...** has most settings in one window.
- **Updates:** a line at the top says when a new version is out. **Update now** installs it and opens the program again.
  With the portable copy, close the program and unzip the new one over the old folder. Your settings and notes stay.
- **Internet:** item names, icons, stats and character pictures are downloaded when they are needed. **Data > Work
  offline** stops every download. The program works without them, but needs the item stats to find upgrades.
- **Data > Bring settings from another copy...** copies your settings, notes and pictures from an older folder.
- `altstatus-cmdline.exe --help` lists what works from a command prompt.

Every page is described at
[github.com/aaronduncan73/forever-altstatus](https://github.com/aaronduncan73/forever-altstatus).

## Removing it

- **The program:** open **Settings > Apps > Installed apps** in Windows and uninstall **Forever Alt Status**. Your settings
  and notes stay in `%LOCALAPPDATA%\Programs\Forever Alt Status`, in case you install it again. Delete that folder too if
  you don't want them. The portable copy is only its own folder, with your settings and notes in it.
- **Its addon:** delete the folder `_forever_\Interface\AddOns\ForeverAltStatus` in your World of Warcraft folder. What it
  recorded is in `ForeverAltStatus.lua`, in your account's `SavedVariables` folder.

## Licence

Forever Alt Status is free to use, change and share under the MIT licence (see `LICENSE`). The maps, quests, routes and
trainers in the `data` folder come from other projects under their own licences, some of them the GPL. Each project's licence
is in its folder there.
