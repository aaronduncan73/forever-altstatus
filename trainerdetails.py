"""Trainer details for the DetailsPanel controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
import travel
from pathlib import Path
import altdata
from forever_altstatus import facts
import outdoor
import skillup
import trainingcost
import voidquest
import whatstraining
from forever_altstatus.professions.training import next_rank

import gearplan
import wowhead
from functools import partial
from forever_altstatus.professions import trainers, training

if TYPE_CHECKING:
    from collections.abc import Callable
    from appcore import App


class TrainerDetails:
    """DetailsPanel operations on the same window-owned state."""

    # What the details panel has, and this uses.
    app: App
    rich_text: Callable
    detail_window: Callable
    close_drawer: Callable
    item_name: Callable

    def item_sources(self, item):
        db, _ = self.app.market_tab.questie_db()
        if not item or not db:
            return {}
        cache = self.app.gear_tab.planner.setdefault("nearby", {})
        key = ("sources", item)
        if key not in cache:
            cache[key] = db.item_sources(item)
        return cache[key]

    def vendor_places(self, who, item):
        sellers = self.item_sources(item).get("vendors")
        if not sellers:
            return []
        cache = self.app.gear_tab.planner.setdefault("nearby", {})
        key = ("vendors", who, item)
        if key not in cache:
            db, zones = self.app.market_tab.questie_db()
            cache[key] = self.app.routes.access_for(who).vendors(db, zones, sellers)
        return cache[key]

    def service_line(self, parts, who, place, details=None):
        import travel
        x, y = place["x"] * 100, place["y"] * 100
        dest = (x, y, place["journey"], place["name"], place["source"])
        trip = place["journey"] or {}
        seconds = trip.get("seconds")
        duration = ("travel time unknown" if seconds is None else
                    travel.minutes(seconds) if seconds >= 60 else "under 1 min")
        for leg in trip.get("legs", ()):
            if leg["kind"] == "teleport":
                duration += " via " + leg["action"].removeprefix("Teleport to ")
                if leg["reagents"]:
                    duration += " (1 rune)"
                if leg["cooldown"]:
                    duration += " if ready"
        name = (place["name"] + "   ", "link", ("call", details)) if details else (place["name"] + "   ", "")
        parts.extend([name,
                      ("Map", "link", ("call", lambda: self.app.zones_tab.open_outdoor(
                          zone=place["zone"], who=who, stop=dest))),
                      (f"\n{place['zone']}  {x:.1f}, {y:.1f}   ·   {duration}\n", "dim")])

    def profession_trainers(self, who, profession, rank=None, teachers=(), need=0):
        """The nearest first, of those who will train this character once they have the skill `need`."""
        skill = max(self.app.prof_rows.get(who, {}).get(profession, (0, 0))[0], need)
        key = ("teachers", who, profession, rank, tuple(teachers), skill)
        cache = self.app.gear_tab.planner.setdefault("nearby", {})
        if key not in cache:
            db, zones = self.app.market_tab.questie_db()
            cache[key] = self.app.routes.access_for(who).trainers(
                profession, db, zones, rank=rank, teachers=teachers, skill=None if rank else skill)
        return cache[key]

    def own_rank(self, who, profession):
        """The rank the character is on, or could start with."""
        maximum = self.app.prof_rows.get(who, {}).get(profession, (0, 0))[1]
        return next((name for name, step in trainers.RANK_STEP.items() if maximum <= 75 * (step + 1)), "Artisan")

    def rank_trainer(self, who, profession, rank):
        """The nearest who teaches this rank, with the way there, or None. Alerts, the to-do list, Errands and the
        plans all ask here, so that they name the same trainer."""
        places = self.profession_trainers(who, profession, rank)
        return self.app.routes.access_for(who).visit(places[0]) if places else None

    def rank_ready(self, who, profession):
        """The next rank, when a trainer would teach it to the character now, or None."""
        skill, maximum = self.app.prof_rows.get(who, {}).get(profession, (0, 0))
        step = training.next_rank(profession, skill, maximum, self.app.by_name[who].get("level") or 0)
        rank = training.NEXT_RANK[maximum][0] if step and step[0] == "ready" else None
        return rank if rank and self.profession_trainers(who, profession, rank) else None

    def trainer_line(self, parts, who, profession, rank=None):
        """The nearest trainer of this rank. Without one, whoever teaches the rank that can be learned now, or the rank
        the character is on: a Journeyman Tailor has nothing new for a tailor on 105."""
        rank = rank or self.rank_ready(who, profession) or self.own_rank(who, profession)
        places = self.profession_trainers(who, profession, rank) or self.profession_trainers(who, profession)
        if places:
            self.service_line(parts, who, self.app.routes.access_for(who).visit(places[0]),
                         partial(self.open_trainer, who, profession, rank=rank))
        return bool(places)

    def fee_text(self, value):
        return "no price" if value is None else altdata.coin(value) if value else "0c"

    def whom_they_train(self, parts, who, profession, place):
        least = trainers.trains_from(place["title"])
        if least:
            parts.append((f"Trains {profession} from {least}\n", "dim"))
        side = "Horde" if self.app.routes.access_for(who).side == 2 else "Alliance"
        parts.append((f"For {side}  ·  {place['source']}\n", "dim"))

    def open_trainer(self, who, profession, craft=None, rank=None, npc=None):
        if who not in self.app.by_name:
            self.close_drawer()
            return
        data = skillup.load(self.app.game_addons)
        lesson = data.get("recipes", {}).get(profession, {}).get((craft or "").lower(), {})
        teachers = skillup.teachers(data, lesson)
        # An old or incomplete catalogue cannot identify a specific recipe teacher.
        places = [] if craft and not teachers else self.profession_trainers(
            who, profession, rank, teachers, lesson.get("skill", 0))
        chosen = next((p for p in places if p["npc"] == npc), places[0] if places else None)
        key = ("trainer", who, profession, craft, rank, npc)
        text = self.detail_window(key, profession + " trainer", partial(self.open_trainer, *key[1:]), who=who)
        if text is None:
            return
        current, maximum = self.app.prof_rows.get(who, {}).get(profession, (0, 0))
        parts = [(f"{who}  ·  {profession} {current}/{maximum}\n", "dim")]
        if craft:
            parts.append((f"Learn {craft}  ·  {self.fee_text(lesson.get('fee'))}\n", "head"))
            if "skill" in lesson:
                need = lesson["skill"]
                parts.append((f"Requires {profession} {need}\n", "gain" if current >= need else "warn"))
        if rank and rank != self.own_rank(who, profession):
            parts.append((f"Next rank  ·  {rank}\n", "head"))
            step = next_rank(profession, current, maximum, self.app.by_name[who]["level"])
            if step and training.NEXT_RANK[maximum][0] == rank:
                parts.append((("Ready to learn" if step[0] == "ready" else step[1]) + "\n", "dim"))
        if not chosen:
            parts.append(("No suitable trainer located for this character.\n", "dim"))
            self.rich_text(text, parts)
            return
        title = chosen["title"] or profession + " trainer"
        parts.append(("\n" + title + "\n", "sub"))
        self.service_line(parts, who, self.app.routes.access_for(who).visit(chosen))
        self.whom_they_train(parts, who, profession, chosen)
        if not self.app.taxi.get(who):
            parts.append(("Travel assumes friendly flight points are known.\n", "dim"))
        parts.append(("SkillUp base fees · personal discount unknown\n", "dim"))
        alternatives = [p for p in places if p != chosen]
        if alternatives:
            parts.append(("\nAlso  ", "dim"))
            for i, other in enumerate(alternatives):
                if i:
                    parts.append(("  ·  ", "dim"))
                parts.append((other["name"], "link", ("call", partial(
                    self.open_trainer, who, profession, craft, rank, other["npc"]))))
            parts.append(("\n", ""))
        parts.append(("\nRank training  ·  estimated from title\n", "sub"))
        for old, (name, need, level) in training.NEXT_RANK.items():
            if (not trainers.teaches_rank(title, chosen["name"], name) or (profession, name) in training.RANK_BOOKS
                    or (profession, name) in training.RANK_QUESTS):
                continue
            fee = skillup.rank_fee(data, profession, old)
            tag = "  ·  known" if maximum > old else ""
            parts.append((f"{name}  ·  skill {need}, level {level}  ·  {self.fee_text(fee)}{tag}\n",
                          "gain" if tag else ""))
        known = [r.get("name") for r in (self.app.recipes.get(who, {}).get(profession) or {}).get("recipes", ())]
        lessons = skillup.syllabus(data, profession, chosen["npc"], known)
        parts.append(("\nRecipes taught here  ·  skill and base fee\n", "sub"))
        if not lessons:
            parts.append(("No recipe list recorded for this trainer.\n", "dim"))
        for required, name, fee, level, learned in lessons:
            tag = "  ·  known" if learned else ""
            level_text = f", level {level}" if level else ""
            parts.append((f"{required}{level_text}   {name}  ·  {self.fee_text(fee)}{tag}\n",
                          "gain" if learned else "sub" if name.lower() == (craft or "").lower() else ""))
        self.rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_recipe_source(self, who, craft, item):
        if who not in self.app.by_name:
            self.close_drawer()
            return
        key = ("recipe_source", who, craft, item)
        text = self.detail_window(key, "Recipe sources", partial(self.open_recipe_source, *key[1:]), who=who)
        if text is None:
            return
        data = skillup.load(self.app.game_addons)
        db, zones = self.app.market_tab.questie_db()
        info = self.item_sources(item)
        label = (db.item(item) or {}).get("name") if db else None
        label = label or self.item_name(item)
        parts = [(f"Learn {craft}\n", "head"), (label + "\n", "", ("item", item))]
        if label.startswith(("Recipe:", "Formula:", "Plans:", "Pattern:")) and craft.lower() not in label.lower():
            parts.append(("Source names differ. Verify the recipe before buying.\n", "warn"))
        parts += self.app.item_links.price(item)
        sellers = self.vendor_places(who, item)
        base = next((fee for i, fee in data.get("vendors", {}).values() if i == item), None)
        cost = self.app.vendor_prices.get(item, base)
        if sellers or cost is not None or info.get("vendors"):
            basis = "observed" if item in self.app.vendor_prices else "base"
            parts.append((f"\nVendors  ·  {self.fee_text(cost)} ({basis})\n", "sub"))
            if not sellers:
                parts.append(("No suitable vendor located.\n", "dim"))
            for seller in sellers[:3]:
                self.service_line(parts, who, self.app.routes.access_for(who).visit(seller))
            parts.append(("Stock and personal discounts may vary.\n", "dim"))
        source = data.get("sources", {}).get(str(item), {})
        rates = dict(source.get("drops", ()))
        drops = list(dict.fromkeys([*rates, *info.get("drops", ())]))
        if drops or source.get("world"):
            parts.append(("\nDrops\n", "sub"))
            if source.get("world"):
                parts.append(("World drop · chance unknown\n", "dim"))
            for enemy in drops:
                parts += self.dropped_by(db, zones, who, enemy)
                parts.append((f"  ·  {rates[enemy]:g}%\n" if enemy in rates else "\n", ""))
        if info.get("quests"):
            parts.append(("\nQuest rewards\n", "sub"))
            for qid in info["quests"]:
                title = (db.quest_details(qid, zones) or {}).get("name") or f"Quest {qid}"
                parts.append((f"{title}\n", "link", ("quest", qid)))
        for obj in info.get("objects", ()):
            parts.append((f"Object · {db.object_name(obj) or obj}\n", ""))
        if not (sellers or cost is not None or any(info.values()) or source):
            parts.append(("No source recorded. Questie, when installed, adds who sells an item.\n", "dim"))
        self.rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def dropped_by(self, db, zones, who, enemy):
        """An enemy and where it is, as a link to the zone or to its place in the dungeon."""
        name = (db.npc(enemy).get(1) if db else None) or f"NPC {enemy}"
        spots = db.npc_places(enemy, most=1) if db else ()
        place = zones.get(spots[0][0]) if spots else None
        return [(name, "")] + ([("  ·  ", ""), self.app.links.place(place, place, "", who, boss=name)] if place else [])

    def open_services(self, who):
        import services
        row = self.app.by_name.get(who)
        if not row:
            return
        text = self.detail_window(("services", who), "Nearest services", lambda: self.open_services(who), who=who)
        if text is None:
            return
        found, origin = self.app.routes.nearby(who)
        parts = [(who + "  ·  Nearest services\n", "head")]
        if not found:
            parts.append(("No reachable services from the recorded position. Check the logout zone "
                          "and travel data.\n", "dim"))
        else:
            parts.append(("Travel from " + origin + ". Select Map for directions.\n", "dim"))
            if not self.app.taxi.get(who):
                parts.append(("Assumes all friendly flight points are known.\n", "dim"))
            parts.append((next(iter(found.values()))["source"] + "\n", "dim"))
            for kind in (*services.COMMON, row["class"], *sorted(services.PROFESSIONS.values())):
                if kind in found:
                    title = kind if kind in services.COMMON else kind + " trainer"
                    parts.append(("\n" + title + "\n", "sub"))
                    if kind == row["class"]:
                        self.service_line(parts, who, found[kind], partial(self.open_training, who))
                    elif kind in services.COMMON or not self.trainer_line(parts, who, kind):
                        self.service_line(parts, who, found[kind])
        self.rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_training(self, who):
        return TrainingView(self).run(who)


class TrainingView:
    """Keep trainer prices, routes and delayed results with their originating visit."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, who):
        self.who = who

        self.row = self.tab.app.by_name.get(self.who)
        if not self.row:
            return
        self.text = self.tab.detail_window(("training", self.who), "Spells to train", lambda: self.tab.open_training(self.who),
                                           who=self.who)
        if self.text is None:
            return
        self.visit = self.tab.nav["stack"][-1]
        self.cls, self.level = self.row["class"], self.row["level"]
        self.catalogue = self.tab.app.trainer_data
        self.groups = voidquest.training(self.row, self.catalogue)
        self.lessons = self.groups["lessons"]
        self.side = 2 if self.row["race"] in gearplan.HORDE_RACES else 1
        self.faction = "Horde" if self.side == 2 else "Alliance"
        self.required_at = {spell: s["level"] for spell, s in self.lessons.items()}
        self.trainers = voidquest.candidates(self.cls, self.side)
        places, self.origin = self.tab.app.routes.nearby(self.who)
        self.closest = places.get(self.cls)
        self.start = self.tab.app.zones_tab.journey_position(self.who) if self.trainers and not self.closest else None
        self.addons = Path(self.tab.app.game_addons) if self.tab.app.game_addons else None
        self.route = None
        self.pending = bool(self.start)
        self.flights = self.tab.app.taxi.get(self.who)
        self.headings = [("now", "Train now"), ("later", "Next 10 levels"),
                    ("blocked", "Earlier rank needed")]
        if not self.row.get("known_spells"):
            self.headings = [("later", "Next 10 levels")]
        self.headings.extend([("conditional", "Check skill or talent"),
                         ("pet", "Pet abilities · check Beast Training"),
                         ("extra", "Other spells · trainer availability unconfirmed")])
        wanted = {i for group, _ in self.headings for spell, _, prev in self.groups[group]
                  for i in (spell, prev) if i}

        wanted.update(t["spell"] for t in self.groups["tomes"])

        self.render()
        if self.pending:
            self.tab.app.zones_tab.map_task(self.compare, self.found)
        if wanted and self.tab.app.internet.auto_var.get():
            cache = wowhead.load_cache(wowhead.SPELL_CACHE)
            missing = [i for i in sorted(wanted) if str(i) not in cache]
            if missing:
                self.tab.app.downloads.run_fetch(missing, False, True, refresh=self.render, spells=True)

    def location(self, parts, trainer, journey):
        name, mid, x, y, _ = trainer
        zone = outdoor.ZONES.get(mid, ("",))[0]
        parts.extend([(name + "  ", "sub"),
                      (f"{zone or mid}  {x*100:.1f}, {y*100:.1f}  ", "")])
        if zone:
            stop = (x * 100, y * 100, journey, name)
            parts.append(("Map", "link", ("call", lambda: self.tab.app.zones_tab.open_outdoor(
                zone=zone, who=self.who, stop=stop))))
        parts.append(("\n", ""))

    def render(self):
        if not self.tab.nav["open"] or not self.tab.nav["stack"] or self.tab.nav["stack"][-1] is not self.visit:
            return
        top = self.text.yview()[0]
        cache = wowhead.load_cache(wowhead.SPELL_CACHE)

        def spell_name(i):
            return (cache.get(str(i)) or {}).get("name") or f"spell {i}"

        parts = [(f"{self.who}  ·  {self.cls} {self.level}\n", "head"),
                 (voidquest.CREDIT +
                  ("   ·   What's Training? (MIT)" if self.catalogue else "") + "\n", "dim")]
        if not self.lessons:
            parts.append(("\nNo training data for this class.\n", "dim"))
            self.tab.rich_text(self.text, parts)
            return
        self.directions(parts)

        def amount(cost, pct):
            if cost is None:
                return "no price"
            return altdata.coin(whatstraining.price(cost, pct)) if cost else "0c"

        def rate(role):
            fid = whatstraining.discount(self.catalogue, role, self.faction, self.tab.app.reps.get(self.who, {}))
            if not fid:
                return 0
            name = self.tab.app.factions.get(fid) or f"Faction {fid}"
            standing = facts.standing(self.tab.app.reps[self.who][fid])[0]
            parts.append((f"10% off at {name} trainers ({standing}).\n", "gain"))
            return 10

        pct = rate(self.cls.upper())
        if self.groups["pet"]:
            parts.append(("Check learned pet abilities separately. ", "dim"))
            pet_pct = rate("PET")
            if not pet_pct:
                parts.append(("Base prices.\n", "dim"))
        for group, title in self.headings:
            entries = self.groups[group]
            if not entries and group not in ("now", "later"):
                continue
            header = f"\n{title}  ·  {len(entries)}"
            if group == "now":
                cost, missing = whatstraining.total(entries, self.lessons, pct)
                header += ("  ·  Subtotal " if missing else "  ·  Total ") + amount(cost, 0)
                header += (f" + {missing} unpriced" if missing else "") + trainingcost.against_purse(self.tab.app, self.who, cost).missing()
            parts.append((header + "\n", "sub"))
            for spell, at, prev in entries:
                lesson = self.lessons[spell]
                cost = amount(lesson.get("cost"), pet_pct if group == "pet" else pct)
                parts.extend([(f"Lv {at}    ", "dim"),
                              (spell_name(spell), "", ("url",
                               f"https://www.wowhead.com/forever/spell={spell}")),
                              ("   " + cost, "gain" if "cost" in lesson else "dim")])
                if lesson.get("skills"):
                    for skill, rank in lesson["skills"]:
                        label = "Poisons" if skill == 40 else f"skill {skill}"
                        parts.append((f"   needs {label} {rank}", "dim"))
                if lesson.get("talent") and group == "conditional":
                    parts.append(("   talent " + spell_name(lesson["talent"]), "dim"))
                if prev and self.row.get("known_spells"):
                    prerequisite = spell_name(prev)
                    if prerequisite == spell_name(spell):
                        prerequisite = (f"Lv {self.required_at[prev]} rank" if prev in self.required_at
                                        else f"earlier rank (spell {prev})")
                    parts.append(("   needs " + prerequisite, "dim"))
                parts.append(("\n", ""))
        if self.groups["tomes"]:
            parts.append(("\nPet tomes by family · full price, separate purchases\n", "sub"))
            parts.append(("Check your demon’s abilities before buying.\n", "dim"))
            for tome in sorted(self.groups["tomes"], key=lambda t: (t["family"], t["level"])):
                item = tome["item"]
                parts.extend([(f"Lv {tome['level']}   {tome['family']}   ", "dim"),
                              (spell_name(tome["spell"]), "", ("item", item)),
                              ("   " + amount(tome["cost"], 0) + "\n", "gain")])
        if not self.route and not self.pending:
            parts.append(("\nClass trainers\n", "sub"))
            for trainer in self.trainers:
                self.location(parts, trainer, None)
        self.tab.rich_text(self.text, parts)
        self.text.yview_moveto(top)

    def compare(self):
        om = travel.OpenMap(self.addons)
        known = om.known_ids(self.flights[0]) if self.flights and om else None
        return voidquest.quickest(om, self.trainers, self.start, self.tab.app.zones_tab.outdoor_name(self.start) or "last position",
                                  self.side, self.level, known)

    def found(self, result):

        self.pending, self.route = False, result
        self.render()

    def directions(self, parts):
        if self.closest:
            parts.append(("\nQuickest trainer from " + self.origin + "\n", "gain"))
            if self.closest.get("title"):
                parts.append((self.closest["title"] + "\n", "sub"))
            self.tab.service_line(parts, self.who, self.closest)
            parts.append((self.closest["source"] + "\n", "dim"))
            if not self.flights:
                parts.append(("Assumes all friendly flight points are known.\n", "dim"))
        elif self.route:
            trainer, journey = self.route
            parts.append(("\nQuickest trainer  ·  " + travel.minutes(journey["seconds"])
                          + " from " + self.tab.app.routes.origin_label(self.who, "last quest position") + "\n", "gain"))
            self.location(parts, trainer, journey)
            if not self.flights:
                parts.append(("Assumes all flight points are known.\n", "dim"))
        elif self.pending:
            parts.append(("\nChecking routes…\n", "dim"))
        elif self.trainers:
            parts.append(("\nNo route estimate. See trainer locations below.\n", "dim"))
        if not self.row.get("known_spells"):
            parts.append(("\nNo usable DataStore spellbook. Log in with DataStore_Spells "
                          "enabled and log out before refreshing.\n", "dim"))
        else:
            parts.append((f"\n{len(self.groups['known'])} known trainer spells hidden\n", "dim"))
