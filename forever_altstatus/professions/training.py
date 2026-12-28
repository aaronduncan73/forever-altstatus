"""Where to learn a profession's next rank or a weapon skill, and when.

The nearest trainer, or for the secondary skills' Expert and Artisan ranks
the book's vendors or the quest. Vanilla's rules, checked against Questie's
WoW Forever data (Dec 2026).
"""
import math

from forever_altstatus.equipment.scoring import TWO_HANDED, USABLE
from forever_altstatus.professions.trainers import RANK_STEP, TRAINER_WORDS, teaches_rank

SECONDARY = ("Cooking", "First Aid", "Fishing", "Poisons")
# Profession ranks: the current cap -> (next rank, skill needed, level needed).
# Vanilla's rules; secondary skills (Cooking, First Aid, Fishing) take a book
# for Expert and a quest for Artisan instead of a trainer.
NEXT_RANK = {75: ("Journeyman", 50, 10), 150: ("Expert", 125, 20),
             225: ("Artisan", 200, 35)}
# (skill, level) where a profession asks for something else. A trainer teaches gathering earlier
# (icy-veins.com/wow-forever/professions-overview), two of the Expert books ask for no level, and
# the Artisan quests ask for skill 225 (both from Questie's WoW Forever data).
GATHERING = {"Journeyman": (50, 1), "Expert": (125, 10), "Artisan": (200, 25)}
OWN_RULES = {"Herbalism": GATHERING, "Mining": GATHERING, "Skinning": GATHERING,
             "Cooking": {"Expert": (125, 1), "Artisan": (225, 35)},
             "First Aid": {"Journeyman": (50, 1), "Expert": (125, 1), "Artisan": (225, 35)},
             "Fishing": {"Journeyman": (50, 1), "Artisan": (225, 35)}}


def rank_step(profession, maximum):
    """-> (next rank, skill needed, level needed) after this cap, or None after the last one."""
    return rank_steps(profession).get(maximum)


def rank_steps(profession):
    """NEXT_RANK with this profession's own rules in it."""
    own = OWN_RULES.get(profession, {})
    return {maximum: (name, *own.get(name, (skill, level))) for maximum, (name, skill, level) in NEXT_RANK.items()}


def _how(profession, name):
    if profession in SECONDARY and name in ("Expert", "Artisan"):
        return "buy the book" if name == "Expert" else "do the quest"
    return "visit a trainer"


def rank_after(profession, maximum, level):
    """What comes after this rank, from which skill and how, in a sentence. "" after the last one."""
    step = rank_step(profession, maximum)
    if not step:
        return ""
    name, skill, need_level = step
    return "%s can be learned from %d on (%s)%s. Without it, skill stops at %d." % (
        name, skill, _how(profession, name), "" if level >= need_level else ", at level %d" % need_level, maximum)


def next_rank(profession, rank, maximum, level):
    """-> None, or (state, text) where state is "ready" (can train now),
    "level" (skill is there, character is too low) or "soon" (within 10)."""
    step = rank_step(profession, maximum)
    if not step:
        return None
    name, skill, need_level = step
    how = _how(profession, name)
    if rank >= skill and level >= need_level:
        return "ready", "%s %d/%d: can learn %s now (%s)" % (
            profession, rank, maximum, name, how)
    if rank >= skill:
        return "level", "%s %d/%d: %s needs level %d" % (
            profession, rank, maximum, name, need_level)
    if rank >= skill - 10:
        return "soon", "%s %d/%d: %s at %d" % (profession, rank, maximum, name, skill)
    return None


RANK_BOOKS = {("Cooking", "Expert"): 16072, ("First Aid", "Expert"): 16084,
              ("Fishing", "Expert"): 16083}
# The last quest of each line gives the rank. The one before it only says who has it.
RANK_QUESTS = {("Cooking", "Artisan"): {"A": (6612, 6610), "H": (6611, 6610)},
               ("First Aid", "Artisan"): {"A": (6625, 6624), "H": (6623, 6622)},
               ("Fishing", "Artisan"): {"A": (6607,), "H": (6607,)}}


def next_in_line(line, log=(), done=()):
    """The quest of a line to do now: the furthest one in the log, or else the first that isn't done."""
    started = [quest for quest in line if quest in log]
    return started[-1] if started else next((quest for quest in line if quest not in done), line[-1])


CAPITALS = {"A": (1519, 1537, 1657), "H": (1637, 1638, 1497)}
EASTERN_KINGDOMS = {1, 3, 4, 8, 10, 11, 12, 28, 33, 36, 38, 40, 41, 44, 45, 46, 47,
                    51, 85, 130, 139, 267, 1497, 1519, 1537}
KALIMDOR = {14, 15, 16, 17, 141, 148, 215, 331, 357, 361, 400, 405, 406, 440, 490,
            493, 618, 1377, 1637, 1638, 1657}


def continent(zone):
    if zone in EASTERN_KINGDOMS:
        return "EK"
    if zone in KALIMDOR:
        return "K"
    return None


def skill_trainers(db):
    """[(npcID, row)] of every NPC that trains something, read once."""
    if getattr(db, "_trainer_rows", None) is None:
        rows = []
        for key in db.npc_meta:
            if key.startswith("Npc-") and key.endswith("-S"):
                row = db._small(key)
                flags = row.get(15)
                if isinstance(flags, int) and flags & 16 and isinstance(row.get(14), str):
                    rows.append((int(key[4:-2]), row))
        db._trainer_rows = rows
    return db._trainer_rows


