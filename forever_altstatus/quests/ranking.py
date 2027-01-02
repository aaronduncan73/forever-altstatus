"""Selection and scoring rules for one stop, independent of saved files and Tk."""


OVERHEAD = 1                # minutes at a stop for selling and looking around: 480 visits to a giver took that on average
WORTH = .5                  # of the best stop's XP a minute: a quest that gives less only fills the time
LOG = 40                    # the most quests a character can have in the log


def gives(quest):
    """The XP of a quest, with that of the creatures killed for it."""
    return quest["xp"] + quest.get("kills", 0)


def cost(quest):
    """The minutes a quest takes, with its share of the way to a hand-in somewhere else."""
    return quest["minutes"] + quest.get("onward", 0)


def select_quests(quests, limit, conflict, room=float("inf"), free=LOG):
    """Keep log quests and the chain they follow even beyond the limit, then compatible pickups by XP/minute.
    Past `room`, the time that is left, nothing is added to the first quest. `free` is how many more fit in the log: what is ready
    to hand in here makes room for others, but what is still to be done here doesn't, as it is worked on together with them."""
    ordered = sorted(quests, key=lambda q: (not q.get("wanted"), q["status"] != "log", -gives(q) / cost(q)))
    kept = []
    total, taken = 0.0, 0
    for quest in ordered:
        if kept and total + cost(quest) > room:
            continue
        if quest["status"] != "log" and not quest.get("wanted"):
            if total + cost(quest) > limit or taken >= free:
                continue
            if any(conflict(quest["id"], other["id"]) for other in kept):
                continue
        kept.append(quest)
        total += cost(quest)
        taken += (quest["status"] != "log") - bool(quest.get("ready"))
    return kept


def worthwhile(quests, pace):
    """What is worth doing at a stop when the best stop gives `pace` XP a minute: never leave out a hand-in, an upgrade
    or the chain they follow, and nothing at all when every quest falls short, for then the stop as a whole is the poor one."""
    kept = [q for q in quests if q["ready"] or q["upgrade"] or q.get("wanted") or gives(q) / cost(q) >= pace * WORTH]
    return kept or quests


def score_stop(hub, travel, extra, zone_name):
    """Credit local follow-ups and upgrades. Display only the actual XP rate. What is handed in somewhere else counts for
    the choice, with the way there ("onward"), but its XP is earned "later", not at this stop. That of its "kills" is."""
    quests = hub["quests"]
    xp = sum(gives(q) for q in quests)
    if not xp and not any(q.get("wanted") or q.get("along") for q in quests):
        return False
    passing = all(q.get("along") for q in quests)       # they only take quests along before they set off
    minutes = sum(q["minutes"] for q in quests) + (0 if passing else OVERHEAD)
    onward = sum(q.get("onward", 0) for q in quests)
    hours = (minutes + travel + onward) / 60.0
    later = sum(q["xp"] for q in quests if q.get("later"))
    kills = xp - sum(q["xp"] for q in quests)
    upgrades = sum(1 for q in quests if q["upgrade"])
    bonus = min(1.45, 1 + 0.15 * upgrades)
    hub.update(credit=bonus, zone=zone_name(hub["zone_id"]), minutes=minutes, travel=travel, onward=onward,
               xp=xp - later - kills, later=later, kills=kills, score=(xp + extra / 2.0) / hours * bonus, rate=xp / hours)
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
