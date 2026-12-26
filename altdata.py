#!/usr/bin/env python3
"""The data side of the Forever Alt Status window: every collect_* reader.

Each one reads one addon's saved file (with luasv) and hands back plain
dicts and lists, with no tkinter anywhere, so they can be tested without a
display (see tests/) and reused from the console.

Sources:
    DataStore.lua              which array index belongs to which character
    DataStore_Characters.lua   levels, XP, rest, gold, played   (via altstatus)
    DataStore_Inventory.lua    equipped items, average item level
    DataStore_Quests.lua       quest logs (with Questie's journey)
    DataStore_Mails.lua        what's in each mailbox and when it runs out
    ForeverAltStatus.lua       weapon skills, professions, recipes with
                               reagents, vendor prices (the companion addon
                               in this repository's addon folder)
    AltsForever.lua            current professions, ranks, caps and recipes
    Skillet.lua                profession ranks, only for a character
                               AltsForever has never seen
    Syndicator.lua             bag/bank/mail contents and item names
    VendorPrices.lua           what vendors charge (ForeverAltStatus's predecessor)
    Skillet's LibPeriodicTable which reagents vendors sell (read from the
                               addon folder, Interface/AddOns/Skillet)
    Auctionator.lua            prices                           (Auctionator CBOR)
"""
import datetime as dt
import os
import re
import sys
import time
from collections import Counter, defaultdict

import charread
import errlog
import flightlog
import inventory                                # noqa: E402
import luasv
from forever_altstatus.saved.reader import FolderReader, ForgivingReader, array_values as _as_list, values as _vals
from forever_altstatus.market import prices, scan
from forever_altstatus.market.profit import above_vendor as above_vendor, crafting_profit as crafting_profit
# Public collector API retained for report callers.
from forever_altstatus.market.prices import (
    below_vendor as below_vendor, cheaper_than_vendor as cheaper_than_vendor,
    price_basis as price_basis, price_change as price_change, turnover as turnover,
    usual_price as usual_price, vendor_sell_prices as vendor_sell_prices,
)
from forever_altstatus.facts import ENCHANTS, FACTION_GROUPS, FACTIONS, VENDOR_REAGENTS
from forever_altstatus.professions import addons as addon_recipes, recipes as recipe_rules, training
from forever_altstatus.quests import headway
from forever_altstatus.wording import coin as coin
import theme
from forever_altstatus.saved import companion as companion_data, datastore, mail as mail_rules
from forever_altstatus.wording import plural
from questiedb import addon_file

import wowhead

EQUIPPED = re.compile(r"\|cnIQ(\d)[^|]*\|Hitem:(\d+):(\d*):[^|]*\|h\[([^\]]+)\]")
BUCKETS = ("bags", "bank", "mail")
SECONDARY = training.SECONDARY


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
def short(name):
    """'Name Surname-Realm' -> 'Name' (the full name when another character
    shares the first name: charread.label)."""
    return charread.label(name)


def _load(sv_dir, filename):
    """Collectors accept a shared folder reader or a one-off folder path."""
    reader = sv_dir if isinstance(sv_dir, FolderReader) else FolderReader(sv_dir, luasv.load)
    return reader.table(filename)


def collect_equipment(sv_dir, *, label=short):
    """-> {character: {"slots": {id: item}, "ail": float, "guild": str|None}}.

    DataStore stores one record per character in a plain array, so the index
    has to be mapped back through DataStore_CharacterIDs: the keys there look
    like "Default..Name Surname".
    """
    index = _load(sv_dir, "DataStore.lua")
    names = _datastore_names(sv_dir, str)

    guild_list = (index.get("DataStore_GuildIDs") or {}).get("List") or []
    char_guild = index.get("DataStore_CharacterGuilds") or {}

    records = _load(sv_dir, "DataStore_Inventory.lua").get(
        "DataStore_Inventory_Characters") or {}

    out = {}
    for number, record in records.items():
        who = names.get(number)
        if not who or not isinstance(record, dict):
            continue
        slots = {}
        for slot_id, link in (record.get("Inventory") or {}).items():
            if not isinstance(link, str):
                continue
            match = EQUIPPED.search(link)
            if not match:
                continue
            enchant = int(match.group(3)) if match.group(3) else 0
            slots[slot_id] = {
                "quality": int(match.group(1)),
                "item_id": int(match.group(2)),
                "enchant": enchant,
                "enchant_name": ENCHANTS.get(enchant),
                "name": match.group(4),
                "link": link,
            }

        # luasv hands back Lua arrays as dicts keyed from 1, so index by the
        # guild number directly rather than subtracting one.
        guild_number = char_guild.get(number)
        raw_guild = None
        if guild_number:
            if isinstance(guild_list, dict):
                raw_guild = guild_list.get(guild_number)
            elif 0 < guild_number <= len(guild_list):
                raw_guild = guild_list[guild_number - 1]
        guild = raw_guild.split("..", 1)[-1] if isinstance(raw_guild, str) else None

        out[label(who)] = {
            "full": who,                  # "First Surname", for the armory
            "slots": slots,
            "ail": record.get("averageItemLvl") or 0,
            "overall_ail": record.get("overallAIL") or 0,
            "updated": record.get("lastUpdate") or 0,
            "guild": guild,
        }
    return out


