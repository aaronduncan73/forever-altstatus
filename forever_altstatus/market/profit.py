"""Net sale proceeds, vendor thresholds and per-definition craft projections."""
from collections import defaultdict
import math
import re

from ..professions.recipes import colour_at
from .prices import usual_price

AH_CUT = 0.05
CUT_LABEL = f"{100 * AH_CUT:g}%"


def net(gross):
    """Keep fractional copper until the caller's existing presentation step."""
    return gross * (1 - AH_CUT)


def profitable(value):
    return (value or 0) > 0


def repaid(cost, profit):
    """How many sales earn back what a recipe costs, or None when either isn't known, it's free or it never does."""
    return math.ceil(cost / profit) if cost and profitable(profit) else None


def clears_thresholds(sells, charges, markup, min_profit):
    return sells / charges - 1 >= markup and net(sells) - charges >= min_profit


def possible_flip(sells, pays, markup, min_profit):
    """Without a known buy price, estimate four times the vendor's sell-back value."""
    if not sells or net(sells) < min_profit:
        return False
    if not pays:
        return True
    return clears_thresholds(sells, 4 * pays, markup, min_profit)


def flip_limits(settings):
    """(markup as a fraction, minimum profit in copper) from the settings."""
    try:
        markup = max(0.0, float(settings.get("flip_markup", 100))) / 100
    except (TypeError, ValueError):
        markup = 1.0
    try:
        profit = round(max(0.0, float(settings.get("flip_min_profit", 10))) * 100)
    except (TypeError, ValueError):
        profit = 1000
    return markup, profit

def above_vendor(market, vendor_prices, markup=1.0, min_profit=1000):
    """Items a vendor sells that usually sell on the auction house for well
    over the vendor's price (buy from the vendor, sell at the auction house):
    [{"item", "charges", "sells", "profit", "markup"}], biggest profit first.
    sells is the usual price (see usual_price); profit is what's left after
    the auction house's 5% cut (the deposit, returned on a sale, isn't
    counted). A row needs both: a markup of at least `markup` (1.0 = the
    auction price is double the vendor's) and a profit of at least
    `min_profit` copper each, so cheap items with a big ratio but a tiny gain
    (2c thread selling for 20c) stay out."""
    out = []
    for item_id, charges in vendor_prices.items():
        record = market.get(item_id)
        if not charges or not record:
            continue
        sells = usual_price(record)
        if not sells:
            continue
        if clears_thresholds(sells, charges, markup, min_profit):
            out.append({"item": item_id, "charges": charges, "sells": sells,
                        "profit": net(sells) - charges, "markup": sells / charges - 1})
    out.sort(key=lambda r: -r["profit"])
    return out


def signature(item, prof, recipe):
    sums = defaultdict(int)
    for i, qty, *_ in recipe.get("reagents") or ():
        sums[i] += qty
    return item, prof, recipe.get("made") or 1, tuple(sorted(sums.items()))

def _definitions(recipes, market):
    # Select definitions before assigning makers. An incomplete scan cannot
    # replace known costs or be arbitrarily assigned to a conflicting variant.
    definitions = defaultdict(set)
    spells = defaultdict(set)
    candidates = []
    for who, known_profs in sorted(recipes.items()):
        for prof, entry in sorted(known_profs.items()):
            for recipe in entry.get("recipes") or ():
                item = recipe.get("item")
                if item not in market or usual_price(market[item]) is None:
                    continue
                key = signature(item, prof, recipe)
                complete = bool(key[-1]) and not recipe.get("partial")
                candidates.append((who, recipe, key, complete))
                if not complete:
                    continue
                definitions[item, prof].add(key)
                if recipe.get("spell"):
                    spells[item, prof, recipe["spell"]].add(key)
    return definitions, spells, candidates


