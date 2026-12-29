"""Offline game artwork. Build and use Maps on the map worker only."""
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
import os
from pathlib import Path
import re
import stat
import struct
import zlib
from tempfile import NamedTemporaryFile

from forever_app.maps import gamecasc, mapdb, outdoor, zoneborders
from forever_app.program import errlog, safefile


# Numeric floor anchors cross-checked against OpenMap Forever v0.8.17
# Data/Forever/DungeonMaps.lua and the Forever root. No map files packaged.
# Each value is the first FileDataID of each floor, in display order.
FLOORS = {
    "Ragefire Chasm": (449736,),
    "Wailing Caverns": (448454,),
    "The Deadmines": (449591, 449603),
    "Shadowfang Keep": (448226, 448238, 448250, 448262, 448274, 448286, 448298),
    "Blackfathom Deeps": (447578, 447590, 447602),
    "The Stockade": (455959,),
    "Gnomeregan": (449580, 449628, 449640, 449652),
    "Razorfen Kraul": (448106,),
    "Scarlet Monastery: Graveyard": (449760,),
    "Scarlet Monastery: Library": (449772,),
    "Scarlet Monastery: Armory": (449784,),
    "Scarlet Monastery: Cathedral": (449796,),
    "Razorfen Downs": (448094,),
    "Uldaman": (448430, 448442),
    "Zul'Farrak": (449820,),
    "Maraudon": (449676, 449688),
    "Sunken Temple": (452514,),
    "Blackrock Depths": (447638, 447650),
    "Dire Maul: East": (449556, 449568),
    "Dire Maul: West": (449520, 449532, 449544),
    "Dire Maul: North": (449508,),
    "Lower Blackrock Spire": (447662, 447674, 447686, 447698, 447710, 447722),
    "Upper Blackrock Spire": (447734,),
    "Stratholme: Living": (448322,),
    "Stratholme: Undead": (448334,),
    "Scholomance": (5332424, 5332436, 5332448, 5332460),   # the original school, not the later redesign
    "Onyxia's Lair": (448070,),
}


PREFERENCES = {
    "game": ("game", "journal", "atlas", "own"),
    "journal": ("journal", "own", "atlas", "game"),
    "atlas": ("atlas", "journal", "own", "game"),
}


def outdoor_style(settings):
    return settings.get("map_style", "game")


def preference(settings, journal=True):
    """Whose dungeon maps come first. Without the Dungeon Journal's marks the game's have no bosses on them, and Atlas's do."""
    return settings.get("map_prefer", "game" if journal else "atlas")


def floor_tiles(first):
    # IDs follow lexical filename order (1, 10, 11, 12, 2, ...).
    offsets = (0, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2, 3)
    return {divmod(i, 4): first + (47 if first == 449580 and i == 8 else delta)
            for i, delta in enumerate(offsets)}


def texture(blob):
    """Use Pillow's native block decoder for BLP2 DXT imagery."""
    from PIL import Image
    if blob[:4] != b"BLP2" or len(blob) < 148:
        raise ValueError("Unknown map texture")
    w, h = struct.unpack_from("<II", blob, 12)
    if not (0 < w <= 512 and 0 < h <= 512):
        raise ValueError("Unexpected map tile dimensions")
    if blob[8] == 2 and blob[10] in (0, 1, 7):
        start = struct.unpack_from("<I", blob, 20)[0]
        length = struct.unpack_from("<I", blob, 84)[0]
        codec = {0: 1, 1: 2, 7: 3}[blob[10]]
        try:
            tile = Image.frombytes("RGBA", (w, h), bytes(blob[start:start+length]), "bcn", (codec,))
            if not blob[9]:
                tile.putalpha(255)
            return tile
        except (ValueError, OSError):
            pass
    with Image.open(BytesIO(blob)) as image:
        return image.convert("RGBA")


