"""Build data/atlasloot/loot.json: what each dungeon and raid drops, from AtlasLoot Forever. Run from the repository root.

python tools/make_atlasloot.py <_forever_ with AtlasLoot Forever installed>

An installed AtlasLoot is read before this list, so it is for players without one. What quests give is left out: the quest
data has that. So are AtlasLoot's drop rates, which are the old game's.
"""
import argparse
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.dungeons import atlasloot  # noqa: E402

FOLDER = "AtlasLootClassic_DungeonsAndRaids"
QUEST = re.compile(r"Quest Rewards|\((?:Alliance|Horde) Quest\)")
UNKNOWN = "UNCONFIRMED"         # AtlasLoot's own words for a drop whose boss nobody has seen


def version(addon):
    with (addon / (FOLDER + "_Forever.toc")).open(encoding="utf-8-sig") as fh:
        return next(line for line in fh if line.startswith("## Version:")).split(":", 1)[1].strip()


def reduced(place):
    bosses = [("Boss not known yet" if b["name"].startswith(UNKNOWN) else b["name"], b["npc"], sorted(set(b["items"]), key=b["items"].index))
              for b in place["bosses"] if not QUEST.search(b["name"])]
    return dict(place, bosses=bosses)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path)
    addon = parser.parse_args().client / "Interface/AddOns" / FOLDER
    places = [reduced(place) for place in atlasloot.instances((addon / "data.lua").read_text(encoding="utf-8", errors="replace"), {})]
    if not any(place["forever"] for place in places):
        parser.error("No Forever dungeons found there.")
    rows = ",\n".join(json.dumps(place, ensure_ascii=False, separators=(",", ":")) for place in places)
    atlasloot.BUNDLED.write_text('{"source": "AtlasLoot %s",\n"instances": [\n%s\n]}\n' % (version(addon), rows), encoding="utf-8", newline="\n")
    print("%d dungeons and raids, %d drops" % (len(places), sum(len(items) for place in places for _, _, items in place["bosses"])))


if __name__ == "__main__":
    main()
