"""Profession levelling routes for the planner (profplan.py).

Source: the wow-professions.com WoW Forever levelling guides, one per
profession (https://www.wow-professions.com/forever/<profession>-leveling-guide),
read 5 Dec 2026. Each route's "source" names its guide and the planner shows
it. Where a guide offers a choice, the route takes the main line and the
alternatives are listed in the route's notes. Craft counts are the guide's
own estimates.

Two additions are not from the guides: the Guard's set extras for
Blacksmithing and the Polished Driftwood Icon for Enchanting (each route's
notes say so). Both are extras, so they never hold the levelling up.

Item names must match the in-game names exactly (case is ignored), because
they are matched against the names in the saved bag data.

Building blocks
    step(from, to, craft, crafts, reagents)
        One row of a route table. `reagents` is per craft. What the craft
        makes goes into the inventory, so later steps can consume it.
        makes=None for crafts that leave no item (enchants).
    extra(skill, craft, count, reagents)
        A side craft made along the way. Never holds the levelling up: if it
        can't be made it's reported and skipped. classes=["Shaman"] limits it
        to those classes.
    manual(from, to, how)
        A stretch levelled without crafting mats (Enchanting by disenchanting).
    MAKE
        Intermediates the planner may craft on demand when a step runs short:
        smelting, bolts of cloth, grinding stones, cured hides. Anything not
        here and not bought is a gathered material.
    bought
        Vendor items: never short; costed with VENDOR_PRICES below.
"""


def step(frm, to, craft, crafts, reagents, makes="", yields=1, source=None,
         learn=None):
    e = {"kind": "step", "from": frm, "to": to, "craft": craft,
         "crafts": crafts, "reagents": reagents,
         "makes": craft if makes == "" else makes, "yields": yields}
    # Only the original guide can identify a required tool. Ordinary steps can shrink to one point.
    if crafts == 1 and to == frm + 1:
        e["tool"] = True
    if source:
        e["source"] = source
    if learn:
        e["learn"] = learn
    return e


def extra(skill, craft, count, reagents, makes="", classes=None):
    return {"kind": "extra", "skill": skill, "craft": craft, "crafts": count,
            "reagents": reagents, "makes": craft if makes == "" else makes,
            "yields": 1, "classes": classes}


def manual(frm, to, how):
    return {"kind": "manual", "from": frm, "to": to, "craft": how,
            "crafts": 0, "reagents": {}, "makes": None, "yields": 1}


def recipe(reagents, yields=1, split=False):
    return {"reagents": reagents, "yields": yields, "split": split}


# Standard trainer ranks: to go past `skill` you need `rank`, at `level`.
TRAINING = [(75, 10, "Journeyman"), (150, 20, "Expert"), (225, 35, "Artisan")]

SMELTING = {
    "Copper Bar":  recipe({"Copper Ore": 1}),
    "Tin Bar":     recipe({"Tin Ore": 1}),
    "Bronze Bar":  recipe({"Copper Bar": 1, "Tin Bar": 1}, yields=2),
    "Silver Bar":  recipe({"Silver Ore": 1}),
    "Iron Bar":    recipe({"Iron Ore": 1}),
    "Mithril Bar": recipe({"Mithril Ore": 1}),
    "Thorium Bar": recipe({"Thorium Ore": 1}),
    "Steel Bar":   recipe({"Iron Bar": 1, "Coal": 1}),
}

WP = "https://www.wow-professions.com/forever/%s-leveling-guide"


ROUTES = {}

