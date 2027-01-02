# Maps and journeys

[Back to the Read Me](../README.md)

## World map

![Both continents, each zone coloured by whether its quests suit the character, with markers where the characters are.](world-map.png)

Select **World map** on Zones or **View > World map**. Choose a continent,
then click a zone or its label to open its Zone map. Use Back (Alt+Left)
or the links beside the title to go up. Purple diamonds open Dungeons, gold
diamonds open Raids. A numbered marker highlights a choice of entrances in
the list below the map.

The browser starts with the Zones character. Choose **Everyone shown** for
static levels. Each zone's label shows its busiest quest levels (at most ten
levels wide); hover over it, or read the list, for the full estimate (the middle
80% of its quest levels, filtered by faction where possible).
Cities show **City**, and zones with under ten quests show **Sparse**. These are
estimates, not entry requirements. Zephras Isle opens from the link under the
continents.

Hover over a zone or read the list below the map for eligible quests and XP.
The same level limit and completion records apply as on Zones. Green covers
your level, amber means there is still XP outside the band, red means the band
starts above the limit with no eligible XP, and grey means no other XP is
available within the limit. A zone may offer more quests later.

Clean uses bundled outlines and coastline. Terrain uses OpenMap tiles where
they cover the land. Game reads continent art from your local installation
and shares the existing map cache. Missing artwork falls back to Clean.

## In-game maps

New installations use **Game** for outdoor maps and entrances, and for dungeons and raids where the
Dungeon Journal is installed: it knows where the bosses are on them. Without it, Atlas's maps come first.
Existing choices stay in effect. Change **Outdoor maps** and **Dungeon maps**
independently in **View > Settings**. The Map selector on an instance overrides
the general preference, even when you select the picture shown while Game loads.

Outdoor maps show the whole zone. Areas the character hasn't explored are greyed out, once the
companion addon has recorded that character. Turn it off with **Layers > Unexplored areas**. A walk beyond the zone adds room around
the start, bends and entrance. Each zone's own map fills that zone up to its border,
so a place looks the same from either side. A capital's map appears when the journey
starts or ends there. Clean fills gaps and takes over if the destination cannot be read.
A thin line marks where zones meet. Turn it off with **Layers > Zone borders**.
**Enlarge map** opens a map over the whole window. This **Large map** has **Fit to route** and **Fit to zone** when there is a walk to show.

Drag the cyan walk onto another road or path to go that way instead, on the zone map or in
**Large map**. The rest of the walk is worked out again from the known paths, with its new
distance and time. Drag a waypoint to move it, or click one and press **Remove waypoint**.
**Add waypoint** places one where you click next. **Prefer roads** keeps to the roads unless
a shortcut is much shorter. **Undo** goes back a step and **Reset journey** to the suggested
walk. Changes last until you close the program. Flights, boats and earlier walks stay as
planned, and a walk drawn as a straight line is a guess that can't be dragged.

Every walk keeps away from creatures that are strong for the character, and from the other side's guards. A yard within
sight of one counts as up to seven, the stronger it is, so a safer way can win although it takes longer. The time shown is
always the real one. Someone more than 5 levels above the creatures goes the quickest way.

**Hazards** marks ground to stay away from, and **Save journey** keeps a walk. **Saved journeys**
also has **Recorded walks…**. In game, type `/fas walk start`, walk, then `/fas walk stop`
(`pause`, `resume` and `discard` work too) and `/reload`. The window shows the walk beside the
way the directions would take. Trim it, then save it as a journey that keeps to your walk.
Parts that follow no known path can be kept as new paths, which all directions then use.
**Share…** and **Import…** swap journeys, paths and hazards with other players as a `.maproutes.json` file. The
window shows exactly what a file will hold, without your account, character or realm names. An
import shows each item on a map and changes nothing until you press **Import**. Journeys you
let others share on are under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
credited to the name you type.

**Share…** at the top of the window [sends your flight times with everything else](tabs.md#sharing-what-you-recorded).
**Data > Flight times > Other players** lets you choose them one by one, as a text to paste into Discord or as a
`.flights.json` file. It holds the flights you tick, and no character. Times from others fill the gaps under **Times to
use**: yours come first, and theirs are used once you press **Save**. The same text twice counts once, and **Remove** takes
someone's times out again.

With **Game maps first**, the next choices are Dungeon Journal, Atlas and your
picture, in that order. While the local files are checked, the next available map
opens. Game appears once every floor is ready. A short message explains a fallback.

On a matching Game floor the app reads the Journal's entrance, boss and transition
positions and estimates a path from the Game picture. This is a guide. Dashed
lines join stops where the app could not trace a path. Switch to Dungeon Journal
for authored steps. When there is no reliable match or fewer than two stops, use
**New route** to draw. On an empty personal picture, tick **Draw my own route**
to start **My route** directly. Each source keeps its own routes. Switching
pictures never copies points from one to another.

This runs offline. The app reads the local game archives and caches pictures
beside the program in `cache/gamemaps`, separately for each build and language.
In **View > Settings > Outdoor maps**, **Clear old versions** keeps only the current
build and language, while **Clear all** asks first and rebuilds pictures on next view.
Saved routes live in the notes file.
