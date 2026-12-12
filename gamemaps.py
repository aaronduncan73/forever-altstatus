"""Offline game artwork. Build and use Maps on the map worker only."""
from collections import defaultdict
from functools import lru_cache
from io import BytesIO
import os
from pathlib import Path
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


def cache_path(home, install):
    game, build, locale = install
    path = (Path(home) / "cache/gamemaps/v1" / build / locale).resolve()
    if path.is_relative_to(game.resolve()):
        raise ValueError("Game artwork cache must be outside the game")
    return path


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
