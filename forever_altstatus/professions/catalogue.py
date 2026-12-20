"""Build one catalogue per installation. Overlay account trainer sightings without mutation."""

# AtlasLoot's profession numbers.
ATLAS_PROFESSIONS = {1: "First Aid", 2: "Blacksmithing", 3: "Leatherworking", 4: "Alchemy",
                     6: "Cooking", 7: "Mining", 8: "Tailoring", 9: "Engineering",
                     10: "Enchanting"}
RECIPE_SOURCE = {"Vendor": "sold by a vendor", "Drop": "drops", "Quest": "quest reward",
                 "Crafted": "crafted", "Other": "found in the world"}


def build(recipe_rows, spell_rows, sources, skillup):
    taught_by = {}
    for item, _, _, spell, comment in recipe_rows:
        taught_by.setdefault(int(spell), (int(item), (comment or "").strip()))
    catalog = {}
    for spell, made_item, prof, skill, low, high, reagents, counts, made in \
            spell_rows:
        name = ATLAS_PROFESSIONS.get(int(prof))
        if not name or made_item == "nil":
            continue
        ids = [int(x) for x in reagents.replace(" ", "").split(",") if x]
        qty = [int(x) for x in counts.replace(" ", "").split(",") if x]
        catalog[int(spell)] = {
            "item": int(made_item), "profession": name, "skill": int(skill),
            # AtlasLoot shows these as orange, yellow, green (halfway), grey.
            "levels": (int(skill), int(low), (int(low) + int(high)) // 2, int(high))
            if int(high) else None,
            "made": int(made or 1), "reagents": list(zip(ids, qty))}
    for spell, (prof, made_item, made, reagents) in skillup.get("recipes", {}).items():
        if spell not in catalog and made_item:
            catalog[spell] = {"item": made_item, "profession": prof, "skill": 1,
                              "levels": None, "made": made, "reagents": reagents}
    return Catalogue(catalog, taught_by, sources, skillup)


class Catalogue:
    def __init__(self, facts, taught_by, sources, skillup):
        self.taught_by, self.sources = taught_by, sources
        self.trainer = skillup.get("trainer", {})
        self.scrolls = skillup.get("scrolls", {})
        self.levels = skillup.get("levels", {})
        self.skills = {spell: info["skill"] for spell, info in facts.items()}
        self.by_item = {}
        for spell, info in facts.items():
            self.by_item.setdefault((info["profession"], info["item"]), []).append(spell)
        self.base = {spell: self._describe(spell, info) for spell, info in facts.items()}

    def _describe(self, spell, info):
        levels = self.levels
        recipe_item, recipe_name = self.taught_by.get(spell, (None, ""))
        fee = None
        # SkillUp Forever asks the same way: a trainer first, then a recipe item.
        if spell in self.trainer:
            fee, skill = self.trainer[spell]
            info["skill"] = skill or info["skill"]
            recipe_item, recipe_name = None, ""
            source = "trainer"
        elif recipe_item or spell in self.scrolls:
            if spell in self.scrolls:
                recipe_item = recipe_item or self.scrolls[spell][0]
                info["skill"] = self.scrolls[spell][1]
            source = RECIPE_SOURCE.get(self.sources.get(recipe_item), "a recipe item")
        else:
            # Forever's own recipes (spell IDs in the millions) don't say
            # how they're learned unless something above does.
            source = "unknown" if spell >= 1000000 else "trainer"
            if spell in levels and levels[spell][0] > 1:
                info["skill"] = levels[spell][0]
            elif spell in levels and info["skill"] <= 1:
                # The game data's placeholder 1: going by yellow claims
                # nobody can learn it before they really can.
                info["skill"] = levels[spell][1]
        self._finish(spell, info, source, fee, recipe_item, recipe_name)
        return info

    def _finish(self, spell, info, source, fee, recipe_item=None, recipe_name=""):
        if spell in self.levels:
            _, yellow, green, grey = self.levels[spell]
            info["levels"] = (min(info["skill"], yellow), yellow, green, grey)
        info.update(recipe_item=recipe_item, recipe_name=recipe_name, source=source, fee=fee)

    def for_account(self, observed, services):
        """Only trainer overrides need new rows. SkillUp observations precede companion ones."""
        changed = {}

        def learn(spell, cost, rank):
            if spell not in self.base:
                return
            fee, skill = changed.get(spell, self.trainer.get(spell, (None, 0)))
            changed[spell] = (cost if cost is not None else fee, rank or skill)

        for seen in observed.values():
            if isinstance(seen, dict):
                for spell, values in seen.items():
                    if isinstance(values, dict) and isinstance(spell, int):
                        learn(spell, values.get(1), values.get(3) or values.get(2))
        for prof, offerings in services.items():
            if isinstance(offerings, dict):
                self._services(prof, offerings, learn)
        if not changed:
            return self.base
        result = self.base.copy()
        for spell, (fee, skill) in changed.items():
            info = result[spell] = dict(self.base[spell], skill=skill or self.skills[spell])
            self._finish(spell, info, "trainer", fee)
        return result

    def _services(self, prof, offerings, learn):
        # On duplicate service entries, only the final observation for the item wins.
        latest = {s["item"]: s for s in offerings.values() if isinstance(s, dict) and s.get("item")}
        for item, service in latest.items():
            for spell in self.by_item.get((prof, item), ()):
                learn(spell, service.get("cost"), service.get("skill"))
