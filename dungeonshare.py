"""Portable player-authored dungeon notes and floor routes."""
import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

FORMAT = "forever-altstatus.dungeon-strategy"
MAX_BYTES = 2 * 1024 * 1024


def select_route_variant(entry, name):
    """Archive the active routes locally. V1 exchange uses only the active routes."""
    name = name.strip()
    if not name or len(name) > 100:
        raise ValueError("Use a route name of 1 to 100 characters.")
    old = entry.get("active_route", "My route")
    if old == name:
        return
    variants = entry.setdefault("route_variants", {})
    variants[old] = entry.get("routes", {})
    entry["routes"] = variants.pop(name, {})
    entry["active_route"] = name


def floor_signature(floor):
    """Fingerprint the displayed floor coordinate system without exporting artwork."""
    if not floor or not floor.get("file"):
        return None
    digest = hashlib.sha256()
    digest.update(("%r,%r\n" % (floor["right"], floor["bottom"])).encode("ascii"))
    try:
        with open(floor["file"], "rb") as image:
            for chunk in iter(lambda: image.read(65536), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def _text(value, limit):
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise ValueError("Invalid or oversized text in the strategy file.")
    value.encode("utf-8")  # Reject isolated surrogates before passing text to Tk.
    return value


def _object(value, keys):
    if not isinstance(value, dict) or set(value) - set(keys):
        raise ValueError("Unexpected fields in the strategy file.")
    return value


def validate(doc):
    _object(doc, ("format", "version", "dungeon", "notes", "routes"))
    if doc.get("format") != FORMAT or type(doc.get("version")) is not int or doc["version"] != 1:
        raise ValueError("Unsupported strategy file format or version.")
    if not _text(doc.get("dungeon"), 240).strip():
        raise ValueError("Missing dungeon name.")
    notes = _object(doc.get("notes"), ("general", "trash", "bosses"))
    for key in ("general", "trash"):
        if key in notes:
            _text(notes[key], 65536)
    bosses = notes.get("bosses", {})
    if not isinstance(bosses, dict) or len(bosses) > 256:
        raise ValueError("Invalid boss strategies.")
    for boss, note in bosses.items():
        if not _text(boss, 240).strip():
            raise ValueError("Empty boss name.")
        _text(note, 65536)
    routes = doc.get("routes")
    if not isinstance(routes, dict) or len(routes) > 128:
        raise ValueError("Invalid floor routes.")
    for floor, route in routes.items():
        if (not isinstance(floor, str) or len(floor) > 3 or not floor.isascii()
                or not floor.isdecimal() or not 1 <= int(floor) <= 128 or floor.startswith("0")):
            raise ValueError("Invalid floor number.")
        _object(route, ("map", "points"))
        stamp = route.get("map")
        if (not isinstance(stamp, str) or len(stamp) != 64
                or any(c not in "0123456789abcdef" for c in stamp)):
            raise ValueError("Invalid floor fingerprint.")
        points = route.get("points")
        if not isinstance(points, list) or not 1 <= len(points) <= 4096:
            raise ValueError("A floor route must have 1 to 4096 stops.")
        for point in points:
            if not isinstance(point, list) or len(point) != 2 or any(
                    type(v) not in (int, float) or not 0 <= v <= 1 for v in point):
                raise ValueError("Route stops must be finite x/y coordinates between 0 and 1.")
    return doc


def pack(name, entry, floors, include_routes=True):
    notes = {k: entry[k] for k in ("general", "trash") if entry.get(k)}
    bosses = {b: t for b, t in entry.get("bosses", {}).items() if t}
    if bosses:
        notes["bosses"] = bosses
    routes = {}
    for key, points in (entry.get("routes", {}) if include_routes else {}).items():
        if not points:
            continue
        if not key.isdecimal() or len(key) > 3 or not 1 <= int(key) <= len(floors):
            raise ValueError("No matching map for floor %s." % key)
        stamp = floor_signature(floors[int(key) - 1])
        if not stamp:
            raise ValueError("Map artwork unavailable for floor %s." % key)
        routes[key] = {"map": stamp, "points": points}
    if not notes and not routes:
        raise ValueError("There are no written notes or drawn routes to export.")
    return validate({"format": FORMAT, "version": 1, "dungeon": name, "notes": notes, "routes": routes})


def write(path, doc):
    data = (json.dumps(validate(doc), ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("Strategy file exceeds 2 MiB.")
    temp = None
    try:
        with NamedTemporaryFile(dir=Path(path).parent, delete=False) as out:
            temp = out.name
            out.write(data)
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def read(path):
    with open(path, "rb") as file:
        data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Strategy file exceeds 2 MiB.")
    try:
        return validate(json.loads(data.decode("utf-8-sig")))
    except RecursionError as err:
        raise ValueError("Strategy file is nested too deeply.") from err


def merge(name, local, doc, floors, replace=False):
    """Return a copy, a preview and a conflict count. An omitted field never deletes a note."""
    validate(doc)
    if doc["dungeon"] != name:
        raise ValueError("This file is for %s. Select that dungeon to import it." % doc["dungeon"])
    result, preview, conflicts = deepcopy(local), [], 0

    def put(group, key, value, title):
        nonlocal conflicts
        if not value:
            return
        target = result.setdefault(group, {}) if group else result
        current = target.get(key)
        if current == value:
            return
        if current:
            conflicts += 1
        preview.append(("Conflict" if current else "Add") + " — " + title)
        if group == "routes":
            preview.append("    %d incoming stops" % len(value))
        else:
            preview.append("    " + value[:200])
        if replace or not current:
            target[key] = value

    for key in ("general", "trash"):
        put(None, key, doc["notes"].get(key), key.title())
    for boss, text in doc["notes"].get("bosses", {}).items():
        put("bosses", boss, text, boss)
    for key, route in doc["routes"].items():
        n = int(key)
        if n > len(floors) or floor_signature(floors[n - 1]) != route["map"]:
            preview.append("Skipped — floor %d map missing or different" % n)
        else:
            put("routes", key, route["points"], "floor %d route" % n)
    return result, preview, conflicts
