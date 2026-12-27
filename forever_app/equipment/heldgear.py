"""Gear you already have: pieces in somebody's bags, bank or mail that would be an upgrade for one of your characters."""
from copy import deepcopy
from functools import partial
from typing import NamedTuple

from forever_altstatus.equipment import held
from forever_altstatus.equipment.held import Copy
from forever_ui.jobs import Slot
from forever_app.equipment.gearcompare import Column
from forever_app.equipment import gearplan, itemstats
from forever_app.program import background, ownfiles
from forever_app.saved import inventoryfacts
from forever_app.saved.snapshot import worker_view

WHERE = {"bags": "bags", "bank": "bank", "mail": "mailbox"}


def family(app, who):
    """The characters that `who` can send mail to."""
    row, everyone = app.by_name[who], app.by_name
    horde = row["race"] in gearplan.HORDE_RACES
    return [w for w in app.who.visible() if w != who and everyone[w].get("account") == row.get("account")
            and (everyone[w]["race"] in gearplan.HORDE_RACES) == horde]


def purse(app, who):
    """The gold, in copper, that `who` has or could be sent."""
    return sum(app.by_name[w]["copper"] or 0 for w in (who, *family(app, who)))


class Person(NamedTuple):
    """What the scoring needs to know about one character, copied on the window's thread."""
    cls: str
    level: int
    role: str
    prefs: dict | None
    worn: dict
    links: dict
    copies: list


