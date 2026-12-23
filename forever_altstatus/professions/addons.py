"""Recipes from the data files of AtlasLoot, SkillUp Forever and Skillet, read as text.

`addons` is the game's Interface/AddOns folder. An addon that isn't there adds nothing.
"""
import os
import re

from . import catalogue

SKILLET_VENDOR_LIST = os.path.join(
    "Skillet", "Libs", "LibPeriodicTable-3.1",
    "LibPeriodicTable-3.1-Tradeskill", "LibPeriodicTable-3.1-Tradeskill.lua")
PT_VENDOR = re.compile(r'\["Tradeskill\.Mat\.BySource\.Vendor"\]\s*=\s*"([\d,]*)"')
ATLAS_SPELL = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(nil|\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,"
                         r"\s*(\d+)\s*,\s*(\d+)\s*,\s*\{([\d,\s]*)\}\s*,\s*\{([\d,\s]*)\}"
                         r"\s*(?:,\s*(\d+))?", re.M)
ATLAS_RECIPE = re.compile(r"^\s*\[(\d+)\]\s*=\s*\{\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\}"
                          r"\s*,?\s*(?:--\s*(.*))?$", re.M)
PT_RECIPE = re.compile(r'\["Tradeskill\.Recipe\.[^".]+\.(Vendor|Drop|Quest|Crafted|Other)"\]'
                       r'\s*=\s*"([\d:,]*)"')


def _classic_block(text, table):
    """The CLASSIC part of an AtlasLoot data table: up to the BCC one."""
    start = text.find(table + ".CLASSIC")
    if start < 0:
        return ""
    end = text.find(table + ".BCC", start)
    return text[start:end if end > 0 else len(text)]


# SkillUp Forever's professions (skill line IDs) by the names used here.
SKILLUP_PROFESSIONS = {129: "First Aid", 164: "Blacksmithing", 165: "Leatherworking",
                       171: "Alchemy", 185: "Cooking", 186: "Mining", 197: "Tailoring",
                       202: "Engineering", 333: "Enchanting"}
SKILLUP_RECIPE = re.compile(r"^\t\[(\d+)\] = \{ skillLine = (\d+), (.*)$", re.M)
SKILLUP_PART = re.compile(r"itemID = (\d+), quantity = ([\d.]+)")
SKILLUP_PAIR = re.compile(r"^\t\[(\d+)\] = \{ (\d+), (\d+) \}", re.M)
SKILLUP_LEVELS = re.compile(r"^\t\[(\d+)\] = \{ (\d+), (\d+), (\d+), (\d+) \}", re.M)


def _lua_table(text, name):
    """The body of `ns.<name> = { ... }` in a SkillUp Forever data file."""
    start = text.find("ns.%s = {" % name)
    if start < 0:
        return ""
    end = text.find("\n}", start)
    return text[start:end if end > 0 else len(text)]


def skillup_data(addons):
    """What SkillUp Forever (GPL-3, read from the user's own copy) knows about
    Forever's recipes, from this Forever build's game data:
    {"recipes": {spell: (profession, made item or None, made, [(id, qty)])},
     "trainer": {spell: (fee in copper, skill to learn)},
     "scrolls": {spell: (recipe item, skill to use it)},
     "levels": {spell: (orange, yellow, green, grey)}}, or {} without it.
    Orange is 1 where the game data has no real value."""
    data = os.path.join(addons, "SkillUpForever", "Data")

    def read(name):
        try:
            with open(os.path.join(data, name), encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""

    recipes_text = read("Recipes.lua")
    if not recipes_text:
        return {}
    recipes = {}
    for spell, line, rest in SKILLUP_RECIPE.findall(_lua_table(recipes_text, "RecipeData")):
        prof = SKILLUP_PROFESSIONS.get(int(line))
        if not prof:
            continue
        reagents_part, _, output = rest.partition("output =")
        made_item, made = None, 1
        out = SKILLUP_PART.search(output)
        if out:
            made_item, made = int(out.group(1)), float(out.group(2))
            made = int(made) if made.is_integer() else made
        recipes[int(spell)] = (prof, made_item, made,
                               [(int(i), int(float(q)))
                                for i, q in SKILLUP_PART.findall(reagents_part)])
    pairs = lambda text: {int(a): (int(b), int(c)) for a, b, c in SKILLUP_PAIR.findall(text)}
    return {
        "recipes": recipes,
        "trainer": pairs(_lua_table(read("Trainer.lua"), "TrainerFees")),
        "scrolls": pairs(_lua_table(recipes_text, "RecipeScrolls")),
        "levels": {int(s): tuple(int(x) for x in rest) for s, *rest in
                   SKILLUP_LEVELS.findall(_lua_table(read("Thresholds.lua"), "Thresholds"))},
    }


def static_catalogue(addons):
    """Every classic and Forever recipe those three know between them, whoever is playing."""
    data = os.path.join(addons, "AtlasLootClassic", "Data")
    try:
        with open(os.path.join(data, "Profession.lua"), encoding="utf-8",
                  errors="replace") as fh:
            spells_text = _classic_block(fh.read(), "PROFESSION_DATA")
        with open(os.path.join(data, "Recipe.lua"), encoding="utf-8",
                  errors="replace") as fh:
            recipes_text = _classic_block(fh.read(), "RECIPE_DATA")
    except OSError:
        spells_text = recipes_text = ""
    sources = {}
    try:
        with open(os.path.join(addons, SKILLET_VENDOR_LIST), encoding="utf-8",
                  errors="replace") as fh:
            listings = PT_RECIPE.findall(fh.read())
    except OSError:
        listings = []
    for kind, body in listings:
        for pair in body.split(","):
            item = pair.partition(":")[0]
            if item.isdigit():
                sources.setdefault(int(item), kind)
    return catalogue.build(ATLAS_RECIPE.findall(recipes_text), ATLAS_SPELL.findall(spells_text),
                           sources, skillup_data(addons))


def vendor_items(addons):
    """{itemID} that Skillet's own list says vendors sell."""
    try:
        with open(os.path.join(addons, SKILLET_VENDOR_LIST), encoding="utf-8", errors="replace") as fh:
            match = PT_VENDOR.search(fh.read())
    except OSError:
        return set()
    return {int(i) for i in match.group(1).split(",") if i} if match else set()
