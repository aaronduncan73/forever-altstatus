"""Saved files with everything filled in, in the shapes the addons and Wowhead really write.

Every character, item and dungeon is invented; the layout is copied from real files, odd
spacing included ("Max Stack: 20Sell Price: 24Dropped by: ..."). Thin samples let a fault
through once: every item with a sell price failed to open, and no test had one.
"""
from contextlib import contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from forever_altstatus.saved.cbor import packed
from forever_altstatus.saved.luatext import literal as lua
from forever_app.online import armory
from forever_app.program import ownfiles
from forever_app.quests import questnotes
from forever_app.start import gamefolder
from tests.window_fixture import opened
from forever_app.online import wowhead

CLASS_IDS = {"Warrior": 1, "Hunter": 3, "Priest": 5, "Shaman": 7, "Mage": 8}
RACE_IDS = {"Human": 1, "Dwarf": 3, "Night Elf": 4, "Gnome": 7}
NOW = 1797930000                # when everybody logged out: 22 December 2026
CAVE = "The Sunken Pantry"

PEOPLE = [        # name, class, race, level, zone, subzone, map, x, y
    ("Ada Lovelace", "Mage", "Human", 26, "Duskwood", "Darkshire", 1431, .74, .44),
    ("Bram Stoker", "Shaman", "Dwarf", 36, "Stormwind City", "Trade District", 1453, .6, .7),
    ("Cora Pearl", "Hunter", "Night Elf", 12, "Westfall", "Sentinel Hill", 1436, .56, .47),
    ("Dora Maar", "Priest", "Human", 30, "Ironforge", "", 1455, .5, .5)]

# id: (name, quality, the lines Wowhead's page gives)
ITEMS = {
    900001: ("Ladle of the Deep Shelf", 3, "Item Level 27|Binds when picked up|Main Hand|Mace|22 - 41 Damage|Speed 1.80|"
             "(17.50 damage per second)|+4 Intellect|+3 Spirit|Durability 75 / 75|Requires Level 22|"
             "Equip: Increases damage and healing done by magical spells and effects by up to 9.|"
             "Sell Price: 34 12Dropped by: Cook GrimbleDrop Chance: 20.24%"),
    900002: ("Damp Pantry Hood", 2, "Item Level 25|Binds when picked up|Head|Cloth|31 Armor|+7 Stamina|+6 Intellect|"
             "Durability 45 / 45|Requires Level 20|Sell Price: 12 60"),
    900003: ("Rat-Gnawed Mail", 2, "Item Level 33|Binds when equipped|Chest|Mail|201 Armor|<Random enchantment>|"
             "Durability 100 / 100|Requires Level 28|Sell Price: 1 2 34Dropped by: Old SquintDrop Chance: 1.02%"),
    900004: ("Worn Reading Cap", 1, "Item Level 10|Head|Cloth|12 Armor|Durability 30 / 30Sell Price: 1 64"),
    900005: ("Patched Travel Cloak", 2, "Item Level 18|Binds when equipped|Back|Cloth|14 Armor|+2 Stamina|"
             "Requires Level 13|Sell Price: 4 9"),
    900006: ("Knotted Pine Staff", 2, "Item Level 22|Two-Hand|Staff|33 - 50 Damage|Speed 3.10|(13.39 damage per second)|"
             "+4 Intellect|Durability 85 / 85|Requires Level 17|Chance on hit: Smells of pine.|Sell Price: 22 1"),
    900007: ("Tough Heron Meat", 1, "Item Level 15|Crafting Reagent|Max Stack: 20Sell Price: 78"
             "Dropped by: Marsh HeronDrop Chance: 34.67%"),
    900008: ("Pattern: Heron Down Cloak", 2, "Item Level 24|Requires Tailoring (70)|Use: Teaches you how to sew a cloak.|"
             "Sell Price: 2|Heron Down Cloak|Item Level 19|Binds when equipped|Back|Cloth|15 Armor|+5 Spirit|"
             "Requires Level 14|Sell Price: 9 35|Requires Linen Cloth (5)"),
    900009: ("Half a Letter", 1, "Item Level 1|Quest Item|Unique"),
    900010: ("Pantry Keeper's Ring", 3, "Item Level 40|Binds when picked up|Unique|Finger|+6 Spirit|Requires Level 35|"
             "Equip: Restores 4 mana per 5 sec.|Classes: Priest, Shaman|Sell Price: 88 70"),
    2589: ("Linen Cloth", 1, "Item Level 5|Crafting Reagent|Max Stack: 20Sell Price: 13"),
    2996: ("Bolt of Linen Cloth", 1, "Item Level 10|Crafting Reagent|Max Stack: 20Sell Price: 40"),
    2568: ("Brown Linen Vest", 1, "Item Level 8|Chest|Cloth|15 Armor|Durability 45 / 45|Requires Level 3|Sell Price: 24"),
    2320: ("Coarse Thread", 1, "Item Level 5|Crafting Reagent|Max Stack: 20Sell Price: 2"),
    6948: ("Hearthstone", 1, "Item Level 1|Unique|Use: Returns you to your inn.")}
