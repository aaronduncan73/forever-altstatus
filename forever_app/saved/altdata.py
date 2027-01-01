#!/usr/bin/env python3
"""The data side of the Forever Alt Status window: every collect_* reader.

Each one reads one addon's saved file (with luasv) and hands back plain
dicts and lists, with no tkinter anywhere, so they can be tested without a
display (see tests/) and reused from the console.

Sources:
    DataStore.lua              which array index belongs to which character
    DataStore_Characters.lua   levels, XP, rest, gold, played   (via charread)
    DataStore_Inventory.lua    equipped items, average item level
    DataStore_Quests.lua       quest logs (with Questie's journey)
    DataStore_Mails.lua        what's in each mailbox and when it runs out
    ForeverAltStatus.lua       weapon skills, professions, recipes with
                               reagents, vendor prices (the companion addon
                               in this repository's addon folder), and all of
                               the above when Altoholic isn't there or is older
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
import math
import re

from forever_app.saved.addontables import datastore_names, datastore_records, load, load_altsforever, load_companion, short
from forever_app.saved.belongings import (
    BAGS_WARN_FREE as BAGS_WARN_FREE, collect_bags as collect_bags, collect_items as collect_items, collect_mail as collect_mail,
    collect_mailboxes, saved_names, stock, syndicator_containers, wowhead_names,
)
from forever_app.maps import flightlog
from forever_app.program import errlog
from forever_app.saved import charread, luasv
from forever_altstatus.saved.reader import ForgivingReader, array_values as _as_list
from forever_altstatus.market import auctionator, prices, scan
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
from forever_app.window import theme
from forever_altstatus.saved import companion as companion_data, endings, golddays, people as saved_people, talents as saved_talents
from forever_altstatus.saved.people import NOBODY
from forever_altstatus.wording import plural
from forever_app.quests.questiedb import addon_file


EQUIPPED = re.compile(r"\|cnIQ(\d)[^|]*\|Hitem:(\d+):(\d*):[^|]*\|h\[([^\]]+)\]")
BUCKETS = ("bags", "bank", "mail")
SECONDARY = training.SECONDARY


def _worn(links):
    """{equipment slot: what is in it} from the links of what somebody wears."""
    slots = {}
    for slot_id, link in links.items():
        match = EQUIPPED.search(link) if isinstance(link, str) else None
        if match:
            enchant = int(match.group(3)) if match.group(3) else 0
            slots[slot_id] = {"quality": int(match.group(1)), "item_id": int(match.group(2)), "enchant": enchant,
                              "enchant_name": ENCHANTS.get(enchant), "name": match.group(4), "link": link}
    return slots


def collect_equipment(sv_dir, *, label=short, people=NOBODY):
    """-> {character: {"slots": {id: item}, "ail": float, "guild": str|None}}.

    DataStore stores one record per character in a plain array, so the index
    has to be mapped back through DataStore_CharacterIDs: the keys there look
    like "Default..Name Surname".
    """
    index = load(sv_dir, "DataStore.lua")
    names = datastore_names(sv_dir, str)

    guild_list = (index.get("DataStore_GuildIDs") or {}).get("List") or []
    char_guild = index.get("DataStore_CharacterGuilds") or {}

    records = load(sv_dir, "DataStore_Inventory.lua").get(
        "DataStore_Inventory_Characters") or {}

    out = {}
    for number, record in records.items():
        who = names.get(number)
        if not who or not isinstance(record, dict):
            continue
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
            "slots": _worn(record.get("Inventory") or {}),
            "ail": record.get("averageItemLvl") or 0,
            "overall_ail": record.get("overallAIL") or 0,
            "updated": record.get("lastUpdate") or 0,
            "guild": guild,
        }
    for name, person in people.items():
        if person.newest or label(name) not in out:
            out[label(name)] = {"full": person.name, "slots": _worn(person.gear), "ail": person.ilvl[0], "overall_ail": person.ilvl[1],
                                "updated": person.at, "guild": person.guild}
    return out


def collect_reputation(sv_dir, af=None, *, label=short, people=NOBODY):
    """-> (factions, reps, headings). factions: {id: name};
    reps: {short name: {factionID: value}}; headings: {factionID: heading name}.
    AltsForever keeps names and values; DataStore_Reputations (value * 256 +
    flags) is read for characters AltsForever has none for, or saw less lately.
    Whoever another addon saw later than those has the standings from there."""
    af = af if af is not None else load_altsforever(sv_dir)
    companion_names, companion_groups = saved_people.factions(load_companion(sv_dir))
    names = {**companion_names, **FACTIONS, **(af.get("factions") or {})}
    groups = {**companion_groups, **FACTION_GROUPS, **(af.get("factionGroups") or {})}
    reps, seen = {}, {}
    for key, c in (af.get("chars") or {}).items():
        if isinstance(c, dict) and isinstance(c.get("reps"), dict) and c["reps"]:
            reps[label(key)] = {int(f): int(v) for f, v in c["reps"].items()}
            seen[label(key)] = saved_people.whole(c.get("updated"))
    for who, record in datastore_records(sv_dir, "DataStore_Reputations.lua",
                                          "DataStore_Reputations_Characters", label):
        if who in reps and (saved_people.whole(record.get("lastUpdate")) or 0) <= (seen[who] or math.inf) + saved_people.SAME:
            continue
        factions = record.get("Factions") or {}
        reps[who] = {int(f): -(int(v) >> 8) if int(v) & 8 else int(v) >> 8 for f, v in factions.items()     # bit 3: below zero
                     if int(f) not in groups.values() or int(f) in groups}
    for name, person in people.items():
        if person.reps and (person.newest or label(name) not in reps):
            reps[label(name)] = dict(person.reps)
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
    data = load(sv_dir, "Skillet.lua" + suffix)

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
    for who, record in datastore_records(sv_dir, "DataStore_Crafts.lua",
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


def skillet_vendor_names(sv_dir):
    """{itemID: name} from Skillet's MissingVendorItems: vendor reagents Skillet
    has seen on a merchant, which nobody may ever have carried in their bags."""
    data = load(sv_dir, "Skillet.lua")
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

    skillet = load(sv_dir, "Skillet.lua")
    return prices.vendor_quotes(vendor, find(skillet, "MissingVendorItems") or {},
                                find(skillet, "NotVendorItems") or {}, _vendor_log(sv_dir))


def _vendor_log(sv_dir):
    logged = dict((load(sv_dir, "VendorPrices.lua").get("VendorPricesDB") or {}).get("items") or {})
    logged.update(load_companion(sv_dir).get("vendor") or {})
    return logged


def collect_recipes(sv_dir, af=None, fas=None, professions=None, *, label=short, links=None, people=NOBODY):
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
    names.update(saved_names(sv_dir, people) if links is None else links)
    for item_id, record in (fas.get("vendor") or {}).items():
        if isinstance(record, dict) and record.get("name"):
            names.setdefault(int(item_id), record["name"])
    if professions is None:
        professions = collect_professions(sv_dir, af, fas, label=label)[1]

    held = stock(sv_dir, label=label, people=people)
    out = recipe_rules.learned(af, fas, companion_data.characters(fas, label=label), professions, names, held, label)
    crafts = load(sv_dir, "DataStore_Crafts.lua")
    records = datastore_records(sv_dir, "DataStore_Crafts.lua", "DataStore_Crafts_Characters", label=label)
    db = _skillet_recipe_db(sv_dir)
    extra = recipe_rules.from_datastore(records, professions, out,
                                        crafts.get("DataStore_Crafts_RecipeCategories") or {}, db, held)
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
    shared = ((load(sv_dir, "Skillet.lua").get("SkilletDB") or {}).get("global")) or {}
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


def collect_prices(sv_dir, kinds=(), *, warnings=None):
    """-> ({"A", "H" or "" for both: {itemID: its scans}}, {the same: {(itemID, ending): its scans}}), the second only for
    the gear in `kinds`. A missing file has no current quotes. What is wrong with it goes in `warnings`."""
    keys = _ending_keys(sv_dir, kinds)
    markets, found = scan.newest(sv_dir, [] if warnings is None else warnings, errlog.note, {key for some in keys.values() for key in some})
    return markets, {side: _endings(keys, records) for side, records in found.items()}


def _endings(keys, records):
    return {kind: record for kind, some in keys.items() if (record := prices.newest(map(records.get, some)))}


def whole(sv_dir, db, items):
    """The same two for one auction house that has been read already, with everything in it. For the command line."""
    market = prices.scan(db, auctionator.varied(db))
    keys = _ending_keys(sv_dir, set(map(endings.of, items)))
    found = {key: record for some in keys.values() for key in some if (record := prices.history(db.get(key)))}
    return market, _endings(keys, prices.dated(found, prices.day(market)))


def _ending_keys(sv_dir, kinds):
    """{(itemID, ending): under what Auctionator saves its prices}. Its own list says that, in the folder of the addon."""
    kinds = [kind for kind in kinds if isinstance(kind, tuple)]
    if not kinds:
        return {}
    try:
        with open(addon_file(sv_dir, "Auctionator", "Data_Forever", "Suffixes.lua"), encoding="utf-8", errors="replace") as stream:
            numbers = auctionator.endings(stream.read())
    except OSError:
        return {}
    return {kind: auctionator.keys(kind, numbers) for kind in kinds}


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
    sv = load(sv_dir, "SkillUpForever.lua").get("SkillUpForeverDB")
    observed = sv.get("trainer") if isinstance(sv, dict) else None
    return shared[root].for_account(observed or {}, load_companion(sv_dir).get("trainers") or {})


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
            data = load(sv_dir, file + ".lua.bak").get(key)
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
    from forever_app.maps import gathering
    characters, label, people = charread.read_folder(sv_dir, with_spells=True)
    sv_dir.people = [row["name"] for row in characters]
    # Also cover non-table reads, including absences and Auctionator's cache.
    sv_dir.observe("Syndicator.lua")
    sv_dir.observe("Auctionator.lua")
    part = sv_dir.part
    af = load_altsforever(sv_dir)
    fas = load_companion(sv_dir)
    prof_names, prof_rows, from_skillet = part("professions", ([], {}, []), collect_professions,
                                               sv_dir, af, fas, label=label)
    links = part("item names", {}, saved_names, sv_dir, people)
    recipes, item_names = part("recipes", ({}, {}), collect_recipes, sv_dir, af, fas, prof_rows,
                               label=label, links=links, people=people)
    questie = sv_dir.table("Questie.lua")
    observed = part("Syndicator bags", {}, syndicator_containers, sv_dir, label=label, people=people)
    bags = part("bags and bank", {}, collect_bags, sv_dir, label=label, observed=observed, people=people)
    mail, mail_gone = part("mail", ({}, {}), collect_mailboxes, sv_dir, label=label, bags=bags, people=people)
    for who, entry in bags.items():             # everything that counts what somebody holds sees the same letters
        entry["mail_slots"] = [cell for cell in mail.get(who, ()) if cell["id"]]
    items = part("items", [], collect_items, sv_dir, bags=bags, label=label, observed=observed, links=links, mail=mail, people=people)
    warnings = []
    markets, of_endings = collect_prices(sv_dir, set(map(endings.of, items)), warnings=warnings)
    completed, sources = part("completed quests", ({}, {}), charread.completion_history, questie, fas, label=label)
    data = {
        "characters": characters,
        "equipment": part("equipment", {}, collect_equipment, sv_dir, label=label, people=people),
        "prof_names": prof_names,
        "prof_rows": prof_rows,
        "prof_from_skillet": from_skillet,
        "recipes": recipes,
        "item_names": item_names,
        "vendor": part("vendor prices", (set(VENDOR_REAGENTS), {}), collect_vendor, sv_dir),
        "vendor_seen": part("vendors", {}, vendor_places, sv_dir),
        "markets": markets,
        "endings": of_endings,
        "catalog": part("recipe catalogue", {}, recipe_catalog, sv_dir, catalogues),
        "items": items,
        "reputation": part("reputation", ({}, {}, {}), collect_reputation, sv_dir, af, label=label, people=people),
        "skills": part("weapon skills", {}, collect_skills, af, fas, label=label),
        "talents": part("talents", {}, saved_talents.collect, af, fas, label=label),
        "gold_days": part("gold by day", [], golddays.collect, af, label=label),
        "bags": bags,
        "completed": completed,
        "completion_sources": sources,
        "quest_logs": part("quest logs", {}, collect_quest_logs, sv_dir, questie, label=label, people=people),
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
    return {**companion_data.recordings(fas, label=label),
            "quest_progress": companion_data.quest_progress(fas, label=label),
            "quest_goals": headway.saved_goals(companion_data.characters(fas, label=label)),
            "quest_partial": companion_data.partial_quest_logs(fas, label=label),
            "lockouts": companion_data.lockouts(fas, label=label),
            "ticked": companion_data.ticked(fas, label=label),
            "quest_spots": companion_data.quest_spots(fas),
            "mailboxes": companion_data.mailboxes(fas),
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
        questie = load(sv_dir, "Questie.lua")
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


def _journey_log(data):
    """(the quests Questie saw them take and neither finish nor abandon, when it last saw one), or None without any."""
    events = [e for e in _as_list(data.get("journey")) if isinstance(e, dict) and e.get("Event") == "Quest" and e.get("Quest")]
    if not events:
        return None
    log = set()
    for e in events:
        if e.get("SubType") == "Accept":
            log.add(e["Quest"])
        else:                          # Complete, Abandon
            log.discard(e["Quest"])
    done = data.get("complete") or {}
    return {q for q in log if not done.get(q)}, max(e.get("Timestamp") or 0 for e in events)


def collect_quest_logs(sv_dir, questie=None, *, label=short, people=NOBODY):
    """-> {character: {questID}}: the quests in each character's log.

    Two sources, and the newer one wins for each character:
    - DataStore_Quests, a copy of the log taken at logout. Each quest is
      packed in one number: bit 0 is 0, bits 1-5 the header (zone) number,
      bits 6-23 the quest ID; higher bits hold other details.
    - Questie's journey, which notes every quest accepted, completed and
      abandoned as it happens.
    The companion addon's copy counts for whoever it saw after DataStore did.
    """
    out, when = {}, {}
    for who, record in datastore_records(sv_dir, "DataStore_Quests.lua", "DataStore_Quests_Characters", label):
        log = set()
        for packed in _as_list(record.get("Quests")):
            if isinstance(packed, int) and packed % 2 == 0 and packed >= 64:
                log.add((packed >> 6) & 0x3FFFF)
        out[who] = log
        when[who] = record.get("lastUpdate") or 0

    if questie is None:
        questie = load(sv_dir, "Questie.lua")
    questie = questie.get("QuestieConfig") or {}
    for key, data in (questie.get("char") or {}).items():
        seen = _journey_log(data) if isinstance(data, dict) else None
        who = label(key)
        if seen and not (who in out and when.get(who, 0) > seen[1]):      # unless DataStore's copy is newer
            out[who] = seen[0]
    for name, person in people.items():
        if person.quests is not None and (person.newest or label(name) not in out):
            out[label(name)] = set(person.quests)
    return out


def newest_logout(characters):
    """Latest real logout; a character saved while online doesn't count."""
    return max((r["logout"] for r in characters if not r.get("online")), default=0)
