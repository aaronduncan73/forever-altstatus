"""Equipment defaults, proficiencies and slot-aware scoring. No readers or UI."""
from dataclasses import dataclass


# Roles and weights - ASSUMPTIONS, vanilla-era rules of thumb for levelling
# --------------------------------------------------------------------------
# Per point of each stat; % stats per 1%. dps_* multiply the weapon's DPS in
# that slot. "school" is single-school spell damage, worth part of "sp".
CASTER = {"sp": 1.0, "school": 0.4, "int": 0.6, "spi": 0.4, "sta": 0.6,
           "scrit": 10, "shit": 10, "mp5": 1.0, "armor": 0.005, "dps_ranged": 1.5}
_MAGE = {"sp": 1.0, "int": 0.5, "spi": 0.3, "mp5": 0.8, "sta": 0.25, "scrit": 6,
         "shit": 5, "armor": 0.002, "dps_ranged": 1.5}
_HEALER = {"sp": 0.8, "heal": 0.8, "int": 1.0, "spi": 0.5, "mp5": 1.8, "sta": 0.4,
           "scrit": 8, "armor": 0.005, "dps_ranged": 0.5}
DEFAULT_WEIGHTS = {
    "Warrior": {
        "Damage": {"str": 1.0, "agi": 0.7, "sta": 0.5, "ap": 0.5, "crit": 14, "hit": 12,
                   "armor": 0.01, "def": 0.1, "dps_main": 3.5, "dps_off": 1.5,
                   "dps_two": 3.5, "dps_ranged": 0.3},
        "Tank": {"sta": 1.0, "armor": 0.06, "def": 1.0, "agi": 0.6, "str": 0.5,
                 "dodge": 12, "parry": 10, "block": 6, "blockval": 0.4, "hit": 5,
                 "dps_main": 1.5, "dps_two": 1.0, "dps_ranged": 0.2},
    },
    "Paladin": {
        "Retribution": {"str": 1.0, "agi": 0.5, "sta": 0.5, "int": 0.3, "ap": 0.45,
                        "crit": 12, "hit": 10, "sp": 0.3, "armor": 0.01,
                        "dps_main": 3.0, "dps_two": 3.5},
        "Holy": dict(_HEALER, spi=0.3),
        "Protection": {"sta": 1.0, "def": 1.0, "armor": 0.05, "sp": 0.6, "str": 0.4,
                       "int": 0.3, "block": 6, "blockval": 0.4, "dps_main": 1.0},
    },
    "Shaman": {
        "Enhancement": {"str": 1.0, "agi": 0.7, "int": 0.35, "sta": 0.5, "ap": 0.45,
                        "crit": 12, "hit": 10, "sp": 0.2, "armor": 0.01,
                        "dps_main": 3.0, "dps_two": 3.5},
        "Elemental": dict(CASTER, mp5=1.2, dps_ranged=0),
        "Restoration": dict(_HEALER, dps_ranged=0),
    },
    "Druid": {
        "Feral": {"agi": 1.0, "str": 1.0, "sta": 0.6, "ap": 0.5, "feral": 0.5,
                  "crit": 12, "hit": 10, "armor": 0.02},
        "Balance": dict(CASTER, dps_ranged=0),
        "Restoration": dict(_HEALER, dps_ranged=0),
    },
    "Priest": {
        "Shadow": dict(CASTER, spi=0.6),
        "Holy": dict(_HEALER, spi=0.8),
    },
    # Mage weights follow the WoW Forever guides (Icy Veins, Method,
    # ConquestCapped, Dec 2026): Fire or Frost damage counts like spell
    # damage for its own spec ("value these equally"), crit is worth roughly
    # 6-9 spell damage per 1% (less at levelling spell power), the 4% hit
    # cap for same-level mobs comes mostly from Elemental Precision, Mp5
    # beats Spirit, and Stamina adds no damage (a little kept for survival
    # while levelling).
    "Mage": {
        "Frost": dict(_MAGE, sd_frost=1.0, sd_fire=0.1, sd_arcane=0.1, scrit=6),
        "Fire": dict(_MAGE, sd_fire=0.95, sd_frost=0.1, sd_arcane=0.1, scrit=7),
        "Arcane": dict(_MAGE, sd_arcane=1.0, sd_fire=0.2, sd_frost=0.2, int=0.7),
    },
    "Warlock": {"Damage": dict(CASTER, sta=0.9)},
    "Hunter": {"Damage": {"agi": 1.0, "rap": 0.45, "int": 0.35, "sta": 0.5, "str": 0.1,
                          "ap": 0.1, "crit": 12, "hit": 12, "armor": 0.01,
                          "dps_ranged": 3.0, "dps_two": 0.5, "dps_main": 0.3}},
    "Rogue": {"Damage": {"agi": 1.0, "str": 0.55, "ap": 0.5, "sta": 0.5, "crit": 14,
                         "hit": 14, "armor": 0.01, "dps_main": 3.0, "dps_off": 2.0,
                         "dps_ranged": 0.3}},
}


