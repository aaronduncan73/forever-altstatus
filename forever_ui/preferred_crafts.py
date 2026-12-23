"""Crafts a character would rather level with: choosing them, and what the choice costs."""
from functools import partial

from forever_altstatus.market.prices import price_basis
from forever_altstatus.professions import preferred

GROUPS = (("known", "They know these"), ("trainer", "From a trainer"), ("recipe", "From a recipe"))


class PreferredCrafts:
    """Kept with the profession plans, by character, profession and recipe."""

    def __init__(self, tab, coin):
        self.tab, self.app = tab, tab.app
        self.coin = coin            # copper in words

    # ---- What is chosen ----------------------------------------------------------
    def entry(self, who, prof):
        return (self.tab.plan_data["data"]["preferred"].get(who) or {}).get(prof) or {}

    def chosen(self, who, prof):
        """{spell: how long it is preferred}"""
        return {int(spell): until if until in preferred.END else preferred.USUAL
                for spell, until in (self.entry(who, prof).get("crafts") or {}).items() if str(spell).isdigit()}

    def spell(self, prof, recipe):
        """The catalogue's number for a recipe in the list, if its levels are known."""
        catalogue = self.app.catalog or {}
        spells = [recipe.get("spell")] if recipe.get("spell") in catalogue else [
            s for s, facts in catalogue.items() if recipe.get("item") and (facts["profession"], facts["item"]) == (prof, recipe["item"])]
        return next((s for s in spells if catalogue[s].get("levels")), None)

    def star(self, who, prof, recipe):
        chosen = self.chosen(who, prof)
        return "★ " if chosen and self.spell(prof, recipe) in chosen else ""

    def save(self, who, prof, crafts, usual=False):
        self.tab.plan_data["data"]["preferred"].setdefault(who, {})[prof] = {
            "crafts": {str(spell): until for spell, until in sorted(crafts.items())}, "usual": usual}
        self.tab.save_plan_data()
        self.tab.show_recipes()
        nav = self.app.panel.nav
        if nav["open"] and nav["stack"] and nav["stack"][-1][0] == ("plan", who, prof):
            self.tab.open_plan(who, prof, again=True)

    def mark(self, who, prof, spell, until):
        """`until` None stops preferring it."""
        crafts = self.chosen(who, prof)
        crafts.pop(spell, None)
        if until:
            crafts[spell] = until
        self.save(who, prof, crafts)

    # ---- The recipe list ---------------------------------------------------------
    def menu(self, recipe, who, prof):
        spell = self.spell(prof, recipe)
        if spell is None:
            return [("Can't be preferred: its skill levels aren't known",
                     partial(self.app.say, "The levels come from SkillUp Forever or AtlasLoot, and neither has this recipe."))]
        now = self.chosen(who, prof).get(spell)

        def choose(until):
            self.mark(who, prof, spell, until)
            self.app.say("%s %s in %s's %s plan." % (
                recipe["name"], "is preferred " + preferred.LABEL[until] if until else "is no longer preferred", who, prof))
        rows = [("%sPrefer in plans %s" % ("✓ " if now == until else "", label), partial(choose, until))
                for until, label, _end in preferred.SPANS]
        if now:
            rows.append(("Stop preferring", partial(choose, None)))
        return rows + [None, ("Choose crafts for the plan…", partial(self.open, who, prof))]

    # ---- Into the plan -----------------------------------------------------------
    def name(self, item):
        name = self.app.panel.item_name(item)
        return None if name == "item %d" % item else name

    def known(self, who, prof):
        rows = ((self.app.recipes.get(who) or {}).get(prof) or {}).get("recipes", ())
        return {r.get("spell") for r in rows} | {("item", r["item"]) for r in rows if r.get("item")}

    @staticmethod
    def source(spell, facts, known):
        """known, trainer or recipe."""
        if spell in known or ("item", facts["item"]) in known:
            return "known"
        return "trainer" if facts.get("source") == "trainer" else "recipe"

    def each(self, item):
        """A rough price for one, to settle a tie between two crafts."""
        return self.app.vendor_prices.get(item) or price_basis(self.app.market.get(item) or {})["price"] or 0

    def pick(self, route, spell, until, known):
        """(a pick for the plan, "") or (None, why it can't be used)."""
        facts = (self.app.catalog or {}).get(spell)
        if not facts or not facts.get("levels"):
            return None, "its skill levels aren't known"
        source = self.source(spell, facts, known)
        if source == "recipe":
            return None, "they need its recipe first"
        reagents = {self.name(item): count for item, count in facts["reagents"]}
        craft = self.name(facts["item"])
        if craft is None or None in reagents or not reagents:
            return None, "its materials aren't known yet"
        for item, _count in [*facts["reagents"], (facts["item"], 1)]:
            self.tab.plan_holdings_ids.setdefault(self.name(item).lower(), item)
        return route.pick(craft, reagents, craft, facts["made"], levels=tuple(facts["levels"]),
                          learn=1 if source == "known" else facts["skill"], until=until,
                          cost=sum(self.each(item) * count for item, count in facts["reagents"])), ""

    def apply(self, route, who, prof):
        """Put the chosen crafts in the route. What became of each is kept on it for the panel."""
        route.choices = []
        chosen = self.chosen(who, prof)
        if not chosen or self.entry(who, prof).get("usual"):
            return
        known = self.known(who, prof)
        rank = max(1, self.app.prof_rows.get(who, {}).get(prof, (0, 0))[0])
        picks = []
        for spell, until in chosen.items():
            pick, why = self.pick(route, spell, until, known)
            picks.append(pick)
            route.choices.append([spell, why])
        used = route.prefer([p for p in picks if p], rank)
        for choice, pick in zip(route.choices, picks):
            if pick and pick not in used:
                choice[1] = "past its skill levels" if pick.ends <= rank else \
                    "it starts after this plan ends" if pick.learn >= route.target else "another choice comes first"

    def label(self, spell):
        facts = (self.app.catalog or {}).get(spell) or {}
        return self.app.panel.item_name(facts["item"]) if facts.get("item") else "Recipe %d" % spell

    def section(self, parts, who, prof, result, totals):
        """In the plan's panel: which crafts are in it, and how it compares with the usual route."""
        change = "link", ("call", partial(self.open, who, prof))
        chosen, usual = self.chosen(who, prof), bool(self.entry(who, prof).get("usual"))
        if not chosen:
            parts += [("\nRather level by making something else, such as bags?  ", "dim"), ("Choose crafts", *change), ("\n", "")]
            return
        parts.append(("\nYour preferred crafts\n", "sub"))
        if usual:
            parts.append(("Not used: this is the usual route. ", ""))
        unused = [(spell, why) for spell, why in result["route"].choices if why]
        used = [self.label(spell) for spell, why in result["route"].choices if not why]
        if used:
            parts.append(("In this plan: %s.\n" % ", ".join(used), "gain"))
            parts.append((self.compare(totals(result["route"]), totals(self.tab.plan_route(who, prof, usual=True))) + "\n", ""))
        for spell, why in unused:
            parts.append(("%s isn't used: %s.\n" % (self.label(spell), why), "dim"))
        parts += [("Change", *change), ("   ", ""),
                  ("Use your crafts" if usual else "Use the usual route", "link", ("call", partial(self.switch, who, prof, not usual))),
                  ("\n", "")]

    def compare(self, mine, usual):
        """"About 6 more crafts and 40s more than the usual route." Each is (crafts, cost or None)."""
        crafts, words = mine[0] - usual[0], []
        if crafts:
            words.append("%d %s craft%s" % (abs(crafts), "more" if crafts > 0 else "fewer", "" if abs(crafts) == 1 else "s"))
        priced = None not in (mine[1], usual[1])
        cost = round(mine[1] - usual[1]) if priced else 0
        if cost:
            words.append("%s %s" % (self.coin(abs(cost)), "more" if cost > 0 else "less"))
        text = "About %s than the usual route." % " and ".join(words) if words else "About the same as the usual route."
        return text if priced else text + " Some prices are missing, so the cost can't be compared."

    def switch(self, who, prof, usual):
        self.save(who, prof, self.chosen(who, prof), usual)

    # ---- Choosing ----------------------------------------------------------------
    def open_picked(self):
        who, prof = self.tab.plan_who.get(), self.tab.plan_prof.get()
        if who and prof:
            self.open(who, prof)
        else:
            self.app.say("Choose a character and a profession first.")

    def candidates(self, who, prof):
        """[(group, learn at, name, spell, facts)] that could give a point between here and the plan's target."""
        rank = max(1, self.app.prof_rows.get(who, {}).get(prof, (0, 0))[0])
        target, known = self.tab.plan_target(who, prof), self.known(who, prof)
        rows, unnamed = [], 0
        for spell, facts in (self.app.catalog or {}).items():
            if facts["profession"] != prof or not facts.get("levels") or facts["levels"][3] <= rank or facts["skill"] >= target:
                continue
            name = self.name(facts["item"])
            if name:
                rows.append((self.source(spell, facts, known), facts["skill"], name, spell, facts))
            else:
                unnamed += 1
        return sorted(rows, key=lambda row: row[1:3]), unnamed

    def prefer_bags(self, who, prof):
        rows, _ = self.candidates(who, prof)
        crafts = self.chosen(who, prof)
        for _group, _learn, name, spell, _facts in rows:
            if preferred.is_bag(name):
                crafts.setdefault(spell, preferred.USUAL)
        self.save(who, prof, crafts)
        self.open(who, prof)

    def choose(self, who, prof, spell, until):
        self.mark(who, prof, spell, until)
        self.open(who, prof)

    def open(self, who, prof):
        text = self.app.panel.detail_window(("preferred", who, prof), "Preferred crafts: %s" % who,
                                            partial(self.open, who, prof), who=who, refresh=True)
        top = text.yview()[0]
        rows, unnamed = self.candidates(who, prof)
        chosen = self.chosen(who, prof)
        parts = [("%s - %s\n" % (who, prof), "sub"),
                 ("The plan makes these in place of its usual crafts. Choose how far: until a craft turns yellow every "
                  "one gives a point, until green most do, and after that few do.\n", "dim"),
                 ("Show the plan", "link", ("call", partial(self.tab.open_plan, who, prof)))]
        if prof == "Tailoring" and any(preferred.is_bag(row[2]) for row in rows):
            parts += [("   ", ""), ("Prefer bags", "link", ("call", partial(self.prefer_bags, who, prof)))]
        if chosen:
            parts += [("   ", ""), ("Clear all", "link", ("call", partial(self.clear, who, prof)))]
        parts.append(("\n", ""))
        if not rows:
            parts.append(("\nNo recipe levels to choose from. They come from SkillUp Forever or AtlasLoot, "
                          "or nothing gives points before this plan's target.\n", "dim"))
        self.group(parts, "Chosen", [row for row in rows if row[3] in chosen], who, prof, chosen)
        for group, title in GROUPS:
            self.group(parts, title, [row for row in rows if row[0] == group and row[3] not in chosen], who, prof, chosen)
        if unnamed:
            parts.append(("\n%d more have no name saved yet.\n" % unnamed, "dim"))
        self.app.panel.rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")          # its indent is for the two-column panels
        text.update_idletasks()
        text.yview_moveto(top)

    def clear(self, who, prof):
        self.save(who, prof, {})
        self.open(who, prof)

    def group(self, parts, title, rows, who, prof, chosen):
        if not rows:
            return
        parts.append(("\n%s\n" % title, "sub"))
        for group, learn, name, spell, facts in rows:
            now = chosen.get(spell)
            parts += [("★ " if now else "", "gain"), (name, "", ("item", facts["item"])),
                      ("   from %d%s\n" % (learn, " · needs its recipe" if now and group == "recipe" else ""), "dim"),
                      ("    Prefer until ", "dim")]
            for until, end in preferred.END.items():
                words = "%d (%s)" % (facts["levels"][end], preferred.TURNS[until])
                parts.append(("✓ " + words, "gain") if until == now else
                             (words, "link", ("call", partial(self.choose, who, prof, spell, until))))
                parts.append(("   ", ""))
            if now:
                parts.append(("stop", "link", ("call", partial(self.choose, who, prof, spell, None))))
            parts.append(("\n", ""))
