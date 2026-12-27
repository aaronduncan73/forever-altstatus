"""Rebuild data/zoneborders from the bundled OpenMap outlines. `--check` compares only.

Each pixel holds the zone (map ID minus 1400, or its number in zoneborders.NEW) whose artwork belongs there. Explore's
subzone outlines come first. Ground between them, and nearby sea, goes to the nearest
zone whose own map covers it. Capitals keep their own maps, so they are left out here.
"""
import argparse
from collections import deque
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageChops

from forever_app.maps import outdoor, travel, worldmap, zoneborders

WIDTH = 1000
INSET = .03     # a zone map's torn edges and corner ornaments


def frames(continent, bounds, size, inset):
    """Pixel box of every zone map, less its decorated edge."""
    found = {}
    for mid, (_, (c, south, east, north, west)) in outdoor.ZONES.items():
        if c == continent and mid not in worldmap.CITIES:
            dx, dy = (north-south)*inset, (west-east)*inset
            found[mid] = (*worldmap.project(bounds, *size, north-dx, west-dy),
                          *worldmap.project(bounds, *size, south+dx, east+dy))
    return found


def spread(owners, size, boxes):
    """Let every zone grow evenly over unclaimed ground inside its own map."""
    width, height = size
    queue = deque(i for i, mid in enumerate(owners) if mid)
    while queue:
        i = queue.popleft()
        mid = owners[i]
        left, top, right, bottom = boxes[mid]
        y, x = divmod(i, width)
        for u, v in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            if max(0, left) <= u < min(width, right) and max(0, top) <= v < min(height, bottom):
                j = v*width + u
                if not owners[j]:
                    owners[j] = mid
                    queue.append(j)


def leftovers(owners, size, boxes):
    """Ground no neighbour could grow into still gets a map, the most detailed that covers it."""
    width, height = size
    order = sorted(boxes.items(), key=lambda item: ((item[1][2]-item[1][0])*(item[1][3]-item[1][1]), item[0]))
    for mid, (left, top, right, bottom) in order:
        for y in range(max(0, top), min(height, bottom)):
            for i in range(y*width + max(0, left), y*width + min(width, right)):
                owners[i] = owners[i] or mid


def build(continent):
    bounds = outdoor.extent(continent)
    _, south, east, north, west = bounds
    size = WIDTH, round(WIDTH*(north-south)/(west-east))
    shapes = worldmap.geometry(travel.OpenMap(None), bounds, *size)
    owners = [0 if mid in worldmap.CITIES else mid
              for mid in (getattr(shapes, "get_flattened_data", None) or shapes.getdata)()]
    whole = frames(continent, bounds, size, 0)
    for i, mid in enumerate(owners):
        # A few outlines reach past their zone's own map, which has nothing to show there.
        y, x = divmod(i, WIDTH)
        if mid and not (whole[mid][0] <= x < whole[mid][2] and whole[mid][1] <= y < whole[mid][3]):
            owners[i] = 0
    for inset in (INSET, 0):
        boxes = frames(continent, bounds, size, inset)
        spread(owners, size, boxes)
    leftovers(owners, size, boxes)
    image = Image.new("L", size)
    image.putdata([mid and zoneborders.stored(mid) for mid in owners])
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for continent in worldmap.NAMES:
        path = zoneborders.ROOT/f"{continent}.png"
        image = build(continent)
        if check:
            with Image.open(path) as saved:
                if saved.size != image.size or ImageChops.difference(saved.convert("L"), image).getbbox():
                    raise SystemExit(f"{path.name} is out of date: run tools/make_zoneborders.py")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            image.save(path, optimize=True)
        print(path.name, *image.size)


if __name__ == "__main__":
    main()
