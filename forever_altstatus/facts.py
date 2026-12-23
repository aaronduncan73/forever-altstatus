"""What the game never saves: names and orders for the numbers in the saved files.

Tables only. Each is a fact about Forever, not a choice this program makes.
"""

# Inventory slot IDs, and the armory's arrangement of them.
SLOT_NAMES = {1: "Head", 2: "Neck", 3: "Shoulder", 4: "Shirt", 5: "Chest",
              6: "Waist", 7: "Legs", 8: "Feet", 9: "Wrist", 10: "Hands",
              11: "Finger 1", 12: "Finger 2", 13: "Trinket 1", 14: "Trinket 2",
              15: "Back", 16: "Main Hand", 17: "Off Hand", 18: "Ranged",
              19: "Tabard"}
LEFT_SLOTS = (1, 2, 3, 15, 5, 4, 19, 9)
RIGHT_SLOTS = (10, 6, 7, 8, 11, 12, 13, 14)
BOTTOM_SLOTS = (16, 17, 18)

# AltsForever's recipe colours: the game's Enum.TradeskillRelativeDifficulty.
DIFFICULTY = {0: "orange", 1: "yellow", 2: "green", 3: "grey"}

# Enchant IDs are not names anywhere in the saved files, so anything missing
# here is shown as its number. Add a line whenever you identify one.
ENCHANTS = {
    66: "Stamina +3",
    783: "Armor +10",
    8481: "Stamina +2 and Armor +16",
}

# Vendor-bought reagents. Nobody has to carry one for it to appear in a
# recipe, so its name may be in none of the saved files. This is only the
# offline fallback: Skillet's vendor list, the Wowhead cache and Syndicator's
# links all win over it, and the window looks up anything still unnamed on
# Wowhead by itself. Add a line if an "item 1234" ever shows up offline.
VENDOR_REAGENTS = {
    # Tailoring: thread, dye, bleach
    2320: "Coarse Thread", 2321: "Fine Thread", 4291: "Silken Thread",
    8343: "Heavy Silken Thread", 14341: "Rune Thread",
    2324: "Bleach", 2325: "Black Dye", 2604: "Red Dye", 2605: "Green Dye",
    4340: "Gray Dye", 4341: "Yellow Dye", 4342: "Purple Dye",
    6260: "Blue Dye", 6261: "Orange Dye", 10290: "Pink Dye",
    # Cooking
    159: "Refreshing Spring Water", 1179: "Ice Cold Milk",
    2596: "Skin of Dwarven Stout", 2665: "Stormwind Seasoning Herbs",
    2678: "Mild Spices", 2692: "Hot Spices", 2894: "Rhapsody Malt",
    3713: "Soothing Spices", 30817: "Simple Flour",
    # Alchemy, Leatherworking, Blacksmithing, Engineering, Enchanting
    3371: "Empty Vial", 3372: "Leaded Vial", 8925: "Crystal Vial",
    18256: "Imbued Vial", 4289: "Salt", 2880: "Weak Flux", 3466: "Strong Flux",
    3857: "Coal", 4399: "Wooden Stock", 4400: "Heavy Stock",
    6217: "Copper Rod", 4470: "Simple Wood",
    # Poisons
    2928: "Dust of Decay", 2930: "Essence of Pain", 3777: "Lethargy Root",
    5173: "Deathweed", 8924: "Dust of Deterioration",
}

# The questing zones that feed each dungeon (where its quests are picked up
# and its prerequisite chains run) - classic geography, both factions.
DUNGEON_HUBS = {
    "The Deadmines": ["Westfall"],
    "Wailing Caverns": ["The Barrens"],
    "Shadowfang Keep": ["Silverpine Forest"],
    "Blackfathom Deeps": ["Ashenvale", "Darkshore"],
    "The Stockade": ["Stormwind City", "Elwynn Forest", "Redridge Mountains"],
    "Ragefire Chasm": ["Orgrimmar"],
    "Gnomeregan": ["Dun Morogh"],
    "Razorfen Kraul": ["The Barrens"],
    "Razorfen Downs": ["The Barrens", "Thousand Needles"],
    "Scarlet Monastery": ["Tirisfal Glades"],
    "Uldaman": ["Badlands", "Loch Modan"],
    "Zul'Farrak": ["Tanaris"],
    "Maraudon": ["Desolace"],
    "Sunken Temple": ["Swamp of Sorrows"],
}

