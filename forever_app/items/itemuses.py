"""Who has a use for an item, and why: for Make room, and for "Worth keeping?" on an item's page."""
from collections import defaultdict
import re

from forever_app.saved.altdata import BAGS_WARN_FREE
from forever_app.items import disenchant
from forever_altstatus import bagsize, locks, usedup
from forever_altstatus.equipment import scoring
from forever_altstatus.makeroom import Item, Use
from forever_altstatus.professions import learnable
from forever_altstatus.professions.training import SECONDARY
from forever_altstatus.saved import endings
from forever_app.equipment import itemstats
from forever_app.saved import inventoryfacts
from forever_app.characters.lockboxes import LockedBoxes
from forever_app.saved.questheadway import Progress
from forever_app.characters.supplies import Supplies

GREY = 3                                            # a recipe that gives no more skill
KEY = 13                                            # the game's class of items that open something
BETTER = "better than what they wear"
NOW = "who can use it now"
SIMPLE_WOOD, FIRES = 4470, 20                       # the wood of the first campfire, and how many fires are plenty to carry
SLOTS = {"head": (1,), "neck": (2,), "shoulder": (3,), "chest": (5,), "waist": (6,), "legs": (7,), "feet": (8,),
         "wrist": (9,), "hands": (10,), "finger": (11, 12), "trinket": (13, 14), "back": (15,), "mainhand": (16,),
         "onehand": (16,), "twohand": (16,), "offhand": (17,), "holdable": (17,), "ranged": (18,)}


def number(lines, words):
    """The number after `words` in a tooltip, or None."""
    found = next((m for line in lines if (m := re.search(words + r":?\s*(\d+)", line))), None)
    return int(found[1]) if found else None


