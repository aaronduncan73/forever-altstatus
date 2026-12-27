"""Which zone owns each point of a continent. Fixed to the world, so a place keeps the
same artwork and border at every zoom, in either direction of a walk."""
from functools import lru_cache
from pathlib import Path

from forever_app.maps import outdoor, travel
from forever_app.program import folders

ROOT = Path(folders.PROGRAM) / "data/zoneborders"
FIRST = 1400            # the pictures store map ID minus this
NEW = {2482: 200, 2521: 201, 2548: 202, 2652: 203}      # Forever's own zones, whose IDs don't fit
_STORED = {value: mid for mid, value in NEW.items()}
SOFT = 2                # rounds the outlines' corners, in stored pixels
INK = "#3b2612"


def stored(mid):
    """The pixel value for a zone's map ID."""
    return NEW.get(mid) or mid - FIRST


def map_id(value: int) -> int:
    return _STORED.get(value) or value + FIRST


@lru_cache(maxsize=4)
def territory(continent):
    """The stored picture, or None for a continent without one."""
    from PIL import Image
    try:
        with Image.open(ROOT / f"{continent}.png") as image:
            return image.convert("L")
    except (OSError, ValueError):
        return None


def owner(continent, north, west) -> int | None:
    """The map ID of the zone holding a world spot, by its real outline. None at sea or off the map."""
    owners = territory(continent)
    if owners is None:
        return None
    _, s, e, n, w = outdoor.extent(continent)
    x, y = int((w - west) * owners.width / (w - e)), int((n - north) * owners.height / (n - s))
    value = owners.getpixel((x, y)) if 0 <= x < owners.width and 0 <= y < owners.height else 0
    return map_id(value) if value and isinstance(value, int) else None


def zone_of(spot) -> int | None:
    """The map ID of the city or zone at a world spot, by the name the game gives it. None off every map. The cities go
    first: their streets lie across the outlines of the zones around them."""
    inside = travel.zone_at(*spot)
    return inside if inside in outdoor.CITIES else owner(*spot) or inside


def _shares(bounds, size):
    """Yield (map ID, how strongly it holds each pixel) for the zones in view."""
    from PIL import Image, ImageFilter
    owners = territory(bounds[0])
    if owners is None:
        return
    _, south, east, north, west = bounds
    _, s, e, n, w = outdoor.extent(bounds[0])
    kx, ky = owners.width / (w - e), owners.height / (n - s)
    left, top, right, bottom = (w - west) * kx, (n - north) * ky, (w - east) * kx, (n - south) * ky
    edge = SOFT * 3
    x, y = int(left) - edge, int(top) - edge
    part = owners.crop((x, y, int(right) + edge + 1, int(bottom) + edge + 1))
    extent = left - x, top - y, right - x, bottom - y
    for value, count in enumerate(part.histogram()):
        if value and count:
            mask = part.point([255 if i == value else 0 for i in range(256)])
            mask = mask.filter(ImageFilter.GaussianBlur(SOFT))
            yield map_id(value), mask.transform(size, Image.Transform.EXTENT, extent, Image.Resampling.BICUBIC)


def footprints(bounds, size):
    """(map ID, mask) in a fixed order. Neighbours overlap a little, so no gap shows."""
    ramp = [max(0, min(255, round((i / 255 - .2) / .13 * 255))) for i in range(256)]
    return [(mid, share.point(ramp)) for mid, share in _shares(bounds, size)]


def draw(image, bounds):
    """A thin line where two zones meet on land."""
    from PIL import Image, ImageChops, ImageFilter
    lines = Image.new("L", image.size)
    owned = Image.new("L", image.size)
    for _, share in _shares(bounds, image.size):
        mask = share.point(lambda v: 255 if v >= 128 else 0)
        owned = ImageChops.lighter(owned, mask)
        lines = ImageChops.lighter(lines, ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(3))))
    # Where a zone meets nothing there is no border to show.
    inner = owned.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(9))
    lines = ImageChops.multiply(lines, inner)
    land = travel.land_mask(bounds, *image.size)
    if land:
        lines = ImageChops.multiply(lines, land)
    image.paste(INK, (0, 0), lines.point(lambda v: v * 4 // 5))