# Reputation standings (classic): the lowest value of each, from Hated up.
STANDINGS = [(42000, "Exalted"), (21000, "Revered"), (9000, "Honored"),
             (3000, "Friendly"), (0, "Neutral"), (-3000, "Unfriendly"),
             (-6000, "Hostile"), (-42000, "Hated")]
STANDING_TOP = {"Exalted": 43000, "Revered": 42000, "Honored": 21000,
                "Friendly": 9000, "Neutral": 3000, "Unfriendly": 0,
                "Hostile": -3000, "Hated": -6000}

# Weapon and armour skill lines (C_SkillInfo IDs), as AltsForever records them.
SKILL_NAMES = {43: "Swords", 55: "2H Swords", 44: "Axes", 172: "2H Axes",
               54: "Maces", 160: "2H Maces", 173: "Daggers", 473: "Fist Weapons",
               136: "Staves", 229: "Polearms", 162: "Unarmed", 45: "Bows",
               46: "Guns", 226: "Crossbows", 176: "Thrown", 228: "Wands",
               95: "Defense"}
SKILL_ORDER = [43, 55, 44, 172, 54, 160, 173, 473, 136, 229, 162, 45, 46, 226, 176,
               228, 95]

# gearplan's weapon type (and whether two-handed) -> skill line
WEAPON_SKILL = {("Sword", False): 43, ("Sword", True): 55, ("Axe", False): 44,
                ("Axe", True): 172, ("Mace", False): 54, ("Mace", True): 160,
                ("Dagger", False): 173, ("Fist Weapon", False): 473,
                ("Staff", True): 136, ("Polearm", True): 229, ("Bow", False): 45,
                ("Gun", False): 46, ("Crossbow", False): 226, ("Thrown", False): 176,
                ("Wand", False): 228}


def standing(value):
    """Reputation value -> (standing name, into it, size of it)."""
    for low, name in STANDINGS:
        if value >= low:
            return name, value - low, STANDING_TOP[name] - low
    return "Hated", value + 42000, 36000


# Faction names and the heading each sits under, for when AltsForever (which
# saves them as it meets them) isn't installed: DataStore saves only the IDs.
# 0 = no heading ("Other"). AltsForever's own names win where it has them.
FACTIONS = {
    469: "Alliance", 67: "Horde", 169: "Steamwheedle Cartel", 0: "Other",
    72: "Stormwind", 47: "Ironforge", 54: "Gnomeregan Exiles", 69: "Darnassus",
    76: "Orgrimmar", 68: "Undercity", 81: "Thunder Bluff", 530: "Darkspear Trolls",
    21: "Booty Bay", 369: "Gadgetzan", 470: "Ratchet", 577: "Everlook",
    529: "Argent Dawn", 609: "Cenarion Circle", 59: "Thorium Brotherhood",
    576: "Timbermaw Hold", 909: "Darkmoon Faire", 270: "Zandalar Tribe",
    749: "Hydraxian Waterlords", 349: "Ravenholdt", 87: "Bloodsail Buccaneers",
    92: "Gelkis Clan Centaur", 93: "Magram Clan Centaur", 589: "Wintersaber Trainers",
    471: "Wildhammer Clan", 70: "Syndicate", 910: "Brood of Nozdormu",
    809: "Shen'dralar", 730: "Stormpike Guard", 729: "Frostwolf Clan",
    890: "Silverwing Sentinels", 889: "Warsong Outriders",
    509: "The League of Arathor", 510: "The Defilers",
    2586: "Azeroth Commerce Authority", 2740: "Kirin Tor", 2779: "High Order",
    2758: "Nightclaw Druids",
}
FACTION_GROUPS = {
    72: 469, 47: 469, 54: 469, 69: 469, 76: 67, 68: 67, 81: 67, 530: 67,
    21: 169, 369: 169, 470: 169, 577: 169,
}