def nearest_places(db, npc_ids, where, faction, most=2):
    """The NPCs among npc_ids that `faction` ("A" or "H") can deal with, as
    [{"id", "name", "title", "zone", "x", "y", "near"}], nearest first:
    in the same zone (by distance when `where` has a spot), then capital
    cities and other zones on the same continent, then the rest. `where` is
    (zoneID, x, y) with x and y possibly None, or None."""
    here = where[0] if where else None
    found = []
    for npc_id in npc_ids:
        row = db.npc(npc_id)
        friendly = row.get(13)
        if friendly and faction and faction not in friendly:
            continue
        for zone, x, y in db.npc_places(npc_id, most=3):
            if here and zone == here:
                if where[1] is not None and x is not None:
                    rank, near = (0, math.hypot(where[1] - x, where[2] - y)), "here"
                else:
                    rank, near = (0, 0), "here"
            elif here and continent(zone) and continent(zone) == continent(here):
                rank = (1 if zone in CAPITALS.get(faction, ()) else 2, 0)
                near = "same continent"
            else:
                rank = (3 if zone in CAPITALS.get(faction, ()) else 4, 0)
                near = "far"
            found.append((rank, {"id": npc_id, "name": row.get(1) or "NPC %d" % npc_id,
                                 "title": row.get(14) or "", "zone": zone, "x": x,
                                 "y": y, "near": near}))
    found.sort(key=lambda t: t[0])
    out, seen = [], set()
    for _rank, place in found:
        if place["id"] not in seen:
            seen.add(place["id"])
            out.append(place)
    return out[:most]


def rank_help(db, profession, rank_name, faction, where):
    """How to learn `rank_name` of `profession`: {"kind": "trainer" | "book", "places": [...] (nearest_places),
    "item": itemID (book)} or None when nothing is known. A rank that a quest earns is in RANK_QUESTS."""
    key = (profession, rank_name)
    if key in RANK_BOOKS:
        item = RANK_BOOKS[key]
        vendors = db.item_sources(item)["vendors"]
        return {"kind": "book", "item": item,
                "places": nearest_places(db, vendors, where, faction, most=3)}
    words = TRAINER_WORDS.get(profession)
    if not words:
        return None
    rank_name = rank_name if rank_name in RANK_STEP else "Journeyman"
    ids = []
    for npc_id, row in skill_trainers(db):
        title = row[14]
        if not any(w in title for w in words):
            continue
        if teaches_rank(title, row.get(1), rank_name):
            ids.append(npc_id)
    return {"kind": "trainer", "places": nearest_places(db, ids, where, faction)}

# Weapon masters and the weapon skills each teaches (skill line IDs, as in
# facts.SKILL_NAMES). Questie knows who and where they are, not what they
# teach; this is from Warcraft Tavern's WoW Forever weapon trainer guide
# (warcrafttavern.com/forever/guides/weapon-trainers/), the same as Classic.
WEAPON_MASTERS = {
    11867: {43, 55, 229, 136, 226, 173},          # Woo Ping, Stormwind
    13084: {226, 173, 176},                       # Bixi Wobblebonk, Ironforge
    11865: {473, 46, 44, 172, 54, 160},           # Buliwyf Stonehand, Ironforge
    11866: {45, 173, 473, 136, 176},              # Ilyenia Moonfire, Darnassus
    11868: {45, 173, 473, 44, 136, 176, 172},     # Sayoc, Orgrimmar
    2704: {45, 44, 136, 176, 172},                # Hanashi, Orgrimmar
    11869: {46, 54, 136, 160},                    # Ansekhwa, Thunder Bluff
    11870: {226, 173, 43, 55, 229},               # Archibald, Undercity
}
WEAPON_SKILL_LEVEL = {229: 20}                    # Polearms from level 20
WEAPON_SKILL_COST = {229: 10000}                  # copper; the rest 10 silver
# gearplan weapon type -> (one-handed skill, two-handed skill)
WEAPON_TYPE_SKILLS = {"Sword": (43, 55), "Axe": (44, 172), "Mace": (54, 160),
                      "Dagger": (173, None), "Fist Weapon": (473, None),
                      "Staff": (None, 136), "Polearm": (None, 229), "Bow": (45, None),
                      "Gun": (46, None), "Crossbow": (226, None), "Thrown": (176, None),
                      "Wand": (228, None)}


def class_weapon_skills(cls):
    """The weapon skill lines a class can train (vanilla rules, as USABLE
    and TWO_HANDED); Wands come with the class, not from a trainer."""
    out = set()
    usable, two = USABLE.get(cls, {}), TWO_HANDED.get(cls, set())
    for kind, (one, both) in WEAPON_TYPE_SKILLS.items():
        if kind not in usable:
            continue
        if one and kind not in ("Staff", "Polearm"):
            out.add(one)
        if both and kind in two:
            out.add(both)
    return out


def weapon_trainers(db, skill, faction, where, most=2):
    """The nearest weapon masters `faction` can use who teach `skill`
    (nearest_places rows)."""
    ids = [npc for npc, taught in WEAPON_MASTERS.items() if skill in taught]
    return nearest_places(db, ids, where, faction, most) if ids else []
