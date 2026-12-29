# Dungeons and raids

[Back to the Read Me](../README.md)

## The list and the pages

A journal of every dungeon. Pick a dungeon from the searchable list on the left (tick **Compare everyone
shown** to see it for all your characters), with its level range and how well it fits. The header shows the
recommended levels as a green band with the character's level marked.

The levels, bosses, drops, quests, strategies and Atlas's maps come with the program. The
[Dungeon Journal](addons.md) addon adds what the bosses do, their portraits, more detailed maps and the walks to the
entrances. Characters who are too low for every dungeon see the first ones to open, and at what level.

There are seven pages:

- **Overview**: entrance, who can go by role, and the top three upgrades. For a raid it is **Readiness**.
- **Upgrades**: every drop and quest reward that's an upgrade, sortable.
- **Strategy**: the plan, route, boss cards and assignments.
- **Loot**: drops and upgrade scores, with portraits from the Dungeon Journal.
- **Preparation**: the keys and quest items to bring and where the last logout left them, the quests to do first, and
  **Build a prep route** for a trip past them all.
- **Quests**: where each starts and ends, its rewards, each character's status, and the numbered chain of
  quests that leads to it, with who to talk to at each step.
- **Map**: floor pictures, suggested routes where the stops are known, and personal or guild routes.

![The Map page of Shadowfang Keep: a line runs from the entrance past five numbered bosses to the stairs, with their names below.](dungeon-map.png)

Your notes and routes are kept in `dungeon-notes.json`.

Each instance can have several maps including Game, the Journal (with that addon), Atlas (bundled, with its numbered
spots named under it) and a picture of your own (**Use a picture…**, kept in `dungeon-maps` beside the program). **Map**
on the Map page switches between them for that instance, and **View > Settings > Dungeon maps** picks which
comes first everywhere.

Routes you draw belong to the map you drew them on. Select **Default** to see the suggested path, or select
**New route** to draw a named alternative.

The Map page's **Export route** and **Import route** share one personal route across its floors.

## Strategy

![The Strategy page of Shadowfang Keep: the map with the route, the bosses with a line of advice, and the card of the chosen boss for tank, melee, ranged and healer.](dungeons.png)

**Strategy** switches the general, trash and individual boss notes together. Every dungeon and raid has a
read-only **Default** set, written from several credited guides, with a card for most bosses: abilities to watch
and advice for Tank, Melee, Ranged and Healer. Existing notes of your own open as **Personal**.

Choose **New set…** for a guild plan, **Add source…** for an optional credit and web link, or **Copy to a new
set** to edit a copy of Default. The set you pick is also used in the next dungeon or raid. Where that one is
empty or missing you get one you have written, or else Default. **View > Settings** has the same choice.

The page has two views. **Run notes** gives The way through and Trash a full page, with **Jump to Trash** when
the notes are long and a link to each boss in route order. **Map & bosses** shows the map with the route, the
boss list and the chosen boss's card, and is where every dungeon and raid opens. An empty plan offers
**Add run notes**.

Use **Edit notes** to change an existing plan. Notes save as you type. **Source** opens the credited link.

Select text in a run note or boss card and use the toolbar or Ctrl+B/I/U. You can also type `**bold**`,
`*italic*` or `_italic_`, `__underline__`, `~small~`, a line starting with `# ` for a heading or `- ` for a
bullet, and `[plan](https://example.org)` or a bare web address. Formatting stays on one line. Hover over a
link to check its address. Brief removes formatting and includes a labelled link's address when it fits.
Exports keep the original text.

## Leading a group

Choose a boss on the map or list. **Learn** opens on your role. **Lead** shows all four roles and shared
assignment slots. The last five nights of names stay local to the instance, separated by set. **Brief**
includes names when you copy the selected boss or the whole run.

**Copy line 1 of N** copies one chat message (up to 255 UTF-8 bytes) and highlights its source. Paste it into
chat, then click again for the next piece. Long boss summaries repeat the boss name in chat. **Copy** and
**Select All** keep the full Brief.

## Sharing notes and routes

Legacy text stays under **Other notes**. Structured cards use version 3 exports. Press **Browse…** to
choose the file, or enter its path. **Export notes + route** shares only the selected strategy, slots and credit, plus a
selected personal route on the main map. Choose the map's **Default** route to share just the notes.

**Import notes + route** opens the dungeon or raid that the file is for, and previews older and current files. Add a new set to keep both versions, or explicitly
replace all notes and credit in a chosen set. Compatible routes can be added separately. Changing strategy
never switches routes.

## Entrance map

![The way to Shadowfang Keep: fly to Southshore, then walk west for four minutes, with the walk drawn on a map.](entrance-map.png)

**Entrance map** opens the outdoor location in the detail panel, with directions for the selected character
from where they last logged out or quested: flights, boats or zeppelins, and the walk in, drawn in cyan on a
labelled map (zones, places, flight points, docks and other entrances). Directions land only at flight points
the character has learned (the companion addon records them when a flight master's map opens; until then every
flight point of their faction counts as known), and the map draws the ones they haven't learned as hollow
rings.

Where Atlas has an entrance map (Blackrock Mountain, Dire Maul, Scarlet Monastery and seven more), **Map
source** switches to it, with its numbered legend, and each instance remembers the choice. **Zone map** on
Zones opens the selected zone's labelled map (Stonewrought Dam and Ashenvale Instance open their surrounding
zone).

Game is the default. View > Settings also offers Clean and painted terrain. Flight points, boats, place names
and terrain come bundled from OpenMap. The walk in is from the Dungeon Journal's walking network, where that addon is
installed. The panel also links to the interactive world map.

## Dungeon or questing

The list's **Advice** column says whether a run is worth more to the character than questing. It shows when one character's
dungeons are listed.

| Advice | Meaning |
|---|---|
| **Go now** | The run itself is worth it: a likely upgrade, or quests worth the trip. |
| **With quests** | Worth it once the dungeon's quests are in the log. |
| **Needs key** | Worth it, but the door stays shut without a key that isn't in their bags, bank or keyring. |
| **At 24** | Good for this character, but wait until that level. |
| **Quest instead** | Questing in the best zone gives more for now. |

**Overview** gives the reasons: the upgrades and how likely they are, the dungeon's quests and the levels they are worth, and
the best zone to quest in, and how long the way there takes from where they are. Loot is judged at the level that the advice
says to wait for. The game data has no XP for most quests of Forever's new dungeons: where it is estimated, the reasons say so.
XP from kills is left out on both sides, because runs differ too much. **What next?** on Zones compares its
route with the best dungeons.

## Raids

![The run notes for Onyxia's Lair: what to bring, who does what, and how to pass the four warders.](raid-notes.png)

Forever's three raids (Barrow Deeps, Hyjal Summit, Onyxia's Lair), on the same pages as Dungeons. **Readiness** shows each character's level and, for Onyxia, whether the Drakefire Amulet was seen
worn, in the bags or in the bank. Each raid has a sourced **Default** strategy; write your own boss notes in
another set.
