"""Selection and scoring rules for one stop, independent of saved files and Tk."""


OVERHEAD = 5                # minutes at a stop for talking, selling and looking around


def select_quests(quests, limit, conflict, room=float("inf")):
    """Keep log quests even beyond the limit, then compatible pickups by XP/minute.
    Past `room`, the time that is left, nothing is added to the first quest."""
    ordered = sorted(quests, key=lambda q: (q["status"] != "log", -q["xp"] / q["minutes"]))
    kept = []
    total = 0.0
    for quest in ordered:
        if kept and total + quest["minutes"] > room:
            continue
        if quest["status"] != "log":
            if total + quest["minutes"] > limit:
                continue
            if any(conflict(quest["id"], other["id"]) for other in kept):
                continue
        kept.append(quest)
        total += quest["minutes"]
    return kept


def score_stop(hub, travel, extra, zone_name):
    """Credit local follow-ups and upgrades. Display only the actual XP rate."""
    quests = hub["quests"]
    xp = sum(q["xp"] for q in quests)
    if not xp:
        return False
    overhead = 1 if all(q["ready"] for q in quests) else OVERHEAD
    minutes = sum(q["minutes"] for q in quests) + overhead
    hours = (minutes + travel) / 60.0
    upgrades = sum(1 for q in quests if q["upgrade"])
    bonus = min(1.45, 1 + 0.15 * upgrades)
    hub.update(zone=zone_name(hub["zone_id"]), minutes=minutes, travel=travel, xp=xp,
               score=(xp + extra / 2.0) / hours * bonus, rate=xp / hours)
    return True


def priority(hub, near):
    """A nearby hand-in beats a higher-scoring distant stop."""
    if hub["travel"] <= near and any(q["ready"] for q in hub["quests"]):
        return 0, hub["travel"]
    return 1, -hub["score"]


def choose_start(ranked, first):
    """Key by membership. Refreshed centroids and rankings may have changed."""
    if isinstance(first, dict):
        first = first.get("key")
    for hub in ranked:
        hub["key"] = (hub["zone_id"], tuple(sorted(q["id"] for q in hub["quests"])))
    selected = next((hub for hub in ranked if hub["key"] == first), None)
    best = selected or ranked[0]
    return best, [hub for hub in ranked if hub is not best][:10], selected is not None