# ---------------------------------------------------------------- Alchemy
ROUTES["alchemy"] = {
    "name": "Alchemy",
    "source": WP % "alchemy",
    "steps": [
        step(1, 11, "Elixir of Minor Force", 10,
             {"Silverleaf": 1, "Empty Vial": 1}),
        step(11, 56, "Elixir of Minor Defense", 45,
             {"Silverleaf": 1, "Peacebloom": 1, "Empty Vial": 1}),
        step(56, 70, "Minor Mana Potion", 15,
             {"Mageroyal": 1, "Peacebloom": 1, "Empty Vial": 1}),
        step(70, 90, "Elixir of Minor Fortitude", 23,
             {"Earthroot": 2, "Peacebloom": 1, "Empty Vial": 1}),
        step(90, 120, "Elixir of Wisdom", 30,
             {"Mageroyal": 1, "Briarthorn": 2, "Empty Vial": 1}),
        step(120, 130, "Lesser Mana Potion", 10,
             {"Mageroyal": 1, "Stranglekelp": 1, "Empty Vial": 1}),
        # Makes 2 oils per craft in Forever (per the guide): 40 oil, 32 used.
        step(130, 150, "Fire Oil", 20,
             {"Firefin Snapper": 2, "Empty Vial": 1}, yields=2, learn=130),
        step(150, 166, "Elixir of Fire Power", 16,
             {"Fire Oil": 2, "Kingsblood": 1, "Leaded Vial": 1}),
        step(166, 195, "Mana Potion", 35,
             {"Stranglekelp": 1, "Kingsblood": 1, "Leaded Vial": 1}),
        step(195, 235, "Nature Protection Potion", 67,
             {"Liferoot": 1, "Stranglekelp": 1, "Leaded Vial": 1},
             source="Vendor: Logannas (Feathermoon) / Glyx Brewright (Booty Bay), BoP"),
        step(235, 250, "Elixir of Greater Intellect", 15,
             {"Blindweed": 1, "Khadgar's Whisker": 1, "Crystal Vial": 1}),
        # Makes 2 oils per craft in Forever (per the guide): 94 oil, 88 used.
        step(250, 260, "Stonescale Oil", 47,
             {"Stonescale Eel": 1, "Leaded Vial": 1}, yields=2),
        step(260, 265, "Elixir of Greater Intellect", 12,
             {"Blindweed": 1, "Khadgar's Whisker": 1, "Crystal Vial": 1}),
        step(265, 300, "Elixir of Greater Defense", 44,
             {"Stonescale Oil": 2, "Sungrass": 1, "Crystal Vial": 1},
             source="Vendor: Soolie Berryfizz (Ironforge), sold as"
                    " 'Elixir of Superior Defense'"),
    ],
    "make": {
        "Fire Oil": recipe({"Firefin Snapper": 2, "Empty Vial": 1}, yields=2),
        "Stonescale Oil": recipe({"Stonescale Eel": 1, "Leaded Vial": 1},
                                 yields=2),
    },
    "bought": ["Empty Vial", "Leaded Vial", "Crystal Vial"],
    "tools": [],
    "notes": [
        "Healing potions are First Aid recipes in Forever, so the route has none.",
        "Alternative 250-300 without fish: ~21 more Elixir of Greater Intellect"
        " to 265, then 55 Superior Mana Potion (2 Sungrass + 2 Blindweed +"
        " Crystal Vial; recipe from Ulthir, Darnassus). Use --to 250 and plan"
        " the rest by hand.",
        "Alternative 70-90: Rage Potion x20 (Sharp Claw + Briarthorn), vendor"
        " recipe in limited supply.",
        "Fire Oil is also cheap on the auction house if the Snapper run short.",
    ],
}