def _makers(recipes, market, costing):
    definitions, spells, candidates = _definitions(recipes, market)
    rows = {}
    for who, recipe, key, complete in candidates:
        item, prof, made, ingredients = key
        if not complete:
            choices = spells.get((item, prof, recipe.get("spell"))) or definitions[item, prof]
            if len(choices) == 1:
                key, = choices
            else:
                key = item, prof, made, ()
        if key not in rows:
            rows[key] = dict(costing(key[2], key[3], usual_price(market[item])),
                             item=item, recipe=recipe["name"], profession=prof,
                             makers=[], learners=[], source=None, recipe_item=None)
        row = rows[key]
        if complete:
            row["recipe"] = recipe["name"]
        if not any(name == who for name, _ in row["makers"]):
            row["makers"].append((who, recipe.get("colour")))
    return rows


def _learners(rows, recipes, catalog, professions, market, costing):
    # Recipes a character could learn now.
    read = {(who, prof) for who, profs in recipes.items() for prof in profs}
    for info in (catalog or {}).values():
        item, prof = info["item"], info["profession"]
        if item not in market:
            continue
        key = signature(item, prof, info)
        row = rows.get(key)
        knows = {who for who, _ in row["makers"]} if row else set()
        for who, profs in sorted((professions or {}).items()):
            rank = (profs.get(prof) or (0, 0))[0]
            if who in knows or (who, prof) not in read or rank < info["skill"]:
                continue
            if row is None:
                name = re.sub(r"^\w+:\s*", "", info["recipe_name"]) or None
                row = rows[key] = dict(
                    costing(info["made"], info["reagents"], usual_price(market[item])),
                    item=item, recipe=name, profession=prof, makers=[], learners=[],
                    source=None, recipe_item=None)
            if not any(w == who for w, _ in row["learners"]):
                row["learners"].append((who, colour_at(info["levels"], rank)))
                row["source"], row["recipe_item"] = info["source"], info["recipe_item"]
                row["fee"] = info.get("fee")


def _ordered(rows):
    variants = defaultdict(list)
    for key in sorted(rows):
        variants[key[:2]].append(key)
    for keys in variants.values():
        if len(keys) > 1:
            for i, key in enumerate(keys, 1):
                rows[key]["variant"] = "Variant %d" % i if key[3] else "Definition unknown"
    return [rows[k] for k in sorted(rows, key=lambda k: (
        rows[k]["profit"] is None, -(rows[k]["profit"] or 0), k))]


def crafting_profit(recipes, market, vendor_ids, vendor_prices, catalog=None,
                    professions=None):
    """One row per distinct recipe definition with an auction price:
    {item, recipe, profession, makers [(who, colour)], made, sells (copper for
    one craft at the usual price, after the AH cut), cost (copper, None if a reagent has no
    price), reagents [(itemID, qty, each, "vendor"|"ah"|None)], profit}.
    A reagent a vendor sells costs the vendor price, anything else its usual
    auction price (usual_price), which is also what the item sells for.

    With a recipe_catalog and {character: {profession: (rank, max)}}, each
    row also has learners [(who, colour)]: characters whose skill is high
    enough to learn it but who haven't (only where their recipes for that
    profession have been read), with source and recipe_item saying how it's
    learned; a row only they could make has no makers."""

    def costing(made, reagent_list, price):
        reagents, cost = [], 0
        for reagent, qty in reagent_list:
            if reagent in vendor_ids and vendor_prices.get(reagent) is not None:
                each, source = vendor_prices[reagent], "vendor"
            elif reagent in market and (quote := usual_price(market[reagent])) is not None:
                each, source = quote, "ah"
            else:
                each, source = None, None
            reagents.append((reagent, qty, each, source))
            cost = None if cost is None or each is None else cost + each * qty
        if not reagents:
            cost = None
        sells = net(price * made)
        return {"made": made, "sells": sells, "cost": cost, "reagents": reagents,
                "profit": None if cost is None else sells - cost}

    rows = _makers(recipes, market, costing)
    if catalog and professions:
        _learners(rows, recipes, catalog, professions, market, costing)
    return _ordered(rows)
