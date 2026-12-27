"""Every character's state, from whichever addon saw them last, and what each is called."""
from contextlib import contextmanager
from contextvars import ContextVar
import os
import time

from forever_altstatus.saved import characters, people, roster
from forever_altstatus.saved.reader import FolderReader, Unusable, array_values
from forever_app.saved import luasv

CLASSES, RACES, REST_CAP = characters.CLASSES, characters.RACES, characters.REST_CAP
bits, parked, pct = characters.bits, characters.parked, characters.pct
MAX_LEVEL, ONLINE_TIMESTAMP = characters.MAX_LEVEL, characters.ONLINE_TIMESTAMP
REST_PER_8H, EIGHT_HOURS = characters.REST_PER_8H, characters.EIGHT_HOURS


def money(copper):
    g, rem = divmod(int(copper), 10000)
    s, c = divmod(rem, 100)
    return "%dg %02ds %02dc" % (g, s, c)


def dur(seconds):
    seconds = int(seconds)
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return "%dd %dh" % (d, h)
    if h:
        return "%dh %dm" % (h, m)
    return "%dm" % m


# Characters are known by their first name, unless two share it: then by
# their full name ("Ada North" and "Ada South"), so neither overwrites the
# other. read() sets which first names are shared.
_SHARED_FIRST = set()
_LOCAL_FIRST = ContextVar("account_roster", default=None)


@contextmanager
def local_roster(names=()):
    """Give a single-account reader private short names, including on the F5 worker."""
    token = _LOCAL_FIRST.set(shared_first_names(names))
    try:
        yield
    finally:
        _LOCAL_FIRST.reset(token)


shared_first_names = roster.shared_first_names


def set_roster(full_names):
    """Note which first names more than one character has."""
    local = _LOCAL_FIRST.get()
    roster = _SHARED_FIRST if local is None else local
    roster.clear()
    roster.update(shared_first_names(full_names))


def label(name, shared=None):
    """Use the full name where two characters share a first name."""
    if shared is None:
        shared = _LOCAL_FIRST.get()
    return roster.label(name, _SHARED_FIRST if shared is None else shared)


def quest_completions(data, *, label=label):
    """Completed quests in the current reader's character namespace."""
    out = {}
    chars = ((data.get("QuestieConfig") or {}).get("char")) or {}
    for key, c in chars.items():
        if not isinstance(c, dict) or not isinstance(c.get("complete"), dict):
            continue
        who = label(str(key).split(" - ")[0])
        out[who] = {int(q) for q, v in c["complete"].items()
                    if v and str(q).lstrip("-").isdigit()}
    return out


def completion_history(questie, companion, *, label=label):
    """Per-character union and source counts. Missing means no evidence."""
    done = quest_completions(questie, label=label)
    counts = {name: {"Questie": len(ids)} for name, ids in done.items()}
    chars = companion.get("chars") or {}
    for key, row in (chars.items() if isinstance(chars, dict) else ()):
        values = row.get("completed") if isinstance(row, dict) else None
        if isinstance(values, dict):  # luasv decodes dense Lua arrays as 1-based maps
            values = [k if v is True else v for k, v in values.items()]
        if not isinstance(values, list):
            continue
        ids = {q for q in values if type(q) is int and 0 < q <= 2147483647}
        if ids:
            who = label(key)
            counts.setdefault(who, {})["Companion"] = len(ids)
            done.setdefault(who, set()).update(ids)
    return done, counts


def _sv_table(sv_dir, filename):
    return FolderReader(sv_dir, luasv.load).table(filename)


def _altoholic(reader):
    """-> (DataStore's numbers, its records). Unusable when there are none that can be read."""
    filename = "DataStore_Characters.lua"
    path = os.path.join(reader, filename)
    if reader.observe(filename) is None:
        raise Unusable("No characters in %s. Log each one in and out once with the companion addon on, or pass --sv with "
                       "your SavedVariables folder." % os.fspath(reader))
    info = reader.table(filename).get("DataStore_Characters_Info")
    if not info:
        raise Unusable("No DataStore_Characters_Info in %s - is Altoholic installed?" % path)
    try:
        return characters.records(info, reader.missed)
    except ValueError as error:
        raise Unusable("No character in %s can be read. Log one in and out to have the game write "
                       "it again." % path) from error


def _saved(reader, filename, table):
    found = reader.table(filename).get(table)
    return found if isinstance(found, dict) else {}


def _deleted(reader):
    """Whom somebody deleted in Altoholic: it takes them off the one list, and leaves them on the other."""
    try:
        ids = _saved(reader, "DataStore.lua", "DataStore_CharacterIDs")
    except (OSError, ValueError):
        return set()
    known, there = array_values(ids.get("List")), ids.get("Set")
    return {str(key).split("..", 1)[-1] for key in known if isinstance(there, dict) and key not in there}


def read_folder(reader, *, with_spells=False):
    """-> (everybody's row, what each is called for short, {the name in their row: the `Person` that another addon saved})."""
    now = time.time()
    others = people.read(_saved(reader, "ForeverAltStatus.lua", "ForeverAltStatusDB"), _saved(reader, "AltsForever.lua", "AltsForeverDB"),
                         now=now)
    try:
        records = _altoholic(reader)
    except Unusable:
        if not others:
            raise
        records = [], []                        # the others are enough
    others = people.still_there(others, _deleted(reader), records[1])
    local = roster.for_names([*(c["name"] for c in records[1]), *others])
    rows, others = people.joined(characters.observations(reader.table, records, local, with_spells), others,
                                 now=now, with_spells=with_spells)
    return rows, local, others


def read(sv_dir, *, with_spells=False):
    reader = FolderReader(sv_dir, luasv.load)
    result, *_ = read_folder(reader, with_spells=with_spells)
    reader.manifest.verify()
    set_roster(row["name"] for row in result)
    return result