# ---------------------------------------------------------------- Blacksmithing
# Main line where the guide branches: 210-240 Path B (Heavy Mithril, no
# plans to buy), 240-270 Imperial Plate, 270-300 option C (no plans). The
# plan-based options are cheaper in Thorium but depend on Auction House
# plans; they are in the notes.
ROUTES["blacksmithing"] = {
    "name": "Blacksmithing",
    "source": WP % "blacksmithing",
    "steps": [
        step(1, 25, "Rough Sharpening Stone", 30, {"Rough Stone": 1}),
        step(25, 75, "Rough Grinding Stone", 84, {"Rough Stone": 2}),
        step(75, 84, "Coarse Grinding Stone", 60, {"Coarse Stone": 2}),
        step(84, 95, "Rough Bronze Leggings", 11, {"Bronze Bar": 6}),
        step(95, 100, "Patterned Bronze Bracers", 5,
             {"Bronze Bar": 5, "Coarse Grinding Stone": 2}),
        step(100, 115, "Heavy Grinding Stone", 30, {"Heavy Stone": 3}),
        step(115, 126, "Patterned Bronze Bracers", 11,
             {"Bronze Bar": 5, "Coarse Grinding Stone": 2}),
        step(126, 136, "Silvered Bronze Boots", 10,
             {"Bronze Bar": 6, "Silver Bar": 1, "Coarse Grinding Stone": 2}),
        step(136, 140, "Silvered Bronze Gauntlets", 4,
             {"Bronze Bar": 8, "Silver Bar": 1, "Coarse Grinding Stone": 2}),
        step(140, 175, "Green Iron Bracers", 40,
             {"Iron Bar": 6, "Green Dye": 1}),
        step(175, 180, "Solid Grinding Stone", 8, {"Solid Stone": 4}),
        step(180, 185, "Solid Sharpening Stone", 28, {"Solid Stone": 1}),
        step(185, 195, "Golden Scale Bracers", 15,
             {"Steel Bar": 5, "Heavy Grinding Stone": 2}),
        step(195, 210, "Mithril Plate Pants", 17, {"Mithril Bar": 12}),
        step(210, 215, "Heavy Mithril Axe", 6,
             {"Mithril Bar": 12, "Citrine": 2, "Solid Grinding Stone": 1,
              "Heavy Leather": 4}),
        step(215, 225, "Mithril Coif", 10,
             {"Mithril Bar": 10, "Mageweave Cloth": 6},
             source="Trainer: Brikk Keencraft (Booty Bay) only"),
        step(225, 235, "Dense Sharpening Stone", 16, {"Dense Stone": 1}),
        step(235, 240, "Big Black Mace", 9,
             {"Mithril Bar": 16, "Black Pearl": 1, "Shadowgem": 4,
              "Solid Grinding Stone": 1, "Thick Leather": 2}),
        step(240, 245, "Imperial Plate Belt", 5,
             {"Thorium Bar": 22, "Rugged Leather": 6, "Aquamarine": 1},
             source="Quest: Derotain Mudsipper (Tanaris), level 50"),
        step(245, 270, "Imperial Plate Bracers", 27,
             {"Thorium Bar": 20, "Star Ruby": 1},
             source="Quest: Derotain Mudsipper (Tanaris), level 50"),
        step(270, 290, "Imperial Plate Boots", 20,
             {"Thorium Bar": 34, "Star Ruby": 1, "Aquamarine": 1},
             source="Quest: Derotain Mudsipper (Tanaris), level 50"),
        step(290, 300, "Imperial Plate Leggings", 10,
             {"Thorium Bar": 44, "Star Ruby": 2},
             source="Quest: Derotain Mudsipper (Tanaris), level 50"),
    ],
    "extras": [
        extra(45, "Guard's Chain Belt", 1,
              {"Copper Bar": 12, "Rough Grinding Stone": 4,
               "Pristine Leather": 2, "Shadowgem": 2}),
        extra(80, "Guard's Gloves", 1,
              {"Bronze Bar": 10, "Rough Grinding Stone": 4,
               "Sulfuric Acid": 2, "Shadowgem": 3}),
        extra(85, "Guard's Boots", 1,
              {"Bronze Bar": 12, "Coarse Grinding Stone": 2,
               "Pristine Leather": 4, "Shadowgem": 5}),
        extra(95, "Guard's Silvered Chain Helm", 1,
              {"Bronze Bar": 15, "Coarse Grinding Stone": 6, "Silver Bar": 4,
               "Pristine Leather": 4, "Shadowgem": 6}),
        extra(110, "Guard's Silvered Chain Shirt", 1,
              {"Bronze Bar": 20, "Coarse Grinding Stone": 6, "Silver Bar": 5,
               "Pristine Leather": 6, "Shadowgem": 8}),
        extra(125, "Guard's Silvered Chain Leggings", 1,
              {"Bronze Bar": 20, "Coarse Grinding Stone": 8, "Silver Bar": 6,
               "Pristine Leather": 6, "Shadowgem": 8}),
    ],
    "make": dict(SMELTING, **{
        "Rough Grinding Stone": recipe({"Rough Stone": 2}),
        "Coarse Grinding Stone": recipe({"Coarse Stone": 2}),
        "Heavy Grinding Stone": recipe({"Heavy Stone": 3}),
        "Solid Grinding Stone": recipe({"Solid Stone": 4}),
    }),
    "bought": ["Green Dye"],
    "tools": ["Blacksmith Hammer"],
    "notes": [
        "Guard's set extras are an own plan, not from the guide. Each plan"
        " costs 30 Merchant's Favor (Stondry Darkhammer, Redridge).",
        "Steel Bar is smelted from Iron Bar + Coal at Mining 165, or bought.",
        "Guide alternatives: 126-140 Bronze Warhammer x14 (Strong Flux, Medium"
        " Leather) if Silver is dear; 210-245 Mithril Spurs (AH plan, cheaper);"
        " 240-255 world-drop plans (Dazzling Mithril Rapier, Runed Mithril"
        " Hammer); 270-300 Radiant Boots/Leggings (AH plans, 508 Thorium + 128"
        " Heart of Fire instead of ~1,100 Thorium).",
        "Imperial Plate quests also take ~100 Thorium Bar to complete - not"
        " counted here.",
    ],
}