WORN = {"Ada Lovelace": {1: 900004, 15: 900005, 16: 900006}, "Bram Stoker": {5: 900003, 15: 900005},
        "Cora Pearl": {}, "Dora Maar": {1: 900002, 11: 900010, 16: 900001}}


def link(item, level=20):
    name, quality, _lines = ITEMS[item]
    return "|cnIQ%d:|Hitem:%d::::::::%d:1489:::::::::|h[%s]|h|r" % (quality, item, level, name)


def stack(item, count=1):
    return {"itemID": item, "itemCount": count, "quality": ITEMS[item][1], "isBound": item == 6948,
            "itemLink": link(item)}


def carried():
    """What is in the backpack and in the one bag that everybody has."""
    return [[stack(6948), stack(2589, 14), stack(900007, 20), {}, stack(900008)] + [{}] * 11,
            [stack(2996, 6), {}, stack(900009), stack(900003)] + [{}] * 4]


def banked():
    return [stack(2589, 20), {}, stack(2996, 3)]


def auctions(**more):
    """Three weeks of prices, and those of `more`: {its key: copper}. Days are counted from the start of 2020."""
    day = (NOW - 1577836800) // 86400
    prices = {str(item): {"m": price, "h": {str(day - n): price + n * 3 for n in range(0, 21, 2)},
                          "l": {str(day - n): price - n for n in range(0, 21, 2)},
                          "a": {str(day - n): 40 + n for n in range(0, 21, 2)}}
              for item, price in {2589: 45, 2996: 150, 2568: 900, 2320: 30, 900003: 14000, 900005: 40, 900007: 60, **more}.items()}
    blob = "".join("\\%03d" % byte for byte in packed(prices))
    return ('\nAUCTIONATOR_PRICE_DATABASE = {\n["__dbversion"] = 8,\n["PvE Alliance"] = {\n"%s",\n},\n}\n'
            "AUCTIONATOR_SAVEDVARS = {\n[\"TimeOfLastBrowseScan\"] = %d,\n}\n" % (blob, NOW))


def status(n):
    """What the companion addon has kept of a whole character since version 1.19.0. It says the same as the other files, so
    nothing of the spells they know, which it does note."""
    name, _cls, race, level, zone, sub, *_ = PEOPLE[n]

    def packed(slots):
        return ",".join("%d:%d%s" % (s["itemID"], s["itemCount"], ":1" if s["isBound"] else "") if s else "" for s in slots)
    backpack, bag = carried()
    return {"at": NOW, "race": RACE_IDS[race], "sex": 2, "side": 1, "guid": "Player-1-%08X" % (n + 1), "bind": sub or zone,
            "xp": level * 100, "xpMax": level * 1700, "rest": level * 400, "resting": True, "money": level * 2511, "zone": zone,
            "subzone": sub or None, "ilvl": 12.5, "ilvlAll": 13.0, "gear": {slot: link(item) for slot, item in WORN[name].items()},
            "bags": {0: {"slots": packed(backpack)}, 1: {"item": 900005, "slots": packed(bag)}},
            "bank": {1: {"slots": packed(banked())}}, "bankAt": NOW, "mailAt": NOW,
            "mail": [{"from": "Bram Stoker", "subject": "For the road", "items": "900007:20", "left": 29.5, "at": NOW}],
            "reps": {72: 7300, 47: 3112, 54: 3150}}


