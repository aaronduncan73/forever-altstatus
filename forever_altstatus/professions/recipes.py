"""Rules for choosing current ranks and learned recipes from decoded observations."""
from collections import defaultdict
import re

from ..saved.reader import array_values as _as_list, values as _vals


def ranks(companions, af, datastore, skillet, label, secondary):
    """A timestamped empty observation is authoritative, including on refresh."""
    by_char = {}
    for who, c in companions.items():
        profs = c.get("professions")
        if not profs and c.get("professionsAt"):
            # Addon 1.3.0 stamps a complete read, so an empty list means the
            # character really has no professions (all unlearned).
            by_char[who] = {}
            continue
        if isinstance(profs, dict) and profs:
            by_char[who] = {name: (int(p.get("rank") or 0), int(p.get("max") or 0))
                            for name, p in profs.items() if isinstance(p, dict)}
    for who, c in (af.get("chars") or {}).items():
        if not isinstance(c, dict) or label(who) in by_char:
            continue
        maxes = c.get("profMax") or {}
        by_char[label(who)] = {name: (rank or 0, maxes.get(name) or 0)
                               for name, rank in (c.get("profs") or {}).items()}

    # Altoholic next: everyone who has it, whether or not AltsForever is there.
    for who, entry in datastore.items():
        if who not in by_char:
            by_char[who] = entry

    from_skillet = []
    for who, entry in skillet.items():
        if who not in by_char:
            by_char[who] = entry
            from_skillet.append(who)

    names = {n for entry in by_char.values() for n in entry}
    ordered = sorted(n for n in names if n not in secondary)
    ordered += [n for n in secondary if n in names]
    return ordered, by_char, sorted(from_skillet)


def _parse_info(value):
    """AltsForever's recipeInfo value, "grey;Name;,id:qty,...;recipeID;
    categoryID;icon;made" (the last four optional), as a dict."""
    if not isinstance(value, str):
        return {}
    parts = value.split(";")
    def num(i):
        try:
            return int(parts[i]) if len(parts) > i and parts[i] else None
        except ValueError:
            return None
    reagents = [(int(a), int(b)) for a, b in re.findall(r",(\d+):(\d+)",
                                                       parts[2] if len(parts) > 2 else "")]
    return {"grey": num(0), "name": parts[1] if len(parts) > 1 else None,
            "reagents": reagents, "recipe_id": num(3), "category": num(4),
            "made": num(6)}


def crafted_names(af):
    info_all = af.get("recipeInfo") or {}
    crafted = {}
    for c in (af.get("chars") or {}).values():
        for prof, made in ((c or {}).get("crafts") or {}).items():
            for item_id, lname in (made or {}).items():
                if isinstance(lname, str) and item_id not in crafted:
                    shown = _parse_info((info_all.get(prof) or {}).get(lname)).get("name")
                    crafted[item_id] = shown or lname.title()
    return crafted


def counts(character, key=lambda item: item):
    stock = defaultdict(int)
    for bucket in ("bags", "bank"):
        for item, count in (character.get(bucket) or {}).items():
            if isinstance(count, (int, float)):
                stock[key(item)] += int(count)
    return stock


def learned(af, fas, chars, professions, names, datastore_stock, label):
    """Select a source per profession. Never revive an unlearned trade."""
    stock = datastore_stock.copy()
    if any(c.get("recipes") for c in chars.values()):
        for key, character in (af.get("chars") or {}).items():
            mine = counts(character or {}, int)
            if mine:
                stock[label(key)] = mine
    out = _companion_recipes(fas, chars, professions, names, stock)
    info_all = af.get("recipeInfo") or {}
    categories = {}
    for cat_id, text in (af.get("recipeCategories") or {}).items():
        order, _, name = str(text).partition(";")
        try:
            categories[int(cat_id)] = (int(order), name)
        except ValueError:
            categories[int(cat_id)] = (0, name or str(text))

    for who, c in (af.get("chars") or {}).items():
        if not isinstance(c, dict):
            continue
        profs, maxes = c.get("profs") or {}, c.get("profMax") or {}
        if label(who) in professions:
            # The current professions (an empty set when the companion addon
            # saw them all unlearned) decide, not AltsForever's older list.
            current = professions[label(who)]
            profs = {p: current[p][0] for p in profs if p in current}
            maxes = {p: current[p][1] for p in profs}
        stock = counts(c)
        entry = {}
        for prof, known in (c.get("recipes") or {}).items():
            if prof in out.get(label(who), {}) or prof not in profs or not isinstance(known, dict):
                continue                      # unlearned since: never show it
            entry[prof] = _af_profession(c, prof, profs, maxes, info_all, categories, stock)
        out.setdefault(label(who), {}).update(entry)
    return out