# ---------------------------------------------------------------- Enchanting
# The guide's Strange Dust track for 21-150 (the one its shopping list uses).
ROUTES["enchanting"] = {
    "name": "Enchanting",
    "source": WP % "enchanting",
    "steps": [
        step(1, 2, "Runed Copper Rod", 1,
             {"Copper Rod": 1, "Mote of Magic": 1}),
        step(2, 21, "Enchant Bracer - Inferior Stamina", 19,
             {"Mote of Magic": 1}, makes=None),
        step(21, 70, "Enchant Chest - Inferior Stamina", 49,
             {"Strange Dust": 1}, makes=None),
        step(70, 85, "Enchant Chest - Inferior Stamina", 21,
             {"Strange Dust": 1}, makes=None),
        step(85, 100, "Enchant Bracer - Minor Stamina", 15,
             {"Strange Dust": 2}, makes=None),
        step(100, 109, "Enchant Cloak - Minor Protection", 9,
             {"Strange Dust": 2}, makes=None),
        step(109, 110, "Runed Silver Rod", 1,
             {"Silver Rod": 1, "Strange Dust": 3, "Lesser Magic Essence": 4,
              "Shadowgem": 1}),
        step(110, 130, "Enchant Cloak - Minor Protection", 29,
             {"Strange Dust": 2}, makes=None),
        step(130, 150, "Enchant Boots - Minor Stamina", 20,
             {"Strange Dust": 4}, makes=None),
        step(150, 151, "Runed Golden Rod", 1,
             {"Golden Rod": 1, "Iridescent Pearl": 1,
              "Greater Astral Essence": 1, "Soul Dust": 1}),
        step(151, 165, "Minor Mana Oil", 16,
             {"Soul Dust": 1, "Maple Seed": 2, "Leaded Vial": 1},
             source="Formula vendor (30s)"),
        step(165, 200, "Enchant Boots - Lesser Agility", 44,
             {"Soul Dust": 1}, makes=None),
        step(200, 201, "Runed Truesilver Rod", 1,
             {"Truesilver Rod": 1, "Black Pearl": 1,
              "Greater Mystic Essence": 1, "Vision Dust": 1}),
        step(201, 220, "Lesser Wizard Oil", 25,
             {"Vision Dust": 1, "Stranglethorn Seed": 2, "Leaded Vial": 1},
             source="Formula vendor (40s)"),
        step(220, 225, "Enchant Cloak - Greater Defense", 5,
             {"Vision Dust": 1}, makes=None),
        step(225, 250, "Enchant Gloves - Agility", 37,
             {"Vision Dust": 1}, makes=None,
             source="Trainer: Annora (Uldaman), Artisan"),
        step(250, 270, "Lesser Mana Oil", 26,
             {"Dream Dust": 1, "Purple Lotus": 1, "Crystal Vial": 1},
             source="Formula: Kania (Silithus)"),
        step(270, 275, "Enchant Shield - Greater Stamina", 5,
             {"Dream Dust": 6}, makes=None,
             source="Formula: Mythrin'dir (Darnassus) / Daniel Bartlett, BoP"),
        step(275, 295, "Wizard Oil", 26,
             {"Illusion Dust": 3, "Firebloom": 2, "Crystal Vial": 1},
             source="Formula: Kania (Silithus)"),
        step(295, 299, "Enchant Shield - Greater Stamina", 8,
             {"Dream Dust": 6}, makes=None),
        step(299, 300, "Runed Arcanite Rod", 1,
             {"Arcanite Rod": 1, "Golden Pearl": 1, "Illusion Dust": 10,
              "Greater Eternal Essence": 4, "Small Brilliant Shard": 4,
              "Large Brilliant Shard": 2},
             source="Formula: Lorelae Wintersong (Moonglade)"),
    ],
    "extras": [
        extra(130, "Polished Driftwood Icon", 1,
              {"Large Glimmering Shard": 1, "Greater Magic Essence": 2,
               "Strange Dust": 3, "Simple Wood": 1}, classes=["Shaman"]),
    ],
    # One Greater Magic Essence splits into three Lesser.
    "make": {"Lesser Magic Essence": recipe({"Greater Magic Essence": 1},
                                            yields=3, split=True)},
    "bought": ["Simple Wood", "Copper Rod", "Maple Seed", "Stranglethorn Seed",
               "Leaded Vial", "Crystal Vial"],
    "tools": [],
    "notes": [
        "Disenchanting also gives points to about 60; do it first.",
        "Silver, Golden, Truesilver and Arcanite Rods are made by a"
        " blacksmith or bought on the auction house.",
        "Polished Driftwood Icon is an own plan (shaman-only, 45 Merchant's"
        " Favor), not from the guide.",
        "Guide alternatives: 21-150 Lesser Magic Essence track (Minor Deflect,"
        " Minor Absorption, Greater Magic Wand, Lesser Intellect); 250-270"
        " Greater Strength bracer if no Purple Lotus; 275-295 Greater Stamina"
        " shield if Illusion Dust is dear.",
        "Artisan is taught only by Annora in Uldaman (group needed).",
    ],
}