def _companion():
    """The companion addon's own record of each character."""
    recipes = {2385: ("Brown Linen Vest", 2568, [(2996, 1), (2320, 1)], 2), 2387: ("Linen Cloak", 2570, [(2996, 1)], 0),
               2963: ("Bolt of Linen Cloth", 2996, [(2589, 2)], 3)}
    chars = {}
    for n, (name, cls, _race, level, _zone, _sub, map_id, x, y) in enumerate(PEOPLE):
        spot = {"map": map_id, "x": x, "y": y, "at": NOW}
        row = dict(map=map_id, zone=_zone, level=level, kills=4, deaths=0, s=dict(fight=90, way=120, still=90, away=60),
                   xp=dict(quest=240, kill=180, rest=60), money=dict(quest=120, loot=30, purchase=-25))
        ledger = dict(session=dict(start=NOW-360, at=NOW, rows={"sample": row}), rows={"sample": row},
                      quests=[dict(id=7, at=NOW, level=level, seconds=180, kills=4, xp=240)])
        chars[name] = {
            "ledger": ledger,
            "class": cls.upper(), "level": level, "seen": NOW, "played": level * 9000, "playedAt": NOW,
            "playedLevel": 4516, "levels": {level: {"at": NOW - 9000, "played": level * 8800, "took": 9496}},
            "pos": spot, "posOutside": spot, "professionsAt": NOW, "questsAt": NOW, "completedAt": NOW, "taxiAt": NOW,
            "professions": {"Tailoring": {"line": 197, "rank": 60 + level, "max": 150},
                            "Alchemy": {"line": 171, "rank": 40 + level, "max": 150},
                            "Cooking": {"line": 185, "rank": 50, "max": 75}},
            "recipes": {"Tailoring": {"at": 60 + level, "seen": NOW, "list": {
                spell: {"name": what, "item": item, "made": 1, "category": 10, "colour": colour,
                        "reagents": [list(r) for r in needs]} for spell, (what, item, needs, colour) in recipes.items()}}},
            "skills": {136: {"rank": level * 4, "max": level * 5}, 95: {"rank": level * 5, "max": level * 5}},
            "taxi": {"Stormwind, Elwynn": 2, "Darkshire, Duskwood": 12, "Sentinel Hill, Westfall": 4},
            "completed": [5, 7, 15, 21, 33, 40, 54, 62, 76, 109], "quests": {56: 0, 57: 0, 163: 1, 166: 0},
            "talents": [0, level - 9, 0] if cls == "Shaman" else [0, 0, level - 9],
            "raidLockouts": {}, "legacyPoints": 2, "legacyLeft": 0, "legacyNodes": {}, "legacySpent": {}, "status": status(n)}
    vendor = {2320: {"name": "Coarse Thread", "price": 10, "stack": 1, "seen": NOW, "vendor": "Tharynn",
                     "zone": "Elwynn Forest"}}
    trainers = {"Tailoring": {"Simple Kilt": {"seen": NOW, "item": 10047, "skill": 50, "cost": 200}}}
    return {"v": 2, "addon": "1.21.0", "game": "1.60", "categories": {10: {"name": "Chest", "order": 10}}, "chars": chars, "vendor": vendor, "trainers": trainers,
            "items": {item: "%d:%s" % (quality, name) for item, (name, quality, _lines) in ITEMS.items()},
            "factions": {469: {"name": "Alliance"}, **{faction: {"name": name, "under": 469} for faction, name in (
                (72, "Stormwind"), (47, "Ironforge"), (54, "Gnomeregan Exiles"))}}}


def _altsforever():
    """Its record of the same people, and everyone's gold together, once a day for forty days. The day before yesterday they
    had a gold less."""
    def packed(slots, bag=0):
        return {0: bag, **{n: s["itemID"] * 1000 + s["itemCount"] if s else 0 for n, s in enumerate(slots, 1)}}
    backpack, bag = carried()
    chars = {name + " - PvE": {
        "name": name, "class": cls.upper(), "level": level, "faction": "Alliance", "realm": "PvE", "money": level * 2511,
        "updated": NOW - 100, "seen": NOW - 100, "xp": level * 100, "xpMax": level * 1700, "rested": level * 400, "resting": True,
        "zone": zone, "hearth": sub or zone, "played": level * 9000, "ilvl": 12.5, "bankAt": NOW - 100, "mailAt": NOW - 100,
        "layout": {0: packed(backpack), 1: packed(bag, 900005), 6: packed(banked())}, "mail": {900007: 20},
        "links": {n: {at: s["itemLink"] for at, s in enumerate(slots, 1) if s} for n, slots in ((0, backpack), (1, bag), (6, banked()))},
        "gear": {slot: link(item) for slot, item in WORN[name].items()}, "reps": {72: 7300, 47: 3112, 54: 3150}}
        for name, cls, _race, level, zone, sub, *_ in PEOPLE}
    today, now = (dt.date.fromtimestamp(NOW) - dt.date(1970, 1, 1)).days, sum(c["money"] for c in chars.values())
    return {"chars": chars, "goldGroup": "normal|Alliance",
            "goldDays": {today - n: now if n < 2 else now - 10000 for n in range(40)}}


