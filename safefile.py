"""Durable personal JSON. Caches and exports have separate policies."""
import json
import os
from pathlib import Path
import tempfile

import errlog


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
        return reader(path)
    except (OSError, ValueError, RecursionError) as original:
        try:
            data = reader(backup(path))
        except FileNotFoundError:
            raise original from None
        errlog.note(f"Recovered {path.name} from its backup")
        return data


def load(path):
    try:
        return read_json(path)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError):
        errlog.note()
        return {}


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


def replace_json(path, data, reader=read_object):
    """Raise on failure for transactional callers. Never rotate a broken primary."""
    path = Path(path)
    temp = _stage(path, "w", lambda f: json.dump(
        data, f, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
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
                pass  # Keep the last good backup if the primary was damaged.
            else:
                os.replace(old, backup(path))
            finally:
                old.unlink(missing_ok=True)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_json(path, data, reader=read_object):
    try:
        replace_json(path, data, reader)
    except (OSError, ValueError, TypeError, RecursionError):
        errlog.note()
        return False
    return True
