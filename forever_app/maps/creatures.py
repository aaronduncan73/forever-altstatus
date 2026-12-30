"""Where hostile creatures would notice a character on the way. Built from Questie's lists by tools/make_creatures.py."""
from array import array
from dataclasses import dataclass
from functools import lru_cache, reduce
from itertools import accumulate
import math
from pathlib import Path

from forever_app.maps import outdoor
from forever_app.program import folders
from forever_altstatus.journeys.creatures import PRICES

ROOT = Path(folders.PROGRAM) / "data/creatures"
CELL = 50 / 3                       # yards across one pixel
FEARED = {1: ("", "H"), 2: ("", "A")}    # the pictures for the Alliance and the Horde. Without a side, only what is hostile to all


def size(continent):
    _, south, east, north, west = outdoor.extent(continent)
    return math.ceil((west - east) / CELL), math.ceil((north - south) / CELL)


def cell(continent, x, y):
    """(column, row) of a world spot, with fractions."""
    _, _, _, north, west = outdoor.extent(continent)
    return (west - y) / CELL, (north - x) / CELL


@lru_cache(maxsize=4)
def picture(continent, side):
    """What one side has to fear on a continent, or None where nothing is known."""
    from PIL import Image, ImageChops
    found = None
    try:
        for friends in FEARED.get(side, ("",)):
            with Image.open(ROOT / f"{continent}{friends}.png") as image:
                part = image.convert("RGBA")
            found = ImageChops.lighter(found, part) if found else part
    except (OSError, ValueError):
        return None
    return found if found and found.size == size(continent) else None


def _pixels(a, b, yards, width, height):
    """The pixels along a straight piece of a walk between two (column, row), about one for each CELL."""
    (x, y), (u, v), count = a, b, round(yards / CELL) or 1
    spots = [(x + (u - x) * part, y + (v - y) * part) for part in ((n + .5) / count for n in range(count))]
    return [min(max(int(row), 0), height - 1) * width + min(max(int(column), 0), width - 1) for column, row in spots]


@lru_cache(maxsize=8)
def _crossed(net, continent):
    """The pixels under every path of a network in one row, and where each path ends in it."""
    width, height = size(continent)
    spots = [x is not None and cell(continent, x, y) for x, y in zip(net.X, net.Y)]
    pixels, ends = array("L"), array("L")
    for a, b, yards in zip(net.A, net.B, net.L):
        pixels.extend(_pixels(spots[a], spots[b], yards, width, height))
        ends.append(len(pixels))
    return pixels, ends


@dataclass(frozen=True)
class Ground:
    """One continent, as a character of this side and level finds it."""
    continent: int
    side: int
    level: int

    def tolls(self, net):
        """The extra yards for each path of a network."""
        pixels, ends = _crossed(net, self.continent)
        strength = _strength(self)
        sums = list(accumulate((PRICES[strength[pixel]] for pixel in pixels), initial=0))
        tolls, first = [], 0
        for end, yards in zip(ends, net.L):
            tolls.append(round((sums[end] - sums[first]) / (end - first) * yards))
            first = end
        return tolls

    def along(self, path):
        """The extra yards for a whole walk."""
        (width, height), strength, total = size(self.continent), _strength(self), 0
        for p, q in zip(path, path[1:]):
            yards = math.dist(p, q)
            pixels = _pixels(cell(self.continent, *p), cell(self.continent, *q), yards, width, height)
            total += yards * sum(PRICES[strength[pixel]] for pixel in pixels) / len(pixels)
        return total


@lru_cache(maxsize=4)
def _strength(ground):
    """For each pixel, how many of the steps the creatures there reach."""
    from PIL import ImageChops
    image = picture(ground.continent, ground.side)
    assert image                # wary() has looked
    reached = [value >= ground.level for value in range(256)]
    return reduce(ImageChops.add, [band.point(reached) for band in image.split()]).tobytes()


@lru_cache(maxsize=32)
def _wary(net, ground):
    result = net.wary(ground)
    if net.guard:           # the player's own rules can have another price for each direction
        result.outward = result if net.outward is net else net.outward.wary(ground)
    return result


def wary(nets, side, level):
    """Networks that keep away from what is too strong for a character of this level: {continent: network}."""
    return {continent: _wary(net, Ground(continent, side, level)) if level and picture(continent, side) else net
            for continent, net in nets.items()}
