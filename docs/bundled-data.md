# Bundled data

[Back to working on the code](../CONTRIBUTING.md)

`data/` holds what the program needs and the saved files don't have. Each folder keeps its own licence, and a `NOTICE`
or `README` with the source, its exact revision and what was changed. Players see the credits in
[Licences and credits](credits.md).

Nothing is downloaded by these tools. Fetch the source yourself at the revision in the notice, then pass its path.
`python tools/<name> --help` lists the options of most of them.

| Folder | What | Licence | Tool | Built from |
|---|---|---|---|---|
| `atlasloot` | What drops in dungeons and raids, with their levels | GPL-2.0 | `make_atlasloot.py` | a game folder with AtlasLoot Forever installed |
| `atlasmaps` | Atlas dungeon maps and their legends | GPL | `make_atlasmaps.py` | a VoidMap checkout |
| `citystreets` | Streets of Stormwind and Ironforge | Our own walks | `make_citystreets.py` | recordings kept outside the repository, see [its guide](../tools/citystreets.md) |
| `disenchant` | What an item may disenchant into | GPL-3.0 | `make_disenchant.py` | the CMaNGOS SQL file |
| `elites` | Which quests need an elite, and the kills each asks for, for players without Questie | GPL-3.0 | `make_elites.py` | a game folder with Questie installed |
| `example` | The made-up characters of **Look around first** | Our own | none | invented: change `characters.json` by hand |
| `landmask` | Where the land ends | From OpenMap (MIT) | `make_landmask.py` | an OpenMap addon folder |
| `legacy` | Legacy rewards. Also writes the companion's `LegacyIDs.lua` | GPL-3.0-or-later | `make_legacy.py` | a Legacy Forever checkout |
| `openmap` | Flight points, boats, named places | MIT | none | copied unchanged from OpenMap |
| `questnotes` | Community quest notes | CC BY 4.0 | `make_questnotes.py` | the notes themselves: edit `questnotes.json`, then run it |
| `routes` | Recommended dungeon walks | Our own | `make_routes.py` | a named route from your own notes |
| `shortestpath` | Portals, trams, trainers and vendors for travel | GPL-3.0-or-later | `make_shortestpath.py` | a Shortest Path Forever checkout, the ClassicDB file and InFlight's licence |
| `skillup` | Recipes, their trainers, fees and colours | GPL-3.0-or-later | `make_skillup.py` | a SkillUp Forever checkout |
| `terrain` | Terrain pictures for the outdoor maps | MIT, art is Blizzard's | `make_terrain.py` | an OpenMap addon folder |
| `voidgather` | Herb and ore spots | MIT | `make_voidgather.py` | a VoidGather checkout, see [the maintainer's guide](voidgather-maintainer.md) |
| `whatstraining` | What class trainers teach | MIT | `make_whatstraining.py` | a What's Training? checkout |
| `zoneborders` | Which zone owns each spot | Built from `openmap` | `make_zoneborders.py` | nothing else |

`data/voidquest` (GPL-3.0) has several files, each with its own tool, all from a VoidQuest checkout:

| File | Tool |
|---|---|
| `quests.json` | `make_questdata.py` |
| `reputation.json`, `trainers.json` | `make_voidquest.py` |
| `itemquests.json` | `make_itemquests.py` |
| `raidquests.json` | `make_raidquests.py` |
| `fastlevel.json` | `make_fastlevel.py` |
| `gearsets.json`, `rules.json` | none. The notice says how they were converted. |

The XP of the quests in Forever's new dungeons isn't in any of these files. `forever_altstatus/quests/dungeonxp.py` has the figures
that warcraft.wiki.gg gives, and estimates the others from quests of about the same level.

The walked journeys that come with the program are reviewed and built by `make_journeys.py`, and the flight times that
players sent by `make_flights.py`. None is approved yet, so there is no `data/flighttimes` folder.
`make_world_bands.py` prints the world map's level bands from a game folder.

## Updating a folder

1. Read its notice. Check that the source still has the same licence.
2. Check out the new revision, run the tool, and look at the difference. A sudden drop in the number of entries means
   the source changed its layout.
3. Update the revision and date in the notice. Some tools refuse any revision but the one written in them: change it there.
4. Run `python tools/check.py`. The tests know some fixed facts, such as who teaches a recipe.
5. If the folder is new, add it to `credits.md`. `tests/test_releases.py` looks for its licence.

An installed addon's own copy is often used ahead of the bundled one, so test without it too. `python tools/demo.py`
has none of them.