def load_companion(sv_dir):
    """The Forever Alt Status addon's saved table, or {} without it."""
    data = _load(sv_dir, "ForeverAltStatus.lua").get("ForeverAltStatusDB")
    return data if isinstance(data, dict) else {}


def load_altsforever(sv_dir):
    """AltsForever's whole saved table, or {} if the addon isn't installed."""
    return _load(sv_dir, "AltsForever.lua").get("AltsForeverDB") or {}


def _datastore_names(sv_dir, label=short, suffix=""):
    """{DataStore character number: short name}."""
    ids = (_load(sv_dir, "DataStore.lua" + suffix).get("DataStore_CharacterIDs") or {}).get("Set") or {}
    return {number: label(key.split("..", 1)[-1]) for key, number in ids.items()}


def _datastore_records(sv_dir, filename, table, label=short, suffix=""):
    """[(short name, record)] from one of DataStore's per-character arrays."""
    names = _datastore_names(sv_dir, label, suffix)
    records = _load(sv_dir, filename + suffix).get(table) or {}
    if not isinstance(records, dict):
        records = dict(enumerate(_as_list(records), 1))
    return [(names[n], r) for n, r in records.items()
            if n in names and isinstance(r, dict)]


def collect_reputation(sv_dir, af=None, *, label=short):
    """-> (factions, reps, headings). factions: {id: name};
    reps: {short name: {factionID: value}}; headings: {factionID: heading name}.
    AltsForever keeps names and values; DataStore_Reputations (value * 256 +
    flags, read only for characters AltsForever has none for) is the fallback."""
    af = af if af is not None else load_altsforever(sv_dir)
    names = dict(FACTIONS)
    names.update(af.get("factions") or {})
    groups = dict(FACTION_GROUPS)
    groups.update(af.get("factionGroups") or {})
    reps = {}
    for key, c in (af.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("reps"), dict) and c["reps"]:
            reps[label(key)] = {int(f): int(v) for f, v in c["reps"].items()}
    for who, record in _datastore_records(sv_dir, "DataStore_Reputations.lua",
                                          "DataStore_Reputations_Characters", label):
        if who in reps:
            continue
        factions = record.get("Factions") or {}
        reps[who] = {int(f): int(v) >> 8 for f, v in factions.items()
                     if int(f) not in groups.values() or int(f) in groups}
    headings = {}
    for faction, heading in groups.items():
        headings[int(faction)] = names.get(heading) or ""
    # Headings themselves (Alliance, Steamwheedle Cartel) are not factions to show.
    heading_ids = {h for h in groups.values() if h}
    for who in reps:
        for h in heading_ids:
            if h not in groups:
                reps[who].pop(h, None)
    return names, reps, headings


