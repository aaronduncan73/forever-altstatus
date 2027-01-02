"""Try known crafts against the same reserved stock and prices as the displayed plan."""
from collections import Counter
from copy import copy

from forever_altstatus.professions import heldcrafts, preferred
from forever_app.professions import profplan, skillup


def candidates(tab, route, who, start, recipes):
    """Use learned spells, never the whole list of what a trainer could teach."""
    catalog = tab.app.catalog or {}
    known = tab.preferred.known(who, route.name)
    found = {}
    for recipe in recipes:
        spell = tab.preferred.spell(route.name, recipe)
        facts = catalog.get(spell)
        if not facts or facts["profession"] != route.name or not heldcrafts.eligible(recipe, facts, start):
            continue
        pick, _ = tab.preferred.pick(route, spell, preferred.USUAL, known)
        if pick:
            pick.entry.update(held=True, source="Uses what you already have")
            found[spell] = pick
    return list(found.values())


def revised(route, picks, start):
    """Try a prefix on a fresh guide. Never round a previously shortened step again."""
    if not picks:
        return route
    trial = copy(route)
    trial.make = route.make.copy()
    trial.prefer(picks, start)
    return trial


def requirements(route, start, own, pool, done, prices):
    """Forecast all the way to the target, including transfers beyond the first blocker."""
    forecast = {}
    ledger = profplan.demand(route, pool, start, done, forecast=forecast)
    rows = [dict(entry=route.plan[i], forecast=batch) for i, batch in forecast.items()]
    # Rank fees are identical for both routes. Recipe lessons can change.
    estimate = skillup.estimate(dict(route=route, steps=rows, start=start), [], *prices)
    missing = {name.lower() for _, names, _ in estimate["rows"] for name in names}
    unpriced = Counter({k: ledger.drawn[k] + ledger.buy[k] + ledger.short[k] for k in missing})
    return heldcrafts.Demand(ledger.short, ledger.drawn - own, estimate["total"], unpriced)


def work_out(tab, data, route, who, holdings, start, reserves):
    """Both sides of a comparison must start from an unmodified guide."""
    recipes = ((tab.app.recipes.get(who) or {}).get(route.name) or {}).get("recipes", ())
    options = candidates(tab, route, who, start, recipes) if start < route.target else []
    route.vendors(tab.plan_holdings_ids, tab.app.vendor_ids,
                  lambda item: tab.app.panel.item_sources(item).get("vendors"), options)

    def adjust(own, pool, done):
        prices = (data, tab.plan_holdings_ids, tab.app.vendor_prices, tab.app.auctions.table(who),
                  [r.get("name") for r in recipes])

        def demand(picks):
            return requirements(revised(route, picks, start), start, own, pool, done, prices)

        bought = {k for k in route.bought if route.show(k) not in profplan.R.NOT_VENDOR}
        picks = heldcrafts.choose(route.plan, start, own, bought, options, demand)
        return revised(route, picks, start)

    return profplan.plan(route, who, holdings, start, reserves, adjust=adjust if options else None)
