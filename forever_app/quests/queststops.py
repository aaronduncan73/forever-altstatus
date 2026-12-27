"""Adapt the existing chain and Questie readers to immutable quest stops."""
from forever_app.maps import outdoor
from forever_app.program import errlog
from forever_app.quests import questiedb
from forever_app.saved.questheadway import Progress
from forever_app.panel.details import quest_record
from forever_altstatus.quests import checklist
from forever_altstatus.quests.destination import Place, Step, resolve


def steps(chain, who, record):
    """Read the states already calculated for the chain, including optional leads."""
    app = chain.tab.app
    progress = Progress(app, who)
    result = []
    for qid, _ in getattr(chain, "steps", [(chain.quest_id, 1)]):
        info = (chain.zx.info(qid) if chain.zx else None) or {}
        title = record["name"] if qid == chain.quest_id else info.get("name") or f"Quest {qid}"
        lead = None
        if getattr(chain, "kind_of", {}).get(qid) == "lead":
            lead = info.get("breadcrumb_for") or info.get("next") or chain.quest_id
        if hasattr(chain, "states"):
            state = chain.states[qid]
        else:
            state = chain.single_state(qid, who, info or record)
        if state == "log" and progress.states.get(qid) == -1:
            state = "failed"
        result.append(Step(qid, title, state, lead, _can_hand_in(progress, qid, record if qid == chain.quest_id else None)))
    return tuple(result)


def _can_hand_in(progress, qid, record):
    found = progress.quest(qid, record)
    return found.hand_in and (found.delivery or not progress.uncertain)


def _spawns(db, kind, key, middle):
    if kind == "item":
        sources = db.item_sources(key) or {}
        for npc in sources.get("drops", ())[:4]:
            yield from db.npc_places(npc, most=4, middle=True)
        for obj in sources.get("objects", ())[:3]:
            yield from db.object_places(obj, most=4, middle=True)
    else:
        lookup = db.object_places if kind == "object" else db.npc_places
        yield from lookup(key, most=4, middle=middle)


def known(zx, target, role):
    kind, key, name = target[:3]
    if not zx or (kind == "item" and role != "do"):
        return
    try:
        for zone, x, y in _spawns(zx.db, kind, key, role == "do"):
            mid = outdoor.zone_id(zx.zone_name(zx.top_zone(zone)) or "")
            if mid and x is not None and y is not None:
                yield Place(name, mid, x, y, questiedb.source(zx.db), (kind, key))
    except Exception:
        errlog.note()


def _label(text):
    return "".join(c for c in text.casefold() if c.isalnum())


def _spots(app, qid, role, targets):
    for source, note in app.panel.quest_book.layers(qid):
        for spot in note["spots"]:
            kind = "do" if spot["kind"] == "object" else spot["kind"]
            if kind == role:
                yield spot, source, None
    items = {key for kind, key, *_ in targets if kind == "item"}
    for spot, item in app.quest_spots.get(qid, ()):
        kind = "do" if spot["kind"] == "object" else spot["kind"]
        if kind == role and (not item or item in items):
            yield spot, "Companion", item


def locations(app, zx, qid, record, role):
    targets = record[{"start": "starts", "end": "ends", "do": "targets"}[role]]
    results = []
    for spot, source, item in _spots(app, qid, role, targets):
        name = spot.get("label", "")
        match = next((t for t in targets if _label(t[2]) == _label(name)
                      or (item and t[:2] == ("item", item))), None)
        if not match and len(targets) == 1 and (not name or role != "do"):
            match = targets[0]
        label = name or (match[2] if match else "Quest spot")
        results.append(Place(label, spot["zone"], spot["x"], spot["y"], source,
                             match[:2] if match else (), bool(targets and not match)))
    for target in targets:
        points = tuple(known(zx, target, role))
        results.extend(points)
        if not points and not any(p.target == target[:2] for p in results):
            results.append(Place(target[2], None, None, None, questiedb.source(zx.db if zx else None), target[:2]))
    return tuple(results)


def _unfinished(app, who, qid, record, places):
    """The spots still worth a visit. All of them when the log knows of more to do than the counts show."""
    done = checklist.finished(Progress(app, who).quest(qid, record), record["targets"])
    left = tuple(p for p in places if p.target not in done)
    return left if any(not p.unmatched for p in left) else places


def facts(chain, who, record):
    app = chain.tab.app
    qid = chain.quest_id
    line = steps(chain, who, record)
    dest = resolve(qid, line, {})
    places, records = {}, {qid: record}
    if dest.role:
        # The next visit, then everything after it up to the hand-in.
        roles = ("start", "do", "end")
        related = [(dest.quest, role) for role in roles[roles.index(dest.role):]]
        related += [(s.quest, "end") for s in line if s.lead_for == dest.quest and s.ready]
        for key, role in related:
            if key not in records:
                records[key] = quest_record(key, app.reference.plan, chain.zx)
            found = locations(app, chain.zx, key, records[key], role)
            places[key, role] = _unfinished(app, who, key, records[key], found) if role == "do" else found
    return qid, line, places
