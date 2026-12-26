# Internet, saved data and files

[Back to the Read Me](../README.md)

## Internet

| Site | Used for | When |
|---|---|---|
| `foreverbuilds.io` | WoW Forever item stats for the upgrade finder | Downloaded once into `foreverbuilds-db.json.gz` the first time you press **Find upgrades**, refreshed every 14 days. |
| `worldofwarcraft.blizzard.com`, `render.worldofwarcraft.com` | The character pictures on the Equipment tab, from each character's public armory page | Downloaded when you pick a character, saved in `portraits\`, and downloaded again only after that character has logged out. Untick **Data > Show character pictures from the armory** to turn them off. |
| `wow-forever.gg` | Where an item or its recipe comes from, on **WoW Forever (wow-forever.gg)** | Only opened in your browser when you click **Look it up on wow-forever.gg** on the Market tab. The window never downloads from it. |
| `nether.wowhead.com`, `wow.zamimg.com` | Item tooltips, names of reagents nobody carries, spell names for Spells to train, and icons | Fetched in the background and cached in `wowhead-cache.json`, `wowhead-spells-cache.json` and `icons\`. **Data > Fetch icons and tooltips from Wowhead** fills the cache in one go. |
| `api.github.com`, `github.com` | New versions of the program | Asked for the newest version's number each time the program starts, and with **Help > Check for updates**. The download itself waits for **Update now**. Untick **View > Settings > Check for a new version when it starts** so that it only looks when you ask. |
| `raw.githubusercontent.com` | Shared quest notes: places and tips that players sent in | Together with the check for a new version, and downloaded only when they have changed. |

Icons and item names download automatically: when you pick a character on the Bags & Mail tab, pick a
character on the Equipment tab, or start the window. To stop that, untick
**Data > Download icons, names and quest notes automatically**, or put
`{"auto_download": false}` in `altstatus-settings.json` beside the scripts. Downloads then
happen only when you ask (**Data > Fetch icons and tooltips from Wowhead**, the **Fetch icons**
button, or **Find upgrades**).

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
   `sv-path.txt` beside the scripts,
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

## Files the program keeps

The files these tools create (`sv-path.txt`, `altstatus-settings.json`, `gear-roles.json`,
`wowhead-cache.json`, `foreverbuilds-db.json.gz`, `wowhead-spells-cache.json`, `icons\`,
`ForeverAltStatus.ico`, `altstatus-error.log`, `stat-weights.json`, `dungeon-notes.json`,
`profession-plan.json`, `flight-times.json`, `flight-log.json`, `progress.json`, `dungeon-maps\`) are personal or caches, and
`.gitignore` keeps them out of git.

Only one window opens on a folder. Starting the program again brings the open one forward: `altstatus.lock` tells the
second start about it, and `altstatus.show` is there for the moment it asks. Both are empty and can be deleted when the
program is closed. If two copies are open after all, such as on a drive without locks, each saves only what you changed in it.

If the shortcut's window doesn't open, the reason is shown in a message box and saved in
`altstatus-error.log`. Smaller problems the window works around (an icon that won't open, a site that's
offline) are written there too, each place that fails once every time the program runs; **Help > Open the error
log** shows it.

**Help > Check for updates** compares your version with the latest release on GitHub (also checked each time
it starts, unless turned off in View > Settings) and shows the update line under the toolbar, and **Help >
Open the download page** goes there. **Skip this version** only quietens the startup check. **Help > Report a
problem...** lists versions, addons, download switches and the newest errors, without folders and without your
account, character and realm names. Copy or save that, and open the project's form on GitHub from there, with your
version and the newest error filled in.

## Rested XP and stat weights

Rested XP is a snapshot from logout. The "est." column projects it forward at vanilla rates.

The upgrade finder's stat weights are rough vanilla rules of thumb for levelling, in `ROLE_WEIGHTS` in
`gearplan.py`. Change them to taste with **Stat weights...**, under **More** on the Equipment tab: your changes are saved in
`stat-weights.json` beside the scripts, and **Back to defaults** undoes them. Mages pick Frost, Fire or
Arcane, with weights taken from the WoW Forever guides, so their own school's damage ("+Frost damage" for
Frost) counts as fully as spell damage. Dungeon drops are chance-based, and quest chains aren't checked, only
whether the quest itself is done.
