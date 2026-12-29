"""Durable personal JSON. Caches and exports have separate policies.

A file may have changed since this program read it, because another copy of the program is open on the same folder.
So a save puts only what changed here into what is on the disk, and leaves the rest of the file as it is there.
"""
import json
import os
from pathlib import Path
import tempfile
import time

from forever_app.program import errlog

WAITS = .01, .02, .04, .08, .16     # seconds between two tries to replace a file

_known = {}         # file -> its content as this program last read or wrote it
unreadable = {}     # name of a file that couldn't be read -> what is used in its place, in words for the player


def _plain(data):
    """As it comes back from the disk: a tuple as a list, a number as a key in quotes."""
    return json.loads(json.dumps(data, ensure_ascii=False, allow_nan=False))


def _remember(path, data):
    try:
        _known[str(path)] = _plain(data)
    except (TypeError, ValueError, RecursionError):
        _known.pop(str(path), None)     # a reader made something else of it


def _merged(path, data, reader):
    """`data`, with what another copy of the program changed in the file meanwhile."""
    before = _known.get(str(path))
    if before is None:
        return data
    try:
        disk = _plain(reader(path))
    except (OSError, ValueError, TypeError, RecursionError):
        return data
    if disk == before or not isinstance(disk, dict):
        return data
    out = dict(disk)
    for key in [*before, *data]:
        if key not in data:
            out.pop(key, None)
        elif key not in before or data[key] != before[key]:
            out[key] = data[key]
    return out


def read_object(path):
    with path.open(encoding="utf-8-sig") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    return data


def backup(path):
    return Path(str(path) + ".bak")


def read_json(path, reader=read_object):
    """Use the same validator on both copies. Preserve errors for strict callers."""
    path = Path(path)
    try:
        data = reader(path)
    except (OSError, ValueError, RecursionError) as original:
        data = _from_backup(path, reader, original)
        errlog.note(f"Recovered {path.name} from its backup")
        if not isinstance(original, FileNotFoundError):
            unreadable[path.name] = "what was in it before the last save is used"
    _remember(path, data)
    return data


def _from_backup(path, reader, original):
    try:
        return reader(backup(path))
    except FileNotFoundError:
        pass
    if isinstance(original, FileNotFoundError):
        _remember(path, {})             # there is none yet
    raise original


def load(path, unset=None):
    """What is in the file, or nothing. `unset`: what the program goes by where the file doesn't say, and saves with the rest."""
    try:
        return read_json(path)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as error:
        errlog.note()
        if isinstance(error, OSError):
            _remember(path, unset or {})        # out of reach for now. A save adds to what is in it, and takes nothing away
        unreadable[Path(path).name] = "it starts empty"
        return {}


def damaged(path):
    """Where a file that can't be read any more goes, so that somebody can still mend it: beside any from before."""
    path, number = Path(path), 1
    while (kept := path.with_name(path.stem + ("-%d" % number if number > 1 else "") + ".damaged.json")).exists():
        number += 1
    return kept


def _stage(path, mode, emit):
    options = {} if "b" in mode else {"encoding": "utf-8", "newline": "\n"}
    stream = tempfile.NamedTemporaryFile(mode, dir=path.parent, prefix=path.name + ".",
                                         suffix=".tmp", delete=False, **options)
    temp = Path(stream.name)
    try:
        with stream:
            emit(stream)
            stream.flush()
            os.fsync(stream.fileno())
        return temp
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def put(temp, path):
    """Put `temp` in the place of `path`, at one stroke. Windows refuses that at the moment when another program reads the old
    one, such as a virus scanner or OneDrive, so it is tried a few times."""
    for wait in WAITS:
        try:
            return os.replace(temp, path)
        except PermissionError:
            time.sleep(wait)
    return os.replace(temp, path)


def replace_json(path, data, reader=read_object):
    """Raise on failure for transactional callers. Never rotate a broken primary."""
    path = Path(path)
    own = _plain(data)
    whole = _merged(path, own, reader)
    temp = _stage(path, "w", lambda f: json.dump(
        whole, f, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    try:
        reader(temp)
        try:
            previous = path.read_bytes()
        except FileNotFoundError:
            pass
        else:
            old = _stage(path, "wb", lambda f: f.write(previous))
            try:
                reader(old)
            except (ValueError, RecursionError):
                put(old, damaged(path))     # and the last good backup stays
            else:
                put(old, backup(path))
            finally:
                old.unlink(missing_ok=True)
        put(temp, path)
        _known[str(path)] = own
    finally:
        temp.unlink(missing_ok=True)


def write_text(path, text):
    """Put this text in the file at one stroke, so that nobody reads half of it. A file that has it already is left alone."""
    path = Path(path)
    try:
        if path.read_text(encoding="utf-8") == text:
            return
    except (FileNotFoundError, UnicodeError):
        pass
    temp = _stage(path, "w", lambda f: f.write(text))
    try:
        put(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, data, reader=read_object):
    try:
        replace_json(path, data, reader)
    except (OSError, ValueError, TypeError, RecursionError):
        errlog.note()
        return False
    return True
