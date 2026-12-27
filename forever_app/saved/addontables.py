"""One table out of an addon's saved file, and whose record is whose in DataStore's.

Every reader accepts a folder's path, or a FolderReader that parses each file only once for all of them.
"""
from forever_app.saved import charread
from forever_altstatus.saved.reader import FolderReader, array_values
from forever_app.saved import luasv


def short(name):
    """'Name Surname-Realm' -> 'Name' (the full name when another character
    shares the first name: charread.label)."""
    return charread.label(name)


def load(sv_dir, filename):
    """Collectors accept a shared folder reader or a one-off folder path."""
    reader = sv_dir if isinstance(sv_dir, FolderReader) else FolderReader(sv_dir, luasv.load)
    return reader.table(filename)


def load_companion(sv_dir):
    """The Forever Alt Status addon's saved table, or {} without it."""
    data = load(sv_dir, "ForeverAltStatus.lua").get("ForeverAltStatusDB")
    return data if isinstance(data, dict) else {}


def load_altsforever(sv_dir):
    """AltsForever's whole saved table, or {} if the addon isn't installed."""
    return load(sv_dir, "AltsForever.lua").get("AltsForeverDB") or {}


def datastore_names(sv_dir, label=short, suffix=""):
    """{DataStore character number: short name}."""
    ids = (load(sv_dir, "DataStore.lua" + suffix).get("DataStore_CharacterIDs") or {}).get("Set") or {}
    return {number: label(key.split("..", 1)[-1]) for key, number in ids.items()}


def datastore_records(sv_dir, filename, table, label=short, suffix=""):
    """[(short name, record)] from one of DataStore's per-character arrays."""
    names = datastore_names(sv_dir, label, suffix)
    records = load(sv_dir, filename + suffix).get(table) or {}
    if not isinstance(records, dict):
        records = dict(enumerate(array_values(records), 1))
    return [(names[n], r) for n, r in records.items()
            if n in names and isinstance(r, dict)]
