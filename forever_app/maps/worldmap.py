"""Questing atlas. Build data and Pillow images on the serial map worker."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from forever_app.dungeons import instanceref, journal
from forever_app.equipment import gearplan
from forever_app.maps import maplayers, outdoor, travel
from forever_app.program import errlog
from forever_app.saved import addonsource
from forever_altstatus.quests import experience
from forever_altstatus.screen import dense, ordinary


NAMES = {1: "Kalimdor", 0: "Eastern Kingdoms"}
CITIES = outdoor.CITIES
BY_NAME = {addonsource.place_key(name): mid for mid, (name, _) in outdoor.ZONES.items()}
COLOURS = {"In range": "#7ee8a4", "Can do": "#ffd276", "Too high": "#ff8982",
           "No XP": "#b3b6bb", "All": "#f6e8bd"}
# Generated 2026-12-14 by tools/make_world_bands.py from QuestieDB (both factions).
# (Full estimate, recommendation). Deadwind Pass uses ZoneInfoForever 1.11.3.
OFFLINE = {
    1411: ((3, 12), (3, 12)), 1412: ((4, 14), (4, 14)),
    1413: ((10, 25), (10, 20)), 1416: ((33, 40), (33, 40)),
    1417: ((33, 42), (33, 42)), 1418: ((37, 50), (37, 45)),
    1419: ((50, 60), (50, 60)), 1420: ((4, 12), (4, 12)),
    1421: ((10, 22), (10, 20)), 1422: ((53, 60), (53, 60)),
    1423: ((55, 60), (55, 60)), 1424: ((24, 40), (24, 34)),
    1425: ((43, 51), (43, 51)), 1426: ((4, 13), (4, 13)),
    1427: ((47, 52), (47, 52)), 1428: ((52, 60), (52, 60)),
    1429: ((2, 10), (2, 10)), 1430: ((55, 60), None),
    1431: ((22, 35), (22, 32)), 1432: ((10, 20), (10, 20)),
    1433: ((15, 26), (15, 25)), 1434: ((34, 47), (35, 45)),
    1435: ((35, 55), (35, 45)), 1436: ((10, 19), (10, 19)),
    1437: ((21, 31), (21, 31)), 1438: ((4, 12), (4, 12)),
    1439: ((12, 21), (12, 21)), 1440: ((20, 30), (20, 30)),
    1441: ((27, 43), (28, 38)), 1442: ((18, 28), (18, 28)),
    1443: ((33, 40), (33, 40)), 1444: ((43, 50), (43, 50)),
    1445: ((35, 60), (35, 45)), 1446: ((45, 60), (45, 54)),
    1447: ((48, 58), (48, 58)), 1448: ((52, 57), (52, 57)),
    1449: ((52, 55), (52, 55)), 1450: ((55, 60), None),
    1451: ((57, 60), (57, 60)), 1452: ((54, 60), (54, 60)),
    1453: ((15, 60), None), 1454: ((15, 60), None),
    1455: ((30, 60), None), 1456: ((15, 60), None),
    1457: ((10, 60), None), 1458: ((15, 60), None),
    2482: ((56, 60), (56, 60)), 2521: ((4, 12), (4, 12)),
    2548: ((38, 44), (38, 44)), 2652: ((42, 45), (42, 45)),
}


def percentiles(levels):
    """Nearest ranks at 10% and 90%. Keep the full span for tiny samples."""
    values = sorted(v for v in levels if 0 < v <= experience.MAX_LEVEL)
    if not values:
        return None
    n = len(values)
    if n < 10:
        return values[0], values[-1]
    return values[(n - 1) // 10], values[(9 * n - 1) // 10]


def recommended(levels):
    """Densest span of at most ten levels apart inside the full estimate.

    Prefer the centre nearest the sample median on ties, then lower levels.
    Never stretch either endpoint beyond a level that actually occurs.
    """
    values = sorted(v for v in levels if 0 < v <= experience.MAX_LEVEL)
    if len(values) < 10:
        return None
    low, high = percentiles(values)
    if high - low <= 10:
        return low, high
    centre = values[(len(values)-1)//2] + values[len(values)//2]
    best = None
    start = 0
    for end, last in enumerate(values):
        if last < low or last > high:
            continue
        while values[start] < low or last - values[start] > 10:
            start += 1
        first = values[start]
        score = (start - end, abs(first + last - centre), first, last)
        if best is None or score < best:
            best = score
    return best[2:]


def samples(zx, horde=None):
    """Distinct eligible quest title/level pairs grouped by outdoor map."""
    levels = defaultdict(dict)
    mask = gearplan.RACE_BIT["Horde" if horde else "Alliance"]
    for qid, q in zx.quests().items():
        if q["repeatable"] or q["special"] or not q["starter"]:
            continue
        # Ignore class errands and zero-XP turn-ins where XP data is present.
        if q["classes"] or (zx.base_xp and not zx.base_xp.get(qid, (0, 0))[1]):
            continue
        mid = BY_NAME.get(addonsource.place_key(zx.zone_name(zx.top_zone(q["zone"]))))
        if mid is None:
            continue
        if horde is not None and ((q["races"] and not q["races"] & mask)
                                  or zx.db.other_faction(qid, horde)):
            continue
        # Same-title chain steps at one level (e.g. Sweet Amber) count once.
        levels[mid][q["name"], q["level"]] = q["level"]
    return {mid: list(rows.values()) for mid, rows in levels.items()}


def profiles(zx, horde=None):
    return {mid: (band, None if mid in CITIES else recommended(values))
            for mid, values in samples(zx, horde).items() if (band := percentiles(values))}


def ranges(zx, horde=None):
    """The original full estimates remain available to callers."""
    return {mid: pair[0] for mid, pair in profiles(zx, horde).items()}


def span(band):
    low, high = band
    return str(low) if low == high else f"{low}–{high}"


def fit(band, level, left, above=3):
    """No XP means none in the current Zones window, not necessarily completed."""
    if not level or left is None:
        return "All"
    if not left:
        return "Too high" if band and level + above < band[0] else "No XP"
    if not band:
        return "All"
    return "In range" if band[0] <= level <= band[1] else "Can do"


@dataclass(frozen=True)
class Zone:
    mid: int
    band: tuple | None
    status: str
    count: int | None
    xp: int
    recommended: tuple | None = None
    skills: str = ""

    @property
    def name(self):
        return outdoor.ZONES[self.mid][0]

    @property
    def span(self):
        if self.mid in CITIES:
            return "City"
        return span(self.recommended) if self.recommended else "Sparse"

    def details(self):
        label = f"{self.name}  {self.span}"
        if self.skills:
            label += " · " + self.skills
        if self.band and self.band != self.recommended:
            label += f" · full {span(self.band)}"
        if self.count is not None:
            noun = "quest" if self.count == 1 else "quests"
            label += f"  ·  {self.count} {noun}  ·  {self.xp:,} XP"
        return label


class Atlas:
    """One per account refresh. Never touch Tk from this object."""
    def __init__(self, addons, plan=None, quests=None):
        """`plan` and `quests` are the shared quest data (referencedata), if it could be read."""
        self.addons = Path(addons) if addons else None
        self.om = travel.OpenMap(self.addons)
        self.plan, self.zx = plan, quests
        self.bands = {}
        self.doors = None

    def zones(self, who, row, above):
        zx = self.zx
        race = row.get("race")
        side = race in gearplan.HORDE_RACES if race in gearplan.RACE_BIT else None
        remaining = None
        if zx:
            for faction in (None, side):
                if faction not in self.bands:
                    self.bands[faction] = profiles(zx, faction)
            if row:
                done = self.plan.completed.get(who, set())
                found = zx.for_character(row["class"], race, row["level"], row.get("xp") or 0,
                                         done, above=above)
                remaining = {BY_NAME.get(addonsource.place_key(z["zone"])): z for z in found
                             if gearplan._place_key(z["zone"]) not in self.plan.instance_zones}
        result = {}
        for mid in outdoor.ZONES:
            band, pick = (self.bands.get(side, {}).get(mid) or self.bands.get(None, {}).get(mid)
                          or OFFLINE.get(mid, (None, None)))
            z = (remaining or {}).get(mid, {})
            count = len(z.get("quests", ())) if remaining is not None else None
            status = fit(pick or band, row.get("level"), count, above)
            if not pick and status in ("In range", "Too high"):
                status = "Can do" if count else "No XP"
            result[mid] = Zone(mid, band, status, count, z.get("xp", 0), pick)
        return result

    def entrances(self):
        """Use only instances we can open. Keep wing names and multiple doors."""
        if self.doors is not None:
            return self.doors
        addon = None
        if self.addons:
            path = self.addons / addonsource.FOLDER
            if path.is_dir():
                try:
                    addon = journal.Journal(str(path))
                except Exception:
                    errlog.note()
        names = list(addon.order) if addon else []
        for d in self.plan.dungeons if self.plan else ():
            if not d["raid"] and not any(addonsource.same_place(n, d["name"]) for n in names):
                names.append(d["name"])
        raids = [row[0] for row in instanceref.RAIDS.values()]
        result = []
        for name in names + raids:
            raid = name in raids
            points = [travel.to_world(mid, x, y) for mid, (x, y, _), _src
                      in outdoor.entrances(addon, self.addons, name) if mid in outdoor.ZONES]
            if not points and self.zx:
                for key, doors in self.zx.entrances.items():
                    if addonsource.same_place(name, key):
                        for zone, x, y in doors:
                            mid = BY_NAME.get(addonsource.place_key(self.zx.zone_name(zone)))
                            if mid and 0 <= x <= 100 and 0 <= y <= 100:
                                points.append(travel.to_world(mid, x / 100, y / 100))
            if not points:
                points = [spot for title, spot, is_raid, *_ in self.om.instances
                          if raid == is_raid and addonsource.same_place(title, name)]
            result.extend((spot, name, raid) for spot in points)
        self.doors = result
        return result


def project(bounds, width, height, x, y):
    _, south, east, north, west = bounds
    return round(width * (west - y) / (west - east)), round(height * (north - x) / (north - south))


def ownership(size, polygons, areas):
    """One hit raster shared with drawing. Smaller UI footprints win overlaps."""
    from PIL import Image, ImageDraw
    hits = Image.new("I", size)
    draw = ImageDraw.Draw(hits)
    for mid in sorted(polygons, key=lambda k: (-areas[k], k)):
        for points in polygons[mid]:
            draw.polygon(points, fill=mid)
    return hits


@lru_cache(maxsize=1500)
def _loops(mid, code):
    return travel.outline(mid, code)


def geometry(om, bounds, width, height):
    """Explore supplies subzones. Merge them before drawing the border."""
    shapes = defaultdict(list)
    areas = {}
    for name, mid, spot in om.subzones:
        code = travel._OUTLINES.get((mid, name))
        if not code or spot[0] != bounds[0]:
            continue
        for loop in _loops(mid, code):
            shapes[mid].append([project(bounds, width, height, x, y) for _, x, y in loop])
    for mid, (_, (c, s, e, n, w)) in outdoor.ZONES.items():
        if c != bounds[0]:
            continue
        areas[mid] = (n - s) * (w - e)
        if mid in CITIES and not shapes[mid]:
            # Explore has no city polygons. Use each city's own UI frame.
            shapes[mid].append([project(bounds, width, height, x, y)
                                for x, y in ((n, w), (n, e), (s, e), (s, w))])
    return ownership((width, height), shapes, areas)


def fill_gaps(regions, land, reach=0.04):
    """Explore's subzone shapes leave unexplored land between them. Let the
    nearest zone claim that land (within a short reach), so clicks and tints
    cover the whole zone, and clear the sea."""
    from PIL import ImageChops, ImageFilter
    sea = ImageChops.invert(land)
    regions = regions.copy()
    regions.paste(0, (0, 0, *regions.size), sea)
    steps = max(1, round(max(regions.size) * reach / 2))
    for _ in range(steps):
        # Mode "I" point() only scales; clip to 8 bits first (zone ids are > 0).
        empty = regions.convert("L").point(lambda v: 255 if v == 0 else 0)
        empty = ImageChops.multiply(empty, land)
        if not empty.getbbox():
            break
        grown = regions.filter(ImageFilter.MaxFilter(5))
        regions.paste(grown, (0, 0), empty)
    return regions


@dataclass
class Page:
    image: object
    style: str
    regions: object
    labels: dict
    markers: list

    def hit(self, x, y):
        if not (0 <= x < self.image.width and 0 <= y < self.image.height):
            return None
        pin = maplayers.hit(self.image, x, y)
        if pin:
            return ("character", pin)
        for cx, cy, doors in self.markers:
            if (cx - x) ** 2 + (cy - y) ** 2 <= dense(8) ** 2:
                return ("doors", doors)
        for key, (l, t, r, b) in self.labels.items():
            if l <= x <= r and t <= y <= b:
                return key
        if self.regions:
            mid = self.regions.getpixel((x, y))
            if mid:
                return ("zone", mid)
        return None


def _markers(doors, bounds, width, height):
    clusters = []
    for (c, x, y), name, raid in doors:
        if c != bounds[0]:
            continue
        a, b = project(bounds, width, height, x, y)
        if not (0 <= a < width and 0 <= b < height):
            continue
        for cx, cy, entries in clusters:
            if (a - cx) ** 2 + (b - cy) ** 2 < dense(17) ** 2:
                if (name, raid) not in entries:
                    entries.append((name, raid))
                break
        else:
            clusters.append((a, b, [(name, raid)]))
    return clusters


def _anchor(mask, bounds, mid):
    """Choose an interior sample nearest the mean, avoiding offshore labels."""
    w, h = mask.size
    left, top, right, bottom = mask.getbbox() or (0, 0, 0, 0)
    pixels = mask.load()
    step = max(1, w // 100)
    samples = [(x, y) for x in range(left, right, step) for y in range(top, bottom, step)
               if pixels[x, y]]
    if not samples:
        return project(bounds, w, h, *travel.to_world(mid, .5, .5)[1:])
    ax = sum(x for x, _ in samples) / len(samples)
    ay = sum(y for _, y in samples) / len(samples)
    return min(samples, key=lambda p: (p[0] - ax) ** 2 + (p[1] - ay) ** 2)


def _place(size, anchor, width, height, taken):
    """Nearest free label rectangle. Reserve all entrance targets first."""
    x, y = anchor
    left = min(size[0] - width - 2, max(2, x - width // 2))
    top = min(size[1] - height - 2, max(2, y - height // 2))
    for d in range(0, max(size), 4):
        for dx in range(-d, d + 1, 4):
            for dy in (d - abs(dx), abs(dx) - d):
                l, t = left + dx, top + dy
                r, b = l + width, t + height
                if l < 1 or t < 1 or r >= size[0] or b >= size[1]:
                    continue
                if all(r + 2 < a or l > c + 2 or b + 2 < q or t > v + 2 for a, q, c, v in taken):
                    return l, t, r, b
    return None


def _caption(z, enabled):
    if z.mid in CITIES:
        return (z.name.removesuffix(" City"), "City") if "cities" in enabled else ("", "")
    levels = z.span if "levels" in enabled else ""
    if "gathering" in enabled and z.skills:
        levels = (levels + "  " + z.skills).strip()
    return z.name if "zones" in enabled else "", levels


def _names(page, zones, anchors, enabled):
    """Overview: zone and city names with their levels, like a poster map.
    Names that would overlap are left out; the continent page shows them all."""
    from PIL import ImageDraw
    draw = ImageDraw.Draw(page.image)
    size, stroke = max(10, min(13, ordinary(page.image.width) // 24)), dense(2)
    big, small = travel._font(dense(size), True), travel._font(dense(size - 1))
    show_levels = page.image.width >= dense(240)  # too cramped below that: the hover has them
    taken = []
    order = sorted(anchors, key=lambda m: (m not in CITIES, -outdoor_area(m, page)))
    for mid in order:
        z = zones[mid]
        name, levels = _caption(z, enabled)
        if not name and not levels:
            continue
        if mid in CITIES or (name and not show_levels):
            levels = ""
        if not name:
            name, levels = levels, ""
        width = round(max(draw.textlength(name, font=big),
                          draw.textlength(levels, font=small) if levels else 0)) + 4
        height = big.size + (small.size + 1 if levels else 0) + 2
        x, y = anchors[mid]
        box = (x - width // 2, y - height // 2, x + width // 2, y + height // 2)
        l, t, r, b = box
        if (l < 1 or t < 1 or r >= page.image.width or b >= page.image.height
                or any(not (r + 2 < a or l > c + 2 or b + 2 < q or t > v + 2)
                       for a, q, c, v in taken)):
            continue
        taken.append(box)
        fill = "#ffd56a" if mid in CITIES else "#fff1cf"
        draw.text((x, t + 1), name, anchor="mt", font=big, fill=fill,
                  stroke_width=stroke, stroke_fill="#1a1208")
        if levels:
            draw.text((x, t + 2 + big.size), levels, anchor="mt", font=small,
                      fill=COLOURS[z.status] if z.status != "All" else "#e9d9b0",
                      stroke_width=stroke, stroke_fill="#1a1208")
    return taken


def outdoor_area(mid, page):
    """Bigger zones claim their label space first."""
    _, (_, s, e, n, w) = outdoor.ZONES[mid]
    return abs((n - s) * (w - e))


def _annotate(page, zones, anchors, enabled):
    from PIL import ImageDraw
    draw = ImageDraw.Draw(page.image)
    font = travel._font(dense(min(15, max(10, ordinary(page.image.width) // 32))), True)
    mark, thin, corner = dense(8), dense(2), dense(4)
    taken = [(x-mark, y-mark, x+mark, y+mark) for x, y, _ in page.markers]
    labels = []
    for mid in sorted(anchors, key=lambda m: (m not in CITIES, -len(zones[m].name))):
        z = zones[mid]
        x, y = anchors[mid]
        title = "  ".join(filter(None, _caption(z, enabled)))
        if not title:
            continue
        box = _place(page.image.size, (x, y), round(draw.textlength(title, font=font)) + dense(10),
                     font.size + dense(6), taken)
        if not box:
            continue  # The linked index always offers every zone.
        taken.append(box)
        page.labels["zone", mid] = box
        l, t, r, b = box
        if not (l <= x <= r and t <= y <= b):
            line = (x, y, min(max(l, x), r), min(max(t, y), b))
            draw.line(line, fill="#12202c", width=dense(3))
            draw.line(line, fill="#f8e6b7", width=dense(1))
            draw.ellipse((x-thin, y-thin, x+thin, y+thin), fill="#ffefb8", outline="#12202c")
        labels.append((box, title, z))
    for box, title, z in labels:
        l, t, r, b = box
        draw.rounded_rectangle(box, corner, fill="#172430", outline="#ecbd6d" if z.mid in CITIES else "#536575")
        draw.text(((l+r)//2, (t+b)//2), title, anchor="mm", font=font, fill=COLOURS[z.status])
    for x, y, entries in page.markers:
        colour = "#ffbd4a" if any(raid for _, raid in entries) else "#cf99ff"
        if len(entries) > 1:
            draw.rounded_rectangle((x-mark, y-mark, x+mark, y+mark), radius=dense(5), fill=colour,
                                   outline="#211138", width=thin)
            draw.text((x, y), str(len(entries)), font=travel._font(dense(11), True),
                      anchor="mm", fill="#1b1830")
        else:
            draw.polygon([(x, y-mark), (x+mark, y), (x, y+mark), (x-mark, y)], fill=colour,
                         outline="#211138", width=thin)


def _pixels(picture) -> Any:
    """Every pixel in turn. Newer versions of Pillow have another name for it."""
    return (getattr(picture, "get_flattened_data", None) or picture.getdata)()


def _continent(atlas, c, zones, width, style, art, preview=False, pins=(), enabled=None):
    from PIL import Image, ImageChops, ImageFilter
    bounds = outdoor.extent(c)
    _, s, e, n, w = bounds
    height = round(width * (n - s) / (w - e))
    size = width, height
    land = outdoor.land_mask(bounds, width, height)
    base = Image.new("RGBA", size, "#234456")
    if land:
        base.paste("#dac597", (0, 0, width, height), land)
    actual = "clean"
    try:
        if style == "game" and art:
            picture = art(c, bounds, width)
            base.alpha_composite(picture)
            actual = "game"
        elif style == "terrain" and land:
            picture = outdoor.render_bounds(atlas.addons, bounds, width)
            if picture:
                picture = picture.resize(size)
                # Some installations have only a few tiles. Never call that
                # coverage of the whole continent.
                missing = ImageChops.subtract(land, picture.getchannel("A"))
                if not any(missing.histogram()[128:]):
                    # OpenMap's ocean tiles have visible black cut-offs.
                    base.paste(picture, (0, 0), land)
                    actual = "terrain"
    except Exception:
        errlog.note()
    regions = geometry(atlas.om, bounds, width, height)
    if land:
        regions = fill_gaps(regions, land)
    ids = {mid: i for i, mid in enumerate(outdoor.ZONES, 1)}
    coverage = Image.new("L", size)
    coverage.putdata([ids.get(mid, 0) for mid in _pixels(regions)])
    anchors = {}
    thickness = dense(3 if width < dense(600) else 5) | 1       # odd, as the filter needs it
    for mid, (_, box) in outdoor.ZONES.items():
        if box[0] != c:
            continue
        mask = coverage.point([255 if i == ids[mid] else 0 for i in range(256)])
        anchors[mid] = _anchor(mask, bounds, mid)
        rect = mask.getbbox()
        if not rect:
            continue
        # Erode only this zone's footprint, plus a border of empty pixels.
        l, t, r, b = rect
        rect = l - 2, t - 2, r + 2, b + 2
        mask = mask.crop(rect)
        z = zones[mid]
        if actual == "clean" or z.status != "All":
            colour = travel.LAND_TONES[mid % len(travel.LAND_TONES)] if z.status == "All" else COLOURS[z.status]
            alpha = (205 if z.status == "All" else 155) if actual == "clean" else 52
            base.paste(colour, rect, mask.point(lambda x: alpha if x else 0))
        if actual == "game":
            continue  # the game's own art already draws its borders
        edge = ImageChops.subtract(mask, mask.filter(ImageFilter.MinFilter(thickness)))
        base.paste("#5d4936" if actual == "clean" else "#554331", rect, edge)
    if land and actual == "clean":
        coast = land.filter(ImageFilter.FIND_EDGES)
        base.paste("#544939", (0, 0, width, height), coast)
    page = Page(base, actual, regions, {}, [])
    if enabled is None:
        enabled = maplayers.layers({}, "world")
    if not preview:
        doors = (d for d in atlas.entrances() if ("raids" if d[2] else "dungeons") in enabled)
        page.markers = _markers(doors, bounds, width, height)
        _annotate(page, zones, anchors, enabled)
        taken = list(page.labels.values())
    else:
        taken = _names(page, zones, anchors, enabled)
    maplayers.draw(base, bounds, pins, enabled, taken)
    return page


def render(atlas, continent, zones, width, style="clean", art=None, pins=(), enabled=None):
    """Return only Pillow data. Tk widgets live on the caller's UI thread."""
    from PIL import Image, ImageDraw
    if continent is not None:
        return _continent(atlas, continent, zones, width, style, art, False, pins, enabled)
    gap, foot = dense(8), dense(36)             # between the two, and for the name under each
    half = (width - gap) // 2
    pages = [_continent(atlas, c, zones, half, style, art, True, pins, enabled) for c in NAMES]
    height = max(p.image.height for p in pages) + foot + dense(6)
    image = Image.new("RGBA", (width, height), "#171e27")
    draw = ImageDraw.Draw(image)
    labels = {}
    for i, (c, page) in enumerate(zip(NAMES, pages)):
        left = i * (half + gap)
        if page.style != "game":
            draw.rectangle((left, 0, left + half - 1, height - foot - 1), fill="#234456")
        top = (height - foot - page.image.height) // 2
        image.alpha_composite(page.image, (left, top))
        for (x, y, r, b), pin in page.image.info.get("pin_hits", ()):
            image.info.setdefault("pin_hits", []).append(((x+left, y+top, r+left, b+top), pin))
        rect = left, 0, left + half - 1, height - 1
        draw.rectangle(rect, outline="#84704c")
        draw.text((left + half // 2, height - foot // 2), NAMES[c], anchor="mm",
                  font=travel._font(min(dense(16), half // 11), True), fill="#ffdc92")
        labels["continent", c] = rect
    actual = pages[0].style if pages[0].style == pages[1].style else "mixed"
    return Page(image, actual, None, labels, [])
