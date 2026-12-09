"""Which character a saved setting belongs to.

Roles, goals and profession plans are saved against a character's GUID
(from DataStore), so they stay with the right character when the name shown
changes (two characters sharing a first name are shown by full name). Older
files used the name shown; such an entry moves over when the name belongs
to exactly one character, and is kept untouched otherwise, so nothing is
lost if it can't be placed yet.

`roster` is {name shown: row} where a row has "name" (the full name) and
"guid" (or None when DataStore hasn't recorded one).
"""


def key(roster, who):
    row = roster.get(who)
    if not row:
        return who
    return row.get("guid") or "name:%s" % row["name"]


def owner(roster, saved):
    """The name shown for a saved key, or None if it isn't (uniquely) one
    of the characters in the roster."""
    for who in roster:
        if saved == key(roster, who):
            return who
    if isinstance(saved, str) and not saved.startswith(("Player-", "name:", "_")):
        hits = {w for w, row in roster.items()
                if saved in (w, row["name"]) or saved == row["name"].split(" ")[0]}
        if len(hits) == 1:
            return hits.pop()
    return None


def by_label(roster, mapping):
    """{saved key: v} -> ({name shown: v}, {key: v} for entries that aren't
    one of the roster's characters)."""
    mine, rest = {}, {}
    for saved, value in (mapping or {}).items():
        who = owner(roster, saved)
        if who is None:
            rest[saved] = value
        else:
            mine[who] = value
    return mine, rest


def by_key(roster, mine, rest):
    """The reverse of by_label, for saving."""
    out = dict(rest)
    out.update({key(roster, who): value for who, value in mine.items()})
    return out
