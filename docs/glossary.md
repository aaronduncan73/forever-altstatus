# Words used here

[Back to working on the code](../CONTRIBUTING.md)

## From the game

| Word | Meaning |
|---|---|
| **Forever** | World of Warcraft Forever, the version this program is for. Its folder is `_forever_`. |
| **SavedVariables** | The folder where the game writes what each addon wants to keep, one Lua file per addon. Written at logout and on `/reload`, never in between. |
| **Addon** | A player-made extension of the game, in Lua, in `Interface\AddOns`. |
| **Alt** | Any of a player's characters other than the main one. |
| **Rested** | A bonus on XP that builds up while logged out: fast in an inn or city, at a quarter of that elsewhere. |
| **Realm** | The server a character is on. Forever leaves its name empty in some places, which upsets some addons. |
| **Rank** | A step of a profession: Apprentice, Journeyman, Expert, Artisan, Master. A trainer's title is one rank above what they teach. |
| **Orange, yellow, green, grey** | How likely a recipe is to raise the skill. Orange always does, grey never. |
| **Soulbound** | Can't be sold or sent to another character. |
| **Suffix** | A random bonus on an item ("of the Bear"). The same item ID can have many. |
| **Legacy** | Forever's account-wide challenges and points. |
| **Instance** | A dungeon or raid: a copy of the place for one group. |
| **UiMap** | The game's number for a map, such as 1453 for Stormwind. Positions on it are percentages from the top left. |
| **Yards** | The game's distance. World positions are in yards: X grows to the north, Y to the west. |

## From this project

| Word | Meaning |
|---|---|
| **Companion** | Our own addon, `addon/ForeverAltStatus`. It saves what no other addon does. |
| **Snapshot** | Everything loaded at one moment. A refresh replaces it as a whole. Also used for a bundled copy of someone's data. |
| **Account scope, combined** | One game account, or all of them shown together. |
| **Display name, label** | A character's first name, or the full name when two share a first name. Lists use it as the key. |
| **Details panel, drawer** | The panel at the right side of the window. Older code calls it the drawer. |
| **Visit** | One opening of a page or map. Late answers for a visit that has ended are dropped. |
| **Service** | A named part of `App`, such as `app.panel` or `app.who`, through which the screens reach each other. |
| **What next?** | The planned route of quest stops for the next hours. The code calls it the route. |
| **Stop** | One place to go, with everything to do there. |
| **Headway** | How far a quest in the log is. |
| **Strategy, note set** | A named set of notes and routes for one dungeon. **Default** comes with the program. |
| **Boss card** | The notes on one boss: Learn, Lead and Brief. |
| **Hazard** | An area the player marked as one to avoid on foot. |
| **Walk, trail** | Positions recorded in the game by the companion. |
| **Walking network, WalkNet** | The Dungeon Journal addon's graph of paths. Our walks can add to it. |
| **Role, weights** | What a character does (Frost mage, tank) and how much each stat is worth for it. |
| **Fits** | An item the character could wear and would gain from. |
| **Baseline** | The list of old excesses that are allowed to stay, in `tools/maintainability.json` and `.basedpyright/baseline.json`. |
