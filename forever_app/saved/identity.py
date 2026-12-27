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
    return row.get("owner_key") or row.get("guid") or "name:%s" % row["name"]


def owner(roster, saved):
    """The name shown for a saved key, or None if it isn't (uniquely) one
    of the characters in the roster."""
    for who in roster:
        if saved == key(roster, who):
            return who
    if isinstance(saved, str) and saved.startswith("name:"):
        # Saved before DataStore had this character's GUID.
        hits = {w for w, row in roster.items() if row["name"] == saved[5:]
                or (row.get("account") and row.get("guid") and
                    saved[5:] == "%s (%s)" % (row["name"], row["account"]))}
        return hits.pop() if len(hits) == 1 else None
    if isinstance(saved, str) and not saved.startswith(("Player-", "name:", "_")):
        hits = {w for w, row in roster.items()
                if saved in (w, row["name"]) or saved == row["name"].split(" ")[0]}
        if len(hits) == 1:
            return hits.pop()
    return None


def shared_pick(roster, saved, visible, current=None, everyone=None):
    """Resolve an explicit choice without displacing a local group view.

    Return None when the tab should keep its pick. Resolve against the whole
    roster before filtering, so a hidden namesake cannot change ownership.
    """
    if everyone is not None and current == everyone:
        return None
    who = owner(roster, saved) if saved else None
    return who if who in visible else None


def by_label(roster, mapping):
    """{saved key: v} -> ({name shown: v}, {key: v} for entries that aren't
    one of the roster's characters)."""
    mine, rest, older = {}, {}, []
    for saved, value in (mapping or {}).items():
        who = owner(roster, saved)
        if who is None:
            rest[saved] = value
        elif saved == key(roster, who):
            mine[who] = value
        else:
            older.append((saved, who, value))
    # A name or provisional key fills in only where the character has no
    # value under its own key yet; otherwise it is kept, untouched, as is.
    for saved, who, value in older:
        if who in mine:
            rest[saved] = value
        else:
            mine[who] = value
    return mine, rest


def by_key(roster, mine, rest):
    """The reverse of by_label, for saving."""
    out = dict(rest)
    out.update({key(roster, who): value for who, value in mine.items()})
    return out


def migrate(roster, mapping):
    """-> (mapping with every entry that clearly belongs to one character
    under that character's key, whether anything moved). Running it again
    changes nothing."""
    mapping = mapping or {}
    out = by_key(roster, *by_label(roster, mapping))
    return out, out != mapping


def migrate_goals(roster, goals):
    """Choose one active row per known owner and item. Keep unresolved rows intact."""
    active, conflicts, winners = [], [], {}
    for goal in goals:
        if not isinstance(goal, dict) or type(goal.get("item")) is not int:
            active.append(goal)
            continue
        who = owner(roster, goal.get("char") or goal.get("who"))
        if who is None:
            active.append(goal)
            continue
        canonical = key(roster, who)
        pair = (canonical, goal["item"])
        stored = goal.get("char") == canonical
        normalised = goal if stored else dict(goal, char=canonical, who=who)
        if pair not in winners:
            winners[pair] = (len(active), stored, goal)
            active.append(normalised)
            continue
        index, previous_stored, original = winners[pair]
        if stored and not previous_stored:
            conflicts.append(original)
            active[index] = normalised
            winners[pair] = (index, True, goal)
        else:
            conflicts.append(goal)
    return active, conflicts
