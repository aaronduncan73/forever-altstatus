"""Strict, data-only quest notes. All coordinates are percentages on a UiMap."""
from datetime import date
from forever_app.program import folders, safefile
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from forever_app.dungeons import notemarkup
from forever_app.program import about, errlog
from forever_altstatus.maps import towns

FORMAT = "forever-altstatus.quest-notes"
LIMIT = 512 * 1024
KINDS = ("start", "do", "end", "object")
HERE = Path(folders.HERE).resolve()
BUNDLE = Path(folders.PROGRAM) / "data/questnotes/questnotes.json"
CACHE = "quest-notes-cache.json"


def document(notes=None, version=1):
    return dict(format=FORMAT, version=version, updated=date.today().isoformat(), notes=notes or {})


def _keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    extra = obj.keys() - set(required) - set(optional)
    if extra or not set(required) <= obj.keys():
        raise ValueError("Unknown or missing field. Expected " + ", ".join((*required, *optional)))


def _day(text):
    if isinstance(text, str) and len(text) == 10 and date.fromisoformat(text).isoformat() == text:
        return text
    raise ValueError("Use a date in YYYY-MM-DD format")


def _positive(n):
    if type(n) is not int or not 0 < n <= 2147483647:
        raise ValueError("Expected a positive integer ID or version")
    return n


def _plain(value, limit):
    if (not isinstance(value, str) or len(value) > limit or not value.isprintable()
            or re.search(r"[<>]|\|[cCrRhHtT]|\[[^]]*\]\(|\*\*|__|" + chr(96), value)
            or notemarkup.strip(value) != value):
        raise ValueError(f"Use plain text up to {limit} characters, without markup")
    return value.strip()


def spot(value):
    _keys(value, ("kind", "zone", "x", "y"), ("label",))
    if value["kind"] not in KINDS:
        raise ValueError("Choose start, do, end or object")
    result = dict(kind=value["kind"], zone=_positive(value["zone"]))
    for k in ("x", "y"):
        n = value[k]
        if type(n) not in (int, float) or not 0 <= n <= 100:
            raise ValueError("Coordinates must be numbers from 0 to 100")
        result[k] = n
    label = _plain(value.get("label", ""), 100)
    if label:
        result["label"] = label
    return result


def entry(value):
    _keys(value, ("spots", "tip", "checked"), ("by", "source"))
    if not isinstance(value["spots"], list):
        raise ValueError("Spots must be a list")
    clean = dict(spots=[spot(s) for s in value["spots"]], tip=_plain(value["tip"], 300),
                 checked=_day(value["checked"]), by=_plain(value.get("by", ""), 80))
    if not clean["spots"] and not clean["tip"]:
        raise ValueError("Add a tip or a spot first")
    if "source" in value:
        url = value["source"]
        if (not isinstance(url, str) or not notemarkup._web(url)
                or urlsplit(url).scheme != "https" or any(c.isspace() or c in '<>"' for c in url)):
            raise ValueError("Use a valid HTTPS source without user credentials")
        clean["source"] = url
    return clean


def encode(obj):
    try:
        data = (json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                + "\n").encode("utf-8")
    except (ValueError, TypeError, RecursionError) as error:
        raise ValueError("Invalid JSON value") from error
    if len(data) > LIMIT:
        raise ValueError("Notes exceed 512 KiB")
    return data


def validate(obj):
    encode(obj)
    _keys(obj, ("format", "version", "updated", "notes"))
    if obj["format"] != FORMAT or not isinstance(obj["notes"], dict):
        raise ValueError("Unknown quest notes format or invalid notes")
    clean = dict(format=FORMAT, version=_positive(obj["version"]), updated=_day(obj["updated"]),
                 notes={})
    for key, note in obj["notes"].items():
        if not isinstance(key, str) or not re.fullmatch(r"[1-9][0-9]{0,9}", key):
            raise ValueError("Expected a numeric quest ID")
        _positive(int(key))
        try:
            clean["notes"][key] = entry(note)
        except ValueError as error:
            raise ValueError(f"Quest {key} — {error}") from error
    encode(clean)
    return clean


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def decode(data):
    if len(data) > LIMIT:
        raise ValueError("Notes exceed 512 KiB")
    try:
        return json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique)
    except (UnicodeError, RecursionError, json.JSONDecodeError) as error:
        raise ValueError("Invalid or deeply nested UTF-8 JSON") from error


