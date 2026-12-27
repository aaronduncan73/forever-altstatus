"""Copy the Atlas dungeon maps that VoidMap ships (Dungeon/Maps/*.blp and
Dungeon/Data/Atlas.lua) into data/atlasmaps: each map as a JPEG and every
map's legend (entrance and boss spots) in atlas.json.

    python tools/make_atlasmaps.py <path to a VoidMap checkout or addon>

The maps are by the Atlas Team, GPL-2.0-or-later; see data/atlasmaps/README.md.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from forever_app.saved import addonsource                               # noqa: E402
from PIL import Image                            # noqa: E402

OUT = os.path.join(HERE, "data", "atlasmaps")


def main(voidmap):
    text = addonsource._read(os.path.join(voidmap, "Dungeon", "Data", "Atlas.lua"))
    blocks = addonsource._blocks(text, r"^ns\.Atlas = \{")
    atlas = addonsource._table(blocks[0][1])
    os.makedirs(OUT, exist_ok=True)
    legend = {}
    for key in sorted(atlas):
        entry = atlas[key]
        blp = os.path.join(voidmap, "Dungeon", "Maps", key + ".blp")
        if not entry.get("img") or not os.path.exists(blp):
            continue
        with Image.open(blp) as im:
            im.convert("RGB").save(os.path.join(OUT, key + ".jpg"), quality=88,
                                   optimize=True)
        rows = []
        for row in addonsource._list(entry.get("rows")):
            row = addonsource._list(row)
            if len(row) < 4:
                continue
            spots = [float(v) / 512 for v in addonsource._list(row[3])]
            rows.append({"label": str(row[0]), "name": str(row[1]), "kind": str(row[2]),
                         "spots": [spots[i:i + 2] for i in range(0, len(spots) - 1, 2)]})
        legend[key] = {k: entry[k] for k in ("zone", "loc", "lv", "prev", "next") if entry.get(k)}
        legend[key]["rows"] = rows
    with open(os.path.join(OUT, "atlas.json"), "w", encoding="utf-8") as f:
        json.dump(legend, f, indent=1, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    print("%d maps" % len(legend))


if __name__ == "__main__":
    main(sys.argv[1])
