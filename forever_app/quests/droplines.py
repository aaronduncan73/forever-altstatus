"""Which quests to abandon when the log is nearly full: what the character's files say about each, and the advice in words."""
from functools import partial

from forever_altstatus.maps import towns
from forever_altstatus.professions.training import RANK_QUESTS
from forever_altstatus.quests import dropping, effort, eligibility, logroom
from forever_altstatus.quests.ranking import LOG
from forever_altstatus.wording import listed
from forever_app.quests import killwords
from forever_app.saved.questheadway import QUEST_ITEM
from forever_app.saved.questlog import QuestLog

RANKS = {quest for sides in RANK_QUESTS.values() for line in sides.values() for quest in line}
NAMES = 5               # of the quests that there would be room for


def candidates(app, who, log, done, keep):
    """[dropping.Candidate] of the quests in `log` that can go. Not those to `keep`, what is started or ready to hand in, and
    what nobody would offer them again. An incomplete reading of the log could call a quest unstarted that isn't."""
    reading = QuestLog(app, who)
    if not reading.zones or reading.progress.uncertain:
        return []
    reading.wanted = reading.upgrades()
    found = (_candidate(app, reading, quest, set(log), done) for quest in sorted(set(log) - set(keep) - RANKS))
    return [candidate for candidate in found if candidate]


def _candidate(app, reading, quest, log, done):
    record, details = reading.zones.info(quest), reading.details(quest)
    headway = reading.progress.quest(quest, details or None)
    if not record or not details or headway.hand_in or any(kind == "item" for kind, *_rest in details["starts"]):
        return None
    zones, level, side = reading.zones, reading.row["level"], "H" if reading.progress.horde else "A"
    places = zones.quest_places(quest)
    spot = places["do"] or places["end"] or places["start"]
    zone = zones.top_zone(spot[0] if spot else record["zone"])
    make = partial(dropping.Candidate, quest, record["name"], zone_id=zone, zone=zones.zone_name(zone) if zone and zone > 0 else "")
    if reading.spent(quest, details):
        return make(why=dropping.SPENT)
    again = eligibility.status(quest, record, level, done, log - {quest}) == "open"
    if not again or record["special"] or record["classes"] or not details["starts"]:
        return None
    if headway.state == -1:
        return make(why=dropping.FAILED)
    if begun(headway):
        return None
    goods = nobody_has(reading.progress.db, headway)
    xp = zones.xp_at(quest, level)
    work, minutes, _how = effort.of(zones, quest, zones.zone_name(zone), side, app.zones_tab.zone_pace(), lambda _places: 0)
    pace = (xp + (work.xp(level) if work else 0)) / max(1, minutes or 1) if xp else float("inf")
    return make(why=dropping.GOODS if goods else None, goods=goods, pace=pace, upgrade=bool(reading.wanted and quest in reading.wanted))


def begun(headway):
    """Whether dropping it would lose any work, or nobody knows."""
    items = [*headway.items, *(part for need in headway.items if need.made_by for part in need.made_by[2])]
    return headway.other_work or any(goal.have for goal in headway.goals) or any(need.held or need.mail for need in items)


def nobody_has(db, headway):
    """'Solid Sharpening Stone', for a quest that only asks for goods to buy or make which no character has. '' for any other."""
    if headway.goals or not headway.items:
        return ""
    for need in headway.items:
        sources = db.item_sources(need.item) if need.item else None
        if not sources or sources["drops"] or sources["objects"] or need.others or need.held or need.mail \
                or (db.item(need.item) or {}).get("class") in (QUEST_ITEM, None):
            return ""
    return listed([need.name for need in headway.items])


# ---- In words ---------------------------------------------------------------------------
def reason(drop):
    if drop.why == dropping.SPENT:
        return "gives half its XP, and nothing higher comes after it"
    if drop.why == dropping.FAILED:
        return "failed, so it has to be taken again anyway"
    if drop.why == dropping.GOODS:
        return "nobody has any %s: take it again once you do" % drop.goods
    where = {dropping.NOWHERE: "no known place to work on it", dropping.HARD: "too hard for now", dropping.INSIDE: "done in a dungeon"}.get(
        drop.why, drop.zone and ("off the route in " if drop.why == dropping.AWAY else "in ") + drop.zone)
    return ", ".join(filter(None, ["not started", where, "can be taken again"]))


def room_for(advice, label):
    """'Scaring Shaky and Akiris by the Bundle in Booty Bay', by the place where they are taken."""
    places: dict = {}
    for quest, name, hub in advice.makes_room[:NAMES]:
        places.setdefault(towns.named(hub["zone"], hub["x"], hub["y"]), []).append(label(quest, name))
    more = len(advice.makes_room) - NAMES
    return listed(["%s in %s" % (listed(names), place) for place, names in places.items()] + (["%d more" % more] if more > 0 else []))


def lines(parts, advice, label):
    """The quests to drop, each with its reason. `label(quest ID, name)` tells quests of one name apart."""
    for drop in advice.drops:
        parts += [("\t", ""), (label(drop.quest, drop.name), "", ("quest", drop.quest)), ("  " + reason(drop) + "\n", "dim")]


def on_route_page(parts, count, advice, label, see_log):
    """That the quest log is nearly full, and what they could drop."""
    if LOG - count >= logroom.TIGHT:
        return
    parts += [("Quest log: %d of %d. The route takes a new quest only where there is room for it. " % (count, LOG), "dim"),
              ("See the quest log", "link", ("call", see_log)), ("\n", "")]
    if not advice or not advice.drops:
        return
    these = "this one" if len(advice.drops) == 1 else "these %d" % len(advice.drops)
    if advice.makes_room:
        parts.append(("Abandon %s to make room for %s. That route gives about %s XP an hour more:\n" % (
            these, room_for(advice, label), killwords.figures(advice.gain)), "sub"))
    else:
        parts.append(("This route fits. To take other quests as well, abandon %s first:\n" % these, "dim"))
    lines(parts, advice, label)


def in_quest_log(app, who):
    """The same quests under a character's quest log, once their route is known: it says which quests to keep."""
    planned = app.routes.plans.get(who) if who in app.by_name else None
    advice = planned.route.get("drop") if planned and planned.route else None
    if not advice or not advice.drops:
        return []
    parts = [("Could be dropped\n", "sub"), ("The log is nearly full, and What next? doesn't need these for its route.\n", "dim")]
    lines(parts, advice, partial(app.routes.quest_label, app.reference.zones, app.by_name[who]))
    return parts
