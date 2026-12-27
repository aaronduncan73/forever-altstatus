"""Read-only dungeon walks bound to the exact artwork and rounded boss pins."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

from forever_app.dungeons import dungeonshare as share, routeorder
from forever_app.program import folders
from forever_app.saved import addonsource

ROOT = Path(folders.PROGRAM) / "data/routes"


def fingerprint(pins):
    positions = sorted((p["name"], round(p["x"], 2), round(p["y"], 2)) for p in pins)
    return hashlib.sha256(json.dumps(positions).encode()).hexdigest()


@lru_cache(maxsize=64)
def artwork(file, right, bottom, stamp):
    return share.floor_signature(dict(file=file, right=right, bottom=bottom))


def signature(reader, name):
    result = []
    for i, floor in enumerate(reader.floors(name), 1):
        image = reader.floor_image(name, i)
        if image is None:
            raise ValueError("No floor artwork")
        pins = [p for p in reader.markers(name, i).get("bosses", ()) if p["floor"] == i]
        file = Path(floor["file"])
        stamp = artwork(file, floor["right"], floor["bottom"], file.stat().st_mtime_ns)
        result.append(dict(label=floor.get("label", ""), size=list(image.size),
                           bosses=fingerprint(pins), map=stamp))
    return result


def exchange(doc):
    return {k: v for k, v in doc.items() if k != "header"}


def validate(doc):
    if not isinstance(doc, dict):
        raise ValueError("Expected a packaged route")
    share.validate_route(exchange(doc))
    head = doc.get("header")
    if not isinstance(head, dict) or set(head) != {"source", "author", "version", "floors"}:
        raise ValueError("Missing route header")
    credit = head["author"]
    if (head["source"] not in ("journal", "atlas", "game", "own")
            or type(head["version"]) is not int or head["version"] != 1
            or not isinstance(credit, str) or not credit.strip() or not credit.isprintable() or len(credit) > 80):
        raise ValueError("Invalid source, version or credit")
    floors = head["floors"]
    if not isinstance(floors, list) or not 1 <= len(floors) <= 128:
        raise ValueError("Invalid floor list")
    for floor in floors:
        check_floor(floor)
    for key, route in doc["routes"].items():
        if (int(key) > len(floors) or floors[int(key)-1]["map"] != route["map"]
                or len(route["points"]) < 2):
            raise ValueError("Route does not match its floor")
    return doc


def check_floor(floor):
    if not isinstance(floor, dict) or set(floor) != {"label", "size", "map", "bosses"}:
        raise ValueError("Invalid floor signature")
    size = floor["size"]
    if (not isinstance(floor["label"], str) or not isinstance(size, list) or len(size) != 2
            or any(type(v) is not int or v <= 0 for v in size)):
        raise ValueError("Invalid floor label or picture size")
    for value in (floor["map"], floor["bosses"]):
        if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdef" for c in value):
            raise ValueError("Invalid floor digest")


@lru_cache(maxsize=32)
def load(path, stamp):
    return share.read(path, validate)


def match(reader, name):
    path = ROOT / (addonsource.picture_slug(name) + ".json")
    if not path.is_file():
        return None, ""
    try:
        doc = load(path, path.stat().st_mtime_ns)
        header = doc["header"]
        if (doc["dungeon"] == name and header["source"] == reader.source(name)
                and header["floors"] == signature(reader, name)):
            return doc, ""
        return None, "Recommended needs the original map and pins."
    except (OSError, ValueError, TypeError, KeyError):
        return None, "Recommended route unavailable."


def points(doc):
    return {key: route["points"] for key, route in doc["routes"].items()}


def selected(tab, name):
    reader = tab.book.the_journal()
    if reader and tab.routes.map_state.get("personal") == (name, reader.source(name), None):
        return match(reader, name)[0]
    return None


def split(path, stops):
    """Split a recorded loop at its ordered visits, preserving exact live endpoints."""
    anchors = [s[:2] for s in stops]
    indices = [0] + [min(range(len(path)), key=lambda i: math.dist(path[i], p))
                     for p in anchors[1:-1]] + [len(path)-1]
    if any(a >= b for a, b in zip(indices, indices[1:])):
        return None
    if any(math.dist(path[i], p) > .045 for i, p in zip(indices, anchors)):
        return None
    return [([p, *map(tuple, path[a+1:b]), q], True)
            for p, q, a, b in zip(anchors, anchors[1:], indices, indices[1:])]


def estimate(reader, name, floor, stops):
    labels = ["Entrance", *routeorder.LOOP, "Entrance"]
    if name == routeorder.SITE and floor == 1 and [s[2] for s in stops] == labels:
        doc, _ = match(reader, name)
        if doc and "1" in doc["routes"]:
            legs = split(points(doc)["1"], stops)
            if legs:
                return legs
    return routeorder.recorded(name, reader.source(name), floor, stops)
