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
from tempfile import NamedTemporaryFile

import errlog
import gamecasc
import mapdb
import outdoor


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
    "Scholomance": (448178, 448190, 448202, 448214),
    "Onyxia's Lair": (448070,),
}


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
        os.replace(temp, path)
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
        for _, _, (low, high, region, _, mid, _, continent) in tables[1957219]:
            if mid not in outdoor.ZONES or low != (0., 0.) or high != (1., 1.):
                continue
            bounds = (continent, region[0], region[1], region[3], region[4])
            if all(abs(a - b) < 0.5 for a, b in zip(bounds, outdoor.ZONES[mid][1])):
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
        art = self.art[mid]
        size = self.sizes[art]

        def compose():
            picture = stitch(self.store, self.base[art], *size)
            for tiles, w, h, x, y in self.layers[art]:
                picture.alpha_composite(stitch(self.store, tiles, w, h), (x, y))
            return picture

        return cached(self.cache / f"zone-{mid}.png", size, compose)

    def floors(self, name):
        """Publish complete floor sets only. A missing floor must never renumber routes."""
        result = []
        for first in FLOORS.get(name, ()):
            path = self.cache / f"floor-{first}.png"
            size = (1002, 668)
            cached(path, size, lambda: stitch(self.store, floor_tiles(first), *size))
            result.append({"file": str(path), "label": "", "right": 1, "bottom": 1})
        return result

    def render_bounds(self, mid, bounds, width):
        """Project a specific zone into the same yard box as the walk and markers."""
        from PIL import Image
        image = self.zone(mid)
        c, south, east, north, west = bounds
        continent, s, e, n, w = self.bounds[mid]
        if continent != c or north <= south or west <= east:
            raise ValueError("Invalid map extent")
        height = max(1, round(width * (north - south) / (west - east)))
        extent = ((w - west) * image.width / (w - e), (n - north) * image.height / (n - s),
                  (w - east) * image.width / (w - e), (n - south) * image.height / (n - s))
        return image.transform((width, height), Image.Transform.EXTENT, extent, Image.Resampling.BICUBIC)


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
