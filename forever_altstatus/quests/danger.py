"""How hard a quest's fights are, from the levels of what it asks you to kill."""


def _easiest(db, npcs, friends):
    """The lowest level among these. None when it isn't known, or when one is a friend to talk to."""
    rows = [db.npc(n) for n in npcs if isinstance(n, int)]
    if any(friends in (row.get(13) or "") for row in rows):
        return None
    return min((row[4] for row in rows if row.get(4)), default=None)


def foes(db, qid, friends):
    """The level of the hardest thing the quest needs killed, taking the easiest source of each,
    or None. `friends` is "A" or "H": NPCs on that side are never foes."""
    goals = db._safe("Quest-%d-10" % qid) or []
    if isinstance(goals, dict):
        goals = [goals.get(i) for i in range(1, 6)]
    levels = []
    for kind, part in zip(("kill", "object", "item", "rep", "credit"), goals):
        for entry in part or []:
            wanted = entry[0] if isinstance(entry, list) and entry else None
            if kind in ("kill", "credit"):
                levels.append(_easiest(db, wanted if isinstance(wanted, list) else [wanted], friends))
            elif kind == "item" and isinstance(wanted, int):
                found = db.item_sources(wanted)
                if not found["objects"] and not found["vendors"]:
                    levels.append(_easiest(db, found["drops"][:4], friends))
    return max((level for level in levels if level), default=None)


def demand(q, mobs, somewhere):
    """The level to compare with the character's: the mobs', else the quest's own.
    A quest with nowhere to work (a delivery) asks for no fighting."""
    return mobs or (q["level"] if somewhere else 0)