def syndicator():
    out = {}
    for name, cls, race, level, *_ in PEOPLE:
        bags = [*carried(), [], [], []]
        worn = [{}] + [stack(WORN[name][i]) if i in WORN[name] else {} for i in range(1, 20)]
        out[name + "-PvE"] = {
            "details": {"class": CLASS_IDS[cls], "className": cls.upper(), "race": race, "faction": "Alliance",
                        "character": name, "realm": "PvE", "realmNormalized": "PvE", "sex": 2},
            "bags": bags, "money": level * 2511, "equipped": worn, "currencies": {}, "auctions": [], "void": [],
            "bank": [], "bankTabs": [{"name": "Tab 1", "depositFlags": 0, "slots": banked()}],
            "mail": [dict(stack(900007, 20), expirationTime=NOW + 90000)],
            "containerInfo": {"bags": [stack(900005), {}, {}, {}]}}
    return {"Characters": out}


def _saved(sv):
    def put(name, **tables):
        (sv / (name + ".lua")).write_text(
            "".join("\n%s = %s\n" % (key, lua(value)) for key, value in tables.items()), encoding="utf-8")

    numbers = range(1, len(PEOPLE) + 1)
    put("DataStore", DataStore_CharacterIDs={"Set": {"Default.." + p[0]: n for n, p in zip(numbers, PEOPLE)}},
        DataStore_CharacterGUIDs=["Player-1-%08X" % n for n in numbers])
    put("DataStore_Characters", DataStore_Characters_Info=[
        {"name": name, "BaseInfo": level | CLASS_IDS[cls] << 7 | RACE_IDS[race] << 11 | 1 << 18 | 1 << 21,
         "zone": zone, "subZone": sub, "bindLocation": sub or zone, "money": level * 2511, "XP": level * 100,
         "maxXP": level * 1700, "restXP": level * 400, "played": level * 9000, "playedThisLevel": 691,
         "lastUpdate": NOW, "lastLogoutTimestamp": NOW} for name, cls, race, level, zone, sub, *_ in PEOPLE])
    put("DataStore_Inventory", DataStore_Inventory_Characters=[
        {"Inventory": {slot: link(item) for slot, item in WORN[p[0]].items()}, "averageItemLvl": 12.5,
         "overallAIL": 13.0, "lastUpdate": NOW, "EquipmentInfo": 0} for p in PEOPLE])
    put("DataStore_Quests", DataStore_Quests_Characters=[
        {"lastUpdate": NOW, "Quests": [5870850, 2562], "QuestHeaders": ["Duskwood"], "Rewards": {}, "Emissaries": {}}
        for _ in PEOPLE])
    put("DataStore_Reputations", DataStore_Reputations_Characters=[
        {"lastUpdate": NOW, "Factions": {72: 1868880, 47: 796752, 54: 806480}} for _ in PEOPLE])
    put("DataStore_Mails", DataStore_Mails_Characters=[{"lastUpdate": NOW, "Mails": []} for _ in PEOPLE])
    (sv / "Auctionator.lua").write_text(auctions(), encoding="latin-1")
    put("Syndicator", SYNDICATOR_DATA=syndicator())
    put("ForeverAltStatus", ForeverAltStatusDB=_companion())
    put("AltsForever", AltsForeverDB=_altsforever())
    put("Questie", QuestieConfig={"char": {"Ada Lovelace - PvE": {"complete": {5: True, 7: True}, "journey": [
        {"Event": "Quest", "SubType": kind, "Quest": quest, "Timestamp": NOW - 5000 + at}
        for at, (kind, quest) in enumerate((("Accept", 7), ("Complete", 7), ("Accept", 56)))]}}})


