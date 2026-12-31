"""Zones and entrances, and OpenMap's terrain tiles: an installed OpenMap's, else the copies
bundled in data/terrain."""
import math
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from forever_app.program import folders
from forever_app.saved import addonsource
from forever_altstatus.maps import towns

# Forever UI-map regions (continent, south, east, north, west) in world yards.
# Source: https://foreverwowmap.com/data/maps.js . Exclude city and indoor maps.
ZONES = {
    1411: ('Durotar', (1, -1716.667, -7250.0, 1808.333, -1962.5)),
    1412: ('Mulgore', (1, -3835.416, -3675.0, 266.666, 2479.167)),
    1413: ('The Barrens', (1, -5143.75, -7510.417, 1612.5, 2622.917)),
    1416: ('Alterac Mountains', (0, -366.667, -2016.667, 1500.0, 783.333)),
    1417: ('Arathi Highlands', (0, -2533.333, -4466.667, -133.333, -866.667)),
    1418: ('Badlands', (0, -7547.917, -4566.667, -5889.583, -2079.167)),
    1419: ('Blasted Lands', (0, -12800.0, -4591.667, -10566.666, -1241.667)),
    1420: ('Tirisfal Glades', (0, 825.0, -1485.417, 3837.5, 3033.333)),
    1421: ('Silverpine Forest', (0, -1133.333, -750.0, 1666.667, 3450.0)),
    1422: ('Western Plaguelands', (0, 500.0, -3883.333, 3366.667, 416.667)),
    1423: ('Eastern Plaguelands', (0, 825.0, -6558.334, 3691.667, -2256.25)),
    1424: ('Hillsbrad Foothills', (0, -1733.333, -2133.333, 400.0, 1066.667)),
    1425: ('The Hinterlands', (0, -1100.0, -5425.0, 1466.667, -1575.0)),
    1426: ('Dun Morogh', (0, -7160.417, -3122.917, -3877.083, 1802.083)),
    1427: ('Searing Gorge', (0, -7587.5, -2554.167, -6100.0, -322.917)),
    1428: ('Burning Steppes', (0, -8983.333, -3195.833, -7031.25, -266.667)),
    1429: ('Elwynn Forest', (0, -10254.166, -1935.417, -7939.583, 1535.417)),
    1430: ('Deadwind Pass', (0, -11533.333, -3333.333, -9866.666, -833.333)),
    1431: ('Duskwood', (0, -11516.666, -1866.667, -9716.666, 833.333)),
    1432: ('Loch Modan', (0, -6327.083, -4752.083, -4487.5, -1993.75)),
    1433: ('Redridge Mountains', (0, -10022.916, -3852.084, -8575.0, -1681.25)),
    1434: ('Stranglethorn Vale', (0, -15422.916, -4160.417, -11168.75, 2220.833)),
    1435: ('Swamp of Sorrows', (0, -11150.0, -4516.667, -9620.833, -2222.917)),
    1436: ('Westfall', (0, -11733.333, -483.333, -9400.0, 3016.667)),
    1437: ('Wetlands', (0, -4904.167, -4525.0, -2147.917, -389.583)),
    1438: ('Teldrassil', (1, 8437.5, -1277.083, 11831.25, 3814.583)),
    1439: ('Darkshore', (1, 3966.667, -3608.333, 8333.333, 2941.667)),
    1440: ('Ashenvale', (1, 829.167, -4066.667, 4672.917, 1700.0)),
    1441: ('Thousand Needles', (1, -6900.0, -4833.333, -3966.667, -433.333)),
    1442: ('Stonetalon Mountains', (1, -339.583, -1637.5, 2916.667, 3245.833)),
    1443: ('Desolace', (1, -2545.833, -262.5, 452.083, 4233.333)),
    1444: ('Feralas', (1, -7000.0, -1508.333, -2366.667, 5441.667)),
    1445: ('Dustwallow Marsh', (1, -5533.333, -6225.0, -2033.333, -975.0)),
    1446: ('Tanaris', (1, -10475.0, -7118.75, -5875.0, -218.75)),
    1447: ('Azshara', (1, 1960.417, -8347.916, 5341.667, -3277.083)),
    1448: ('Felwood', (1, 3300.0, -4108.333, 7133.333, 1641.667)),
    1449: ("Un'Goro Crater", (1, -8433.333, -3166.667, -5966.667, 533.333)),
    1450: ('Moonglade', (1, 6952.083, -3689.583, 8491.666, -1381.25)),
    1451: ('Silithus', (1, -8281.25, -945.834, -5958.334, 2537.5)),
    1452: ('Winterspring', (1, 3800.0, -7416.667, 8533.333, -316.667)),
    2482: ('Mount Hyjal', (1, 3989.583, -4395.834, 6304.166, -922.916)),
    2548: ('Riverglades', (0, -9700.0, -6741.666, -6466.666, -1891.666)),
    2652: ("Shen'dralas", (1, -3266.666, -25.0, -1900.0, 2025.0)),
    # UiMap 2521 is the world-linked Zephras map. 2665 is an unparented
    # duplicate without a usable zone art layer in the 2026-12-14 client.
    2521: ("Zephras Isle", (2991, 1247.917, -1331.25, 4956.25, 4231.25)),
    # Capital cities (UiMapAssignment, WoW Forever client 2026-12-13).
    1453: ('Stormwind City', (0, -9154.17, -14.584, -7995.83, 1722.92)),
    1454: ('Orgrimmar', (1, 1338.461, -5083.206, 2273.877, -3680.601)),
    1455: ('Ironforge', (0, -5096.846, -1504.216, -4569.241, -713.591)),
    1456: ('Thunder Bluff', (1, -1545.833, -527.083, -850.0, 516.667)),
    1457: ('Darnassus', (1, 9532.587, 1880.03, 10238.316, 2938.363)),
    1458: ('Undercity', (0, 1237.841, -86.182, 1877.945, 873.193)),
}