# ---------------------------------------------------------------- Engineering
ROUTES["engineering"] = {
    "name": "Engineering",
    "source": WP % "engineering",
    "steps": [
        step(1, 35, "Rough Blasting Powder", 56, {"Rough Stone": 1}),
        step(35, 55, "Handful of Copper Bolts", 28, {"Copper Bar": 1}),
        step(55, 56, "Arclight Spanner", 1, {"Copper Bar": 6}),
        step(56, 75, "Rough Copper Bomb", 28,
             {"Copper Bar": 1, "Handful of Copper Bolts": 1,
              "Rough Blasting Powder": 2, "Linen Cloth": 1}, yields=2),
        step(75, 93, "Coarse Blasting Powder", 27, {"Coarse Stone": 1}),
        step(93, 97, "Coarse Dynamite", 9,
             {"Coarse Blasting Powder": 3, "Linen Cloth": 1}, yields=2),
        step(97, 105, "Silver Contact", 8, {"Silver Bar": 1}, yields=5),
        step(105, 125, "Bronze Tube", 25, {"Bronze Bar": 2, "Weak Flux": 1}),
        step(125, 135, "Standard Scope", 10,
             {"Bronze Tube": 1, "Moss Agate": 1}),
        step(135, 143, "Heavy Blasting Powder", 40, {"Heavy Stone": 1}),
        step(143, 150, "Whirring Bronze Gizmo", 15,
             {"Bronze Bar": 2, "Wool Cloth": 1}),
        step(150, 160, "Bronze Framework", 15,
             {"Bronze Bar": 2, "Medium Leather": 1, "Wool Cloth": 1}),
        step(160, 175, "Explosive Sheep", 15,
             {"Heavy Blasting Powder": 2, "Whirring Bronze Gizmo": 1,
              "Bronze Framework": 1, "Wool Cloth": 2}),
        step(175, 193, "Solid Blasting Powder", 61, {"Solid Stone": 2}),
        step(193, 194, "Gyromatic Micro-Adjustor", 1, {"Steel Bar": 4}),
        step(194, 195, "Iron Grenade", 3,
             {"Iron Bar": 1, "Heavy Blasting Powder": 1, "Silk Cloth": 1}, yields=3),
        step(195, 200, "Mithril Tube", 6, {"Mithril Bar": 3}),
        step(200, 215, "Unstable Trigger", 21,
             {"Mithril Bar": 1, "Mageweave Cloth": 1,
              "Solid Blasting Powder": 1}),
        step(215, 238, "Mithril Casing", 40, {"Mithril Bar": 3}),
        step(238, 250, "Hi-Explosive Bomb", 20,
             {"Mithril Casing": 2, "Unstable Trigger": 1,
              "Solid Blasting Powder": 2}, yields=4),
        step(250, 260, "Dense Blasting Powder", 44, {"Dense Stone": 2}),
        step(260, 286, "Thorium Widget", 28,
             {"Thorium Bar": 3, "Runecloth": 1},
             source="Schematic: Gearcutter Cogspinner (Ironforge)"),
        step(286, 300, "Thorium Tube", 15, {"Thorium Bar": 6},
             source="Schematic: Xizzer Fizzbolt (Winterspring), BoP"),
    ],
    "make": dict(SMELTING, **{
        "Rough Blasting Powder": recipe({"Rough Stone": 1}),
        "Coarse Blasting Powder": recipe({"Coarse Stone": 1}),
        "Heavy Blasting Powder": recipe({"Heavy Stone": 1}),
        "Solid Blasting Powder": recipe({"Solid Stone": 2}),
        "Handful of Copper Bolts": recipe({"Copper Bar": 1}),
    }),
    "bought": ["Weak Flux"],
    "tools": ["Blacksmith Hammer", "Arclight Spanner",
              "Gyromatic Micro-Adjustor"],
    "notes": [
        "Steel Bar comes from a blacksmith or the auction house.",
        "Guide alternatives: 97-105 Flying Tiger Goggles if Silver is dear;"
        " 260-286 Thorium Grenades (PvP); 286-300 Thorium Shells (world-drop"
        " schematic).",
    ],
}

