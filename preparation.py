"""Instance preparation from the active character's quest rules and saved progress."""
from collections import defaultdict

import gearplan
import instanceref

# Access and optional routes are deliberately distinct. Absence from a snapshot
# is not proof that the character does not own the item.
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
    "Stratholme: Undead": (12382, "Key to the City · side entrance"),
    "Barrow Deeps": (None, "Brooch of the Wardens · gated section only"),
    "Onyxia's Lair": (16309, "Drakefire Amulet · each raider"),
}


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
                items.append((item, label + " · " + zx._all[qid]["name"]))
    for item, label in items:
        status = ""
        if item == 16309:
            status = instanceref.amulet_status(bags, gear, done)
        elif item:
            status = "not confirmed"
            for field, where in (("bag_slots", "in bags"), ("bank_slots", "in bank · withdraw it")):
                if any(s and s.get("id") == item for bag in (bags or {}).get(field) or () for s in bag):
                    status = where
                    break
        yield item, label, status


def prerequisites(zx, qid, reverse):
    q = zx._all[qid]
    required = [*(q.get("pre_all") or ()), q.get("parent"), q.get("start_with")]
    choices = list(q.get("pre_any") or ())
    if not any(required) and not choices and qid not in getattr(zx, "rules", {}):
        choices = sorted(reverse.get(qid, ()))
    return list(dict.fromkeys(i for i in required if i)), choices


def chains(zx, targets, cls, race, level, done, log):
    """Postorder for all prerequisites, including parallel branches. Return
    the actionable frontier separately. An active child supersedes its past."""
    fits = zx._fits(cls, race)
    reverse = defaultdict(set)
    for i, q in zx._all.items():
        if q.get("next") and not q.get("breadcrumb_for"):
            reverse[q["next"]].add(i)
    result, frontier = [], set()
    for target in targets:
        rows, seen = [], set()

        def visit(i, live=True, alternative=False):
            if i in seen:
                return
            seen.add(i)
            q = zx._all.get(i)
            if not q:
                state = "done" if i in done else "in log" if i in log else "not yet · no definition"
                rows.append((i, f"Quest {i}", state, alternative))
                return
            must, choices = prerequisites(zx, i, reverse)
            excluded = (q.get("gate") is False or
                        (q.get("max_level") and level > q["max_level"]) or
                        any(x in done or x in log for x in q.get("exclusive") or ()))
            pending = live and i not in done and i not in log and fits(i) and not excluded
            for pre in must:
                visit(pre, pending)
            if choices:
                # Preserve all options for inspection. Follow only one branch.
                def priority(x):
                    entry = zx._all.get(x)
                    ready = (entry and entry.get("gate") is not False and entry["req"] <= level
                             and zx.ready(entry, done))
                    return (x not in done, x not in log, not fits(x), not ready, x)
                chosen = min(choices, key=priority)
                for pre in sorted(choices, key=priority):
                    visit(pre, pending and pre == chosen, len(choices) > 1)
            if i in done:
                state = "done"
            elif i in log:
                state = "in log"
            elif not fits(i):
                state = "not yet · faction, race or class"
            elif q.get("gate") is False or (q.get("max_level") and level > q["max_level"]):
                state = "not yet · unavailable for this character"
            elif q["req"] > level:
                state = "not yet · level %d" % q["req"]
            elif q.get("gate"):
                state = "not yet · " + str(q["gate"])
            elif any(x in done or x in log for x in q.get("exclusive") or ()):
                state = "not yet · conflicting quest"
            elif not zx.ready(q, done) or (choices and not any(x in done for x in choices)):
                state = "not yet · earlier quest"
            else:
                state = "available now"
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
        q = zx._all.get(i)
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
    fits = zx._fits(cls, race)
    name = entry["name"]
    targets = {q["id"] for q in (entry.get("fdj") or {}).get("quests", ())
               if not q.get("hidden") and not q.get("unavailable") and fits(q["id"])}
    # Include completed end quests for the checklist, even though the planner
    # normally omits them. A journal can also list class quests filed elsewhere.
    targets.update(i for i, _ in zx.dungeon_quests(name, cls, race, level, set(), also=entry["key"]))
    if entry.get("raid") == "ONYXIA":
        targets.add(6602 if race in gearplan.HORDE_RACES else 6502)
    ordered = sorted(targets, key=lambda i: (i in done, zx._all.get(i, {}).get("name", ""), i))
    paths, active = chains(zx, ordered, cls, race, level, done, log)
    actions = {}
    for i in sorted(active):
        q = zx._all[i]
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


def tasks(zx, guide, level, log, pace):
    entries = []
    for i, (action, spot) in guide["actions"].items():
        if not spot:
            continue
        zone, x, y = spot[:3]
        label = spot[3] if len(spot) > 3 else ""
        q = zx._all[i]
        ready = action == "Hand in"
        mins = 1 if ready else gearplan.quest_minutes(pace, i, zx.zone_name(zone))[0] or 5
        entries.append(dict(id=i, name=q["name"], level=q["level"], zone_id=zone,
                            where=(x, y), xp=zx.xp_at(i, level), minutes=mins,
                            status="log" if i in log else "take", ready=ready,
                            upgrade=0, hard=False, action=action,
                            **{"from": label if i not in log else "", "to": label if ready else ""}))
    return entries
