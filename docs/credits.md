# Licences and credits

[Back to the Read Me](../README.md)

## Licence

MIT: use, change and share it freely. See [LICENSE](../LICENSE).

The map data in `data/` comes from [OpenMap](https://github.com/openmap-world/openmap)
(© 2026 OpenMap contributors, MIT; see `data/openmap/LICENSE.txt`). Its authors note that
the terrain art is Blizzard's.

The dungeon maps in `data/atlasmaps` are by the Atlas Team, from
[Atlas Kalimdor & Eastern Kingdoms](https://github.com/arithmandar/Atlas-Kalimdor-and-Eastern-Kingdoms)
as shipped in [VoidMap](https://github.com/bughatti/voidmap) (GPL-2.0-or-later, passed on
under the GPL v3; see `data/atlasmaps/LICENSE.txt` and `README.md` there).

What drops in dungeons and raids, in `data/atlasloot`, comes from
[AtlasLoot Forever](https://github.com/Hoizame/AtlasLootClassic) by Hoizame, Sliccer and contributors (GPL-2.0; see
`data/atlasloot/LICENSE` and `NOTICE.txt`).

The quests, reputation rewards and class trainer data in `data/voidquest` come from VoidQuest's
VoidDB (GPL-3.0; see `data/voidquest/LICENSE` and `NOTICE.txt` for its own sources and
credits).

The lists of quests that need an elite and of what each quest asks for, in `data/elites`, were worked out from
[Questie](https://github.com/Questie/Questie)'s database (GPL-3.0; see `data/elites/LICENSE` and `NOTICE.txt`).
So were the maps of where hostile creatures notice a character, in `data/creatures` (with the same two files).

The recipes, trainers and fees in `data/skillup` are reduced from
[SkillUp Forever](https://github.com/cjber/skillup-forever) by cjber (GPL-3.0-or-later; see `data/skillup/LICENSE` and
`NOTICE` for its own sources).

What class trainers teach, in `data/whatstraining`, comes from
[What's Training?](https://github.com/fusionpit/WhatsTraining) by Sveng (MIT; see `data/whatstraining/LICENSE` and `NOTICE`).

What an item may disenchant into, in `data/disenchant`, is adapted from
[CMaNGOS ClassicDB](https://github.com/cmangos/classic-db) (GPL-3.0; see `data/disenchant/LICENSE` and `NOTICE.txt`).

The catalogue in `data/legacy` and `addon/ForeverAltStatus/LegacyIDs.lua` are derived
from [Legacy Forever](https://github.com/cjber/legacy-forever) by cjber and contributors
(GPL-3.0-or-later). The client tables come from Blizzard Entertainment via
[wago.tools](https://wago.tools/). See `data/legacy/LICENSE` and `NOTICE.txt`.

Zone stories, chapters and the reasons a zone fits are an idea from
[Adventure Guide Forever](https://github.com/cjber/adventure-guide-forever) by cjber
(GPL-3.0-or-later). They are worked out here from the quest data, with none of its code or data.

The base gathering locations and skill requirements in `data/voidgather` come from
[VoidGather](https://github.com/bughatti/voidgather) by Vede (MIT; see
`data/voidgather/LICENSE` and `NOTICE.txt`).
Players can [export their own gathers](voidgather-export.md) without sharing account files.
[Maintainer instructions](voidgather-maintainer.md) cover review, approval and offline regeneration.

The community quest notes in `data/questnotes` are shared under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/): reuse them freely, with credit
(see `data/questnotes/LICENSE`). Send your own with Data > Share my notes. Put an alias in
Public credit on a note to be credited, or leave it empty to stay anonymous.

Quest times and flight times that players let others share on are under the same licence. Those that come with the
program name whoever wanted credit. Send your own with **Share…** at the top of the window, and choose **Save for everybody**.

These are separate data files. The program itself stays MIT.

## Travel data

[Shortest Path Forever v1.59.4](https://github.com/cjber/shortest-path-forever/tree/8748362)
by cjber supplies optional travel data. See [data/shortestpath/NOTICE.txt](../data/shortestpath/NOTICE.txt)
for sources, the GPL licence and regeneration inputs. A newer installed release
overrides the snapshot's compatible tables. NPC locations remain pinned to classic-db.
The walking network is unchanged.
