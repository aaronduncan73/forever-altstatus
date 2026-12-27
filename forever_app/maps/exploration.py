"""Which named areas a character has explored, and the shade over the rest.

The companion addon records the "Explore <zone>" criteria each character has met. The bundled
Legacy catalogue names each criterion's area, and OpenMap has that area's outline. Both use the
game's own names, so they are joined by zone and name.
"""
from collections import defaultdict
from functools import lru_cache
import re

from forever_app.legacy import legacy, legacydata
from forever_app.maps import travel, worldmap


def _plain(name):
    return re.sub(r"[^a-z]", "", re.sub(r"^the ", "", name.casefold()))


@lru_cache(maxsize=4)
def _join(pieces):
    """{criterion: (map ID, area name)} for every area that can be explored."""
    outlined, listed = defaultdict(dict), defaultdict(dict)
    for name, mid in pieces:
        outlined[mid][_plain(name)] = name
    for place in legacydata.catalogue()[0]["places"]:
        if place["kind"] == "explore":
            listed[place["zone"]][place["id"]] = _plain(place.get("name", ""))
    found = {}
    for mid, criteria in listed.items():
        left = dict(outlined[mid])
        missing = []
        for cid, name in criteria.items():
            if name in left:
                found[cid] = mid, left.pop(name)
            else:
                missing.append(cid)
        # A few areas carry two names, such as Ironforge and Gates of Ironforge. When a zone
        # has a single one left over on each side, they are the same area.
        if len(missing) == len(left) == 1:
            found[missing[0]] = mid, next(iter(left.values()))
    return found


def areas(om):
    return _join(tuple((name, mid) for name, mid, _ in om.subzones))


def recorded(state, who):
    """The criteria `who` has met, or None when the addon hasn't recorded them."""
    state = legacy.table(state)
    for name, ids in legacy.table(state.get("explored")).items():
        if isinstance(name, str) and who in (name, legacy.shown_name(state, name)):
            return {cid for cid, done in legacy.table(ids).items() if done is True}
    return None


def unexplored(om, state, who):
    """{(map ID, area name)} left to explore, or None when nothing is recorded for `who`."""
    seen = recorded(state, who)
    return None if seen is None else frozenset(area for cid, area in areas(om).items() if cid not in seen)


def summary(om, mid, left, who):
    """One line about a zone: how much is explored and, when little is left, what."""
    total = sum(zone == mid for zone, _ in areas(om).values())
    if not total:
        return ""
    if left is None:
        return f"No explored areas recorded for {who}. Log in with the companion addon, then log out."
    names = sorted(name for zone, name in left if zone == mid)
    line = f"{who} has explored {total - len(names)} of {total} areas"
    return line + (". Left: " + ", ".join(names) if 0 < len(names) <= 6 else "") + "."


@lru_cache(maxsize=8)
def _mask(pieces, left, bounds, size):
    from PIL import Image, ImageDraw, ImageFilter
    mask = Image.new("L", size)
    pen = ImageDraw.Draw(mask)
    # Explored outlines go last: where two overlap, the ground has been seen.
    for wanted, ink in ((True, 255), (False, 0)):
        for name, mid, continent in pieces:
            code = travel._OUTLINES.get((mid, name))
            if continent != bounds[0] or not code or ((mid, name) in left) != wanted:
                continue
            for loop in worldmap._loops(mid, code):
                pen.polygon([worldmap.project(bounds, *size, x, y) for _, x, y in loop], fill=ink)
    return mask.filter(ImageFilter.GaussianBlur(max(1, size[0] / 500)))


def shade(image, bounds, om, left):
    """Grey and darken the areas in `left`. Drawn on the artwork, under everything else."""
    from PIL import Image
    pieces = tuple((name, mid, spot[0]) for name, mid, spot in om.subzones)
    mask = _mask(pieces, left, bounds, image.size)
    if not mask.getbbox():
        return
    grey = image.convert("L").point(lambda v: v * 11 // 20)
    dark = Image.merge("RGB", (grey, grey, grey.point(lambda v: min(255, v + 10))))
    image.paste(dark.convert(image.mode), (0, 0), mask.point(lambda v: v * 4 // 5))
