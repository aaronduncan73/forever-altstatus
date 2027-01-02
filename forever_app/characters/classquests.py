"""Class quests that unlock something: which are open for a character, who has the next step, and a page for each."""
from functools import partial

from forever_app.equipment.gearplan import HORDE_RACES
from forever_app.maps import travel
from forever_app.maps.services import place_words
from forever_app.professions import whatstraining
from forever_app.program import errlog
from forever_app.quests import voidquest
from forever_app.quests.whatnext import Evening
from forever_app.saved.questheadway import Progress
from forever_app.saved.questlog import ODD_DATA
from forever_altstatus import todo
from forever_altstatus.quests import classquests
from forever_altstatus.quests.classquests import DONE, LATER, OPEN, STARTED
from forever_altstatus.wording import plural

GROUPS = (STARTED, "Started"), (OPEN, "Open now"), (LATER, "From a higher level"), (DONE, "Done")


def named(unlock):
    """Its name inside a sentence."""
    return unlock.what[0].lower() + unlock.what[1:] if unlock.what.startswith("A ") else unlock.what


class ClassQuests:
    """Worked out once for each time the saved files are read."""

    def __init__(self, app):
        self.app = app
        self.known, self.places = {}, {}
        for cache in (self.known, self.places):
            app.snapshot.register_cache(cache)
        app.commands.add("class-quests", "Class quests", lambda: self.open(app.panel.detail_who()),
                         aliases=("poisons", "pet", "stance", "totem", "form"), enabled=lambda: bool(app.panel.detail_who()))

    # ---- What is open ----------------------------------------------------------------
    def of(self, who):
        """[[Way]] of each unlock, by level. Empty when nobody knows what they have learned or done."""
        if who not in self.known:
            try:
                self.known[who] = self.read(who)
            except ODD_DATA:
                errlog.note()
                self.known[who] = []
        return self.known[who]

    def read(self, who):
        app, row = self.app, self.app.by_name.get(who) or {}
        zx, plan = app.reference.zones, app.reference.plan
        if zx is None or plan is None or not (row.get("known_spells") and app.reference.knows_done(who)):
            return []
        zx.quests()
        fits = zx.applies(row["class"], row["race"])
        records = {}

        def record(quest):
            if quest not in records:
                records[quest] = zx.character_record(quest)
            return records[quest]
        lessons = voidquest.training(row, app.trainer_data)["lessons"]
        return classquests.of(classquests.Hero(
            row["class"], row["level"], record, lambda quest: bool(record(quest)) and fits(quest, record(quest)),
            plan.completed[who], app.quest_logs.get(who) or (), whatstraining.with_earlier(row["known_spells"], lessons)))

    def waiting(self, who):
        """Those worth doing first that can be done today."""
        return [ways[0] for ways in self.of(who) if ways[0].waiting and ways[0].unlock.first]

    def ahead(self, who, levels):
        """Those that open within so many levels."""
        level = self.app.by_name[who]["level"]
        return [ways[0] for ways in self.of(who) if ways[0].state == LATER and level < ways[0].unlock.level <= level + levels]

    # ---- In words -----------------------------------------------------------------------
    def name(self, quest):
        return (self.app.reference.zones.records.get(quest) or {}).get("name") or "quest %d" % quest

    def progress(self, who, quest):
        """How far a quest of their log is, or None when they don't have it yet."""
        return Progress(self.app, who).quest(quest) if quest in (self.app.quest_logs.get(who) or ()) else None

    def side(self, who):
        return "H" if self.app.by_name[who]["race"] in HORDE_RACES else "A"

    def what(self, who, way):
        """The line in the to-do list."""
        quest, thing = self.name(way.now), named(way.unlock)
        found = self.progress(who, way.now)
        if found and found.hand_in:
            return "For %s, hand in %s" % (thing, quest)
        if quest == way.unlock.what:
            return "%s %s, from a class quest" % ("Get" if way.state == OPEN else "Carry on for", thing)
        return "%s %s: %s" % ("Get" if way.state == OPEN else "Carry on for", thing, quest)

    def where(self, who, key):
        """Who to see for the next step, and how far that is."""
        way, place = self.nearest(who, key)
        found = self.progress(who, way.now)
        words = place_words(place) if place else "Ask your class trainer" if found is None else "Their quest log says where"
        if found and not found.hand_in:
            summary = found.summary()
            words = "  ·  ".join(filter(None, (summary[:1].upper() + summary[1:], "then to " + words if place else words)))
        return words

    def people(self, who, quest):
        """The NPCs to see: whoever gives it, or takes it back once it is in their log. An item can start a quest too: then
        whoever sends them to it."""
        zx, row, db = self.app.reference.zones, self.app.by_name[who], self.app.reference.plan.db
        logged = quest in (self.app.quest_logs.get(who) or ())
        details = db.quest_details(quest, self.app.reference.plan.zones) or {}
        found = [p[1] for p in details.get("ends" if logged else "starts", ()) if p[0] == "npc"]
        if not found and not logged:
            leads = [qid for qid, _step, kind in zx.chain_line(quest, row["class"], row["race"])
                     if kind == "lead" and zx.records[quest]["name"] in zx.records[qid]["name"] + " The " + zx.records[qid]["name"]]
            for lead in leads:
                found += [p[1] for p in (db.quest_details(lead) or {}).get("starts", ()) if p[0] == "npc"]
        return found

    def nearest(self, who, key):
        """(the way whose next step is nearest, its place or None). Several trainers can have the same quest."""
        if (who, key) not in self.places:
            db, zones = self.app.reference.quest_db()
            access = self.app.routes.access_for(who)
            ways = next(ways for ways in self.of(who) if ways[0].unlock.key == key)
            found = [(places[0], way) for way in ways if way.now and (
                places := access.vendors(db, zones, self.people(who, way.now), trusted=True))]
            best = min(found, key=lambda pair: pair[0]["estimate"], default=None)
            self.places[who, key] = (best[1], access.visit(best[0])) if best else (ways[0], None)
        return self.places[who, key]

    # ---- The pages ----------------------------------------------------------------------
    def open(self, who):
        """All of them for one character."""
        text = self.app.panel.detail_window(("class-quests", who), "Class quests", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        row = self.app.by_name[who]
        parts = [("Class quests for %s\n" % who, "head"),
                 ("What a %s unlocks with quests.\n" % row["class"].lower(), "dim")]
        mine = self.of(who)
        if not mine:
            parts.append(("\nNothing is recorded of what %s has learned and done. Log in with the companion addon and DataStore, and "
                          "log out again.\n" % who if not row.get("known_spells") or not self.app.reference.knows_done(who) else
                          "\nNo class quest is known that unlocks something for them.\n", "dim"))
        for state, title in GROUPS:
            ways = [found[0] for found in mine if found[0].state == state]
            if ways:
                parts.append(("\n%s\n" % title, "sub"))
            for way in ways:
                parts += [("\t", ""), (way.unlock.what, "", ("call", partial(self.open_one, who, way.unlock.key))),
                          ("   level %d" % way.unlock.level + ("  ·  " + self.name(way.now) if way.waiting else "") + "\n", "dim")]
        self.app.panel.rich_text(text, parts)

    def open_one(self, who, key):
        """Why it matters, what to have with them, the steps and the way to the next one."""
        found = next((ways for ways in self.of(who) if ways[0].unlock.key == key), None)
        if not found:
            self.open(who)
            return
        unlock = found[0].unlock
        text = self.app.panel.detail_window(("class-quest", who, key), unlock.what, partial(self.open_one, who, key), who=who, follow=self.open)
        if text is None:
            return
        parts = [(unlock.what + "\n", "head"), ("A class quest for %ss of level %d\n" % (unlock.cls.lower(), unlock.level), "dim"),
                 (unlock.why + "\n", "")]
        way, place = self.nearest(who, key) if found[0].steps else (found[0], None)
        if way.state == DONE:
            parts.append(("\n%s has it.\n" % who, "gain"))
        else:
            self.before(parts, who, way)
            self.next_step(parts, who, way, place)
            self.steps(parts, who, way, found)
        if unlock.then:
            parts += [("\nRight after\n", "sub"), (unlock.then + "\n", "")]
        parts += [("\n", ""), ("All class quests", "link", ("call", partial(self.open, who))), ("   ·   ", "dim"),
                  ("Spells to train", "link", ("call", partial(self.app.panel.open_training, who))), ("\n", "")]
        self.app.panel.rich_text(text, parts)

    def before(self, parts, who, way):
        """What to have before they set out."""
        row, db = self.app.by_name[who], self.app.reference.plan.db
        known = whatstraining.with_earlier(row["known_spells"], voidquest.training(row, self.app.trainer_data)["lessons"])
        lines = [("\t✓ %s: known\n" % need.text, "gain") if need.spell in known else ("\t%s\n" % need.text, "") for need in way.unlock.needs]
        elites = {foe for quest in way.steps for foe in db.elites(quest, self.side(who))}
        lines += [("\tA friend: %s is an elite of level %s\n" % (name, level or "?"), "warn") for name, level in sorted(elites)]
        if lines:
            parts += [("\nBefore you go\n", "sub"), *lines]

    def next_step(self, parts, who, way, place):
        quest, level = way.now, self.app.by_name[who]["level"]
        found = self.progress(who, quest)
        if way.state == LATER:
            parts.append(("\nOpens at level %d, in %s\n" % (way.unlock.level, plural(way.unlock.level - level, "level"))
                          if level < way.unlock.level else "\nThe next step opens later\n", "sub"))
        else:
            parts.append(("\nHand in now\n" if found and found.hand_in else "\nIn the quest log now\n" if found else "\nTake this next\n", "sub"))
        parts.append((self.name(quest) + "\n", "link", ("quest", quest)))
        details = self.app.reference.plan.db.quest_details(quest) or {}
        parts += [(line + "\n", "") for line in details.get("text") or ()]
        if found and not found.hand_in and found.summary():
            parts.append((found.summary() + "\n", "dim"))
        if not place:
            parts.append(("Nobody is known who %s. Ask a %s trainer.\n" % (
                "takes it back" if found else "gives it", way.unlock.cls.lower()), "dim"))
            return
        if found and not found.hand_in:
            parts.append(("Hand it in to:\n", "dim"))
        self.app.panel.service_line(parts, who, place)
        if (place["journey"] or {}).get("legs"):
            om = self.app.routes.access_for(who).om
            parts += [(line + "\n", "directions") for line in travel.describe(om, place["journey"], place["name"])]
        if way.waiting:
            parts += [("Put it first in What next?", "link", ("call", partial(self.follow, who, quest))), ("\n", "")]

    def steps(self, parts, who, way, ways):
        before, db = way.total - len(way.steps), self.app.reference.plan.db
        side = self.side(who)
        parts.append(("\n%s%s\n" % (plural(len(way.steps), "step") + " to go", ", %d done" % before if before else ""), "sub"))
        for n, quest in enumerate(way.steps, before + 1):
            details = db.quest_details(quest, self.app.reference.plan.zones) or {}
            givers = [p for p in details.get("starts", ()) if p[0] == "npc"]
            giver = next((p for p in givers if side in (db.npc_faction(p[1]) or side)), None)
            parts += [("\t%d. " % n, "dim"), (self.name(quest), "", ("quest", quest)),
                      ("   " + ", ".join(filter(None, giver[2:4])) + "\n" if giver else "\n", "dim")]
        mine = {self.name(quest) for quest in way.steps}
        others = [[self.name(q) for q in other.steps] for other in ways if {self.name(q) for q in other.steps} != mine]
        for names in others[:2]:
            parts.append(("\tOr instead: %s\n" % ", ".join(names), "dim"))

    def follow(self, who, quest):
        """Put the chain first in What next?, and show it there."""
        Evening(self.app.routes, who, self.app.by_name[who]).follow(quest)
        self.app.routes.open_next(who)

    # ---- On other pages -------------------------------------------------------------------
    def on_route_page(self, parts, who, done):
        """What is open and not in the route, as it gives little XP. `done`: the quests they ticked there."""
        away, key = self.app.characters_tab.todo.away(), self.app.who.char_key(who)
        for way in self.waiting(who):
            if way.now not in done and (key, "%s:%s" % (todo.CLASS, way.unlock.key)) not in away:
                parts += [("\nClass quest open: ", "sub"), (way.unlock.what, "", ("call", partial(self.open_one, who, way.unlock.key))),
                          ("  ·  ", "dim"), ("Put it first", "link", ("call", partial(self.follow, who, way.now))), ("\n", "")]

    def for_poisons(self, who):
        """What leads to the page of the quest for Poisons, for somebody who doesn't know them yet, or None."""
        ways = next((ways for ways in self.of(who) if ways[0].unlock.key == "rogue-poisons"), None)
        return partial(self.open_one, who, "rogue-poisons") if ways and ways[0].state != DONE else None

    def next_levels(self, news, who, levels):
        """Adds those that open soon to the lines of each level. -> those open now, as lines"""
        for way in self.ahead(who, levels):
            needs = [need.text.partition(",")[0] for need in way.unlock.needs[:1]]
            news[way.unlock.level] += [("\t", ""), (way.unlock.what, "gain", ("call", partial(self.open_one, who, way.unlock.key))),
                                       ("  class quest%s\n" % "".join(", have ready: " + need for need in needs), "dim")]
        now = [ways[0] for ways in self.of(who) if ways[0].waiting]
        return [part for way in now for part in (
            ("\t", ""), (way.unlock.what, "gain", ("call", partial(self.open_one, who, way.unlock.key))),
            ("  class quest of level %d: %s\n" % (way.unlock.level, self.name(way.now)), "dim"))]