class ItemUses:
    """What is known about an item in somebody's bags, bank or mail, and about everyone who could use it."""

    def __init__(self, app):
        self.app = app
        self.supplies, self.boxes = Supplies(app), LockedBoxes(app)
        app.snapshot.on_reset(self.reset)
        self.reset()

    def reset(self):
        self.ahead = None               # what each could learn soon, worked out once for everyone
        self.asked = {}                 # character -> what their quests ask for
        self.routes = {}                # character -> what the routes of their professions ask for

    # ---- The item itself --------------------------------------------------------------
    def tooltip(self, item):
        return (self.app.gear_tab.art["cache"].get(str(item)) or {}).get("lines") or ()

    def about(self, item):
        """Its slot, stats and so on, from its tooltip or the item database. Empty when neither has it."""
        gear = self.app.gear_tab
        return itemstats.described(item, gear.art["cache"], gear.planner.itemdb or self.app.held.itemdb)

    def worn(self, who, slot):
        """The item level of the weakest thing worn there. None when one of them isn't known."""
        gear = (self.app.equipment.get(who) or {}).get("slots", {})
        levels = [number(self.tooltip(gear[s]["item_id"]), "Item Level") if gear.get(s) else None
                  for s in SLOTS.get(slot, ())]
        known = [level for level in levels if level is not None]
        return min(known) if known and len(known) == len(levels) else None

    def item(self, who, stacks, *, apart=0, leftover=(), needed=""):
        """All of one item that somebody has. `apart`: how many of the stacks are in a bag for one kind of thing.
        `needed`: why they use it up, if they do."""
        first = stacks[0]
        lines, about = self.tooltip(first["id"]), self.about(first["id"])
        slot, recipe = about.get("slot"), itemstats.teaches(lines)
        tool = needed or self.tool(first, lines) or self.firewood(who, stacks)
        if any(r["item"] == first["id"] for r in self.app.held.shared.get(who, ())):
            tool = BETTER
        if recipe:
            tool = self.to_learn(who, first["name"], lines)
        level = number(lines, "Requires Level") or 0
        later = slot and scoring.can_use(self.app.by_name[who]["class"], level, about)
        return Item(
            first["id"], first["name"], sum(s["count"] for s in stacks), len(stacks),
            1 if first["quality"] is None else first["quality"], bool(first["bound"]),
            number(lines, "Max Stack") or (1 if slot else None), bool(lines or about), "Quest Item" in lines, leftover,
            not slot and not recipe and any(x.startswith("Use:") for x in lines), level if later or not slot else 0,
            (number(lines, "Item Level") or 0) if slot else 0, self.worn(who, slot) if slot else None, tool, apart,
            "it has an effect that can't be scored" if slot and about.get("special") else
            "a locked box that nobody here can open yet" if locks.needed(lines) is not None else "",
            next(iter(endings.bonuses(first.get("link"))), None))

    def tool(self, slot, lines):
        """Why something stays whoever has it."""
        if "fishing pole" in " ".join([slot["name"], *lines]).lower():
            return "for fishing"
        db, _zones = self.app.reference.quest_db()
        return "a key" if db and (db.item(slot["id"]) or {}).get("class") == KEY else ""

    def firewood(self, who, stacks):
        """Why wood stays with whoever lights campfires with it. More than they need to carry goes by the other rules."""
        item, books = stacks[0]["id"], self.app.recipes.get(who) or {}
        if sum(s["count"] for s in stacks) > FIRES or "Cooking" not in (self.app.prof_rows.get(who) or {}):
            return ""
        fires = (r for r in (books.get("Cooking") or {}).get("recipes") or () if (r.get("name") or "").endswith("Campfire"))
        burns = item == SIMPLE_WOOD or any(reagent[0] == item for r in fires for reagent in r.get("reagents") or ())
        return "for campfires" if burns else ""

    def to_learn(self, who, name, lines):
        """Why to keep a recipe: they have its profession and don't know it yet."""
        needs = next((m[1] for line in lines if (m := re.match(r"Requires ([A-Z][A-Za-z ]+) \(\d+\)$", line))), None)
        if not needs or needs not in (self.app.prof_rows.get(who) or {}):
            return ""
        book = (self.app.recipes.get(who) or {}).get(needs) or {}
        makes = name.partition(": ")[2].lower()
        known = any((r.get("name") or "").lower() == makes for r in book.get("recipes") or ())
        return "" if known else "a recipe for their " + needs

    # ---- Who wants it -----------------------------------------------------------------
    def uses(self, holders, others, names):
        """item -> [Use], for the items in `names`: {item: its name}. The most pressing come first. The `holders` have them
        now, and the `others` could be sent them."""
        out, everyone = defaultdict(list), (*holders, *others)
        for item, use in (*self.for_quests(holders, everyone), *self.for_themselves(everyone, names),
                          *self.levelling(everyone, names), *self.crafts(everyone), *self.weak(holders, others, names), *self.later(everyone, names)):
            if item in names and use not in out[item]:
                out[item].append(use)
        for item in names:
            if (need := locks.needed(self.tooltip(item))) is not None:
                rogues = self.boxes.pickers(everyone)
                out[item] += [Use(rogue.who, "to pick its lock") for rogue in [locks.opener(need, holders[0], rogues)] if rogue]
        return out

    def for_quests(self, holders, everyone):
        for who in everyone:
            for item, quest in (*(self.quest_items(who) if who in holders else ()), *self.collecting(who, who in holders)):
                yield item, Use(who, "for the quest %s" % quest if quest else "for a quest in the log", True)

    def for_themselves(self, everyone, names):
        """Goals, gear, what they use up, and recipes they don't know yet."""
        for goal in self.app.panel.goal_list():
            if goal["who"] in everyone:
                yield goal["item"], Use(goal["who"], "a goal you pinned")
        for who in everyone:
            yield from ((row["item"], Use(who, BETTER)) for row in self.app.held.shared.get(who, ()))
            yield from ((item, Use(who, why)) for item, why in self.supplies.needed(who, names).items())
        for item, name in names.items():
            lines = self.tooltip(item)
            if itemstats.teaches(lines):
                yield from ((item, Use(who, why)) for who in everyone if (why := self.to_learn(who, name, lines)))

    def weak(self, holders, others, names):
        """(item, Use) for food, potions and scrolls that every one of the `holders` has outgrown, for the `others` at the
        right level. Whoever has the lowest level comes first, who gets the most out of it."""
        levels = {who: self.app.by_name[who]["level"] for who in (*holders, *others)}
        for item in names:
            lines = self.tooltip(item)
            requires = number(lines, "Requires Level") or 0
            if self.about(item).get("slot") or not all(usedup.outgrown(requires, levels[who]) for who in holders):
                continue
            for who in sorted(others, key=lambda w: (levels[w], w)):
                if requires <= levels[who] and not usedup.outgrown(requires, levels[who]) and usedup.suits(
                        lines, self.app.by_name[who]["class"], self.app.prof_rows.get(who) or {}):
                    yield item, Use(who, NOW, weak=True)

    def levelling(self, everyone, names):
        """(item, Use) for what the levelling routes of their main professions take, to the end of the next rank. It counts
        although they can't make anything of it yet."""
        for who in everyone:
            if who not in self.routes:
                self.routes[who] = self.on_routes(who)
            for item, name in names.items():
                for prof, makes in self.routes[who].get(name.lower(), {}).items():
                    yield item, Use(who, "to level " + prof, makes=tuple(makes), levels=True)

    def on_routes(self, who):
        """{material, in small letters: {profession: [(skill that the step starts at, or 0 for now, what it makes)]}}"""
        out = defaultdict(dict)
        for prof, (skill, _most) in (self.app.prof_rows.get(who) or {}).items():
            route = self.app.professions_tab.plan_route(who, prof, skill + learnable.RANK)
            ahead = [e for e in route.plan if e["kind"] == "step" and e["to"] > skill] if route else ()
            for step in ahead:
                for material in route.materials(step):
                    out[material].setdefault(prof, []).append((step["from"] if step["from"] > skill else 0, step["craft"]))
        return out

    def crafts(self, names, grey=False):
        """(item, Use) for what their recipes are made from, the highest skill first. `grey`: only the recipes that give no
        more skill, which are left out otherwise."""
        books = []
        for who, prof, book in ((w, p, b) for w in names for p, b in (self.app.recipes.get(w) or {}).items()):
            makes = defaultdict(list)
            for recipe in (r for r in book["recipes"] if (r.get("colour") == GREY) == grey):
                for reagent in recipe.get("reagents") or ():
                    makes[reagent[0]].append(recipe.get("name"))
            books.append((-(book.get("skill") or 0), who, prof, makes))
        for _skill, who, prof, makes in sorted(books, key=lambda c: c[:3]):
            for item, recipes in makes.items():
                yield item, Use(who, "for %s" % prof, makes=tuple((0, name) for name in recipes if name))

    def later(self, everyone, names):
        """(item, Use) for the recipes they could learn by the end of their next rank, whoever is nearest to one first."""
        if self.ahead is None:
            self.ahead = self.look_ahead()
        found = [(makes[0][0] - skill, who, prof, item, [(needed if needed > skill else 0, made) for needed, made in makes])
                 for who in everyone for prof, skill, book in self.ahead.get(who, ()) for item, makes in book.items() if item in names]
        for _away, who, prof, item, makes in sorted(found, key=lambda f: (f[2] in SECONDARY, *f[:4])):
            yield item, Use(who, "for %s later" % prof, later=True, levels=prof not in SECONDARY, makes=tuple(
                (needed, self.app.item_names[made]) for needed, made in makes if made in self.app.item_names))
        dust = disenchant.materials()
        for item in (item for item, name in names.items() if name in dust):
            enchanting = {who for _away, who, prof, i, _makes in found if i == item and prof == "Enchanting"}
            yield from ((item, Use(who, "for Enchanting later", later=True, levels=True)) for who in everyone
                        if who not in enchanting and "Enchanting" in (self.app.prof_rows.get(who) or {}))

    def look_ahead(self):
        """{character: [(profession, skill, {material: [(skill needed, what it makes)]})]}"""
        books = learnable.books(self.app.catalog)
        return {who: [(prof, rank[0], learnable.coming(prof, rank[0], ((self.app.recipes.get(who) or {}).get(prof) or {}).get("recipes") or (), books[prof]))
                      for prof, rank in rows.items() if prof in books] for who, rows in self.app.prof_rows.items()}

    def collecting(self, who, all_of_it):
        """(item, quest name) for what their quests ask for, or only for what they don't have enough of."""
        if who not in self.asked:
            progress, asked = Progress(self.app, who), []
            for quest in self.app.quest_logs.get(who) or ():
                name = (progress.db.quest_details(quest) or {}).get("name") if progress.db else None
                asked += [(need.item, name, need.met) for need in progress.quest(quest).items if need.item]
            self.asked[who] = asked
        return [(item, name) for item, name, met in self.asked[who] if all_of_it or not met]

    def quest_items(self, who):
        """(item, quest name) for what starts or belongs to a quest in their log, from VoidQuest's list."""
        facts = self.app.inventory.result           # whoever shows this has asked for it
        if not facts or not facts[1]:
            return
        uses, titles = facts[1][:2]
        active = set(self.app.quest_logs.get(who) or ())
        for item in {s["id"] for s in inventoryfacts.slots(self.app.bags[who])}:
            yield from ((item, titles.get(quest)) for quest in active.intersection(uses.get(item, ())))

    def spare(self, who):
        """Whether they have room for more."""
        bags = self.app.bags.get(who)
        return bool(bags) and sum(b["free"] for b in bagsize.ordinary(bags["bags"])) > BAGS_WARN_FREE

    def kept(self, who):
        """The names, in small letters, of what was set aside for a profession plan."""
        reserves = self.app.professions_tab.load_plan_data()["reserves"].get(who) or {}
        return frozenset(name.lower() for name, count in reserves.items() if count)
