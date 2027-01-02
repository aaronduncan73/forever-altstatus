"""Cooking and First Aid on Professions: what to make next to level them, and what it takes."""
from functools import partial

from forever_app.saved.altdata import coin
from forever_altstatus.professions import practice, training
from forever_app.professions.lessonways import LessonWays
from forever_altstatus.professions.practice import Craft

FAR = {"Drop", "World drop", "Quest", "No trainer found"}       # not to be counted on for a plan


class PracticePlan:
    """The plan's page. `tab` is the Professions tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    # ---- What could be made -----------------------------------------------------------
    def priced(self, reagents):
        """((item, how many, copper for one or None), ...)"""
        return tuple((item, count, self.app.shopping.costs(item)[0]) for item, count, *_have in reagents)

    def crafts(self, who, prof, target):
        """Known recipes, and those from a trainer, a vendor or the auction house on the way to `target`."""
        catalog = self.app.catalog or {}
        by_item = {facts["item"]: facts for facts in catalog.values() if facts["profession"] == prof and facts["item"]}
        out = []
        for r in ((self.app.recipes.get(who) or {}).get(prof) or {"recipes": ()})["recipes"]:
            facts = catalog.get(r.get("spell")) or by_item.get(r["item"])
            if facts and facts["levels"] and r["reagents"]:
                out.append(Craft(r["name"], 1, tuple(facts["levels"]), self.priced(r["reagents"]), r["item"]))
        for lesson in self.tab.learn.lessons(who, prof, target):
            facts = by_item.get(lesson.item)
            if not facts or not facts["levels"] or not facts["reagents"]:
                continue
            way = self.tab.learn.way(who, prof, lesson)
            if way and FAR.isdisjoint(way[:2]) and way[2] is not None:
                out.append(Craft(lesson.name, lesson.skill, tuple(facts["levels"]), self.priced(facts["reagents"]), lesson.item,
                                 way[2], "%s: %s" % (way[0], way[1])))
        return out

    # ---- The page ---------------------------------------------------------------------
    def open(self, who, prof):
        panel = self.app.panel
        text = panel.detail_window(("practice", who, prof), "%s plan: %s" % (prof, who), partial(self.open, who, prof), who=who,
                                   follow=lambda other: self.open(other, prof))
        if text is None:
            return
        rank, top = self.app.prof_rows.get(who, {}).get(prof, (0, 0))
        parts = [("%s - %s %d/%d\n" % (who, prof, rank, top), "head")]
        if not rank:
            panel.rich_text(text, [*parts, ("They haven't learned it yet. Any trainer in a city teaches it.\n", "")])
            return
        if rank >= top:
            parts.append(("As far as this rank goes.\n", "gain"))
            panel.trainer_line(parts, who, prof)
            panel.rich_text(text, parts)
            return
        parts.append(("The cheapest way to %d at this week's prices, with what your characters have already used first. The numbers "
                      "are averages, so a few more or less may be needed. Each craft counts as a little effort, so a slightly dearer recipe can "
                      "come before one that rarely gives a point.\n" % top, "directions"))
        stock, short, total = self.tab.shared.stock(who), {}, 0
        ways = LessonWays(self.tab, who, prof)
        for step in practice.way_up(self.crafts(who, prof, top), rank, top, stock):
            total += self.step(parts, step, stock, short, ways)
        if short:
            parts.append(("\nWhat is missing costs about %s.\n" % (coin(round(total)) if total >= 1 else "nothing"), "sub"))
            parts += [self.app.shopping.link(short.items(), "Put what is missing on the shopping list"), ("\n", "")]
        self.ready(parts, who, prof, rank)
        after = training.rank_after(prof, top, self.app.by_name[who].get("level") or 0)
        if after:
            parts.append(("\n%s\n" % after, "dim"))
        panel.rich_text(text, parts)

    def step(self, parts, step, stock, short, ways):
        """One craft and its materials, taken out of `stock`. -> what the missing ones cost"""
        cost = 0
        craft = step.craft
        parts.append(("\n%d–%d  " % (step.start, step.end), "sub"))
        if craft is None:
            parts.append(("nothing with known prices gives skill here\n", "dim"))
            return 0
        parts += [(craft.name, "", ("item", craft.item)) if craft.item else (craft.name, ""), (" × %d\n" % step.crafts, "sub")]
        taught = ways.data.get("recipes", {}).get(ways.prof, {}).get(craft.name.lower(), {})
        if craft.learn is not None and craft.where.startswith("Trainer") and "fee" in taught:
            ways.learn(parts, craft.name, taught, step.start)
        elif craft.learn is not None:
            parts.append(("\tLearn it first  ·  %s%s\n" % (craft.where, ", " + coin(round(craft.learn)) if craft.learn else ""), "warn"))
        for item, each, price in craft.reagents:
            need = each * step.crafts
            have = min(need, stock[item])
            stock[item] -= have
            parts += [("\t%d " % need, ""), (self.app.panel.item_name(item), "", ("item", item)),
                      ("  ·  %s\n" % ("you have them all" if have == need else "a vendor sells it" if item in self.app.vendor_ids else
                                       "you have %d" % have if have else "none yet"),
                       "gain" if have == need else "dim")]
            if have < need:
                short[item] = short.get(item, 0) + need - have
                cost += (need - have) * (price or 0)
        return cost

    def ready(self, parts, who, prof, rank):
        """What they can make this minute that still gives skill."""
        found = [(r, self.tab.shared.count(who, r)) for r in ((self.app.recipes.get(who) or {}).get(prof) or {"recipes": ()})["recipes"]
                 if r["colour"] in (0, 1, 2) and r["reagents"]]
        found = sorted(((r, n) for r, n in found if n), key=lambda pair: (pair[0]["colour"], -pair[1]))
        if found:
            parts.append(("\nWith what you have now\n", "sub"))
        for r, count in found[:6]:
            parts += [("\t", ""), (r["name"], "", ("call", partial(self.tab.show_recipe, r, who, prof))),
                      ("  %d, %s\n" % (count, self.tab.SKILL_UP[r["colour"]]), "dim")]