def stitch(reader, tiles, width, height):
    from PIL import Image
    if not (0 < width <= 2048 and 0 < height <= 2048):
        raise ValueError("Unexpected map layer dimensions")
    picture = Image.new("RGBA", (width, height))
    for y in range(0, height, 256):
        for x in range(0, width, 256):
            tile = texture(reader.read(tiles[y // 256, x // 256]))
            picture.paste(tile, (x, y))
    return picture


CACHE_VERSION = "v1"


@dataclass
class CacheFolder:
    folder: Path
    build: str
    locale: str
    current: bool
    count: int = 0
    size: int = 0


@dataclass
class CacheInfo:
    folders: list
    active: Path | None
    incomplete: bool = False
    removed: int = 0


def _linked(info):
    # Junctions and other Windows reparse points need not be symlinks.
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _cache_root(home, game):
    home = Path(os.path.abspath(home))
    root = home / "cache" / "gamemaps"
    # Do not accept a redirect of the whole cache, including through its parents.
    for part in (home, root.parent, root):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("Unexpected map cache directory")
    # The program folder itself may be reached through a short (8.3) name, a
    # different letter case or a linked ancestor: compare its real location.
    home = home.resolve()
    root = home / "cache" / "gamemaps"
    game = game.resolve()
    if (root.resolve() != root or root.is_relative_to(game) or game.is_relative_to(root)
            or any((parent / ".build.info").is_file() for parent in (root, *root.parents))):
        raise ValueError("Unsafe game map cache location")
    return root


def cache_path(home, install):
    game, build, locale = install
    root = _cache_root(home, game)
    path = root / CACHE_VERSION / build / locale
    if not path.is_relative_to(root) or path.resolve() != path or ".." in path.parts:
        raise ValueError("Game map cache path leaves its folder")
    return path


def _inspect(home, game, clear=None):
    """Walk only the known picture layout. Run on the same worker as Maps.

    Resolve the active build again on the worker for each operation. An
    unrecognised installation must never turn every folder into an old one.
    """
    game = Path(game).resolve()
    root = _cache_root(home, game)
    try:
        current = cache_path(home, gamecasc.installation(game))
    except (OSError, ValueError, KeyError, IndexError):
        errlog.note()
        current = None
    result = CacheInfo([], current)
    if clear == "old" and current is None:
        raise ValueError("Cannot identify the game version to keep")

    def children(folder, pattern, files=False):
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    try:
                        path = folder / entry.name
                        info = entry.stat(follow_symlinks=False)
                        # Windows directory enumeration can report zero links even
                        # for hard-linked files. Recheck before any destructive work.
                        if files and clear and not info.st_nlink:
                            info = path.lstat()
                        if _linked(info) or not re.fullmatch(pattern, entry.name):
                            raise ValueError("Unexpected map cache entry: " + entry.name)
                        if files:
                            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                                raise ValueError("Unexpected map cache file")
                        elif not stat.S_ISDIR(info.st_mode):
                            raise ValueError("Expected map cache folder")
                        # For measurement, a plain file under an already verified
                        # directory needs only its directory entry's metadata.
                        if not files or clear:
                            if path.resolve(strict=True) != path or path.is_relative_to(game):
                                raise ValueError("Unsafe map cache entry")
                        yield path, info.st_size
                    except FileNotFoundError:
                        continue
                    except (OSError, ValueError, RuntimeError):
                        result.incomplete = True
                        errlog.note()
        except FileNotFoundError:
            return
        except OSError:
            result.incomplete = True
            errlog.note()

    def remove_empty(folder):
        try:
            if folder.resolve(strict=True) != folder or _linked(folder.lstat()):
                raise ValueError("Unsafe map cache folder")
            folder.rmdir()
        except FileNotFoundError:
            pass
        except (OSError, ValueError, RuntimeError):
            result.incomplete = True
            errlog.note()

    for version, _ in children(root, CACHE_VERSION):
        for build, _ in children(version, r"[a-fA-F0-9]{32}"):
            for folder, _ in children(build, r"[a-zA-Z]{4}"):
                row = CacheFolder(folder, build.name, folder.name, folder == current)
                result.folders.append(row)
                deleting = clear == "all" or (clear == "old" and not row.current)
                if (deleting and clear == "old"
                        and cache_path(home, gamecasc.installation(game)) != current):
                    raise ValueError("Active game build changed during clean-up")
                for picture, size in children(folder, r"(?:zone|floor)-[0-9]+\.png", files=True):
                    if deleting:
                        try:
                            picture.unlink()
                            result.removed += size
                            continue
                        except FileNotFoundError:
                            continue
                        except OSError:  # A picture may be open in another process.
                            result.incomplete = True
                            errlog.note()
                    row.count += 1
                    row.size += size
                if deleting and not row.count:
                    remove_empty(folder)
            if clear and (clear == "all" or build != current.parent):
                remove_empty(build)
        if clear == "all":
            remove_empty(version)
    if clear == "all":
        remove_empty(root)
    return result


def cache_info(home, game):
    """Count managed pictures and their bytes by build and locale, without opening CASC."""
    return _inspect(home, game)


def clear_cache(home, game, *, all_versions=False):
    """Clear obsolete pictures, or all pictures after the caller confirms."""
    operation = _inspect(home, game, "all" if all_versions else "old")
    result = cache_info(home, game)
    result.incomplete |= operation.incomplete
    result.removed = operation.removed
    return result


def save_image(image, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        image.save(temp, format="PNG", compress_level=1)
        safefile.put(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def cached(path, size, create):
    from PIL import Image
    if path.is_file():
        try:
            with Image.open(path) as image:
                if image.size == size:
                    return image.convert("RGBA")
        except (OSError, ValueError):
            errlog.note()
    image = create()
    save_image(image, path)
    return image


def tile_groups(records):
    tiles = defaultdict(dict)
    for _, parent, (row, col, layer, file_id) in records:
        if layer == 0:
            tiles[parent][row, col] = file_id
    return tiles


def _detail(image):
    """Compare corridor outlines in normalised space. Ignore the shared frame,
    broad shading and differences in texture compression."""
    from PIL import ImageChops, ImageFilter, ImageStat
    if abs(image.width / image.height - 1.5) > 0.01:
        return None
    grey = image.convert("L").resize((192, 128)).crop((10, 7, 182, 121))
    detail = ImageChops.subtract(grey, grey.filter(ImageFilter.GaussianBlur(3)), offset=128)
    energy = ImageStat.Stat(detail).var[0]
    return (detail, energy) if energy > 4 else None


def _similarity(a, b):
    """Normalised correlation using Var(A-B) = Var(A)+Var(B)-2Cov(A,B)."""
    from PIL import ImageChops, ImageStat
    if a is None or b is None:
        return 0
    x, vx = a
    y, vy = b
    # Halve before subtraction so the signed difference fits in one byte.
    diff = ImageChops.subtract(x, y, scale=2, offset=128)
    return (vx + vy - 4 * ImageStat.Stat(diff).var[0]) / (2 * (vx * vy) ** 0.5)


def _best(scores):
    """Require both strong alignment and a clear lead over similar floors."""
    ranked = sorted(enumerate(scores, 1), key=lambda pair: -pair[1])
    if ranked and ranked[0][1] >= 0.75 and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= 0.08):
        return ranked[0][0]
    return None


def match_floors(game, journal):
    """Game -> Journal, 1-based. Only accept unique matches in both directions."""
    scores = [[_similarity(a, b) for b in journal] for a in game]
    reverse = [_best(column) for column in zip(*scores)]
    return {i: j for i, row in enumerate(scores, 1)
            if (j := _best(row)) and reverse[j - 1] == i}


# Journal pictures redrawn from a Game floor: too different to compare, but known
# to share its geometry. {Game floor: (Journal picture, frames or None)}.
# A frame says which Journal pins belong on the Game floor, and where:
# (Journal floor, scale, left, top, from x, to x), Journal = left + scale * Game.
REDRAWN = {
    447698: ("LowerBlackrockSpireUrok", None),
    452514: ("SunkenTempleMap", None),
    447734: ("UpperBlackrockSpireMap", ((1, 1.145, 0.0594, 0.1508, 0.34, 1),)),
}
# The Journal shows Scholomance with the game's own tiles, but sets the study
# wings of floor 3 beside floor 2. Areas joined only by another floor are listed
# as boxes (x, y, right, bottom), so no route is traced over the blank parchment.
SCHOLOMANCE = {
    2: dict(journal_frames=((2, 1, 0, 0, 0, 0.6),)),
    3: dict(journal_frames=((3, 1, 0, 0, 0, 1), (2, 0.85, 0.0947, 0.1384, 0.6, 1)),
            apart=((0.28, 0, 0.6, 0.4), (0.2, 0.45, 0.42, 1))),
    4: dict(apart=((0.55, 0, 1, 0.6),)),
}


def redrawn(name, journal_floors):
    """{Game floor: what to add to it} for the known redrawn pictures."""
    if name == "Scholomance" and len(journal_floors) == 4 and not any(f.get("file") for f in journal_floors):
        return {i: dict(SCHOLOMANCE.get(i, {}), journal_floor=i) for i in range(1, 5)}
    names = {Path(f["file"]).stem.casefold(): i for i, f in enumerate(journal_floors, 1) if f.get("file")}
    found = {}
    for i, first in enumerate(FLOORS.get(name, ()), 1):
        picture, frames = REDRAWN.get(first, ("", None))
        if picture.casefold() in names:
            found[i] = dict(journal_floor=names[picture.casefold()], journal_frames=frames)
    return found


# Full-map UiMapAssignment frames. Do not put these in the list of outdoor
# neighbours, or the continent artwork would bleed into individual zones.
CONTINENTS = {1: (1414, -11733.3, -19733.2, 12799.9, 17066.6),
              0: (1415, -16000., -19199.9, 7466.6, 16000.)}


class Maps:
    def __init__(self, install, home):
        self.install = install
        self.cache = cache_path(home, install)
        self.store = gamecasc.Storage(install)
        self.store.select(mapdb.TABLES)
        tables = {k: list(mapdb.rows(self.store.read(k), k)) for k in mapdb.TABLES}
        self.art = {mid: aid for _, mid, (phase, aid) in tables[1957217] if phase == 0}
        self.base = tile_groups(tables[1957210])
        styles = {s: (w, h) for _, s, (layer, w, h, tw, th) in tables[1957208]
                  if layer == 0 and (tw, th) == (256, 256)}
        self.sizes = {a: styles[s] for a, _, (_, _, s) in tables[1957202] if s in styles}
        self.bounds = {}
        self.continent_bounds = {}
        frames = {mid: (c, *box) for c, (mid, *box) in CONTINENTS.items()}
        for _, _, (low, high, region, _, mid, _, continent) in tables[1957219]:
            if low != (0., 0.) or high != (1., 1.):
                continue
            bounds = (continent, region[0], region[1], region[3], region[4])
            if mid in frames and all(abs(a - b) < 0.5 for a, b in zip(bounds, frames[mid])):
                self.continent_bounds[mid] = bounds
            elif mid in outdoor.ZONES and all(abs(a - b) < 0.5 for a, b in zip(bounds, outdoor.ZONES[mid][1])):
                self.bounds[mid] = bounds
        overlays = tile_groups(tables[1957212])
        self.layers = defaultdict(list)
        for overlay, _, (_, art, w, h, x, y) in tables[1134579]:
            # A few exploration records have no texture rows (including Mulgore).
            if overlays.get(overlay) and w and h:
                self.layers[art].append((overlays[overlay], w, h, x, y))
        ids = {fid for group in (self.base, overlays) for tiles in group.values() for fid in tiles.values()}
        for starts in FLOORS.values():
            for first in starts:
                ids.update(floor_tiles(first).values())
        self.store.retain(ids)

    def available(self, mid):
        """Check all tile locations for this zone without decoding any pictures."""
        art = self.art.get(mid)
        if mid not in self.bounds or art not in self.sizes or not self.base.get(art):
            return False
        groups = [self.base[art]] + [row[0] for row in self.layers[art]]
        return all(fid in self.store.locations for group in groups for fid in group.values())

    def zone(self, mid):
        if mid not in self.bounds:
            raise ValueError("Zone geometry differs from the game")
        return self._picture(mid)

    def continent(self, c, bounds, width):
        """Crop a cached native map without rounding the world frame to pixels."""
        from PIL import Image
        mid = CONTINENTS[c][0]
        _, s, e, n, w = self.continent_bounds[mid]
        where, south, east, north, west = bounds
        if where != c or not (s <= south < north <= n and e <= east < west <= w and width > 0):
            raise ValueError("Invalid continent crop")
        image = self._picture(mid)
        dx, dy = image.width / (w - e), image.height / (n - s)
        box = ((w - west) * dx, (n - north) * dy, (w - east) * dx, (n - south) * dy)
        size = width, max(1, round(width * (north - south) / (west - east)))
        return image.transform(size, Image.Transform.EXTENT, box, Image.Resampling.BICUBIC)

    def _picture(self, mid):
        art = self.art[mid]
        size = self.sizes[art]

        def compose():
            picture = stitch(self.store, self.base[art], *size)
            for tiles, w, h, x, y in self.layers[art]:
                picture.alpha_composite(stitch(self.store, tiles, w, h), (x, y))
            return picture

        return cached(self.cache / f"zone-{mid}.png", size, compose)

    def floors(self, name, journal_floors=()):
        """Publish complete floor sets only. A missing floor must never renumber routes."""
        result, details = [], []
        for first in FLOORS.get(name, ()):
            path = self.cache / f"floor-{first}.png"
            size = (1002, 668)
            image = cached(path, size, lambda: stitch(self.store, floor_tiles(first), *size))
            if journal_floors:
                details.append(_detail(image))
            result.append({"file": str(path), "label": "", "right": 1, "bottom": 1})
        if journal_floors:
            from forever_app.dungeons.journal import open_floor
            addon = [_detail(img) if (img := open_floor(f)) else None for f in journal_floors]
            for i, origin in match_floors(details, addon).items():
                result[i - 1]["journal_floor"] = origin
            taken = {f.get("journal_floor") for f in result}
            for i, extra in redrawn(name, journal_floors).items():
                if "journal_floor" not in result[i - 1] and extra["journal_floor"] not in taken:
                    result[i - 1].update(extra)
        return result

    def neighbours(self, mid, bounds):
        """Paint edge slivers first, then zones with more of their area visible."""
        c, south, east, north, west = bounds
        visible = []
        for other, (continent, s, e, n, w) in self.bounds.items():
            if other == mid or continent != c:
                continue
            height = min(north, n) - max(south, s)
            width = min(west, w) - max(east, e)
            if height > 0 and width > 0:
                visible.append((height * width / ((n - s) * (w - e)), other))
        return [other for _, other in sorted(visible)]

    def render_bounds(self, mid, bounds, width, cities=()):
        """Project all overlapping zones into the walk's yard box. Cache only zones.
        Each zone's map fills its own ground. Capitals show only when asked for."""
        from PIL import Image, ImageChops
        c, south, east, north, west = bounds
        if self.bounds[mid][0] != c or north <= south or west <= east or width <= 0:
            raise ValueError("Invalid map extent")
        height = max(1, round(width * (north - south) / (west - east)))
        view = Image.new("RGBA", (width, height))
        dx, dy = (west - east) / width, (north - south) / height

        def paint(zone, image, mask=None):
            _, s, e, n, w = self.bounds[zone]
            # Clip in output pixels before resampling. Adjacent edges round
            # identically, and a small sliver needs only a small allocation.
            left, right = max(0, round((west - w) / dx)), min(width, round((west - e) / dx))
            top, bottom = max(0, round((north - n) / dy)), min(height, round((north - s) / dy))
            if left >= right or top >= bottom:
                return
            sx, sy = image.width / (w - e), image.height / (n - s)
            extent = ((w - west + left * dx) * sx, (n - north + top * dy) * sy,
                      (w - west + right * dx) * sx, (n - north + bottom * dy) * sy)
            layer = image.transform((right - left, bottom - top), Image.Transform.EXTENT,
                                    extent, Image.Resampling.BICUBIC)
            if mask:
                shape = mask.crop((left, top, right, bottom))
                layer.putalpha(ImageChops.multiply(layer.getchannel("A"), shape))
            view.alpha_composite(layer, (left, top))

        pictures = {mid: self.zone(mid)}  # target failure uses the existing Clean fallback

        def picture(zone):
            if zone not in self.bounds:
                return None
            if zone not in pictures:
                try:
                    pictures[zone] = self.zone(zone)
                except (KeyError, OSError, ValueError, IndexError, struct.error, zlib.error):
                    errlog.note()  # one missing neighbour need not hide a readable target
                    pictures[zone] = None
            return pictures[zone]

        ground = zoneborders.footprints(bounds, view.size)
        if not ground or any(picture(zone) is None for zone, _ in ground):
            for other in self.neighbours(mid, bounds) + [mid]:
                if picture(other):
                    paint(other, picture(other))
        for zone, mask in ground:
            if picture(zone):
                paint(zone, picture(zone), mask)
        for city in sorted(cities):
            if city in self.bounds and self.bounds[city][0] == c and picture(city):
                paint(city, picture(city))
        return view


def local(addons, home):
    """Resolve the active install each time. Reuse one build's small location index."""
    if not addons:
        raise FileNotFoundError("Missing AddOns directory")
    install = gamecasc.installation(Path(addons).resolve().parents[1])
    return _open(install, Path(home).resolve())


@lru_cache(maxsize=1)
def _open(install, home):
    maps = Maps(install, home)
    # Reading a real base tile detects unavailable local archives and unsupported codecs.
    for mid in maps.bounds:
        if maps.available(mid):
            try:
                texture(maps.store.read(maps.base[maps.art[mid]][0, 0]))
                return maps
            except (OSError, ValueError, KeyError):
                continue
    raise ValueError("No readable game map tiles")