class MapFollower:
    """Debounce list picks only for the visible, list-owned drawer entry."""

    def __init__(self, timer, nav, redraw):
        self.timer = timer
        self.nav = nav
        self.redraw = redraw
        self.pending = None

    def top(self, source):
        stack = self.nav["stack"]
        if source and self.nav["open"] and stack:
            key = stack[-1][0]
            if len(key) == 6 and key[0] == "outdoor" and key[-1] == source:
                return stack[-1]
        return None

    def select(self, source, name):
        owner = self.top(source)
        if owner is None:
            return
        if self.pending is not None:
            self.timer.after_cancel(self.pending)
            self.pending = None
        _, zone, instance, who, _pick, _source = owner[0]
        if not name or name == (zone if source == "zone" else instance):
            return

        def latest():
            self.pending = None
            # Back or close/reopen may have rebuilt even an identical map.
            if self.top(source) is owner:
                self.redraw(**{source: name}, who=who, follow=source)

        self.pending = self.timer.after(150, latest)


def _terrain():
    """data/terrain beside the program (beside the .exe when built): OpenMap's
    terrain tiles, bundled (tools/make_terrain.py)."""
    return Path(folders.PROGRAM) / "data" / "terrain"


TERRAIN = _terrain()


def terrain_available(addons=None):
    """Whether the terrain view has tiles: an installed OpenMap's or the bundled ones."""
    return TERRAIN.is_dir() or bool(addons) and (
        Path(addons) / "OpenMap/Media/Textures/Forever/MapMiniLOD").is_dir()


# Questie AreaTable IDs 146 and 16169 have no UiMap. Keep both quest
# buckets distinct and resolve their parent only when choosing a map.
PARENT_MAPS = {"Stonewrought Dam": 1432, "Ashenvale Instance": 1440}
CITIES = range(1453, 1459)


