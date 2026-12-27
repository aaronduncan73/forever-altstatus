"""Zones > Story and camps: why a zone fits a character, its quest chains, and its monsters' levels.

Everything is worked out from the player's own Questie, or the bundled quest data without it. The idea of zone stories, chapters and
reasons comes from Adventure Guide Forever (GPL-3.0-or-later). None of its code or data is here.
"""
from forever_app.panel import panelpages
from functools import partial

from forever_app.program import errlog
from forever_app.quests import questiedb
from forever_altstatus.quests import eligibility, stories
from forever_app.saved.questheadway import Progress

ELITE = {1: "elite", 2: "rare elite", 3: "boss", 4: "rare"}


def levels(npc):
    """'11', '9–10' or '11 elite' from Questie's row. '' when it has no level."""
    low, high = npc.get(4) or 0, npc.get(5) or 0
    if not low:
        return ""
    text = f"{low}–{high}" if high > low else str(low)
    return text + (" " + ELITE[npc[6]] if npc.get(6) in ELITE else "")


def targets(db, quest_id):
    """NPC IDs a quest has you fight, for the kill itself or for what they drop."""
    parts = db._safe("Quest-%d-10" % quest_id)
    if isinstance(parts, dict):
        parts = [parts.get(i) for i in range(1, 6)]
    out = []
    for kind, part in zip(("kill", "object", "item"), parts or []):
        ids = [e[0] for e in part or [] if isinstance(e, list) and e and isinstance(e[0], int)]
        if kind == "kill":
            out += ids
        elif kind == "item":
            out += [npc for i in ids for npc in db.item_sources(i)["drops"][:4]]
    return list(dict.fromkeys(out))


class ZoneStory:
    """One character's view of one zone."""

    def __init__(self, zx, zone, who, done, active, ready=()):
        self.zx, self.zone, self.row = zx, zone, who
        self.done, self.active = done, active
        level = who["level"]
        self.now = [qid for qid, *_ in zone["quests"] if eligibility.status(
            qid, zx.records[qid], level, done, active) in ("log", "open")]
        self.todo = [qid for qid in self.now if qid not in ready]
        self.stories = stories.stories(self.now, self.line, done)

    def line(self, qid):
        return self.zx.chain_line(qid, self.row["class"], self.row["race"])

    def told(self, story):
        start = self.zx.quest_places(story.opening)["start"]
        return self.zx.records[story.opening]["name"], start[3] if start and len(start) > 3 else ""

    def reasons(self):
        level = self.row["level"]
        quests = [(self.zx.records[q]["level"], self.zx.xp_at(q, level), self.zx.xp_at(q, level + 1)) for q in self.now]
        starts = [self.zx.quest_places(q)["start"] for q in self.now if q not in self.active]
        home = next((self.zx.records[q]["zone"] for q in self.now), None)
        places = [(s[1], s[2], s[3]) for s in starts if s and s[0] == home and len(s) > 3]
        return stories.reasons(level, quests, self.stories, stories.around(places, stories.TOWN), self.told)

    def camps(self):
        """[(lowest level, name, level text, (x, y), spawns there, quest IDs)] for quests to do now."""
        found = {}
        for qid in self.todo:
            home = self.zx.records[qid]["zone"]
            for npc in targets(self.zx.db, qid):
                points = [(x, y) for zone, x, y in self.zx.db.npc_spawns(npc) if self.zx.top_zone(zone) == home]
                if points:
                    found.setdefault(npc, (points, []))[1].append(qid)
        rows = []
        for npc, (points, quests) in found.items():
            info = self.zx.db.npc(npc)
            if levels(info):
                spot, count = stories.camp(points)
                rows.append((info[4], info.get(1) or f"NPC {npc}", levels(info), spot, count, quests))
        return sorted(rows, key=lambda r: r[:2])


def read(app, who, zone):
    zx, row = app.reference.zones, app.by_name.get(who)
    plan = app.reference.plan
    if not zx or not row or not plan or not zone["quests"]:
        return None
    log = app.quest_logs.get(who, set())
    view = zx.route_view(log, app.prof_rows.get(who), app.reps.get(who), row.get("known_spells"), app.factions)
    return ZoneStory(view, zone, row, plan.completed.get(who, set()), log, Progress(app, who).ready())


def brief(app, who, zone):
    """The two strongest reasons, for the line above the zone's quests."""
    try:
        story = read(app, who, zone)
        found = story.reasons() if story else ()
    except Exception:       # missing or unexpected Questie data
        errlog.note()
        return ""
    return ". ".join(found[:2]) + "." if found else ""


def chapters(story):
    parts = [("\nStories\n", "head")] if story.stories else []
    for one in story.stories:
        name, giver = story.told(one)
        parts += [(name, "sub"), (f"  ·  chapter {one.chapter} of {one.total}\n", "dim"),
                  ("\tNext: " if one.started else "\tBegin with: ", "dim"),
                  (story.zx.records[one.quest]["name"], "", ("quest", one.quest))]
        if not one.started and giver:
            parts.append((f"  ·  from {giver}", "dim"))
        parts.append(("\n", ""))
    return parts


def monsters(story, show):
    rows = story.camps()
    if not rows:
        return []
    level = story.row["level"]
    parts = [("\nMonsters your quests need\n", "head"), ("Lowest level first. Map shows where most of them are.\n", "dim")]
    for low, name, text, spot, count, quests in rows:
        style = "bad" if low > level + stories.NEAR_LEVEL or "elite" in text else ""
        parts += [(f"{text}  {name}", style), (f"  ·  {stories.plural(count, 'spawn', 'spawns')} together  ", "dim"),
                  ("Map", "link", ("call", partial(show, spot, name))), ("\n", "")]
        for n, qid in enumerate(quests[:3]):
            parts += [("\t" if not n else ", ", ""), (story.zx.records[qid]["name"], "", ("quest", qid))]
        parts.append((f" and {len(quests)-3} more\n" if len(quests) > 3 else "\n", "dim"))
    return parts


def open_page(app, who, zone):
    name = zone["zone"]
    text = app.panel.detail_window(("zonestory", name, who), name, lambda: open_page(app, who, zone),
                                   after=panelpages.check_again("Story and camps"))
    if text is None:
        return
    parts = [(f"{name} for {who}\n", "head")]
    try:
        story = read(app, who, zone)
        if not story or not story.now:
            parts.append(("No quests here to take or do right now.\n", "dim"))
        else:
            parts.append(("\nWhy this zone fits\n", "head"))
            parts += [(f"{reason}.\n", "") for reason in story.reasons()]
            parts += chapters(story)
            parts += monsters(story, lambda spot, label: app.zones_tab.open_outdoor(
                zone=name, who=who, stop=(*spot, None, label, "Quest monster")))
            parts.append((f"\nWorked out from {questiedb.source(story.zx.db)}. Zone stories are an idea from Adventure Guide Forever.\n", "dim"))
    except Exception:
        errlog.note()
        parts.append(("Could not read the quest data.\n", "bad"))
    app.panel.rich_text(text, parts)
