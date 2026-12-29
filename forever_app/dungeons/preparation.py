"""Instance preparation from the active character's quest rules and saved progress."""
from collections import defaultdict
from functools import partial

from forever_app.equipment import gearplan
from forever_altstatus.quests import effort, eligibility, handins
from forever_app.dungeons import instanceref

# Access and optional routes are deliberately distinct. Absence from a snapshot
# is not proof that the character does not own the item.
KEY_SOURCES = {7146: "from Doan's Strongbox, behind Arcanist Doan in Scarlet Monastery: Library"}
KEYS = {
    "Gnomeregan": (6893, "Workshop Key · side entrance"),
    "Scarlet Monastery: Armory": (7146, "The Scarlet Key"),
    "Scarlet Monastery: Cathedral": (7146, "The Scarlet Key"),
    "City of Dalaran": (None, "Dalaran Sewer Key · check access before leaving"),
    "Zul'Farrak": (9240, "Mallet of Zul'Farrak · optional boss"),
    "Maraudon": (17191, "Scepter of Celebras · shortcut"),
    "Blackrock Depths": (11000, "Shadowforge Key · shortcut"),
    "Upper Blackrock Spire": (12344, "Seal of Ascension · check group access"),
    "Dire Maul: North": (18249, "Crescent Key"),
    "Dire Maul: West": (18249, "Crescent Key"),
    "Scholomance": (13704, "Skeleton Key"),
    "Stratholme: Living": (7146, "The Scarlet Key · opens the Scarlet Bastion"),
    "Stratholme: Undead": (12382, "Key to the City · side entrance"),
    "Barrow Deeps": (None, "Brooch of the Wardens · gated section only"),
    "Onyxia's Lair": (16309, "Drakefire Amulet · each raider"),
}
# Without these nobody gets in, short of a rogue. The other keys save a walk or open a part of it.
LOCKED = {"Scarlet Monastery: Armory", "Scarlet Monastery: Cathedral", "Dire Maul: North", "Dire Maul: West", "Scholomance"}
KEY_IDS = {item for item, _label in KEYS.values() if item}


def held(item, bags):
    """Where the last logout left an item this character should carry."""
    bags = bags or {}
    for groups, where in ((bags.get("bag_slots"), "in bags"),
                          ([bags.get("keyring_slots") or ()], "on the keyring"),
                          (bags.get("bank_slots"), "in bank · withdraw it")):
        if any(s and s.get("id") == item for group in groups or () for s in group):
            return where
    if not bags.get("bag_slots"):
        status = "bags not recorded for this character"
    elif item in KEY_IDS and bags.get("keyring_slots") is None:
        status = "not in bags · keyring not recorded"
    else:
        status = "not found at last logout"
    return " · ".join(filter(None, (status, KEY_SOURCES.get(item))))


def bring(zx, name, ids, bags, gear, done):
    items = [KEYS[name]] if name in KEYS else []
    seen = set()
    for qid in sorted(ids - done):
        small = zx.db._small("Quest-%d-S" % qid) or {}
        extra = zx._field(qid, 21) or ()
        if isinstance(extra, dict):
            extra = extra.values()
        elif isinstance(extra, int):
            extra = [extra]
        # Questie source items, not loot objectives to collect inside.
        if not hasattr(extra, "__iter__"):
            extra = ()
        for item in [small.get(11), *extra]:
            if isinstance(item, int) and item > 0 and item not in seen:
                seen.add(item)
                label = (zx.db.item(item) or {}).get("name") or f"Item {item}"
                items.append((item, label + " · " + zx.records[qid]["name"]))
    for item, label in items:
        status = ""
        if item == 16309:
            status = instanceref.amulet_status(bags, gear, done)
        elif item:
            status = held(item, bags)
        yield item, label, status


def prerequisites(zx, qid, reverse):
    q = zx.records[qid]
    required, choices = eligibility.requirements(q)
    if not any(required) and not choices and qid not in getattr(zx, "rules", {}):
        choices = sorted(reverse.get(qid, ()))
    return required, choices


def checklist_label(decision, q, choices, done):
    """A reverse Journal link can supply a prerequisite absent from the record."""
    if decision == "done":
        return "done"
    if decision == "log":
        return "in log"
    if decision == "character":
        reason = "faction, race or class"
    elif decision == "unavailable":
        reason = "unavailable for this character"
    elif decision == "level":
        reason = "level %d" % q["req"]
    elif decision == "conflict":
        reason = "conflicting quest"
    elif q.get("gate"):
        reason = str(q["gate"])
    elif decision == "locked" or (choices and not any(x in done for x in choices)):
        reason = "earlier quest"
    else:
        return "available now"
    return "not yet · " + reason