def _letters(name):
    return "".join(filter(str.isalpha, name.casefold()))


_ZONE_IDS = {_letters(name): mid for mid, (name, _) in ZONES.items()}
_ZONE_IDS.update({_letters(name): mid for name, mid in PARENT_MAPS.items()})
_ZONE_IDS.update({_letters(name): _ZONE_IDS[_letters(zone)] for name, zone in towns.NAMES.items()})


@lru_cache(maxsize=1000)
def zone_id(name):
    """The map of a zone. Questie writes Un'Goro Crater and Shen'dralas without their apostrophes."""
    return _ZONE_IDS.get(_letters(name or ""))


def spelled(name):
    """A zone's name as the game writes it."""
    mid = zone_id(name)
    return name if mid is None or name in PARENT_MAPS else ZONES[mid][0]


def zone_at(c, X, Y):
    """The smallest zone of ZONES holding a world spot, or None."""
    best = None
    for map_id, (_name, (zc, south, east, north, west)) in ZONES.items():
        if zc == c and south <= X <= north and east <= Y <= west:
            area = (north - south) * (west - east)
            if best is None or area < best[0]:
                best = (area, map_id)
    return best and best[1]


def web_map(map_id, spot=None):
    base = "https://foreverwowmap.com/"
    if spot:
        x, y, label = spot
        return base + "#r=%dg:%.2f,%.2f:%s" % (map_id, x*100, y*100, quote_plus(label))
    return base + ("#r=%dg:50,50:Zone+centre" % map_id if map_id else "")


def entrance(journal_data, addons, name):
    """Prefer the journal's normalised pins. HandyNotes uses percentages."""
    def marker(row, label, scale):
        if not isinstance(row, dict) or type(row.get("mapID")) is not int:
            return None
        x, y = row.get("x"), row.get("y")
        if all(type(v) in (int, float) and 0 <= v <= scale for v in (x, y)):
            return row["mapID"], (x / scale, y / scale, name), label
        return None

    if journal_data:
        for path, pattern in (("Data/DungeonEntrances.lua", r"^local entrances = \{"),
                              ("Systems/Raids.lua", r"^    local ENTRANCES = \{")):
            for key, row in journal_data.literal(path, pattern).items():
                if isinstance(row, dict):
                    title = str(row.get("label", "")).removesuffix(" Entrance")
                    if addonsource.same_place(str(key), name) or addonsource.same_place(title, name):
                        result = marker(row, "ForeverDungeonJournal", 1)
                        if result:
                            return result
    if addons:
        path = addons / "HandyNotes_DungeonRaidLocations-Forever/Data/Entrances.lua"
        tables = addonsource._blocks(addonsource._read(path), r"^ns\.Entrances = \{")
        if tables:
            try:
                rows = addonsource._list(addonsource._table(tables[0][1]))
            except (TypeError, ValueError, IndexError, ZeroDivisionError):
                rows = []
            for row in rows:
                if isinstance(row, dict) and addonsource.same_place(str(row.get("name") or row.get("key")), name):
                    result = marker(row, "HandyNotes", 100)
                    if result:
                        return result
    return None, None, ""


# Entrances the addons don't list yet: name -> [(map ID, x, y in 0..1, where it's from)].
EXTRA_ENTRANCES = {
    # Barrow Deeps also opens in Winterspring (Wowhead guide comments, Dec 2026: the
    # guide's own coordinates are the quartermaster's).
    "Barrow Deeps": [(1452, 0.498, 0.471, "Winterspring entrance, from Wowhead comments")],
}


def entrances(journal_data, addons, name):
    """Every known entrance: [(map ID, (x, y, name), source)], the addons' first."""
    found = []
    first = entrance(journal_data, addons, name)
    if first[0] is not None:
        found.append(first)
    for key, extra in EXTRA_ENTRANCES.items():
        if addonsource.same_place(key, name):
            for map_id, x, y, source in extra:
                if not any(m == map_id and abs(s[0] - x) < 0.02 and abs(s[1] - y) < 0.02
                           for m, s, _src in found):
                    found.append((map_id, (x, y, name), source))
    return found