class HeldGear:
    """One answer for every character, worked out beside the window and kept until something in it changes."""

    def __init__(self, app):
        self.app = app
        self.search = Slot()
        self.made_from, self.itemdb = None, None
        self.found, self.shared = {}, {}        # every upgrade held for each, and the same with nothing given twice
        self.waiting = []                       # who wants to know when it has been worked out
        app.callbacks.on_close(self.search.clear)

    # ---- What there is ----------------------------------------------------------------
    def copies(self):
        """Every piece in bags, banks and mail."""
        return [Copy(s["id"], who, where, s.get("link"), s["bound"], s["name"]) for who, bags in self.app.bags.items()
                for where, s in inventoryfacts.placed(bags)]

    def reach(self, who, copies=None):
        return held.within_reach(self.copies() if copies is None else copies, who, family(self.app, who))

    def person(self, who, copies):
        row, gear = self.app.by_name[who], self.app.gear_tab
        worn = (self.app.equipment.get(who) or {}).get("slots", {})
        return Person(row["class"], row["level"], gear.role_for(who, row["class"]), deepcopy(gear.preferences(who)),
                      {sid: i["item_id"] for sid, i in worn.items()}, {sid: i.get("link") for sid, i in worn.items()},
                      self.reach(who, copies))

    # ---- Working it out ---------------------------------------------------------------
    def look(self, done):
        """Work it out again if anything changed since. `done()` follows when that has been done, not when there is nothing new."""
        cache = self.app.gear_tab.art["cache"] or {}
        copies = self.copies()
        # Without what a character wears there is nothing to compare with.
        people = {w: self.person(w, copies) for w in self.app.who.visible() if (self.app.equipment.get(w) or {}).get("slots")}
        skills = {w: self.app.skills.get(w) for w in people}
        inputs = gearplan.SCORING_REVISION, len(cache), self.app.reference.stamp, people, skills
        if inputs == self.made_from:
            if self.looking():
                self.waiting.append(done)
            return
        self.made_from = inputs
        self.waiting.append(done)
        weights = gearplan.scoring_snapshot()[1]
        tips = {i: (cache.get(str(i)) or {}).get("lines") for p in people.values()
                for i in (*p.worn.values(), *(c.item for c in p.copies))}
        request = object()
        self.search.start(request)
        self.itemdb = self.app.gear_tab.planner.itemdb or self.itemdb
        source = self.app.reference.plan
        scorer = gearplan.Planner.scorer(weights, worker_view(source).db if source else None)
        background.start(self.app.callbacks, partial(self.score, scorer, people, tips),
                         partial(self.finish, request), lambda _err: self.search.finish(request) and self.waiting.clear())

    def looking(self):
        return self.search.owner is not None

    def score(self, scorer, people, tips):
        """On a thread of its own. -> {character: upgrades}"""
        if self.itemdb is None:
            try:
                self.itemdb = itemstats.ItemDB(ownfiles.HERE)
            except (OSError, ValueError):
                self.itemdb = False
        return {who: self.for_one(scorer, who, p, tips) for who, p in people.items()}

    def for_one(self, scorer, who, person, tips):
        found, links = {}, {}
        for copy in person.copies:
            # Its tooltip or the quest data has to say which level it needs.
            if tips.get(copy.item) or scorer.db and (scorer.db.item(copy.item) or {}).get("req_level"):
                found.setdefault(copy.item, []).append(copy.source(who))
                links.setdefault(copy.item, copy.link)
        scorer.item_links = links
        rows, _places, _current = scorer.upgrades(
            person.cls, person.level, person.role, person.worn, tips, found, itemdb=self.itemdb or None,
            links=person.links, prefs=person.prefs)
        return [r for r in rows if r["item"] in found]

    def finish(self, request, found):
        if not self.search.finish(request):
            return
        self.found = {who: [r for r in rows if "untrained" not in (self.app.gear_tab.weapon_doubt(who, r["info"]) or ())]
                      for who, rows in found.items() if who in self.app.by_name}
        self.shared = held.shared_out(self.found)
        waiting, self.waiting = self.waiting, []
        for done in dict.fromkeys(waiting):
            done()

    # ---- In words ---------------------------------------------------------------------
    @staticmethod
    def place(source):
        """"Bram's bank", or "their bags" for the character's own."""
        return ("their " if source["own"] else source["who"] + "'s ") + WHERE[source["where"]]

    def places(self, row):
        return " or ".join(dict.fromkeys(self.place(s) for s in row["sources"] if s["kind"] == "held"))

    def name(self, row):
        """As it reads in the game, random bonus included."""
        return next((s["called"] for s in row["sources"] if s.get("called")), "") or self.app.panel.item_name(row["item"])

    def wanted(self):
        """item -> whoever it is meant for."""
        return {row["item"]: who for who, rows in self.shared.items() for row in rows}

    def open(self, who):
        panel = self.app.panel
        text = panel.detail_window(("held", who), "Gear you already have", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        mine = self.shared.get(who, [])
        parts = [("Gear you already have, for %s\n" % who, "head"),
                 ("In your characters' bags, banks and mail, and better than what %s wears as %s. Soulbound items are only "
                  "counted for whoever has them.\n" % (who, self.app.gear_tab.role_for(who, self.app.by_name[who]["class"])),
                  "directions")]
        for row in mine:
            self.line(parts, who, row)
        if not mine:
            parts.append(("\nNothing at the moment.\n", ""))
        chosen = {r["item"] for r in mine}
        others = [r for r in self.found.get(who, ()) if r["best"] and r["item"] not in chosen and r["gain"] >= held.LEAST]
        if others:
            parts.append(("\nAlso better than what they wear\n", "sub"))
            wanted = self.wanted()
            for row in others:
                self.line(parts, who, row, wanted.get(row["item"]))
        panel.rich_text(text, parts)

    def line(self, parts, who, row, other=None):
        worn = ((self.app.equipment.get(who) or {}).get("slots", {}).get(row["slot_id"]) or {}).get("name", "nothing")
        parts += [("\n" + row["slot"] + "  ", "dim"),
                  (self.name(row), "", ("call", partial(self.compare, who, row))),
                  ("  +%.1f\n" % row["gain"], "gain"),
                  ("\tin %s, instead of %s\n" % (self.places(row), worn), "dim")]
        if other:
            parts.append(("\t%s gains more from it\n" % other, "dim"))

    def compare(self, who, row):
        gear, sid = self.app.gear_tab, row["slot_id"]
        worn = (self.app.equipment.get(who) or {}).get("slots", {}).get(sid)
        quality = (gear.art["cache"].get(str(row["item"])) or {}).get("quality")
        gear.compare_view(who, [Column.worn(worn, row), Column.upgrade(self.name(row), row, self.places(row), quality)],
                          ("held-compare", who, row["item"]), partial(self.compare, who, row),
                          gear.role_for(who, self.app.by_name[who]["class"]))