def chains(zx, targets, cls, race, level, done, log):
    """Postorder for all prerequisites, including parallel branches. Return
    the actionable frontier separately. An active child supersedes its past."""
    fits = zx.applies(cls, race)
    reverse = defaultdict(set)
    for i, q in zx.records.items():
        if q.get("next") and not q.get("breadcrumb_for"):
            reverse[q["next"]].add(i)
    result, frontier = [], set()
    for target in targets:
        rows, seen = [], set()

        def visit(i, live=True, alternative=False):
            if i in seen:
                return
            seen.add(i)
            q = zx.records.get(i)
            if not q:
                state = "done" if i in done else "in log" if i in log else "not yet · no definition"
                rows.append((i, f"Quest {i}", state, alternative))
                return
            must, choices = prerequisites(zx, i, reverse)
            decision = eligibility.status(i, q, level, done, log, fits=fits(i))
            pending = live and decision in ("open", "locked", "level")
            for pre in must:
                visit(pre, pending)
            if choices:
                # Preserve all options for inspection. Follow only one branch.
                def priority(x):
                    entry = zx.records.get(x)
                    ready = entry and eligibility.status(x, entry, level, done, log) == "open"
                    return (x not in done, x not in log, not fits(x), not ready, x)
                chosen = min(choices, key=priority)
                for pre in sorted(choices, key=priority):
                    visit(pre, pending and pre == chosen, len(choices) > 1)
            state = checklist_label(decision, q, choices, done)
            if live and state in ("available now", "in log"):
                frontier.add(i)
            rows.append((i, q["name"], state, alternative))

        visit(target)
        result.append((target, rows))
    return result, frontier


def barrow(zx, level, done, log, finished, paths, actions):
    # These two records have objectives but no starter or race/class data
    # usable for routing in older QuestieDB builds. Never infer raid access.
    steps = []
    for i in (96265, 96266):
        q = zx.records.get(i)
        if not q or q["name"] != "Secret of the Barrow Deeps":
            continue
        if i in done:
            state = "done"
        elif i in log:
            state = "in log"
        elif level < 60:
            state = "not yet · level 60"
        elif i == 96265:
            state = "not yet · check Corrupted Gemstone from raid shards"
        elif 96265 not in done:
            state = "not yet · earlier quest"
        else:
            state = "check Watchers standing with Thera Duskwhisper"
        if i not in done and (i in finished or (i == 96266 and i not in log and 96265 in done)):
            spots = zx.db.npc_places(268606, most=1)
            pin = tuple(spots[0]) + ("Thera Duskwhisper",) if spots and None not in spots[0] else None
            actions[i] = ("Hand in" if i in finished else "Check access", pin)
        steps.append((i, q["name"], state, False))
    if steps:
        paths.append((steps[-1][0], steps))


def guide(zx, entry, row, done, log, finished, bags, gear):
    cls, race, level = row["class"], row["race"], row["level"]
    fits = zx.applies(cls, race)
    name = entry["name"]
    targets = {q["id"] for q in (entry.get("fdj") or {}).get("quests", ())
               if not q.get("hidden") and not q.get("unavailable") and fits(q["id"])}
    # Include completed end quests for the checklist, even though the planner
    # normally omits them. A journal can also list class quests filed elsewhere.
    targets.update(i for i, _ in zx.dungeon_quests(name, cls, race, level, set(), also=entry["key"]))
    if entry.get("raid") == "ONYXIA":
        targets.add(6602 if race in gearplan.HORDE_RACES else 6502)
    ordered = sorted(targets, key=lambda i: (i in done, zx.records.get(i, {}).get("name", ""), i))
    paths, active = chains(zx, ordered, cls, race, level, done, log)
    actions = {}
    for i in sorted(active):
        q = zx.records[i]
        places = zx.quest_places(i)
        if i in log and i in finished:
            action, spot = "Hand in", places["end"]
        elif i in log:
            action, spot = "Objective", places["do"]
            if not spot and (i in targets or zx.instance_of(q["zone"])):
                action, spot = "Inside instance", None
        else:
            action, spot = "Pick up", places["start"]
        if spot and zx.instance_of(spot[0]):
            action, spot = "Inside instance", None
        actions[i] = action, spot
    if entry.get("raid") == "BARROW" and not targets.intersection({96265, 96266}):
        barrow(zx, level, done, log, finished, paths, actions)
    return dict(paths=paths, actions=actions,
                items=list(bring(zx, name, targets, bags, gear, done)))


def tasks(zx, guide, level, log, pace, side="A"):
    """The steps outdoors as entries of a route. `side`: the character's, "A" or "H"."""
    entries = []
    for i, (action, spot) in guide["actions"].items():
        if not spot:
            continue
        zone, x, y = spot[:3]
        label = spot[3] if len(spot) > 3 else ""
        q = zx.records[i]
        ready = action == "Hand in"
        way = partial(handins.walk, estimate=zx.travel_minutes, logged=i in log)
        mins = 1 if ready else effort.of(zx, i, zx.zone_name(zone), side, pace, way)[1] or 5
        entries.append(dict(id=i, name=q["name"], level=q["level"], zone_id=zone,
                            where=(x, y), xp=zx.xp_at(i, level), minutes=mins,
                            status="log" if i in log else "take", ready=ready,
                            upgrade=0, hard=False, action=action,
                            **{"from": label if i not in log else "", "to": label if ready else ""}))
    return entries