def _af_profession(c, prof, profs, maxes, info_all, categories, stock):
    info = info_all.get(prof) or {}
    makes = {lname: item_id for item_id, lname
             in ((c.get("crafts") or {}).get(prof) or {}).items()
             if isinstance(lname, str)}
    recipes = []
    for lname, value in c["recipes"][prof].items():
        facts = _parse_info(info.get(lname))
        grey = facts.get("grey")
        colour = value if isinstance(value, int) and 0 <= value <= 3 else None
        if grey and profs[prof] >= grey:
            colour = 3                # same rule as AltsForever's window
        order, cat_name = categories.get(facts.get("category"), (9999, ""))
        reagents = [(item_id, qty, stock.get(item_id, 0))
                    for item_id, qty in facts.get("reagents") or []]
        can = min((have // qty for _, qty, have in reagents if qty),
                  default=None) if reagents else None
        recipes.append({
            "spell": facts.get("recipe_id"), "partial": not reagents,
            "name": facts.get("name") or lname.title(),
            "category": cat_name, "category_order": order,
            "colour": colour, "grey": grey,
            "item": makes.get(lname), "made": facts.get("made") or 1,
            "reagents": reagents, "can_make": can,
        })
    return {"skill": profs[prof], "max": maxes.get(prof) or 0,
                   "read_at": (c.get("recipesAt") or {}).get(prof),
                   "recipes": recipes}


def _companion_recipes(fas, chars, professions, names, stock):
    categories = {}
    for cat_id, cat in (fas.get("categories") or {}).items():
        if isinstance(cat, dict):
            categories[int(cat_id)] = (int(cat.get("order") or 0), cat.get("name") or "")
    out = {}
    for who, c in chars.items():
        mine = stock.get(who, {})
        known = professions.get(who) or {}
        entry = {}
        for prof, record in (c.get("recipes") or {}).items():
            if prof not in known or not isinstance(record, dict):
                continue                      # unlearned since: never show it
            skill, cap = known[prof]
            recipes = _companion_list(record, skill, mine, categories, names)
            entry[prof] = {"skill": skill, "max": cap, "read_at": record.get("at"),
                           "recipes": recipes}
        if entry:
            out[who] = entry
    return out


def _companion_list(record, skill, mine, categories, names):
    recipes = []
    for spell, r in (record.get("list") or {}).items():
        if not isinstance(r, dict):
            continue
        reagents = []
        for pair in _vals(r.get("reagents")):
            pair = _as_list(pair)
            if len(pair) == 2:
                reagents.append((int(pair[0]), int(pair[1]), mine.get(int(pair[0]), 0)))
        can = min((have // qty for _, qty, have in reagents if qty),
                  default=None) if reagents else None
        colour = r.get("colour")
        if record.get("at") is not None and skill > record["at"] and colour is not None:
            colour = None                 # read at a lower skill: may be out of date
        order, cat_name = categories.get(r.get("category"), (9999, ""))
        item = r.get("item")
        if item and r.get("name"):
            names.setdefault(int(item), r["name"])
        recipes.append({
            "spell": spell, "partial": bool(r.get("partial")),
            "name": r.get("name") or "Recipe %s" % spell,
            "category": cat_name, "category_order": order,
            "colour": colour if colour in (0, 1, 2, 3) else None, "grey": None,
            "item": item, "made": r.get("made") or 1,
            "reagents": reagents, "can_make": can,
        })
    return recipes


# Each profession's own spell, as Skillet files its recipes under it.
TRADE_SPELLS = {"Alchemy": 2259, "Blacksmithing": 2018, "Cooking": 2550, "Enchanting": 7411,
                "Engineering": 4036, "First Aid": 3273, "Fishing": 7620, "Herbalism": 2366,
                "Leatherworking": 2108, "Mining": 2575, "Skinning": 8613, "Tailoring": 3908}


def colour_at(levels, skill):
    """Recipe colour from its (orange, yellow, green, grey) levels: 0-3."""
    if not levels:
        return None
    _, yellow, green, grey = levels
    return 3 if skill >= grey else 2 if skill >= green else 1 if skill >= yellow else 0


def from_datastore(records, professions, skip, category_names, db, stock):
    """Use DataStore's learned spells with Skillet details for remaining professions."""
    out = {}
    for who, record in records:
        mine = stock.get(who, {})
        entry = {}
        for prof in (record.get("Professions") or {}).values():
            if not isinstance(prof, dict) or not prof.get("Crafts"):
                continue
            name = prof.get("Name")
            if name in skip.get(who, {}) or name not in (professions.get(who) or {}):
                continue
            skill, cap = professions[who][name]
            recipes = _crafts(prof, db, skill, mine, category_names)
            if recipes:
                entry[name] = {"skill": skill, "max": cap, "read_at": None,
                               "recipes": recipes}
        if entry:
            out[who] = entry
    return out


def _crafts(prof, db, skill, mine, category_names):
    name = prof.get("Name")
    order = [c for group in _vals(prof.get("Categories")) for c in _vals(group)]
    recipes = []
    for cat, packed_list in prof["Crafts"].items():
        for packed in _vals(packed_list):
            packed = int(packed)
            if not (packed >> 2) & 1:
                continue                  # listed, but not learned
            spell = packed >> 7
            info = db.get(spell) or {"name": "Recipe %d" % spell, "item": None,
                                     "made": 1, "reagents": [], "levels": None}
            if info.get("trade") and TRADE_SPELLS.get(name, info["trade"]) != info["trade"]:
                continue                  # left over from an unlearned profession
            colour = colour_at(info["levels"], skill)
            reagents = [(i, q, mine.get(i, 0)) for i, q in info["reagents"]]
            can = min((have // qty for _, qty, have in reagents if qty),
                      default=None) if reagents else None
            recipes.append({
                "spell": spell, "partial": not reagents,
                "name": info["name"],
                "category": category_names.get(cat) or "",
                "category_order": order.index(cat) if cat in order else 9999,
                "colour": packed & 3 if colour is None else colour,
                "grey": info["levels"][3] if info["levels"] else None,
                "item": info["item"], "made": info["made"],
                "reagents": reagents, "can_make": can,
            })
    return recipes
