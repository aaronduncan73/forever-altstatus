"""Dungeon or questing: gather what the verdict on a dungeon needs, and say it on Dungeons and in What next?."""
from functools import partial

from forever_app.panel import panelpages
from forever_app.dungeons import preparation
from forever_app.equipment.gearstate import SOON
from forever_app.quests.routeui import travel
from forever_app.saved import whereabouts
from forever_app.saved.questheadway import Progress
from forever_altstatus.quests import experience
from forever_altstatus.wording import plural, spell
from forever_altstatus.quests.dungeonworth import (
    CLOSED, GO, QUESTING, QUESTS, UNKNOWN, WAIT, Case, Prize, Work, about, judge)

STYLES = {GO: "gain", QUESTS: "gain", WAIT: "", QUESTING: "dim", UNKNOWN: "dim", CLOSED: "dim"}
LIMITS = "XP from kills, the length of a run, the way there and finding a group are not counted.\n"


class DungeonAdvice:
    """One answer for each character and dungeon, the same wherever it is shown."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.answers = {}
        self.ways = {}              # (character, dungeon) -> how to get there, in words
        self.app.snapshot.register_cache(self.answers)
        self.app.snapshot.register_cache(self.ways)

    # ---- What it goes by --------------------------------------------------------
    def checked(self, who):
        """(key, rows) of the last search for upgrades with the role and look-ahead in use, or (None, None)."""
        gear = self.app.gear_tab
        key = who, gear.role_for(who, self.app.by_name[who]["class"]), gear.levels_ahead()
        found = gear.planner.results.get(key)
        return (key, found[0]) if found else (None, None)

    def quests(self, e, who):
        """(Work, the quests whose rewards count and how surely), or (None, {}) without quest data."""
        plan, zx = self.app.reference.plan, self.app.reference.zones
        if plan is None or zx is None or who not in plan.completed:
            return None, {}
        row, headway = self.app.by_name[who], Progress(self.app, who)
        tally = {kind: [0, 0] for kind in ("ready", "first", "later", "done")}
        rewards, later_at, unpriced, guessed = {}, 0, 0, 0
        for quest in self.tab.quests.quests_of(e, who):
            state = self.tab.quests.quest_state(quest, who)
            if not state or state[1] == 4:                  # not for them, or closed to them
                continue
            in_log = quest["id"] in (self.app.quest_logs.get(who) or ())
            done = state[1] == 5 or in_log and headway.quest(quest["id"]).ready
            kind = "done" if done else ("ready", "ready", "first", "later")[state[1]]
            tally[kind][0] += 1
            xp = 0 if done else zx.xp_at(quest["id"], row["level"])
            tally[kind][1] += xp
            unpriced += not done and not xp
            guessed += bool(xp) and quest["id"] in zx.guessed_xp
            if kind == "later":
                info = zx.info(quest["id"]) or {}
                later_at = max(later_at, quest["requires"] or 0, info.get("req") or 0)
            elif not done:
                rewards[quest["id"]] = 1.0 if kind == "ready" else .5
        levels = {kind: experience.levels_worth(row["level"], row.get("xp") or 0, xp)
                  for kind, (_n, xp) in tally.items()}
        return Work(tally["ready"][0], levels["ready"], tally["first"][0], levels["first"],
                    tally["later"][0], levels["later"], later_at, tally["done"][0], unpriced, guessed), rewards

    def prizes(self, e, who, rewards):
        """Upgrades in there, from the search the Equipment tab makes. None when that can't say."""
        key, rows = self.checked(who)
        low, gear = e["levels"][1], self.app.gear_tab
        if rows is not None and low > self.app.by_name[who]["level"]:       # judged for when they can go
            rows = [r for r in gear.planner.soon.get(key, ()) if (r["info"].get("req") or 0) <= low + gear.levels_ahead()]
        if rows is None or e["al"] is None or key in gear.planner.blind and not rows:
            return None
        found = []
        for r in rows:
            if not r.get("best", True):
                continue
            here = [s for s in r["sources"] if s["kind"] == "dungeon" and s["name"] == e["al"]["name"]]
            if here:
                rates = [s["chance"] / 100 for s in here if s.get("chance")]
                found.append(Prize(r["item"], r["gain"], r["slot_id"], max(rates, default=None),
                                   trash=all("trash" in s["boss"].casefold() for s in here)))
            sure = max((rewards.get(s.get("id"), 0) for s in r["sources"] if s["kind"] == "quest"), default=0)
            if sure:
                found.append(Prize(r["item"], r["gain"], r["slot_id"], sure, True))
        return tuple(found)

    # ---- The answers ------------------------------------------------------------
    def of(self, e, who):
        """The verdict on dungeon `e` for `who`, or None for a raid."""
        if e.get("raid") or who not in self.app.by_name:
            return None
        key, _rows = self.checked(who)
        about_now = who, e["name"], key
        if about_now not in self.answers:
            self.answers[about_now] = self._judge(e, who, key)
        return self.answers[about_now]

    def _judge(self, e, who, key):
        level = self.app.by_name[who]["level"]
        if not self.tab.index.can_enter(e, who):
            return judge(Case(level, e["levels"], None, may_enter=False))
        work, rewards = self.quests(e, who)
        return judge(Case(level, e["levels"], self.prizes(e, who, rewards), self.app.gear_tab.planner.worn.get(key, 0), work,
                          checked_to=level + SOON, **self.key(e, who)))

    def key(self, e, who):
        """The key without which the door stays shut, unless they have it. Rogues open most of them without."""
        item, label = preparation.KEYS.get(e["name"], (None, ""))
        if e["name"] not in preparation.LOCKED or self.app.by_name[who]["class"] == "Rogue":
            return {}
        where = preparation.held(item, self.app.bags.get(who))
        if where.startswith(("in ", "on ")):
            return {}
        return {"key": label.split(" · ")[0].removeprefix("The "), "key_note": where}

    def way(self, e, who):
        """How long it takes to get there from where they are, in words, or "" where that isn't known."""
        about_now = who, e["name"]
        if about_now not in self.ways:
            self.ways[about_now] = self._way(e, who)
        return self.ways[about_now]

    def _way(self, e, who):
        zx, routes = self.app.reference.zones, self.app.routes
        start = whereabouts.middle(routes.where_is(who)) if zx else None
        doors = zx.entrance(e["al"]["name"] if e["al"] else e["name"], e["key"]) if start else ()
        if not doors:
            return ""
        journey, ways = routes.quest_journey(zx, self.app.by_name[who], who, roads=False), []
        for zone, x, y in doors:
            hub = {"zone_id": zone, "x": x, "y": y}
            hub["travel"] = zx.travel_minutes(start, hub, journey)
            ways.append(hub)
        best = min(ways, key=lambda hub: (hub["travel"] is None, hub["travel"]))
        if best["travel"] is None:
            return "No way there is known from where they are."
        return "The way there takes %s." % travel(best).replace(" estimated", ", at a guess")

    def scored(self, who):
        """Their gear was scored again. What next? shows the new answers by itself."""
        for key in [k for k in self.answers if k[0] == who]:
            del self.answers[key]
        panel = self.app.panel
        page = panel.nav["stack"][-1] if panel.nav["open"] and panel.nav["stack"] else None
        if page and page.key == ("next", who):
            panelpages.redraw(panel, page)

    def look(self, who):
        """Have their upgrades checked if that needs no press: True while it is being done."""
        gear = self.app.gear_tab
        if gear.upgrades.owner:
            return gear.upgrades.owner.who == who
        key = who, gear.role_for(who, self.app.by_name[who]["class"]), gear.levels_ahead()
        if key in gear.planner.results or key in gear.tried or not gear.checks_itself():
            return False
        gear.tried.add(key)
        self.app.callbacks.after(10, self.app.snapshot.guard(
            partial(gear.find_upgrades, who, download=self.app.internet.auto_var.get())), name="dungeon-advice")
        return True

    # ---- In words ---------------------------------------------------------------
    def explain(self, e, verdict, who):
        """The reasons, and how to fill in what is missing."""
        parts = [(" ".join(verdict.reasons) + "\n", "prose")] if verdict.reasons else []
        if verdict.kind in (GO, QUESTS, QUESTING, WAIT) and (way := self.way(e, who)):
            parts.append((way + "\n", "dim"))
        if "loot" in verdict.missing:
            waiting = self.app.gear_tab.upgrades.owner
            if waiting and waiting.who == who:
                parts.append(("Checking gear… the answer may change.\n", "dim"))
            elif not self.app.gear_tab.worn(who):
                parts.append(("This leaves out its loot, as what they wear isn't recorded yet.\n", "dim"))
            else:
                parts += [("This leaves out its loot. ", "dim"),
                          ("Check upgrades\n", "link", ("call", partial(self.app.gear_tab.find_upgrades, who)))]
        return parts

    def overview(self, e, who):
        """What the Overview page says about going."""
        verdict = self.of(e, who)
        if verdict is None:
            return []
        parts = [("\nDungeon or questing\n", "sub"), (verdict.text, "gain" if verdict.kind == GO else "head"), ("  for %s\n" % who, "dim")]
        if verdict.kind == CLOSED:
            return parts
        parts += self.explain(e, verdict, who)
        zone = self.best_zone(who)
        if zone:
            parts += [("Questing instead: ", "dim"), self.app.links.place(zone["zone"], zone["zone"], "", who),
                      (" has %s for them, worth %s.\n" % (plural(len(zone["quests"]), "quest"), about(zone["levels"])), "dim")]
        return [*parts, (LIMITS, "dim")]

    def best_zone(self, who):
        if self.app.by_name[who]["level"] >= experience.MAX_LEVEL:
            return None
        zones = self.app.zones_tab.zone_xp(who, self.app.zones_tab.zone_above()) or {}
        worth = self.app.zones_tab.zone_worth(who, zones)
        return max(zones.values(), key=lambda z: worth[z["zone"]], default=None)

    def ranked(self, who):
        """[(entry, verdict)] near their level, best first."""
        level = self.app.by_name[who]["level"]
        near = [e for e in self.tab.index.dungeon_list() if e["levels"][1] - 6 <= level <= e["levels"][2] + 3]
        rows = [(e, self.of(e, who)) for e in near]
        return sorted(((e, v) for e, v in rows if v and v.kind != CLOSED),
                      key=lambda r: (r[1].order, r[0]["levels"][1]))

    def headline(self, who):
        """One line above the route in What next?, or nothing."""
        now = [e["name"] for e, v in self.ranked(who) if v.kind == GO and not v.key][:3]
        if not now:
            return []
        parts = [("Dungeons worth a run now: ", "directions")]
        for name in now:
            parts += [self.app.links.instance(name, name, "directions", who=who), (", ", "directions")]
        return [*parts[:-1], (". The reasons are below the route.\n", "directions")]

    def beside_route(self, who, route):
        """What next?'s section: the route above against the dungeons. `route` is (minutes, the XP of its quests, upgrades) or None."""
        self.look(who)
        rows = self.ranked(who)
        if not rows:
            return []
        good = [(e, v) for e, v in rows if v.kind in (GO, QUESTS)][:3]
        parts = [("\nDungeon or questing\n", "sub")]
        if route:
            minutes, xp, upgrades = route
            row = self.app.by_name[who]
            parts.append(("Questing, as above: %s in about %s%s, without the kills.\n" % (
                about(experience.levels_worth(row["level"], row.get("xp") or 0, xp)),
                spell(minutes),
                ", with %s" % plural(upgrades, "upgrade") if upgrades else ""), "directions"))
        for e, verdict in good or [r for r in rows if r[1].kind in (WAIT, UNKNOWN)][:1]:
            parts += [self.app.links.instance(e["name"], e["name"], "", who=who),
                      (": " + verdict.text + "\n", STYLES[verdict.kind]), *self.explain(e, verdict, who)]
        if not good and not any(v.kind == UNKNOWN for _e, v in rows):
            parts.append(("No dungeon is worth more than questing for %s now.\n" % who, "prose"))
        return [*parts, (LIMITS, "directions")]
