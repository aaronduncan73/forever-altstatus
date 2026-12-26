"""How hard a quest's fights are, from the levels and ranks of what it asks you to kill."""

ELITE = 1, 2, 3         # Questie's ranks: elite, rare elite and boss. 4 is rare, and no stronger than others.
UNKNOWN = 1000          # it writes 9999 for a level nobody knows
ALONE = 4               # how far above an elite most characters can take it by themselves


def _level(row):
    level = row.get(4) or 0
    return level if 0 < level < UNKNOWN else None


def _fights(db, qid, friends):
    """For each thing the quest needs that only a fight can give: the rows of all who will do.
    People on the character's own side (`friends`, "A" or "H") are there to talk to."""
    goals = db._safe("Quest-%d-10" % qid) or []
    if isinstance(goals, dict):
        goals = [goals.get(i) for i in range(1, 6)]
    for kind, part in zip(("kill", "object", "item", "rep", "credit"), goals):
        for entry in part or []:
            wanted = entry[0] if isinstance(entry, list) and entry else None
            mobs = wanted if isinstance(wanted, list) else [wanted]
            if kind == "item" and isinstance(wanted, int):
                found = db.item_sources(wanted)
                mobs = found["drops"] if not found["objects"] and not found["vendors"] else []
            elif kind not in ("kill", "credit"):
                continue
            rows = [db.npc(n) for n in mobs if isinstance(n, int)]
            if rows and not any(friends in (row.get(13) or "") for row in rows):
                yield rows


def foes(db, qid, friends):
    """The level of the hardest thing the quest needs killed, taking the easiest source of each, or None."""
    easiest = (min(filter(None, map(_level, rows[:4])), default=None) for rows in _fights(db, qid, friends))
    return max(filter(None, easiest), default=None)


def elites(db, qid, friends):
    """[(name, level or None)]: the easiest elite for each thing that nobody weaker can give."""
    found = {}
    for rows in _fights(db, qid, friends):
        if not all(row.get(6) in ELITE for row in rows):
            continue
        row = min(rows, key=lambda r: _level(r) or UNKNOWN)
        if _level(row) or not row.get(13):          # a leader of the other side, of no known level, is there to talk to
            found[row.get(1) or "an elite"] = _level(row)
    return list(found.items())


def outdoors(source, qid, friends):
    """The elites of a quest outside an instance. Inside one everything takes a group, so nothing is said."""
    record = source.info(qid)
    return source.db.elites(qid, friends) if record and not source.instance_of(record["zone"]) else []


def alone(level, needed, quest_level):
    """Whether a character of this level can go without a group. Where an elite's level isn't known, the quest's is used."""
    return all(level >= (elite or quest_level or 0) + ALONE for _name, elite in needed)


def demand(q, mobs, somewhere):
    """The level to compare with the character's: the mobs', else the quest's own.
    A quest with nowhere to work (a delivery) asks for no fighting."""
    return mobs or (q["level"] if somewhere else 0)
