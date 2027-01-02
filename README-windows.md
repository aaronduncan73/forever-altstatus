# Forever Alt Status for Windows

See every WoW Forever character on your account (levels, rested XP, gold, gear, professions, reputations, bags, bank and
mail) without logging in. It also plans where to quest next, finds better gear, and shows what your characters can craft
or sell at a profit.

## Getting started

1. Run **ForeverAltStatus-Setup.exe**. It installs just for you, so it doesn't ask for administrator rights. With the
   portable zip, unzip it anywhere you like and keep the files together.
2. Open **Forever Alt Status**. It finds the game by itself, or asks for your World of Warcraft folder. **Look around
   first** shows the whole program with made-up characters.
3. Click **Add the addon**. It puts the program's own addon into the game. If the game is open, type `/reload` there.
4. Log each character in and out once. While you're there, open each profession window, the bank, a mailbox, and a flight
   master's map on each continent.

The program only reads what its addon saves when a character logs out, so the game doesn't have to be running, and
your characters are never touched. **Help > What it reads and changes** says exactly what it does.

Windows may say that it "protected your PC", because the program isn't signed. Click **More info**, then
**Run anyway**. You only need to do this once.

## Addons

You only need the first one. **Help > Setup check** in the program says which others would help, and with what.

| Addon | Needed? | What it adds |
|---|---|---|
| **Forever Alt Status** | **Yes**, and it comes with the program | Everything about your characters. In the game, `/fas` shows your to-do list, and `/fas help` what else you can type. |
| [**Auctionator**](https://www.curseforge.com/wow/addons/auctionator) | For the Market tab | Auction house prices. |
| [**Questie**](https://www.curseforge.com/wow/addons/questie) | Optional | More about each quest, and how long your quests took before the program's own addon began to time them. |
| [**Dungeon Journal**](https://www.curseforge.com/wow/addons/dungeonjournal) | Optional | What each boss does, more detailed maps, and the walking paths to entrances. |
| [**AtlasLoot Forever**](https://www.curseforge.com/wow/addons/atlasloot-forever) | Optional | A list of what drops in dungeons and raids that may be newer than the program's own. |
| [**Altoholic**](https://www.curseforge.com/wow/addons/altoholic/files/all) | Optional | Characters that only Altoholic has seen show as well. |

[A few more](https://github.com/aaronduncan73/forever-altstatus/blob/main/docs/addons.md) add small extras.

## If something is wrong

- **It can't find your characters:** click **Choose folder…** in the first window, or later
  **Data > Choose WoW folder...**, and pick your World of Warcraft folder, the one with `_forever_` in it.
- **A character is missing:** log it in and out once. **Data > Account** has your other WoW accounts.
- **A page is empty:** it says what fills it, and what to do in the game.
- **Anything else:** **Help > Report a problem...** opens a form with your version filled in, and a report to paste into it.
  You need a free GitHub account to send it.

## Good to know

- **F1** or **? Help** explains the page you are on. **Help > What's this?** (Shift+F1) explains any button, column or symbol
  that you click.
- **Ctrl+K** searches everything. **F5** reads the saved files again. **Ctrl+plus** and **Ctrl+minus** change the text
  size. **View > Settings...** has most settings in one window.
- **Updates:** a line at the top says when a new version is out, as often as you choose in **View > Settings**. **Update
  now** installs it and opens the program again. With the portable copy, close the program and unzip the new one over the
  old folder. Your settings and notes stay.
- **Data > Save as a web page…** puts your characters in one file, for your phone or a friend.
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
- **Its addon:** delete `ForeverAltStatus` and `ForeverAltStatus_List` in `_forever_\Interface\AddOns`, in your World of
  Warcraft folder. What it recorded is in `ForeverAltStatus.lua`, in your account's `SavedVariables` folder.

## Licence

Forever Alt Status is free to use, change and share under the MIT licence (see `LICENSE`). The maps, quests, routes and
trainers in the `data` folder come from other projects under their own licences, some of them the GPL. Each project's licence
is in its folder there.