# ---------------------------------------------------------------- Leatherworking
ROUTES["leatherworking"] = {
    "name": "Leatherworking",
    "source": WP % "leatherworking",
    "steps": [
        step(1, 30, "Light Leather", 35, {"Ruined Leather Scraps": 3}),
        step(30, 40, "Cured Light Hide", 10, {"Light Hide": 1, "Salt": 1}),
        step(40, 70, "Embossed Leather Gloves", 30,
             {"Light Leather": 3, "Coarse Thread": 2}),
        step(70, 80, "Embossed Leather Pants", 10,
             {"Cured Light Hide": 1, "Light Leather": 6, "Coarse Thread": 2}),
        step(80, 95, "Cured Medium Hide", 20, {"Medium Hide": 1, "Salt": 1}),
        step(95, 105, "Fine Leather Belt", 22,
             {"Light Leather": 6, "Coarse Thread": 2}),
        step(105, 125, "Dark Leather Belt", 20,
             {"Fine Leather Belt": 1, "Cured Medium Hide": 1,
              "Fine Thread": 2, "Gray Dye": 1}),
        step(125, 130, "Heavy Leather", 8, {"Medium Leather": 5}),
        step(130, 143, "Cured Heavy Hide", 25, {"Heavy Hide": 1, "Salt": 3}),
        step(143, 150, "Hillman's Leather Gloves", 8,
             {"Medium Leather": 14, "Fine Thread": 4}),
        step(150, 165, "Barbaric Shoulders", 15,
             {"Heavy Leather": 8, "Cured Heavy Hide": 1, "Fine Thread": 2}),
        step(165, 175, "Guardian Gloves", 10,
             {"Heavy Leather": 4, "Cured Heavy Hide": 1, "Silken Thread": 1}),
        step(175, 185, "Barbaric Harness", 10,
             {"Heavy Leather": 14, "Fine Thread": 2, "Iron Buckle": 1}),
        # Yellow at 200. Allow two attempts per point for the last ten.
        step(185, 210, "Nightscape Headband", 30,
             {"Thick Leather": 5, "Silken Thread": 2}),
        step(210, 235, "Nightscape Pants", 30,
             {"Thick Leather": 14, "Silken Thread": 4}),
        step(235, 265, "Wicked Leather Gauntlets", 36,
             {"Rugged Leather": 8, "Black Dye": 1, "Rune Thread": 1},
             source="Pattern: Leonard Porter (Western Plaguelands)"),
        step(265, 300, "Runic Leather Headband", 49,
             {"Rugged Leather": 14, "Runecloth": 10, "Rune Thread": 1},
             source="Pattern: Jase Farlane (Eastern Plaguelands)"),
    ],
    "make": {
        "Cured Light Hide": recipe({"Light Hide": 1, "Salt": 1}),
        "Cured Medium Hide": recipe({"Medium Hide": 1, "Salt": 1}),
        "Cured Heavy Hide": recipe({"Heavy Hide": 1, "Salt": 3}),
        "Fine Leather Belt": recipe({"Light Leather": 6, "Coarse Thread": 2}),
    },
    "bought": ["Salt", "Coarse Thread", "Fine Thread", "Silken Thread",
               "Rune Thread", "Gray Dye", "Black Dye", "Iron Buckle"],
    "tools": [],
    "notes": [
        "Runic Leather Headband (265-300) uses 490 Runecloth. The guide's"
        " cheaper-in-cloth options: Tooled Leather Bracers (50 Runecloth),"
        " Blue Suede Bracers (100). Use --to 265 to leave 265-300 out.",
        "Guide alternatives: 175-185 Thick Armor Kit if no Iron Buckles;"
        " 235-265 Tooled Leather Boots / Blue Suede Shoes.",
    ],
}