def render(addons, map_id, max_width=640):
    """Crop the Forever terrain minimap to a zone's full world-yard extent."""
    if map_id not in ZONES:
        return None
    image = render_bounds(addons, ZONES[map_id][1], None)
    if image is not None:
        from PIL import Image
        image.thumbnail((max_width, max_width), Image.Resampling.LANCZOS)
    return image


def render_bounds(addons, bounds, max_width=640):
    """Crop the Forever terrain minimap to (continent, south, east, north,
    west) in world yards, scaled to max_width (wider or narrower than the
    tiles; None keeps the tiles' own scale), or None without OpenMap's terrain."""
    sources = [(TERRAIN, "jpg")]
    if addons:
        sources.insert(0, (Path(addons) / "OpenMap/Media/Textures/Forever/MapMiniLOD", "tga"))
    sources = [(d, ext) for d, ext in sources if d.is_dir()]
    if not sources:
        return None
    directory, ext = sources[0]
    from PIL import Image
    continent, south, east, north, west = bounds
    # OpenMap's Close.lua ShowLOD: map columns run against world Y,
    # rows against world X. Each fine LOD tile covers four 1600/3-yard tiles.
    def pixel(yards):
        return round((32 - yards / (1600 / 3)) * 64)
    left, top, right, bottom = pixel(west), pixel(north), pixel(east), pixel(south)
    image = Image.new("RGBA", (right - left, bottom - top))
    for row in range(top // 256, math.ceil(bottom / 256)):
        for col in range(left // 256, math.ceil(right / 256)):
            path = directory / f"{continent}_4_{col}_{row}.{ext}"
            if path.is_file():
                with Image.open(path) as tile:
                    if tile.size != (256, 256):
                        return None
                    image.paste(tile.convert("RGBA"), (256 * col - left, 256 * row - top))
    if image.getbbox() is None:
        return None
    if not max_width:
        return image
    height = max(1, round(image.height * max_width / image.width))
    return image.resize((max_width, height), Image.Resampling.LANCZOS)


def extent(continent):
    """Union of the UI rectangles in world yards, without the continent's ocean."""
    boxes = [b for _, b in ZONES.values() if b[0] == continent]
    if not boxes:
        raise ValueError("No outdoor maps on this continent")
    return (continent, min(b[1] for b in boxes), min(b[2] for b in boxes),
            max(b[3] for b in boxes), max(b[4] for b in boxes))


LAND_ORIGIN = {0: (1280, 1280), 1: (0, 0)}    # see tools/make_landmask.py


@lru_cache(maxsize=4)
def _coast(continent):
    from PIL import Image
    path = Path(folders.PROGRAM) / "data/landmask" / f"land{continent}.png"
    if continent not in LAND_ORIGIN or not path.is_file():
        return None
    with Image.open(path) as image:
        return image.convert("L")


def land_mask(bounds, W, H):
    """The bundled coastline (data/landmask) cropped to the view and scaled
    to W x H: 255 land, 0 sea. None when it isn't there."""
    c, south, east, north, west = bounds
    coast = _coast(c)
    if coast is None:
        return None
    from PIL import Image, ImageFilter

    def pixel(yards):
        return (32 - yards / (1600 / 3)) * 64

    ox, oy = LAND_ORIGIN[c]
    box = (pixel(west) - ox, pixel(north) - oy, pixel(east) - ox, pixel(south) - oy)
    part = coast.transform((max(1, W // 2), max(1, H // 2)), Image.Transform.EXTENT, box,
                           Image.Resampling.BILINEAR)
    part = part.resize((W, H), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(1.5))
    return part.point([255 * (value > 127) for value in range(256)])
