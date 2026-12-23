"""When one character's record can't be read, find whose it is and read everyone else's.

Only used after a part has failed, so a sound set of files costs nothing extra.
"""
import copy

# Where each file keeps one entry per character: file name, then the way down to them.
SAVED = {"DataStore.lua": ("DataStore_CharacterIDs", "Set"), "Questie.lua": ("QuestieConfig", "char"),
         "AltsForever.lua": ("AltsForeverDB", "chars"), "ForeverAltStatus.lua": ("ForeverAltStatusDB", "chars")}
PASSED = *SAVED.values(), ("chars",)       # the same, once taken out of its file


def owner(key):
    """The full name in "Default..Ada Vale", "Ada Vale - Realm" or "Ada Vale-Realm"."""
    return str(key).split("..", 1)[-1].split("-")[0].strip()


def kept(table, way, who):
    """A copy of `table` with only these characters at the end of `way`. The original stays as it is."""
    name, rest = way[0], way[1:]
    inner = table.get(name) if isinstance(table, dict) else None
    if not isinstance(inner, dict):
        return table
    return {**table, name: kept(inner, rest, who) if rest else
            {key: value for key, value in inner.items() if owner(key) in who}}


def view(value, who):
    """An argument of a collector as if only these characters had been saved."""
    if hasattr(value, "table"):
        only = copy.copy(value)
        only.table = lambda name: kept(value.table(name), SAVED[name], who) if name in SAVED else value.table(name)
        return only
    for way in PASSED:
        value = kept(value, way, who)
    return value


def read(collect, args, options, people, faults):
    """-> (what `collect` makes of the readable characters, the names of the others).

    LookupError when it isn't one character's record that is wrong."""
    def attempt(who):
        return collect(*(view(value, who) for value in args), **options)

    people, sound = [owner(name) for name in people], set()
    for name in people:
        try:
            attempt({name})
        except faults:
            continue
        sound.add(name)
    if not sound or len(sound) == len(people):
        raise LookupError("Not one character's record")
    return attempt(sound), [name for name in people if name not in sound]
