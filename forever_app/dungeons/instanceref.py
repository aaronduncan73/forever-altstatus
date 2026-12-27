"""Forever raid catalogue and editorial reference cards (reviewed 2026-12-11)."""
from forever_app.dungeons import defaultstrategies
from forever_app.saved import addonsource

REVIEWED = "2026-12-11"
BLIZZARD = "https://news.blizzard.com/en-gb/article/24303009/world-of-warcraft-forever-raid-overviewlocations-raid-sizes-and-attunement"
ONYXIA = "https://www.wowhead.com/forever/guide/raids/onyxias-lair-overview"
BARROW = "https://wowbuildsforever.com/raids/barrow-deeps"
HYJAL = "https://www.instancegps.app/r/hyjal_summit"
THANES = "https://wowbocho.com/forever/dungeon/hall-of-thanes/"
RAIDS = {
    "BARROW": ("Barrow Deeps", 10, "Mount Hyjal, Winterspring or Blackmaw Hold"),
    "HYJAL": ("Hyjal Summit", 20, "Near Nordrassil, Mount Hyjal"),
    "ONYXIA": ("Onyxia's Lair", 40, "Dustwallow Marsh"),
}
GUIDES = {
    ("Hall of Thanes", "Magmatus"): ("Community tactic", THANES,
        "Interrupt the summoner accompanying the pull. Keep the party clear of the boss's close-range fire."),
    ("Onyxia's Lair", "Onyxia"): ("Encounter guide", ONYXIA,
        "Ground: tank facing away from the raid. Air: spread and move out of Deep Breath. Landing: prepare for fear and floor eruptions."),
}


def default_strategy(instance):
    """A fresh read-only Default set: written strategies first, else the editorial cards."""
    written = defaultstrategies.strategy(instance)
    if written:
        return written
    cards = [(boss, card) for (name, boss), card in GUIDES.items() if name == instance]
    if not cards:
        return None
    label, url, _ = cards[0][1]
    return {"source": {"label": label, "url": url},
            "bosses": {boss: text for boss, (_, link, text) in cards if link == url}}


ITINERARIES = {
    "Hall of Thanes": [
        ("Full clear", "Clear the tomb approach, then Faldrim Anvilmar and Magmatus. Continue into the deeper halls for Plunder and Durgen Dirgehammer.", THANES)],
    "Hyjal Summit": [
        ("Wing choice", "Begin with Bandalar. Choose a wing with the raid leader, then regroup for the remaining branches before the final encounters.", BLIZZARD),
        ("Targeted run", "Agree on a target before the opening guardian. Consult the targeted itineraries for the branch and return path.", HYJAL)],
    "Barrow Deeps": [
        ("Opening section", "Plan for Chillhowl, Khalith, Amethrax, Ravus and Darlissa, and Elder Tangleclaw. Check the Brooch of the Wardens before planning the gated section.", BARROW)],
    "Onyxia's Lair": [
        ("Raid preparation", "Meet in Dustwallow Marsh. Each raider must carry the Drakefire Amulet. Confirm fire preparation before entering the lair.", BLIZZARD)],
}


def raid_entries(j, atlas=()):
    rows = j.literal("Systems/Raids.lua", r"^local RAIDS = \{") if j else {}
    records = {r["key"]: r for r in addonsource._list(rows) if isinstance(r, dict) and "key" in r}
    out = []
    for key, (name, size, location) in RAIDS.items():
        record = records.get(key, {})
        names = addonsource._list(record.get("bosses")) or (["Onyxia"] if key == "ONYXIA" else [])
        bosses = [dict(name=b, hidden=False, rare=False, trash=False, loot=[], description="")
                  for b in names]
        aliases = {"BARROW": ("Barrow Deeps",), "HYJAL": ("Mount Hyjal", "Hyjal Summit"),
                   "ONYXIA": ("Onyxias Lair", "Onyxia", "Onyxia's Lair")}
        match = next((r for r in atlas if r.get("forever") and r.get("raid")
                      and r["name"] in aliases[key] and r.get("bosses")), None)
        if match:
            by_name = {b["name"].casefold(): b for b in bosses}
            for record in match["bosses"]:
                boss = by_name.get(record["name"].casefold())
                if boss is None:
                    boss = dict(name=record["name"], hidden=False, rare=False, trash=False, description="")
                    bosses.append(boss)
                boss["loot"] = [dict(id=i, name="", slot="") for i in record["items"]]
        data = dict(name=name, bosses=bosses, quests=[], location=location, description="")
        out.append(dict(name=name, key="forever:raid:" + key, levels=(60,60,60), raid=key,
                        size=size, forever=False, fdj=data, al=None))
    return out


def amulet_status(bags, gear, completed):
    if any(slot.get("item_id") == 16309 for slot in (gear or {}).get("slots", {}).values()):
        return "equipped"
    for field, label in (("bag_slots", "seen in bags"), ("bank_slots", "seen in bank; take it with you")):
        if any(slot and slot.get("id") == 16309 for bag in (bags or {}).get(field) or () for slot in bag):
            return label
    if completed and ({6502, 6602} & set(completed)):
        return "attunement quest completed; carried amulet unconfirmed"
    return "unconfirmed"
