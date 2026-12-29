"""Portable player-authored dungeon notes and floor routes."""
import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path
from tempfile import NamedTemporaryFile

from forever_app.dungeons import strategies
from forever_app.program import safefile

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
    if "active_route" in entry or entry.get("routes"):
        variants[old] = entry.get("routes", {})
    entry["routes"] = variants.pop(name, {})
    entry["active_route"] = name


def variants(entry):
    result = dict(entry.get("route_variants", {}))
    active = entry.get("active_route", "My route")
    if entry.get("routes") or "active_route" in entry:
        result[active] = entry.get("routes", {})
    return result


def smooth(entry, name=None):
    return (entry.get("smooth") or {}).get(name or entry.get("active_route", "My route")) is True


def set_smooth(entry, enabled):
    key = entry.get("active_route", "My route")
    if enabled:
        entry.setdefault("smooth", {})[key] = True
    elif "smooth" in entry:
        entry["smooth"].pop(key, None)
        if not entry["smooth"]:
            del entry["smooth"]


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
    _object(doc, ("format", "version", "dungeon", "notes", "routes", "set", "source"))
    version = doc.get("version")
    if doc.get("format") != FORMAT or type(version) is not int or version not in (1, 2, 3):
        raise ValueError("Unsupported strategy file format or version.")
    if version == 1:
        if "set" in doc or "source" in doc:
            raise ValueError("Unexpected strategy metadata in a version 1 file.")
    else:
        if strategies.valid_name(doc.get("set"), allow_default=True) != doc["set"]:
            raise ValueError("Invalid set name.")
        source = _object(doc.get("source", {}), ("label", "url"))
        strategies.source_credit(source.get("label", ""), source.get("url", ""))
    if not _text(doc.get("dungeon"), 240).strip():
        raise ValueError("Missing dungeon name.")
    notes = _object(doc.get("notes"), ("general", "trash", "bosses"))
    for key in ("general", "trash"):
        if key in notes:
            _text(notes[key], 65536)
    _validate_cards(notes, version)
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
    # Bare, pre-sets callers (including route-only sharing) retain the v1 contract.
    named = "strategies" in entry
    data = strategies.active(name, entry) if named else entry
    notes = {k: data[k] for k in ("general", "trash") if data.get(k)}
    bosses = {b: deepcopy(t) for b, t in data.get("bosses", {}).items() if t}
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
    if not notes and not routes and not (named and data.get("source")):
        raise ValueError("There are no written notes or drawn routes to export.")
    doc = dict(format=FORMAT, version=1, dungeon=name, notes=notes, routes=routes)
    structured = any(isinstance(note, dict) for note in bosses.values())
    if named or structured:
        doc.update(version=3 if structured else 2, set=entry.get("active_strategy", strategies.PERSONAL),
                   source=deepcopy(data.get("source", {})))
    return validate(doc)


ROUTE_FORMAT = "forever-altstatus.map-route"


def validate_route(doc):
    _object(doc, ("format", "version", "dungeon", "name", "routes", "smooth"))
    if type(doc.get("smooth", False)) is not bool:
        raise ValueError("Expected a boolean Smooth setting.")
    if doc.get("format") != ROUTE_FORMAT or not _text(doc.get("name"), 100).strip():
        raise ValueError("Choose an exported map route.")
    validate(dict(format=FORMAT, version=doc.get("version"), dungeon=doc.get("dungeon"),
                  routes=doc.get("routes"), notes={}))
    if not doc["routes"]:
        raise ValueError("The route has no drawn stops.")
    return doc


def pack_route(name, entry, floors):
    doc = pack(name, {"routes": entry.get("routes", {})}, floors)
    return validate_route(dict(format=ROUTE_FORMAT, version=1, dungeon=name,
                               name=entry.get("active_route", "My route"), routes=doc["routes"],
                               **({"smooth": True} if smooth(entry) else {})))


def import_route(name, local, doc, floors):
    validate_route(doc)
    if name != doc["dungeon"]:
        raise ValueError("Select " + doc["dungeon"] + " to import this route.")
    points = {}
    for key, route in doc["routes"].items():
        i = int(key) - 1
        if i >= len(floors) or floor_signature(floors[i]) != route["map"]:
            raise ValueError("Floor %s is missing or has different artwork." % key)
        points[key] = route["points"]
    entry = deepcopy(local)
    available = variants(entry)
    base = doc["name"].strip()
    if base.casefold() == "default":
        base = "Imported Default"
    label = base
    suffix = 2
    used = {k.casefold(): k for k in available}
    while label.casefold() in used:
        existing = used[label.casefold()]
        if available[existing] == points and smooth(entry, existing) == doc.get("smooth", False):
            label = existing
            break
        tail = " (%d)" % suffix
        label = base[:100-len(tail)] + tail
        suffix += 1
    select_route_variant(entry, label)
    entry.update(active_route=label, routes=points)
    set_smooth(entry, doc.get("smooth", False))
    return entry, label


def suggested_set(entry, doc):
    label = doc.get("set", "Imported")
    if label == strategies.DEFAULT:
        label = "Imported Default"
    return strategies.available(entry, label)


def matching_routes(doc, floors):
    return {key: item for key, item in doc["routes"].items()
            if int(key) <= len(floors) and floor_signature(floors[int(key)-1]) == item["map"]}