# Vanilla proficiencies. (type, minimum level) - an ASSUMPTION about Forever,
# apart from Forever's own changes: rogues use one-handed axes and druids
# polearms (Warcraft Tavern's Forever weapon trainer guide).
USABLE = {
    "Warrior": {"Cloth": 1, "Leather": 1, "Mail": 1, "Plate": 40, "Shield": 1,
                "Sword": 1, "Axe": 1, "Mace": 1, "Dagger": 1, "Fist Weapon": 1,
                "Polearm": 1, "Staff": 1, "Bow": 1, "Gun": 1, "Crossbow": 1, "Thrown": 1},
    "Paladin": {"Cloth": 1, "Leather": 1, "Mail": 1, "Plate": 40, "Shield": 1,
                "Sword": 1, "Axe": 1, "Mace": 1, "Polearm": 1, "Libram": 1},
    "Hunter": {"Cloth": 1, "Leather": 1, "Mail": 40, "Sword": 1, "Axe": 1,
               "Dagger": 1, "Fist Weapon": 1, "Polearm": 1, "Staff": 1, "Bow": 1,
               "Gun": 1, "Crossbow": 1},
    "Rogue": {"Cloth": 1, "Leather": 1, "Sword": 1, "Mace": 1, "Dagger": 1,
              "Fist Weapon": 1, "Axe": 1, "Bow": 1, "Gun": 1, "Crossbow": 1, "Thrown": 1},
    "Priest": {"Cloth": 1, "Mace": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Shaman": {"Cloth": 1, "Leather": 1, "Mail": 40, "Shield": 1, "Axe": 1, "Mace": 1,
               "Dagger": 1, "Fist Weapon": 1, "Staff": 1, "Totem": 1},
    "Mage": {"Cloth": 1, "Sword": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Warlock": {"Cloth": 1, "Sword": 1, "Dagger": 1, "Staff": 1, "Wand": 1},
    "Druid": {"Cloth": 1, "Leather": 1, "Mace": 1, "Dagger": 1, "Fist Weapon": 1,
              "Staff": 1, "Polearm": 1, "Idol": 1},
}
DUAL_WIELD = {"Warrior": 20, "Rogue": 10, "Hunter": 20}   # vanilla trainer levels


# QuestieDB item (class, subclass) -> the tooltip type name, so gear a class
# can never use is skipped before anything is fetched from Wowhead.
SUBCLASS_TYPE = {
    (4, 1): "Cloth", (4, 2): "Leather", (4, 3): "Mail", (4, 4): "Plate",
    (4, 6): "Shield", (4, 7): "Libram", (4, 8): "Idol", (4, 9): "Totem",
    (2, 0): "Axe", (2, 1): "Axe", (2, 2): "Bow", (2, 3): "Gun", (2, 4): "Mace",
    (2, 5): "Mace", (2, 6): "Polearm", (2, 7): "Sword", (2, 8): "Sword",
    (2, 10): "Staff", (2, 13): "Fist Weapon", (2, 15): "Dagger", (2, 16): "Thrown",
    (2, 18): "Crossbow", (2, 19): "Wand", (2, 20): "Fishing Pole",
}


def worth_fetching(cls, level, qinfo):
    """Could this class ever wear it? Judged from QuestieDB alone, before
    the tooltip is known. Unknown subclasses (cloaks, rings, trinkets,
    off-hand items are armour subclass 0) are kept."""
    kind = SUBCLASS_TYPE.get((qinfo.get("class"), qinfo.get("subclass")))
    if kind is None:
        return qinfo.get("class") == 4 or qinfo.get("class") == 2 and qinfo.get("subclass") not in (14, 17, 20)
    need = USABLE.get(cls, {}).get(kind)
    return need is not None and level + 4 >= need


# Two-handed weapon types each class can train (vanilla). Rogues none, casters
# only staves, priests no two-handed maces.
TWO_HANDED = {
    "Warrior": {"Sword", "Axe", "Mace", "Polearm", "Staff"},
    "Paladin": {"Sword", "Axe", "Mace", "Polearm"},
    "Hunter": {"Sword", "Axe", "Polearm", "Staff"},
    "Shaman": {"Axe", "Mace", "Staff"},
    "Druid": {"Mace", "Staff", "Polearm"},
    "Priest": {"Staff"}, "Mage": {"Staff"}, "Warlock": {"Staff"},
    "Rogue": set(),
}


def can_use(cls, level, info):
    if info["classes"] and cls not in info["classes"]:
        return False
    if info["slot"] == "twohand" and info["type"] not in TWO_HANDED.get(cls, set()):
        return False
    if info["type"] == "Staff" and info["slot"] != "twohand":
        return False
    kind = info["type"]
    if kind is None or kind in ("Fishing Pole",):
        return kind is None and info["slot"] not in (None, "shirt", "tabard")
    need = USABLE.get(cls, {}).get(kind)
    if need is None:
        return False
    if kind in ("Totem", "Idol", "Libram") and info["slot"] != "ranged":
        return False
    return level >= need


# Rogue weapon speed. WoW Forever, per the wowsims/forever simulator (built
# from the game's spell data): Sinister Strike, Backstab and Ambush use
# NORMALISED weapon damage, so a slow main hand does not make them hit
# harder - only weapon DPS counts. Poisons proc at a flat chance per landed
# hit (Instant 20%, "measured in game"; Deadly 30%), so a faster weapon
# lands more poison per second. Levelling guides put Instant Poison on both
# hands, so both hands get a speed bonus from level 20 (when poisons train).
# ASSUMPTIONS: vanilla Instant Poison damage per rank (Forever also adds an
# Attack Power share, not counted), 80% of swings landing, and 4 points per
# point of poison DPS (roughly what the weights give white-hit DPS).
INSTANT_POISON = [(60, 130), (52, 105), (44, 76), (36, 50), (28, 34), (20, 22)]
POISON_CHANCE, POISON_LANDED, POISON_POINTS = 0.20, 0.80, 4.0


def poison_points(info, level):
    """Extra points a rogue's melee weapon earns from poison procs."""
    if not info or not info.get("speed") or info.get("slot") == "ranged" or \
            info.get("type") in (None, "Shield", "Staff", "Polearm"):
        return 0.0
    damage = next((d for lvl, d in INSTANT_POISON if level >= lvl), 0)
    return POISON_POINTS * POISON_CHANCE * POISON_LANDED * damage / info["speed"]


def damage_worth(info, weights, slot_key):
    """Points for each of a weapon's damage per second in that slot."""
    if slot_key == "ranged":
        return weights.get("dps_ranged", 0)
    if info["slot"] == "twohand":
        return weights.get("dps_two", weights.get("dps_main", 0))
    return weights.get("dps_off" if slot_key == "off" else "dps_main", 0)


def fights_with(info, weights):
    """Whether a role hits with this weapon, so that skill with it matters. A caster's staff is worn for its stats."""
    return any(damage_worth(info, weights, slot) > 0 for slot in (("ranged",) if info["slot"] == "ranged" else ("main", "off")))


def score(info, weights, slot_key, poison_level=0):
    """Points for one item in one equipment slot under these weights.
    poison_level: a rogue's level, to add the poison-per-hit bonus."""
    if info is None:
        return 0.0
    total = sum(weights.get(k, 0) * v for k, v in info["stats"].items())
    if poison_level and slot_key in ("main", "off") and info.get("dps"):
        total += poison_points(info, poison_level)
    if info["dps"]:
        total += damage_worth(info, weights, slot_key) * info["dps"]
    return total


PREFERENCE_FACTOR = 0.6
ARMOUR_SLOTS = {1, 3, 5, 6, 7, 8, 9, 10}


def heaviest(cls, level):
    return next((kind for kind in ("Plate", "Mail", "Leather", "Cloth")
                 if USABLE.get(cls, {}).get(kind, 999) <= level), None)


def preference_factor(prefs, cls, level, sid, info):
    """Apply one policy to the actual destination, after class and level checks."""
    if not prefs:
        return 1
    group = {16: "main", 17: "off", 18: "ranged"}.get(sid)
    if sid in ARMOUR_SLOTS:
        group = "armour"
    pref = prefs.get(group)
    if not isinstance(pref, dict):
        return 1
    kind = info.get("type")
    choice = pref.get("hand")
    if group == "armour":
        match = choice != "heaviest" or kind == heaviest(cls, level)
    else:
        hand = ("two" if info["slot"] == "twohand" else "one") if sid == 16 else (
            "shield" if kind == "Shield" else "held" if info["slot"] == "holdable" else "weapon")
        match = (not choice or choice == hand) and (
            not pref.get("types") or kind in pref["types"])
    return 1 if match else 0 if pref.get("mode") == "strict" else PREFERENCE_FACTOR


def effective_weights(custom):
    effective = {}
    for cls, roles in DEFAULT_WEIGHTS.items():
        for role, weights in roles.items():
            merged = dict(weights)
            changes = (custom.get(cls) or {}).get(role) or {}
            if isinstance(changes, dict):
                merged.update({k: float(v) for k, v in changes.items()
                               if isinstance(v, (int, float))})
            effective.setdefault(cls, {})[role] = {k: v for k, v in merged.items() if v}
    return effective


@dataclass(frozen=True)
class Policy:
    character_class: str
    level: int
    ahead: int
    weights: dict
    prefs: dict | None

    def points(self, info, slot_key):
        poison = self.level if self.character_class == "Rogue" and self.level >= 20 else 0
        return score(info, self.weights, slot_key, poison)

    def wearable(self, info):
        required = info.get("req") or 0
        return required <= self.level + self.ahead and can_use(self.character_class, max(self.level, required), info)

    def factor(self, sid, info):
        return preference_factor(self.prefs, self.character_class, self.level, sid, info)

    @property
    def dual(self):
        return self.level >= DUAL_WIELD.get(self.character_class, 99)