def collect_skills(af, fas=None, *, label=short):
    """{short name: {skillID: (rank, max)}}: the companion addon's
    {rank, max} records first, then AltsForever's (rank*1000 + max)."""
    out = {}
    for who, c in companion_data.characters(fas or {}, label=label).items():
        skills = c.get("skills")
        if isinstance(skills, dict) and skills:
            out[who] = {int(k): (int(v.get("rank") or 0), int(v.get("max") or 0))
                        for k, v in skills.items() if isinstance(v, dict)}
    for key, c in (af.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("skills"), dict) and label(key) not in out:
            out[label(key)] = {int(k): (int(v) // 1000, int(v) % 1000)
                               for k, v in c["skills"].items()}
    return out


def _skillet_professions(sv_dir, suffix="", *, label=short):
    """{character: {profession: (rank, max)}} from Skillet. Skillet keeps the
    ranks of professions a character has since unlearned, so this is only a
    fallback for characters AltsForever has no record of."""
    data = _load(sv_dir, "Skillet.lua" + suffix)

    def find(node):
        if isinstance(node, dict):
            if "tradeSkills" in node:
                return node["tradeSkills"]
            for value in node.values():
                found = find(value)
                if found is not None:
                    return found
        return None

    by_char = {}
    for who, rows in (find(data) or {}).items():
        entry = {}
        for record in (rows or {}).values():
            if isinstance(record, dict) and record.get("name"):
                entry[record["name"]] = (record.get("rank") or 0, record.get("maxRank") or 0)
        by_char[label(who)] = entry
    return by_char


def _datastore_professions(sv_dir, suffix="", *, label=short):
    """{character: {profession: (rank, max)}} from Altoholic's DataStore_Crafts.
    Each profession's rank is packed as max * 65536 + rank."""
    out = {}
    for who, record in _datastore_records(sv_dir, "DataStore_Crafts.lua",
                                          "DataStore_Crafts_Characters", suffix=suffix, label=label):
        professions = record.get("Professions") or {}
        ranks = record.get("Ranks") or {}
        if not isinstance(professions, dict):
            professions = dict(enumerate(_as_list(professions), 1))
        if not isinstance(ranks, dict):
            ranks = dict(enumerate(_as_list(ranks), 1))
        entry = {}
        for i, prof in professions.items():
            packed = int(ranks.get(i) or 0)
            # 0 means DataStore never read the rank (often a secondary skill).
            if isinstance(prof, dict) and prof.get("Name") and packed:
                entry[prof["Name"]] = (packed & 0xFFFF, packed >> 16)
        if entry:
            out[who] = entry
    return out


def collect_professions(sv_dir, af=None, fas=None, *, label=short):
    """-> (ordered profession names, {character: {profession: (rank, max)}},
    names of characters that came from Skillet instead of AltsForever).

    AltsForever re-reads the professions at every login and whenever skills
    change, dropping any that were unlearned, so it is the source of truth.
    Altoholic (DataStore_Crafts) covers everyone else, then Skillet. The
    companion addon, which reads them the same way, comes before all; from
    addon 1.3.0 its empty list (with professionsAt) means none are left."""
    if af is None:
        af = load_altsforever(sv_dir)
    if fas is None:
        fas = load_companion(sv_dir)
    return recipe_rules.ranks(companion_data.characters(fas, label=label), af,
                              _datastore_professions(sv_dir, label=label),
                              _skillet_professions(sv_dir, label=label), label, SECONDARY)


def syndicator_names(sv_dir):
    """{itemID: name} from every item link Syndicator has saved."""
    path = os.path.join(sv_dir, "Syndicator.lua")
    names = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for match in datastore.ITEM_LINK.finditer(fh.read()):
                names.setdefault(int(match.group(1)), match.group(2))
    return names


def skillet_vendor_names(sv_dir):
    """{itemID: name} from Skillet's MissingVendorItems: vendor reagents Skillet
    has seen on a merchant, which nobody may ever have carried in their bags."""
    data = _load(sv_dir, "Skillet.lua")
    names = {}

    def walk(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "MissingVendorItems" and isinstance(value, dict):
                    for item_id, record in value.items():
                        name = record.get("name") if isinstance(record, dict) else record
                        if isinstance(name, str) and name:
                            try:
                                names.setdefault(int(item_id), name)
                            except (TypeError, ValueError):
                                pass
                else:
                    walk(value)
    walk(data)
    return names


def wowhead_names():
    """{itemID: name} from the Wowhead cache."""
    names = {}
    try:
        for key, entry in wowhead.load_cache().items():
            if isinstance(entry, dict) and entry.get("name"):
                names[int(key)] = entry["name"]
    except Exception:
        errlog.note()
    return names


def collect_vendor(sv_dir):
    """-> ({itemID} sold by vendors, {itemID: copper per item}).

    Which reagents vendors sell is Skillet's own rule: its LibPeriodicTable
    vendor list, plus what Skillet has seen on merchants (MissingVendorItems),
    minus its NotVendorItems. The VENDOR_REAGENTS table and anything the
    companion addon (or the older VendorPrices) has seen on a merchant count too.
    Prices come only from what a vendor actually charged in game: the
    companion addon and VendorPrices first, then the few Skillet records that
    carry one."""
    vendor = set(VENDOR_REAGENTS) | addon_recipes.vendor_items(addon_file(sv_dir))

    def find(node, key):
        if isinstance(node, dict):
            for k, value in node.items():
                if k == key and isinstance(value, dict):
                    return value
                found = find(value, key)
                if found is not None:
                    return found
        return None

    skillet = _load(sv_dir, "Skillet.lua")
    return prices.vendor_quotes(vendor, find(skillet, "MissingVendorItems") or {},
                                find(skillet, "NotVendorItems") or {}, _vendor_log(sv_dir))


def _vendor_log(sv_dir):
    logged = dict((_load(sv_dir, "VendorPrices.lua").get("VendorPricesDB") or {}).get("items") or {})
    logged.update(load_companion(sv_dir).get("vendor") or {})
    return logged


def collect_recipes(sv_dir, af=None, fas=None, professions=None, *, label=short, links=None):
    """-> {character: {profession: {...}}} for each profession the character
    knows now and has opened at least once (AltsForever only learns recipes
    from the open profession window). Each profession:
        skill, max, read_at   current skill, cap, skill when last opened
        recipes               list of {name, category, category_order,
                              colour (0-3 or None), grey, item, made,
                              reagents [(itemID, qty, have)], can_make}
    and the second value is {itemID: name} for showing reagents."""
    if af is None:
        af = load_altsforever(sv_dir)
    if fas is None:
        fas = load_companion(sv_dir)
    names = dict(VENDOR_REAGENTS)
    names.update(recipe_rules.crafted_names(af))
    names.update(skillet_vendor_names(sv_dir))
    names.update(wowhead_names())
    names.update(syndicator_names(sv_dir) if links is None else links)
    for item_id, record in (fas.get("vendor") or {}).items():
        if isinstance(record, dict) and record.get("name"):
            names.setdefault(int(item_id), record["name"])
    if professions is None:
        professions = collect_professions(sv_dir, af, fas, label=label)[1]

    stock = _datastore_stock(sv_dir, label=label)
    out = recipe_rules.learned(af, fas, companion_data.characters(fas, label=label), professions, names, stock, label)
    crafts = _load(sv_dir, "DataStore_Crafts.lua")
    records = _datastore_records(sv_dir, "DataStore_Crafts.lua", "DataStore_Crafts_Characters", label=label)
    db = _skillet_recipe_db(sv_dir)
    extra = recipe_rules.from_datastore(records, professions, out,
                                        crafts.get("DataStore_Crafts_RecipeCategories") or {}, db, stock)
    for who, entries in extra.items():
        out.setdefault(who, {}).update(entries)
    if extra:
        for info in db.values():
            if info["item"] and info["name"]:
                names.setdefault(info["item"], info["name"])
    return out, names


def _skillet_recipe_db(sv_dir):
    """Skillet's shared recipe database: {spellID: {name, item, made,
    reagents [(itemID, qty)], levels (orange, yellow, green, grey) or None}}."""
    shared = ((_load(sv_dir, "Skillet.lua").get("SkilletDB") or {}).get("global")) or {}
    names = shared.get("recipeNameDB") or {}
    levels = shared.get("SkillLineAbility") or {}
    out = {}
    for spell, text in (shared.get("recipeDB") or {}).items():
        try:
            parts = str(text).split(" ")
            made_item, _, made = parts[1].partition(":")
            numbers = [int(x) for x in parts[2].split(":")] if len(parts) > 2 and \
                parts[2] not in ("", "nil") else []
            steps = [int(x) for x in str(levels.get(spell) or "").split("/") if x.isdigit()]
            out[int(spell)] = {
                "trade": int(parts[0]),
                "name": names.get(spell) or "Recipe %s" % spell,
                "item": int(made_item) or None, "made": int(made or 1),
                "reagents": list(zip(numbers[0::2], numbers[1::2])),
                "levels": steps if len(steps) == 4 else None}
        except (ValueError, IndexError):
            continue
    return out


def _datastore_containers(sv_dir, label=short):
    """{character: {bagID: bag record}} from Altoholic's DataStore_Containers."""
    return {who: record.get("Containers") or {} for who, record in _datastore_records(
        sv_dir, "DataStore_Containers.lua", "DataStore_Containers_Characters", label)}


# DataStore's bag numbers: 0 the backpack, 1-4 the bags, 6-11 Forever's bank
# tabs (6 being the bank itself).
DS_BAGS, DS_BANK = (0, 1, 2, 3, 4), (6, 7, 8, 9, 10, 11)


def _datastore_bags(sv_dir, label=short):
    """collect_bags' shape from DataStore_Containers."""
    out = {}
    for who, containers in _datastore_containers(sv_dir, label).items():
        bags, bag_slots = [], []
        for n in DS_BAGS:
            summary, slots = datastore.bag_contents(containers.get(n) or {}, "backpack" if n == 0 else "bag")
            if n == 0:
                summary["name"] = "Backpack"
            bags.append(summary)
            bag_slots.append(slots)
        bank, bank_slots = [], []
        for tab_id, n in enumerate(DS_BANK, 1):
            summary, slots = datastore.bag_contents(containers.get(n) or {}, "bank" if tab_id == 1 else "bag")
            if not slots:
                continue
            summary.update(tab_id=tab_id, source="Altoholic",
                           kind="bank" if tab_id == 1 else "bag")
            summary["name"] = summary["name"] or ("Bank" if tab_id == 1 else "Tab %d" % tab_id)
            bank.append(summary)
            bank_slots.append(slots)
        out[who] = {"bags": bags, "bank": bank or None, "bag_slots": bag_slots,
                    "bank_slots": bank_slots or None}
    return out


def _datastore_stock(sv_dir, *, label=short):
    """{character: {itemID: count in bags and bank}} from DataStore_Containers."""
    out = {}
    for who, containers in _datastore_containers(sv_dir, label=label).items():
        counts = defaultdict(int)
        for n in DS_BAGS + DS_BANK:
            for packed in ((containers.get(n) or {}).get("items") or {}).values():
                if packed:
                    counts[int(packed) >> 16] += int(packed) & 0xFFFF or 1
        out[who] = dict(counts)
    return out


def collect_market(sv_dir, realm=None, *, warnings=None):
    """Select the largest realm by default. A missing file has no current quotes."""
    messages = [] if warnings is None else warnings
    market = scan.newest(sv_dir, realm, messages, errlog.note)
    if warnings is None:
        for message in messages:
            print(message, file=sys.stderr)
    return market


def vendor_places(sv_dir):
    """{itemID: (vendor name, zone)} for items the Forever Alt Status addon
    (or the older VendorPrices) saw on a vendor."""
    out = {}
    for item_id, record in _vendor_log(sv_dir).items():
        if isinstance(record, dict) and record.get("vendor"):
            try:
                out[int(item_id)] = (record.get("vendor"), record.get("zone") or "")
            except (TypeError, ValueError):
                pass
    return out


def recipe_catalog(sv_dir, catalogues=None):
    """Every recipe AtlasLoot or SkillUp Forever knows for the classic game
    (Forever's own additions included): {spellID: {item, profession, skill
    (to learn it), levels (orange, yellow, green, grey) or None, made,
    reagents [(itemID, qty)], recipe_item, recipe_name, source, fee}}.
    source is "trainer" (fee is the trainer's base fee in copper, or None)
    unless a recipe item teaches it, then how that item is found (from
    Skillet's LibPeriodicTable) where known, else "a recipe item"; "unknown"
    for Forever's own recipes neither addon says how to learn.
    SkillUp Forever's learn levels and skill-up colours are this Forever
    build's, so they win over AtlasLoot's (Classic's). {} with neither."""
    shared = {} if catalogues is None else catalogues
    root = os.path.normcase(os.path.abspath(addon_file(sv_dir)))
    if root not in shared:
        shared[root] = addon_recipes.static_catalogue(addon_file(sv_dir))
    sv = _load(sv_dir, "SkillUpForever.lua").get("SkillUpForeverDB")
    observed = sv.get("trainer") if isinstance(sv, dict) else None
    return shared[root].for_account(observed or {}, load_companion(sv_dir).get("trainers") or {})


def collect_prices(sv_dir):
    """{itemID: lowest buyout} from Auctionator's last scan, or {} if none."""
    return prices.asks(collect_market(sv_dir))


def _containers(sv_dir):
    data = _load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    return {key: (c, inventory.containers(c)) for key, c in (data.get("Characters") or {}).items()
            if isinstance(c, dict)}


def collect_bags(sv_dir, label=short, *, observed=None):
    """{short name: {bags: [bag], bank: [bag] or None, bag_slots: [[slot]],
    bank_slots: [[slot]] or None, keyring_slots and mail_slots: [slot]
    (optional)}}.
    bag: {name, slots, free, bound, quality, item_id, kind} where kind is
    "backpack", "bag", "empty" (no bag in that slot) or "bank" (the bank's
    own tab). slot: None (empty) or {id, count, quality, name, bound}.
    Syndicator keeps every bag slot by slot, empty ones included, so a bag's
    size is its slot count. Forever's bank is tabbed: tab 1 is the bank
    itself and each further tab is a bag placed in the bank."""
    out = _datastore_bags(sv_dir, label)
    if observed is None:
        observed = _containers(sv_dir)
    now = time.time()

    def slot_of(st):
        if st is None:
            return None
        return {"id": st.item_id, "count": st.count, "quality": st.quality,
                "name": st.name, "bound": st.bound, "link": st.link}

    def bag_of(entry, slots, kind):
        item = slot_of(inventory.stack(entry))
        return {"name": item["name"] if item else None, "slots": len(slots),
                "free": sum(1 for s in slots if s is None),
                "bound": item["bound"] if item else None,
                "quality": item["quality"] if item else None,
                "item_id": item["id"] if item else None,
                "kind": kind if item or kind in ("backpack", "bank") else "empty"}

    for key, (c, found) in observed.items():
        info = c.get("containerInfo") or {}
        contents = [[slot_of(x) for x in bag] for bag in found["bags"]]
        while len(contents) < 5:
            contents.append([])
        bag_slots = contents[:5]
        bags = [bag_of(None, bag_slots[0], "backpack")]
        bags[0]["name"] = "Backpack"
        holders = _vals(info.get("bags"))
        for i in range(4):
            bags.append(bag_of(holders[i] if i < len(holders) else None,
                               bag_slots[i + 1], "bag"))
        who = label(key)
        fallback = out.get(who, {})
        tabs = {holder["tab_id"]: (holder, slots)
                for holder, slots in zip(fallback.get("bank") or (), fallback.get("bank_slots") or ())}
        if found["bank_layout"] == "legacy":
            tabs.clear()  # Older bank containers have no reliable cross-addon tab mapping.
        holders = dict(inventory.indexed(info.get("characterBank") or info.get("bank")))
        metadata = dict(inventory.indexed(c.get("bankTabs")))
        for tab_id, raw in zip(found["bank_ids"], found["bank"] or ()):
            slots = [slot_of(x) for x in raw]
            kind = "bank" if tab_id == 1 else "bag"
            b = bag_of(holders.get(tab_id), slots, kind)
            tab = metadata.get(tab_id)
            name = tab.get("name") if isinstance(tab, dict) else None
            b.update(tab_id=tab_id, source="Baganator", kind=kind)
            b["name"] = "Bank" if tab_id == 1 else b["name"] or name or "Tab %d" % tab_id
            tabs[tab_id] = b, slots
        ordered = [tabs[i] for i in sorted(tabs)]
        out[who] = {"bags": bags, "bank": [b for b, _ in ordered] or None,
                    "bag_slots": bag_slots, "bank_slots": [s for _, s in ordered] or None}
        if found["keyring"] is not None:
            out[who]["keyring_slots"] = [slot_of(s) for s in found["keyring"]]
        if found["mail"] is not None:
            out[who]["mail_slots"] = [{**(slot_of(s) or {}), "left": None if s.expires is None else (s.expires - now) / 86400}
                                      for s in found["mail"] if s]
    return out


def collect_items(sv_dir, *, bags=None, prices=None, label=short, observed=None, links=None, mail=None):
    """-> list of {item, id, character, where, count, bound, unknown, unit,
    value, source}, one per item, holder and place, priced if possible.
    bound: how many of the count are confirmed soulbound; unknown: how many
    have no binding recorded (all of them in Altoholic's copy, where bound is
    None). Bank quantities come from the same selected tabs as Bags. A
    mixed-source row retains the binding counts from each contributing tab.
    mail: what is in each mailbox, as `collect_mailboxes` has it."""
    names = wowhead_names()
    names.update(syndicator_names(sv_dir) if links is None else links)
    if prices is None:
        prices = collect_prices(sv_dir)
    if observed is None:
        observed = _containers(sv_dir)
    if bags is None:
        bags = collect_bags(sv_dir, label, observed=observed)
    if mail is None:
        mail, _gone = collect_mailboxes(sv_dir, label=label, bags=bags)
    rows, covered = [], set()
    for who, (_, slots) in sorted(observed.items()):
        inventory.slot_names(slots, names)
        covered.add(label(who))
        rows.extend(inventory.stock_rows(label(who), "bags", inventory.totals(slots["bags"]), "Baganator", names))
    for who, entry in bags.items():
        counts, sources = inventory.bank_counts(entry, names)
        rows.extend(inventory.stock_rows(who, "bank", counts, sources, names))
    for who, containers in sorted(_datastore_containers(sv_dir, label).items()):
        if who not in covered and containers:               # only where Syndicator didn't see the bags
            rows.extend(inventory.stock_rows(who, "bags", _bag_counts(containers, names), "Altoholic", names))
    for who, cells in sorted(mail.items()):
        rows.extend(_mail_rows(who, cells, names))
    for row in rows:
        if row["item"].startswith("item ") and names.get(row["id"]):
            row["item"] = names[row["id"]]
        unit = row["unit"] = prices.get(row["id"])
        row["value"] = unit * row["count"] if unit is not None else None
    return rows


def _bag_counts(containers, names):
    counts = Counter()
    for n in DS_BAGS:
        bag = containers.get(n) or {}
        for index in (bag.get("items") or {}):
            slot = datastore.slot(bag, index)
            if slot:
                counts[slot["id"], None] += slot["count"]
                names.setdefault(slot["id"], slot["name"])
    return counts


def _mail_rows(who, cells, names):
    """What is in one mailbox, by item. Altoholic doesn't say what is bound."""
    counts, sources = Counter(), defaultdict(set)
    for cell in cells:
        if cell["id"]:
            counts[int(cell["id"]), cell["bound"]] += int(cell["count"] or 1)
            sources[int(cell["id"])].add("Altoholic" if cell["bound"] is None else "Baganator")
            names.setdefault(int(cell["id"]), cell["name"])
    return inventory.stock_rows(who, "mail", counts, {item: " + ".join(sorted(s)) for item, s in sources.items()}, names)


def holdings_stock(folder):
    """Use the same item rows as the window, with the caller providing prices."""
    sv_dir = FolderReader(folder, luasv.load)
    sv_dir.observe("Syndicator.lua")
    data = _load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    names = list(data.get("Characters") or {})
    names.extend(_datastore_names(sv_dir, label=str).values())
    # DataStore can contain a bare first name for a character whose
    # Syndicator entry gives the surname. Only distinct full names prove a collision.
    shared = charread.shared_first_names(n for n in names if " " in n.split("-")[0])
    rows = collect_items(sv_dir, prices={}, label=lambda n: charread.label(n, shared))
    sv_dir.manifest.verify()
    return rows


def price_text(value):
    return "no price" if value is None else theme.money(value)


def coverage(rows):
    """Count filtered stacks before combining characters or locations."""
    priced = [r["value"] for r in rows if r["value"] is not None]
    if not rows:
        return "No matching stacks"
    if not priced:
        return "No auction prices · %s unpriced" % plural(len(rows), "stack")
    return "Priced subtotal %s · %d of %d stacks priced" % (
        price_text(sum(priced)), len(priced), len(rows))


def day_words(day, today=None):
    """A date as you would say it: today, yesterday, 5 days ago, or 23 Nov once it is over two weeks old."""
    if day is None:
        return "-"
    ago = ((today or dt.date.today()) - day).days
    if 0 <= ago < 2:
        return ("today", "yesterday")[ago]
    return "%d days ago" % ago if 0 < ago <= 14 else day.strftime("%d %b")


def money(copper):
    return theme.money(copper) if copper else "-"


def recipe_capacity(count):
    """Display and numeric sort key. Missing reagents give no estimate."""
    return ("—", None) if count is None else (count, count)


def recipe_vendor_cost(total, complete):
    """Same price notation in the recipe list and its details."""
    if complete:
        return coin(total) if total else "0c"
    return coin(total) + " + ?" if total else "?"


def legacy_snapshot(sv_dir, fas, af, *, label=short):
    """Keep historical evidence out of the live profession and recipe readers."""
    state = fas.get("legacy")
    if not isinstance(state, dict):
        return {}
    result = dict(state)
    result["ranks"] = _legacy_ranks(sv_dir, fas, af, label=label)
    result["allocations"] = {
        who: {k: c[k] for k in ("legacySpent", "legacySpentAt", "legacyNodes", "legacyPoints") if k in c}
        for who, c in companion_data.characters(fas, label=label).items() if isinstance(c.get("legacySpent"), dict)}
    return result


def _legacy_ranks(sv_dir, fas, af, suffix="", *, label=short):
    high = {}

    def keep(who, prof, rank):
        if isinstance(prof, str) and type(rank) is int and rank > 0:
            values = high.setdefault(label(who), {})
            values[prof] = max(values.get(prof, 0), rank)

    def pairs(value):
        return value.items() if isinstance(value, dict) else ()

    for who, c in pairs(fas.get("chars")):
        if not isinstance(c, dict):
            continue
        for prof, data in pairs(c.get("professions")):
            if isinstance(data, dict):
                keep(who, prof, data.get("rank"))
        for prof, rank in pairs(c.get("professionHigh")):
            keep(who, prof, rank)
    for who, c in pairs(af.get("chars")):
        if isinstance(c, dict):
            for prof, rank in pairs(c.get("profs")):
                keep(who, prof, rank)
    for reader in (_skillet_professions, _datastore_professions):
        try:
            for who, values in reader(sv_dir, suffix, label=label).items():
                for prof, (rank, _) in values.items():
                    keep(who, prof, rank)
        except (ValueError, TypeError, AttributeError, OSError, IndexError):
            continue  # A damaged optional backup must not hide the other evidence.
    return high


def legacy_backups(sv_dir, *, label=short):
    """Read standard WoW backups only when Legacy is opened. Match DataStore IDs by snapshot."""
    def backup(file, key):
        try:
            data = _load(sv_dir, file + ".lua.bak").get(key)
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError, AttributeError, OSError, IndexError):
            return {}

    return _legacy_ranks(sv_dir, backup("ForeverAltStatus", "ForeverAltStatusDB"),
                         backup("AltsForever", "AltsForeverDB"), ".bak", label=label)


def load_all(sv_dir, *, manifests=None, catalogues=None):
    """Tables expire here. Only revision stamps survive until the last account."""
    reader = ForgivingReader(sv_dir, luasv.load, errlog.note)
    data = _load_all(reader, catalogues)
    reader.manifest.verify()
    if manifests is not None:
        manifests.append(reader.manifest)
    return data


def _load_all(sv_dir, catalogues):
    import gathering
    characters, label = charread.read_folder(sv_dir, with_spells=True)
    sv_dir.people = [row["name"] for row in characters]
    # Also cover non-table reads, including absences and Auctionator's cache.
    sv_dir.observe("Syndicator.lua")
    sv_dir.observe("Auctionator.lua")
    part = sv_dir.part
    af = load_altsforever(sv_dir)
    fas = load_companion(sv_dir)
    prof_names, prof_rows, from_skillet = part("professions", ([], {}, []), collect_professions,
                                               sv_dir, af, fas, label=label)
    links = part("item names", {}, syndicator_names, sv_dir)
    recipes, item_names = part("recipes", ({}, {}), collect_recipes, sv_dir, af, fas, prof_rows,
                               label=label, links=links)
    questie = sv_dir.table("Questie.lua")
    observed = part("Syndicator bags", {}, _containers, sv_dir)
    bags = part("bags and bank", {}, collect_bags, sv_dir, label=label, observed=observed)
    mail, mail_gone = part("mail", ({}, {}), collect_mailboxes, sv_dir, label=label, bags=bags)
    for who, entry in bags.items():             # everything that counts what somebody holds sees the same letters
        entry["mail_slots"] = [cell for cell in mail.get(who, ()) if cell["id"]]
    warnings = []
    market = collect_market(sv_dir, warnings=warnings)
    completed, sources = part("completed quests", ({}, {}), charread.completion_history, questie, fas, label=label)
    data = {
        "characters": characters,
        "equipment": part("equipment", {}, collect_equipment, sv_dir, label=label),
        "prof_names": prof_names,
        "prof_rows": prof_rows,
        "prof_from_skillet": from_skillet,
        "recipes": recipes,
        "item_names": item_names,
        "vendor": part("vendor prices", (set(VENDOR_REAGENTS), {}), collect_vendor, sv_dir),
        "vendor_seen": part("vendors", {}, vendor_places, sv_dir),
        "market": market,
        "catalog": part("recipe catalogue", {}, recipe_catalog, sv_dir, catalogues),
        "items": part("items", [], collect_items, sv_dir, bags=bags, label=label, observed=observed,
                      links=links, mail=mail, prices=prices.asks(market)),
        "reputation": part("reputation", ({}, {}, {}), collect_reputation, sv_dir, af, label=label),
        "skills": part("weapon skills", {}, collect_skills, af, fas, label=label),
        "bags": bags,
        "completed": completed,
        "completion_sources": sources,
        "quest_logs": part("quest logs", {}, collect_quest_logs, sv_dir, questie, label=label),
        "gathering": part("gathering places", {}, lambda: gathering.observations(
            sv_dir.table("VoidGather.lua").get("VoidGatherDB"))),
        "legacy": part("Legacy progress", {}, legacy_snapshot, sv_dir, fas, af, label=label),
        "journeys": part("quest history", {}, collect_journeys, sv_dir, questie, label=label),
        "mail": mail,
        "mail_gone": mail_gone,
        **part("companion addon's details", _companion_parts({}), _companion_parts, fas, label=label),
    }
    if warnings:
        data["market_warnings"] = warnings
    if sv_dir.warnings():
        data["load_warnings"] = sv_dir.warnings()
    return data


def _companion_parts(fas, *, label=short):
    return {"quest_progress": companion_data.quest_progress(fas, label=label),
            "quest_goals": headway.saved_goals(companion_data.characters(fas, label=label)),
            "quest_partial": companion_data.partial_quest_logs(fas, label=label),
            "lockouts": companion_data.lockouts(fas, label=label),
            "quest_spots": companion_data.quest_spots(fas),
            "levels": companion_data.levels(fas, label=label),
            "positions": companion_data.positions(fas, label=label),
            "taxi": companion_data.taxi(fas, label=label),
            **flightlog.recordings(fas)}


def collect_journeys(sv_dir, questie=None, *, label=short):
    """-> {character: [event]}: Questie's journey for each character, oldest
    first. Events are {"Event": "Quest", "SubType": "Accept" | "Complete" |
    "Abandon", "Quest": id, "Level": character level, "Timestamp": seconds}
    or {"Event": "Level", "NewLevel": n, "Timestamp": seconds}."""
    if questie is None:
        questie = _load(sv_dir, "Questie.lua")
    out = {}
    for key, data in ((questie.get("QuestieConfig") or {}).get("char") or {}).items():
        if not isinstance(data, dict):
            continue
        events = [e for e in _as_list(data.get("journey"))
                  if isinstance(e, dict) and isinstance(e.get("Timestamp"), (int, float))]
        if events:
            events.sort(key=lambda e: e["Timestamp"])
            out[label(key)] = events
    return out


def collect_quest_logs(sv_dir, questie=None, *, label=short):
    """-> {character: {questID}}: the quests in each character's log.

    Two sources, and the newer one wins for each character:
    - DataStore_Quests, a copy of the log taken at logout. Each quest is
      packed in one number: bit 0 is 0, bits 1-5 the header (zone) number,
      bits 6-23 the quest ID; higher bits hold other details.
    - Questie's journey, which notes every quest accepted, completed and
      abandoned as it happens.
    """
    out, when = {}, {}
    for who, record in _datastore_records(sv_dir, "DataStore_Quests.lua", "DataStore_Quests_Characters", label):
        log = set()
        for packed in _as_list(record.get("Quests")):
            if isinstance(packed, int) and packed % 2 == 0 and packed >= 64:
                log.add((packed >> 6) & 0x3FFFF)
        out[who] = log
        when[who] = record.get("lastUpdate") or 0

    if questie is None:
        questie = _load(sv_dir, "Questie.lua")
    questie = questie.get("QuestieConfig") or {}
    for key, data in (questie.get("char") or {}).items():
        if not isinstance(data, dict):
            continue
        events = _as_list(data.get("journey"))
        quest_events = [e for e in events if isinstance(e, dict)
                        and e.get("Event") == "Quest" and e.get("Quest")]
        if not quest_events:
            continue
        latest = max(e.get("Timestamp") or 0 for e in quest_events)
        who = label(key)
        if who in out and when.get(who, 0) > latest:
            continue                       # DataStore's copy is newer
        log = set()
        for e in quest_events:
            if e.get("SubType") == "Accept":
                log.add(e["Quest"])
            else:                          # Complete, Abandon
                log.discard(e["Quest"])
        done = data.get("complete") or {}
        out[who] = {q for q in log if not done.get(q)}
    return out


def collect_mail(sv_dir, label=short, *, opened=None):
    """-> {character: [letter]} from DataStore_Mails: what each letter holds
    and how many days it has left, counted on from when the mailbox was
    last opened. A letter with "returned" set is deleted when it runs out,
    not sent back. "read" is unset for one that another of your characters
    sent since. opened: filled with when each mailbox was last opened."""
    now = time.time()
    out, opened = {}, {} if opened is None else opened
    for who, record in _datastore_records(sv_dir, "DataStore_Mails.lua", "DataStore_Mails_Characters", label):
        letters, updated = [], record.get("lastUpdate") or 0
        opened[who] = updated
        for m in _as_list(record.get("Mails")):
            if not isinstance(m, dict) or m.get("daysLeft") is None:
                continue
            checked = m.get("lastCheck") or record.get("lastUpdate") or now
            left = float(m["daysLeft"]) - max(0, now - checked) / 86400.0
            link, sender = m.get("link") or "", m.get("sender") or ""
            match = datastore.ITEM_LINK.search(link)
            letters.append({
                "quality": mail_rules.link_quality(link),
                "left": left,
                "returned": bool(m.get("returned")),
                "item_id": m.get("itemID"),
                "name": match.group(2) if match else (m.get("subject") or "a letter"),
                "count": m.get("count") or 1,
                "money": m.get("money") or 0,
                "sender": sender if "Auction House" in sender else label(sender),
                "read": checked <= updated + 60,
            })
        # DataStore lists a letter and each thing attached to it separately;
        # keep the bare letter only when nothing is attached to it.
        attached = {round(l["left"], 3) for l in letters if l["item_id"]}
        letters = [l for l in letters if l["item_id"] or l["money"]
                   or round(l["left"], 3) not in attached]
        out[who] = sorted(letters, key=lambda l: l["left"])
    return out


def collect_mailboxes(sv_dir, *, label=short, bags):
    """-> ({character: [cell]}, {character: [cell]}): what is in each mailbox
    now, by whichever addon saw it last, and what ran out in it, with where
    each letter "went". See forever_altstatus/saved/mail.py."""
    opened, now = {}, time.time()
    letters = collect_mail(sv_dir, label, opened=opened)
    try:
        saved = os.path.getmtime(os.path.join(sv_dir, "Syndicator.lua"))
    except OSError:
        saved = now
    # The game writes the file of every addon that is switched on, at each logout.
    stale = {who for who, at in opened.items() if saved + 3600 < at <= now}
    return mail_rules.settled(mail_rules.mailboxes(letters, bags, stale), opened, now)


BAGS_WARN_FREE = 3


def newest_logout(characters):
    """Latest real logout; a character saved while online doesn't count."""
    return max((r["logout"] for r in characters if not r.get("online")), default=0)