# ---------------------------------------------------------------- Tailoring
ROUTES["tailoring"] = {
    "name": "Tailoring",
    "source": WP % "tailoring",
    "steps": [
        step(1, 30, "Bolt of Linen Cloth", 30, {"Linen Cloth": 2}),
        step(30, 55, "Linen Belt", 28,
             {"Bolt of Linen Cloth": 1, "Coarse Thread": 1}),
        step(55, 80, "Bolt of Woolen Cloth", 37, {"Wool Cloth": 3}),
        step(80, 95, "Woolen Cape", 22,
             {"Bolt of Woolen Cloth": 1, "Fine Thread": 1}),
        step(95, 100, "Double-stitched Woolen Shoulders", 5,
             {"Bolt of Woolen Cloth": 3, "Fine Thread": 2}),
        step(100, 120, "Bolt of Silk Cloth", 55, {"Silk Cloth": 4}),
        step(120, 125, "Azure Silk Hood", 5,
             {"Bolt of Silk Cloth": 2, "Blue Dye": 2, "Fine Thread": 1}),
        step(125, 140, "Small Silk Pack", 15,
             {"Bolt of Silk Cloth": 3, "Heavy Leather": 2, "Fine Thread": 3}),
        step(140, 150, "Bolt of Mageweave", 23, {"Mageweave Cloth": 5},
             source="Expert trainer"),
        step(150, 171, "Crimson Silk Vest", 21,
             {"Bolt of Silk Cloth": 4, "Red Dye": 2, "Fine Thread": 2}),
        step(171, 185, "Crimson Silk Pantaloons", 16,
             {"Bolt of Silk Cloth": 4, "Red Dye": 2, "Silken Thread": 2}),
        # SkillUp TrainerFees and RecipeTrainerSets identify 12049, not 439088.
        step(185, 200, "Black Mageweave Leggings", 22,
             {"Bolt of Mageweave": 2, "Silken Thread": 3},
             source="Trainer · spell 12049 · yellow 185, green 200, grey 215"),
        step(200, 205, "Black Mageweave Shoulders", 5,
             {"Bolt of Mageweave": 3, "Heavy Silken Thread": 2},
             source="Artisan trainer"),
        step(205, 215, "Bolt of Runecloth", 23, {"Runecloth": 5}),
        step(215, 225, "Red Mageweave Bag", 17,
             {"Bolt of Mageweave": 5, "Red Dye": 2, "Heavy Silken Thread": 2}),
        step(225, 240, "Runecloth Belt", 24,
             {"Bolt of Runecloth": 3, "Rune Thread": 1}),
        step(240, 250, "Runecloth Gloves", 11,
             {"Bolt of Runecloth": 4, "Rugged Leather": 4, "Rune Thread": 1},
             source="Pattern: Qia (Winterspring), BoP"),
        step(250, 280, "Runecloth Cuffs", 39,
             {"Bolt of Runecloth": 5, "Ironweb Spider Silk": 1,
              "Rune Thread": 1},
             source="Pattern: Pexmit (Mount Hyjal), BoP"),
        step(280, 300, "Runecloth Shoulders", 58,
             {"Bolt of Runecloth": 7, "Ironweb Spider Silk": 2,
              "Rugged Leather": 4, "Rune Thread": 1},
             source="Pattern: world drop / auction house"),
    ],
    "make": {
        "Bolt of Linen Cloth": recipe({"Linen Cloth": 2}),
        "Bolt of Woolen Cloth": recipe({"Wool Cloth": 3}),
        "Bolt of Silk Cloth": recipe({"Silk Cloth": 4}),
        "Bolt of Mageweave": recipe({"Mageweave Cloth": 5}),
        "Bolt of Runecloth": recipe({"Runecloth": 5}),
    },
    "bought": ["Coarse Thread", "Fine Thread", "Silken Thread",
               "Heavy Silken Thread", "Rune Thread", "Blue Dye", "Red Dye"],
    "tools": [],
    "notes": [
        "First Aid uses the same cloth - bank cloth once First Aid is done.",
        "Guide alternatives: 215-225 Runecloth Belt x10 (no bags); 250-280"
        " Runecloth Gloves then Shoulders if no Cuffs pattern; 280-300"
        " Wizardweave Turban if no Shoulders pattern.",
    ],
}


