"""What a quest gives and takes in words: the XP of its kills, apart from that of the quest itself, and its time."""
from forever_altstatus.quests import experience
from forever_altstatus.wording import listed, plural, spell


def figures(xp):
    """'1,890': three figures are as sure as an estimate gets."""
    return format(int(round(xp, min(0, 3 - len(str(round(xp)))))), ",")


def roughly(xp):
    return "about " + figures(xp)


def worth(hub):
    """The XP of a stop: what its quests give there, what comes when the rest is handed in somewhere else, and what its kills give."""
    here, later, kills = hub["xp"], hub.get("later"), hub.get("kills")
    said = ["%s XP%s" % (format(here, ","), " here" if later else "")] if here or not (later or kills) else []
    said += ["%s XP when handed in" % format(later, ",")] if later else []
    said += ["%s XP from kills" % roughly(kills)] if kills else []
    return listed(said)


def in_all(hub):
    """The same as one number, for a list that has no room for more."""
    return "%s XP" % roughly(sum(hub.get(kind) or 0 for kind in ("xp", "later", "kills"))) if hub.get("kills") else worth(hub)


def fights(quest):
    """'about 1,890 more from 10 kills', for a quest of a stop. A creature counts for every quest there that asks for it."""
    needs, count = quest.get("needs"), round(quest["asks"].kills) if quest.get("asks") else 0
    if not count:
        return ""
    if not round(needs.kills):
        return "its kills count for another quest here too"
    said = plural(round(needs.kills), "kill" if round(needs.kills) == count else "more kill")
    return "%s more from %s" % (roughly(quest["kills"]), said) if quest["kills"] else said + " too low to give XP"


def takes(found, pace, quest, zone, begun=False):
    """'Takes about 9 minutes: your characters did it 3 times.' What a quest's page says of its time, and what that rests on.
    `found` is QuestWork's answer for it, and `pace` holds the times it was made from."""
    minutes, how = found["minutes"], found["how"]
    if how == "timed":
        times = len(pace["quests"][quest])
        basis = ": your characters did it " + ("once" if times == 1 else "%d times" % times)
    elif how == "players":
        players = pace["others"][quest].players
        basis = ": %s timed it" % ("another player" if players == 1 else "%d other players" % players)
    else:
        basis = {"counted": ", counted from what it asks for", "zone": ", your average for a quest in " + zone}.get(
            how, ", your average for a quest")
    return "%s %s%s.\n" % ("From start to end it takes" if begun else "Takes",
                           "less than a minute" if minutes < 1 else "about " + spell(minutes), basis)


def route(stops, row):
    """What a whole route takes and gives, for the top of its page."""
    minutes = sum(hub["minutes"] + hub["travel"] for hub in stops)
    quests, kills, rested = (sum(hub.get(kind) or 0 for hub in stops) for kind in ("xp", "kills", "rested"))
    xp = quests + kills + rested
    levels = experience.levels_worth(row["level"], row.get("xp") or 0, xp)
    parts = ["%s from the quests" % format(quests, ","), "%s from the kills" % figures(kills)] if kills else []
    parts += ["%s more for being rested" % figures(rested)] if rested else []
    return "About %s and %s XP (%.1f levels), or %s XP an hour%s.\n" % (
        spell(minutes), figures(xp), levels, figures(xp * 60 / max(1, minutes)), ": " + listed(parts) if parts else "")
