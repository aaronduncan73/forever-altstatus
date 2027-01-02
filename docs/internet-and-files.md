# Internet, saved data and files

[Back to the Read Me](../README.md)

**Help > What it reads and changes** says all of this in short, with the folders on your own computer. The window for a
first start has the same page. In the game's folder the program writes only two folders of its own, both in
`Interface\AddOns`: `ForeverAltStatus`, its addon, and `ForeverAltStatus_List`, your to-do list for `/fas`.

## Internet

| Site | Used for | When |
|---|---|---|
| `foreverbuilds.io` | WoW Forever item stats for the upgrade finder | Downloaded into `foreverbuilds-db.json.gz` the first time upgrades are looked for: when you open Equipment or Zones, or press **Find upgrades**. Refreshed every 14 days. A new one is checked before it takes the place of the one that works. |
| `worldofwarcraft.blizzard.com`, `render.worldofwarcraft.com` | The character pictures on the Equipment tab, from each character's public armory page | Downloaded when you pick a character, saved in `portraits\`, and downloaded again only after that character has logged out. Untick **Data > Show character pictures from the armory** to turn them off. |
| `wow-forever.gg` | Where an item or its recipe comes from, on **WoW Forever (wow-forever.gg)** | Only opened in your browser when you click **Look it up on wow-forever.gg** on the Market tab. The window never downloads from it. |
| `nether.wowhead.com`, `wow.zamimg.com` | Item tooltips, names of reagents nobody carries, spell names for Spells to train, and icons | Fetched in the background and cached in `wowhead-cache.json`, `wowhead-spells-cache.json` and `icons\`. **Data > Fetch icons and tooltips from Wowhead** fills the cache in one go. |
| `api.github.com`, `github.com` | New versions of the program | Asked for the newest version's number each time the program starts, and with **Help > Check for updates**. The download itself waits for **Update now**. **Only when I ask**, under **View > Settings**, stops the look at the start. |
| `raw.githubusercontent.com` | Shared quest notes: places and tips that players sent in | Together with the check for a new version, and downloaded only when they have changed. |

Icons and item names download automatically: when you pick a character on the Bags & Mail tab, pick a
character on the Equipment tab, or start the window. To stop that, untick
**Data > Download icons, names and quest notes automatically**, or put
`{"auto_download": false}` in `altstatus-settings.json` beside the scripts. Downloads then
happen only when you ask (**Data > Fetch icons and tooltips from Wowhead**, the **Fetch icons**
button, or **Find upgrades**).

The program uploads nothing. **Share...** shows you what it would share, and then puts a text on the clipboard or saves a file.
You send that yourself.

**Data > Work offline** stops every download, including the update check, until you untick
it. The **Internet** part of **View > Settings** can also switch off item names and icons, item
stats or shared quest notes on their own. Links you click still open in your browser.

Offline, the window still opens. You won't get icons or stats for items the caches don't have yet, and it can't find
upgrades without those stats.

## Where it looks for your saved data

The tools need WoW Forever's SavedVariables folder:
`<WoW>\_forever_\WTF\Account\<ACCOUNT NAME>\SavedVariables`. They look, in this order:

1. the `ALTSTATUS_SV` environment variable,
2. the folder chosen in the window (saved in `altstatus-settings.json`), then
   `sv-path.txt` beside the scripts,
3. a World of Warcraft folder the scripts are inside (if you unzip them into your WoW
   folder, for example),
4. the WoW folder Battle.net recorded in the registry,
5. `World of Warcraft`, `Program Files (x86)\World of Warcraft`, `Program Files\World of Warcraft`, `Games\World of
   Warcraft` and `Blizzard\World of Warcraft` on every drive. On a Mac, `World of Warcraft` in Applications, in your
   home folder, and in the `Applications`, `Games` and `Documents` folders there.

With more than one account, it opens the one played last. **Data > Account** switches to another, and **Combined (all
accounts)** there shows everyone in one list. It remembers what you choose.

**Data > Choose WoW folder...** picks another folder (any folder from the WoW folder down to `SavedVariables`), and
**Help > Setup check** lists which addons and characters were found. The window asks for the folder itself when it can't
find one, and the command line uses the same folder. For one run from a command prompt, `--sv "D:\...\SavedVariables"`
reads another one.

## Files the program keeps

Everything you set, write or draw is in one folder:

- **Windows:** `%LOCALAPPDATA%\Programs\Forever Alt Status`. Paste that into the address bar of File Explorer.
- **Mac:** `~/Library/Application Support/Forever Alt Status`. In Finder, choose **Go > Go to Folder...** and paste
  that.
- **Portable version, or running from source:** the program's own folder.

To back it up, close the program and copy the folder. **Data > Bring settings from another copy...** brings it back.

| Files | What they hold |
|---|---|
| `altstatus-settings.json` | Your settings, reminders, shopping list, watched prices and what you are saving up for. |
| `dungeon-notes.json`, `quest-notes-personal.json`, `map-journeys.json`, `dungeon-maps\` | Dungeon notes and routes, quest notes, journeys and hazards, and your own map pictures. |
| `gear-roles.json`, `stat-weights.json`, `profession-plan.json` | Roles, stat weights and levelling plans. |
| `progress.json`, `flight-times.json`, `flight-log.json` | What it recorded from your own play. |
| `shared-flights.json`, `shared-quests.json`, `shared-characters.json` | Flight times, quest times and play that other players sent you. |
| `portraits\`, `icons\`, `wowhead-cache.json`, `wowhead-spells-cache.json`, `foreverbuilds-db.json.gz` | Downloads. It fetches them again when they are gone. |
| `sv-path.txt`, `altstatus-error.log` | The game folder for the scripts, and what went wrong. |

**Look around first** keeps nothing: its made-up characters are in a temporary folder that is deleted when you close that
window. A web page that you saved with **Data > Save as a web page…** is wherever you put it.

A file that ends in `.bak` is the version before the last save. One that ends in `.damaged.json` couldn't be read any more, such as
after a slip in an edit by hand. The program went on without it and kept it for you to mend. `.gitignore` keeps all of these out of git.

Only one window opens on a folder. Starting the program again brings the open one forward: `altstatus.lock` tells the
second start about it, and `altstatus.show` is there for the moment it asks. Both are empty and can be deleted when the
program is closed. If two copies are open after all, such as on a drive without locks, each saves only what you changed in it.

If the shortcut's window doesn't open, the reason is shown in a message box and saved in
`altstatus-error.log`. Smaller problems the window works around (an icon that won't open, a site that's
offline) are written there too, each place that fails once every time the program runs; **Help > Open the error
log** shows it.

A new version is offered in a line under the toolbar. **Offer new versions**, under **View > Settings**, decides how
often: each one, one a week at most, or only when you ask with **Help > Check for updates**. If you are new to the program,
it starts with one a week. **Skip this version** quietens the line for that version, and **Help > Open the download page**
goes to the releases on GitHub.

**Help > Report a problem...** lists versions, addons, download switches and the newest errors, without folders and without
your account, character and realm names. Copy or save that, and open the project's form on GitHub from there, with your
version and the newest error filled in.

## A new computer, or a second one

1. Install the game, the addons and the program there.
2. With the game closed, copy the folder `_forever_\WTF\Account` from your World of Warcraft folder to the same place on
   the new computer. It holds what the addons recorded. Without it, log each character in and out once, and scan the
   auction house again.
3. Copy [the folder with your settings and notes](#files-the-program-keeps) as well, and use
   **Data > Bring settings from another copy...** to choose that copy.

If you play on both, each computer only knows the characters as they logged out there.

It also works on a computer without the game. Copy `_forever_\WTF` and `_forever_\Interface\AddOns` there, keep the
folder names, and use **Choose folder…** to pick the copy. The program then draws the maps itself, because the game's
own pictures are in the game.

## Rested XP and stat weights

Rested XP is a snapshot from logout. The "est." column projects it forward at vanilla rates.

The upgrade finder's stat weights are rough vanilla rules of thumb for levelling, in `ROLE_WEIGHTS` in
`gearplan.py`. Change them to taste with **Stat weights...**, under **More** on the Equipment tab: your changes are saved in
`stat-weights.json` beside the scripts, and **Back to defaults** undoes them. Mages pick Frost, Fire or
Arcane, with weights taken from the WoW Forever guides, so their own school's damage ("+Frost damage" for
Frost) counts as fully as spell damage. Dungeon drops are chance-based, and quest chains aren't checked, only
whether the quest itself is done.