# Vendor prices in copper, each, at list price (Friendly-or-better reputation
# with the vendor's faction takes 5-20% off). Classic-era prices, which Forever
# kept: checked 2 Dec 2026 against warcraft.wiki.gg / WoWClassicDB vendor
# lists and Forever auction prices (outof.games, timesaver.gg). Vials are sold
# in fives (Empty 20c, Leaded 2s, Crystal 25s per five), so they're per vial
# here. An item missing from this table is shown with "?" and no total.
VENDOR_PRICES = {
    "Empty Vial": 4,
    "Leaded Vial": 40,
    "Crystal Vial": 500,
    "Simple Wood": 38,
    "Weak Flux": 100,
    "Salt": 50,
    "Coarse Thread": 10,
    "Fine Thread": 100,
    "Silken Thread": 500,
    "Heavy Silken Thread": 2000,
    "Rune Thread": 5000,
    "Bleach": 25,
    "Blue Dye": 50,
    "Red Dye": 50,
    "Gray Dye": 350,
    "Black Dye": 1000,
    "Orange Dye": 1000,
    "Blacksmith Hammer": 18,
}

# Items treated as bought, but not from a vendor: shown without a price.
NOT_VENDOR = {
    "Iron Buckle": "made by a blacksmith or the auction house",
}

# Vendors have only a few of these at a time, some at the Darkmoon Faire alone, so a plan can't rest on them.
A_FEW = {"Peacebloom", "Silverleaf", "Earthroot", "Mageroyal", "Briarthorn", "Swiftthistle", "Bruiseweed", "Stranglekelp",
         "Wild Steelbloom", "Kingsblood", "Liferoot", "Khadgar's Whisker", "Fadeleaf", "Goldthorn",
         "Light Leather", "Medium Leather", "Heavy Leather", "Thick Leather", "Rugged Leather",
         "Strange Dust", "Soul Dust", "Vision Dust", "Lesser Magic Essence", "Greater Magic Essence",
         "Lesser Astral Essence", "Greater Astral Essence"}


# What you can type for each profession. Any unambiguous prefix of the full
# name works too (e.g. "leath", "tail").
ALIASES = {
    "alch": "alchemy",
    "bs": "blacksmithing", "blacksmith": "blacksmithing", "smith": "blacksmithing",
    "ench": "enchanting", "enchant": "enchanting", "enc": "enchanting",
    "eng": "engineering", "engi": "engineering", "engineer": "engineering",
    "lw": "leatherworking", "leather": "leatherworking",
    "tailor": "tailoring",
}