def _journal(addon):
    for sub in ("Data", "Core", "Media"):
        (addon / sub).mkdir(parents=True)
    (addon / "ForeverDungeonJournal.toc").write_text("## Title: Journal\n")
    slots = {900001: "Main Hand, Mace", 900002: "Head, Cloth", 900003: "Chest, Mail", 900010: "Finger"}

    def loot(*items):
        return [[item, ITEMS[item][0], slots[item], ITEMS[item][1]] for item in items]

    pantry = {
        "level": "20-38", "location": "Beneath the mill, Westfall", "description": "Nobody has been down for a while.",
        "bosses": [{"name": "Cook Grimble", "npcID": 910001, "description": "Throws pans.", "loot": loot(900001, 900002)},
                   {"name": "Old Squint", "npcID": 910002, "rare": True, "loot": loot(900003, 900010)}],
        "quests": [{"id": 166, "name": "A Full Larder", "level": 22, "requires": 14, "faction": "Alliance",
                    "pickup": "The miller, Westfall", "turnin": "The miller, Westfall", "objective": "Find the cheese.",
                    "rewards": "Choose: Damp Pantry Hood or Rat-Gnawed Mail\n3,570 XP", "rewardChoice": True,
                    "rewardItems": [[900002, ITEMS[900002][0], 2], [900003, ITEMS[900003][0], 2]]}]}
    (addon / "Data" / "Dungeons.lua").write_text(
        "local ADDON_NAME, FDJ = ...\nFDJ.DB = %s\nFDJ.ORDER = %s\n" % (lua({CAVE: pantry}), lua([CAVE])))
    floors = []
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        Image = None
    if Image:
        picture = Image.new("RGB", (300, 200), (40, 30, 20))
        ImageDraw.Draw(picture).rectangle((10, 90, 290, 110), fill=(220, 200, 160))
        picture.save(addon / "Media" / "pantry.tga")
        floors = [{"texture": "Interface\\AddOns\\ForeverDungeonJournal\\Media\\pantry"}]
    maps = {CAVE: {"floors": floors, "entrance": {"floor": 1, "x": .1, "y": .5, "angle": 0}, "bosses": [
        {"name": "Cook Grimble", "x": .5, "y": .5}, {"name": "Old Squint", "x": .9, "y": .5}]}}
    (addon / "Core" / "Journal.lua").write_text("FDJ.DUNGEON_MAPS = %s\n" % lua(maps))


def write(home):
    """Fill the program's own folder, and make the game's beside it. -> SavedVariables"""
    game = home.parent / "World of Warcraft" / "_forever_"
    home.mkdir()
    sv = game / "WTF" / "Account" / "SAMPLE" / "SavedVariables"
    sv.mkdir(parents=True)
    _saved(sv)
    _journal(game / "Interface" / "AddOns" / "ForeverDungeonJournal")
    (home / "wowhead-cache.json").write_text(json.dumps({
        str(item): {"name": name, "quality": quality, "icon": "inv_misc_bag_07", "lines": [name] + lines.split("|"),
                    "read": NOW} for item, (name, quality, lines) in ITEMS.items()}), encoding="utf-8")
    return sv


@contextmanager
def an_hour_later():
    """The clock of whoever looks at these files, whatever day it is. By the real one everybody is fully rested after a week
    and every letter is lost after a month, and then tests fail that nobody touched."""
    clock = time.time
    ahead = NOW + 3600 - clock()
    with patch.object(time, "time", lambda: clock() + ahead):           # date.today() goes by it too, datetime.now() doesn't
        yield


@contextmanager
def sample(change=None):
    """These files in a folder that goes away again, after `change(SavedVariables)`. -> SavedVariables

    Whatever the program saves meanwhile goes there too, never to your own settings. Everybody logged out an hour ago."""
    settings = dict(setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False,
                    work_offline=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        home = Path(folder) / "tools"
        sv = write(home)
        if change:
            change(sv)
        for path in sv.iterdir():
            os.utime(path, (NOW, NOW))          # the game writes them at each logout
        with an_hour_later(), \
                patch.multiple(ownfiles, HERE=str(home), ROLES_FILE=str(home / "roles.json"),
                               SETTINGS_FILE=str(home / "settings.json"), load_settings=lambda: settings), \
                patch.multiple(gamefolder, SV_FILE=str(home / "sv-path.txt"), SETTINGS_FILE=str(home / "settings.json")), \
                patch.multiple(wowhead, HERE=str(home), CACHE_FILE=str(home / "wowhead-cache.json"),
                               SPELL_CACHE=str(home / "spells.json"), ICON_DIR=str(home / "icons")), \
                patch.object(questnotes, "HERE", home), patch.object(armory, "PORTRAIT_DIR", str(home / "portraits")):
            yield sv


@contextmanager
def window(test, change=None):
    """The real window on these files."""
    with sample(change) as sv, opened(test, sv) as ui:
        ui.app.root.geometry("1500x900+0+0")
        yield ui