def import_set(name, local, doc, floors, target, *, replace=False, include_routes=True):
    """Stage the complete change on a copy. Never overwrite a local route."""
    validate(doc)
    if doc["dungeon"] != name:
        raise ValueError("Select " + doc["dungeon"] + " to import this strategy.")
    entry = deepcopy(local)
    strategies.prepare(name, entry)
    incoming = deepcopy(doc["notes"])
    if doc.get("source"):
        incoming["source"] = deepcopy(doc["source"])
    if any(incoming.get(k) for k in ("general", "trash", "source")) or any(
            incoming.get("bosses", {}).values()):
        if replace:
            strategies.select(name, entry, target)
            data = strategies.editable(entry)
            strategies.roster_set(entry, target)
            data.clear()
            data.update(incoming)
        else:
            strategies.create(entry, target, incoming)
    elif replace or not include_routes or not doc["routes"]:
        raise ValueError("This file contains no strategy to import.")
    return _routes(name, entry, doc, floors, include_routes)


def _routes(name, entry, doc, floors, include_routes):
    label = None
    if include_routes and doc["routes"]:
        matches = matching_routes(doc, floors)
        if not matches:
            raise ValueError("No matching floor artwork. Import just the notes instead.")
        route = dict(format=ROUTE_FORMAT, version=1, dungeon=name,
                     name="Imported strategy", routes=matches)
        entry, label = import_route(name, entry, route, floors)
    return entry, label


def write(path, doc, validator=validate):
    data = (json.dumps(validator(doc), ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError("Strategy file exceeds 2 MiB.")
    temp = None
    try:
        with NamedTemporaryFile(dir=Path(path).parent, delete=False) as out:
            temp = out.name
            out.write(data)
        safefile.put(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def read(path, validator=validate):
    with open(path, "rb") as file:
        data = file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Strategy file exceeds 2 MiB.")
    try:
        return validator(json.loads(data.decode("utf-8-sig")))
    except RecursionError as err:
        raise ValueError("Strategy file is nested too deeply.") from err


def merge(name, local, doc, floors, replace=False):
    """Legacy field merge for unnamed v1 documents only."""
    validate(doc)
    if doc["version"] >= 2 or "strategies" in local:
        raise ValueError("Use import_set for named strategies.")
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


def _validate_cards(notes, version):
    bosses = notes.get("bosses", {})
    if not isinstance(bosses, dict) or len(bosses) > 256:
        raise ValueError("Invalid boss strategies.")
    for boss, note in bosses.items():
        if not _text(boss, 240).strip():
            raise ValueError("Empty boss name.")
        if isinstance(note, dict) and version == 3:
            _object(note, (*strategies.SECTIONS, "source", "slots", "author"))
            for field, value in note.items():
                if field == "slots":
                    strategies.validate_slots(value)
                elif field == "author":
                    strategies.author(value)
                elif field == "source":
                    source = _object(value, ("label", "url"))
                    strategies.source_credit(source.get("label", ""), source.get("url", ""))
                else:
                    _text(value, 65536)
                    if field == "summary" and value and not value.isprintable():
                        raise ValueError("The summary must fit on one line.")
        else:
            _text(note, 65536)


def without_authors(doc):
    """The published v3 reader rejects unknown fields, even optional ones."""
    result = deepcopy(doc)
    for value in result["notes"].get("bosses", {}).values():
        if isinstance(value, dict):
            value.pop("author", None)
    return validate(result)


def comparisons(data, doc):
    """Resolve inherited credit before comparing or moving any card."""
    rows = {}
    notes = doc["notes"]
    for boss, value in notes.get("bosses", {}).items():
        mine = strategies.as_card(data.get("bosses", {}).get(boss))
        theirs = strategies.as_card(value)
        if mine and data.get("source") and not mine.get("source"):
            mine["source"] = data["source"]
        if theirs and doc.get("source") and not theirs.get("source"):
            theirs["source"] = doc["source"]
        if theirs and not theirs.get("source") and data.get("source"):
            theirs["source"] = {"label": "Uncredited"}
        if theirs:
            rows["boss", boss] = mine, theirs
    for field in ("general", "trash"):
        if notes.get(field):
            rows[field, field.title() + " notes"] = data.get(field, ""), notes[field]
    if doc.get("source"):
        rows["source", "Set source"] = {"source": data.get("source", {})}, {"source": doc["source"]}
    return rows


def import_selected(name, local, doc, floors, target, take, include_routes=False):
    validate(doc)
    if doc["dungeon"] != name:
        raise ValueError("Wrong instance.")
    entry = deepcopy(local)
    strategies.select(name, entry, target)
    data = strategies.editable(entry)
    rows = comparisons(data, doc)
    if not take <= rows.keys():
        raise ValueError("Unknown comparison choice.")
    if ("source", "Set source") in take and data.get("source") != doc.get("source"):
        # Changing inherited set credit must not reattribute retained cards.
        for boss, value in data.get("bosses", {}).items():
            card = strategies.as_card(value)
            if card and not card.get("source"):
                card["source"] = deepcopy(data.get("source") or {"label": "Uncredited"})
                data["bosses"][boss] = card
    for key in take:
        mine, theirs = rows[key]
        if mine == theirs:
            continue
        field, boss = key
        if field == "boss":
            data.setdefault("bosses", {})[boss] = strategies.compact_card(theirs)
            for night in entry.get("roster", {}).values():
                night.get(target, {}).pop(boss, None)
        elif field == "source":
            data[field] = deepcopy(theirs[field])
        else:
            data[field] = theirs
    return _routes(name, entry, doc, floors, include_routes)