def read(path):
    with Path(path).open("rb") as stream:
        return validate(decode(stream.read(LIMIT + 1)))


def load(folder=HERE, bundle=BUNDLE):
    """A bad download cannot hide the bundled data. The bundle wins ties."""
    newest = document(version=0)
    for path in (bundle, Path(folder) / CACHE):
        try:
            obj = read(path)
            if obj["version"] > newest["version"]:
                newest = obj
        except (ValueError, OSError):
            continue
    return newest


PERSONAL = "quest-notes-personal.json"


def atomic_write(path, data):
    """Replace only after the full validated write has succeeded."""
    import os
    import tempfile
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".quest-", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            stream.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        safefile.put(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Book:
    """One live view per app. Cache the independent Questie guesses, never the overlay."""

    def __init__(self, folder=HERE):
        self.folder = Path(folder)
        self.shared = load(self.folder)
        self.personal = document()
        self.problem = ""
        self.path = self.folder / PERSONAL
        self.on_disk = None
        self.dirty = False
        self.drafts = {}                # quest -> what was typed and not saved yet, for when its page opens again
        self.notify = None
        try:
            self.personal = self.on_disk = safefile.read_json(self.path, read)
        except FileNotFoundError:
            pass
        except (ValueError, OSError) as error:
            self.problem = f"Cannot read {PERSONAL}. Repair it before saving. {error}"

    def save(self, qid, note, *, keep_edit=False):
        if self.problem:
            raise ValueError(self.problem)
        notes = dict(self.personal["notes"])
        if note is None:
            notes.pop(str(qid), None)
        else:
            notes[str(qid)] = entry(note)
        updated = validate(document(notes, self.personal["version"] + 1))
        if keep_edit:
            self.personal = updated
            self.dirty = True
            return self.retry()
        self._commit(updated)

    def _commit(self, updated):
        try:
            current = safefile.read_json(self.path, read)
        except FileNotFoundError:
            current = None
        if current != self.on_disk:
            raise ValueError("Personal notes changed on disk. Copy this edit before reopening the app.")
        safefile.replace_json(self.path, updated, read)
        self.personal = self.on_disk = updated
        self.dirty = False

    def retry(self):
        if self.dirty:
            try:
                self._commit(self.personal)
            except OSError:
                errlog.note()
            finally:
                if self.notify:
                    self.notify(self.dirty)
        return not self.dirty

    def layers(self, qid):
        for title, doc in (("Personal", self.personal), ("Shared", self.shared)):
            note = doc["notes"].get(str(qid))
            if note:
                yield title, note

    def places(self, qid, guesses, zones):
        """First usable point per purpose. Object observations can guide an objective."""
        notes = list(self.layers(qid))
        if not notes:
            return guesses
        from forever_app.maps import outdoor
        result = dict(guesses)
        ids = {name: area for area, name in zones.items()}
        for _, note in reversed(notes):
            selected = set()
            for s in sorted(note["spots"], key=lambda p: p["kind"] == "object"):
                kind = "do" if s["kind"] == "object" else s["kind"]
                name = outdoor.ZONES.get(s["zone"], (None,))[0]
                if kind in selected or name not in ids:
                    continue
                point = (ids[name], s["x"], s["y"])
                if kind != "do":
                    fallback = guesses.get(kind)
                    point += (s.get("label") or (fallback[3] if fallback else "Quest spot"),)
                result[kind] = point
                selected.add(kind)
        return result

    def suggestions(self, qid, rows, zx=None, targets=()):
        """Only fill absent endpoints. An inferred object needs an exact item match."""
        from forever_app.maps import outdoor
        if not rows:
            return []
        base = zx._questie_places(qid) if zx else {}
        items = {key for kind, key, _ in targets if kind == "item"}
        known = [s for _, note in self.layers(qid) for s in note["spots"]]
        offered = []
        for s, item in rows:
            kind = s["kind"]
            if s["zone"] not in outdoor.ZONES or (item and item not in items):
                continue
            if kind != "object" and (base.get(kind) or any(p["kind"] == kind for p in known)):
                continue
            if any(p["zone"] == s["zone"] and p["kind"] == kind
                   and (p["x"]-s["x"])**2 + (p["y"]-s["y"])**2 <= 1 for p in known + offered):
                continue
            offered.append(s)
        return offered

    def details(self, qid, show):
        from forever_app.maps import outdoor
        parts = []
        for title, note in self.layers(qid):
            if not parts:
                parts.append(("\nNotes\n", "sub"))
            credit = " · " + note["by"] if note["by"] else ""
            parts.append((f"{title}{credit} · checked {note['checked']}\n", "dim"))
            if note["tip"]:
                parts.append((note["tip"] + "\n", ""))
            for s in note["spots"]:
                zone = towns.named(outdoor.ZONES.get(s["zone"], (None,))[0], s["x"], s["y"])
                label = s["kind"].title()
                place = zone or f"map #{s['zone']}"
                parts.append((f"{label}: {place} {s['x']:g}, {s['y']:g}  ", ""))
                if zone:
                    parts.append(("Map", "link", ("call", lambda z=zone, p=s: show(z, p))))
                else:
                    parts.append(("Map unavailable", "dim"))
                parts.append(("\n", ""))
                if s.get("label"):
                    parts.append((s["label"] + "\n", "dim"))
            if note.get("source"):
                host = urlsplit(note["source"]).hostname
                parts.append((f"Source · {host}\n", "link", ("url", note["source"])))
        return parts


DELIVERY = BUNDLE.with_name("delivery.json")
INFO_CACHE = "quest-notes-delivery.json"
INFO_LIMIT = 8192


def metadata(data):
    if len(data) > INFO_LIMIT:
        raise ValueError("Oversized delivery instructions")
    info = decode(data)
    _keys(info, ("version", "how", "sha256"))
    _positive(info["version"])
    if not isinstance(info["sha256"], str) or not re.fullmatch("[a-f0-9]{64}", info["sha256"]):
        raise ValueError("Invalid notes checksum")
    if not _plain(info["how"], 600):
        raise ValueError("Missing sharing instructions")
    return info


def instructions(folder):
    for path in (Path(folder) / INFO_CACHE, DELIVERY):
        try:
            with path.open("rb") as stream:
                return metadata(stream.read(INFO_LIMIT + 1))["how"]
        except (OSError, ValueError):
            continue
    return "Review your export before sending it to the project owner."


def fetch_main(name, limit):
    from forever_app.program import network
    from urllib.request import urlopen
    network.check("notes")
    url = f"https://raw.githubusercontent.com/{about.REPO}/main/data/questnotes/{name}"
    with urlopen(url, timeout=5) as response:
        return response.read(limit + 1)


def refresh(folder, enabled, fetch=fetch_main):
    """Run off the UI thread. A tiny descriptor avoids downloading unchanged data."""
    import hashlib
    from http.client import HTTPException
    if not enabled:
        return None
    folder = Path(folder)
    try:
        info = metadata(fetch("delivery.json", INFO_LIMIT))
        current = load(folder)
        if info["version"] < current["version"]:
            return None
        if info["version"] > current["version"]:
            data = fetch("questnotes.json", LIMIT)
            candidate = validate(decode(data))
            if hashlib.sha256(encode(candidate)).hexdigest() != info["sha256"]:
                return None
            if candidate["version"] != info["version"]:
                return None
            if candidate["version"] > load(folder)["version"]:
                atomic_write(folder / CACHE, encode(candidate))
        if instructions(folder) != info["how"]:
            try:
                atomic_write(folder / INFO_CACHE, encode(info))
            except OSError:
                pass  # A contact-cache failure must not defer use of valid new notes.
        return load(folder)
    except (OSError, ValueError, RecursionError, HTTPException, EOFError):
        return None


def aliases(folders, characters):
    """Use local identity dictionaries for redaction only, across account switches."""
    from forever_app.saved import addontables
    result = set(characters)
    for account, folder in folders:
        result.update((account, Path(folder).parent.name))
        store = addontables.load(folder, "DataStore.lua")
        ids = (store.get("DataStore_CharacterIDs") or {}).get("Set") or {}
        for key in ids:
            if isinstance(key, str):
                result.update(key.split(".", 2)[1:])
        result.update((addontables.load_companion(folder).get("chars") or {}).keys())
        result.update(str(key).split("-")[0].strip() for key in addontables.load_altsforever(folder).get("chars") or {})
        # Some Forever DataStore keys omit the realm. Include local folder names.
        home = Path(folder).parent
        if Path(folder).name.lower() != "savedvariables":
            continue
        for realm in home.iterdir():
            if realm.is_dir() and realm.name.lower() != "savedvariables":
                result.add(realm.name)
                result.update(c.name for c in realm.iterdir() if c.is_dir())
    return {s for s in result if isinstance(s, str) and s.strip()}


def scrubber(names):
    """A function that masks local names, email addresses and similar in a piece of text."""
    from urllib.parse import unquote_plus
    import unicodedata

    def normal(s):
        return unicodedata.normalize("NFKC", s)

    tokens = {token for name in names for token in [normal(name), *normal(name).split()] if token}
    # Mask substrings conservatively. Very short aliases must be standalone.
    terms = [re.escape(s) if len(s) >= 3 else r"(?<![^\W_])" + re.escape(s) + r"(?![^\W_])"
             for s in sorted(tokens, key=len, reverse=True)]
    private = re.compile("|".join([r"Player-[\w-]+", r"[\w.-]+@[\w.-]+", r"\w+#\d{3,}", *terms]), re.I)

    def scrub(s):
        decoded = normal(s)
        for _ in range(4):
            value = normal(unquote_plus(decoded))
            if value == decoded:
                break
            decoded = value
        if private.search(decoded) or private.search(normal(s)):
            return private.sub("…", decoded)
        return s

    return scrub


def export(personal, chosen, points, names):
    """Construct a fresh document. Never serialise a character or an event record."""
    scrub = scrubber(names)
    notes = {}
    for qid in chosen:
        n = entry(personal["notes"][str(qid)])
        n["tip"] = scrub(n["tip"])
        if scrub(n["by"]) != n["by"]:
            n["by"] = ""
        if "source" in n and scrub(n["source"]) != n["source"]:
            del n["source"]
        for p in n["spots"]:
            if "label" in p:
                p["label"] = scrub(p["label"])
        notes[str(qid)] = n
    for qid, point in points:
        note = notes.setdefault(str(qid), dict(tip="", spots=[], checked=date.today().isoformat()))
        # Drop everything except coordinates and kind, even a locally supplied label.
        point = spot({k: point[k] for k in ("kind", "zone", "x", "y")})
        if point not in note["spots"]:
            note["spots"].append(point)
    if not notes:
        raise ValueError("Tick at least one contribution.")
    return validate(document(notes))


def issue(text):
    """-> the address of a new issue with these notes in it, or without them when they are too long for one"""
    title = "Quest notes contribution"
    full = about.issue(title=title, body=text)
    if len(full) <= about.LONGEST:
        return full, False
    return about.issue(title=title, body=f"{title}. Please attach the saved file before submitting."), True


def preview(base, paths):
    """Group by quest, keeping each distinct proposal. No implicit last-file winner."""
    groups, errors = {}, []
    total = 0
    for i, path in enumerate(paths, 1):
        if i > 200:
            errors.append("Review at most 200 files per batch.")
            break
        try:
            doc = read(path)
            total += len(encode(doc))
            if total > 4 * 1024 * 1024:
                errors.append("Over 4 MiB of notes. Split this batch.")
                break
            for key, proposal in doc["notes"].items():
                variants = groups.setdefault(key, [])
                if proposal not in variants:
                    variants.append(proposal)
        except (OSError, ValueError) as exc:
            errors.append(f"File {i} · {exc if isinstance(exc, ValueError) else 'Cannot read file'}")
    rows = []
    for key, variants in groups.items():
        old = base["notes"].get(key)
        for proposal in variants:
            if old == proposal:
                continue
            state = "Conflict" if len(variants) > 1 else ("Changed" if old else "New")
            rows.append((key, state, old, proposal))
    return rows, errors


def merge(base, choices):
    if not choices:
        raise ValueError("Accept a proposal first.")
    notes = dict(base["notes"])
    for key, note in choices.items():
        notes[key] = entry(note)
    return validate(document(notes, base["version"] + 1))


def add_spots(old, proposal):
    combined = list(old["spots"])
    for s in proposal["spots"]:
        if s not in combined:
            combined.append(s)
    if combined == old["spots"]:
        raise ValueError("No new spots to add.")
    return entry(dict(old, spots=combined))
