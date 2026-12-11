"""Copy OpenMap's terrain tiles (Media/Textures/Forever/MapMiniLOD/<c>_4_<col>_<row>.tga,
256 x 256) into data/terrain as JPEGs on the map's sea colour, for the terrain view.

    python tools/make_terrain.py "<AddOns>/OpenMap"

OpenMap is MIT; its authors note the map art is Blizzard's (see data/terrain/README.md).
"""
import re
import sys
from pathlib import Path

from PIL import Image

SEA = (8, 14, 11)


def main(openmap):
    source = Path(openmap) / "Media/Textures/Forever/MapMiniLOD"
    out = Path(__file__).resolve().parent.parent / "data" / "terrain"
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in sorted(source.glob("*_4_*_*.tga")):
        if not re.fullmatch(r"[01]_4_\d+_\d+", path.stem):
            continue
        with Image.open(path) as tile:
            flat = Image.new("RGB", tile.size, SEA)
            rgba = tile.convert("RGBA")
            flat.paste(rgba, (0, 0), rgba)
        flat.save(out / (path.stem + ".jpg"), quality=82, optimize=True)
        count += 1
    print(count, "tiles")


if __name__ == "__main__":
    main(sys.argv[1])
