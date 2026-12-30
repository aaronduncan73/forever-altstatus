"""Make data/landmask/land<continent>.png: where the land is (white) and the
sea or the void (black), one pixel per 1600/3/64 yards, traced from OpenMap's
terrain tiles (Media/Textures/Forever/MapMiniLOD). Only this black-and-white
outline is kept, so the clean maps know the coastline; no picture is copied.

    python tools/make_landmask.py "<AddOns>/OpenMap"

Pixel (0, 0) of land<c>.png is LOD pixel ORIGIN[c] (see outdoor.LAND_ORIGIN):
LOD pixel = (32 - yards / (1600/3)) * 64, columns from world Y, rows from X.
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageFilter


def land(pixel):
    r, g, b, a = pixel
    water = b > r + 6 and g > r          # teal water
    return a > 128 and r + g + b > 50 and not water


def main(openmap):
    tiles_dir = Path(openmap) / "Media/Textures/Forever/MapMiniLOD"
    out = Path(__file__).resolve().parent.parent / "data" / "landmask"
    out.mkdir(parents=True, exist_ok=True)
    for c in (0, 1):
        tiles = []
        for p in tiles_dir.glob("%d_4_*.tga" % c):
            m = re.fullmatch(r"%d_4_(\d+)_(\d+)" % c, p.stem)
            if m:
                tiles.append((int(m[1]), int(m[2]), p))
        c0, r0 = min(t[0] for t in tiles), min(t[1] for t in tiles)
        c1, r1 = max(t[0] for t in tiles), max(t[1] for t in tiles)
        mask = Image.new("L", ((c1 - c0 + 1) * 256, (r1 - r0 + 1) * 256), 0)
        for col, row, path in tiles:
            with Image.open(path) as im:
                tile = Image.new("L", (256, 256), 0)
                tile.putdata([255 if land(p) else 0 for p in im.convert("RGBA").getdata()])
            mask.paste(tile, ((col - c0) * 256, (row - r0) * 256))
        # Drop specks and thin lines, then fill pinholes.
        mask = mask.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
        mask = mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
        mask.convert("1").save(out / ("land%d.png" % c), optimize=True)
        print("land%d.png" % c, "origin", (c0 * 256, r0 * 256), mask.size)


if __name__ == "__main__":
    main(sys.argv[1])
