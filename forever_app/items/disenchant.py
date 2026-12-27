"""Opt-in Classic estimates. Never modify the holdings or the planner ledger."""
from functools import lru_cache
import json
from pathlib import Path

from forever_app.program import folders
from forever_app.saved.inventoryfacts import slots

SETTING = "estimate_disenchant"
ROOT = Path(folders.PROGRAM)


@lru_cache(maxsize=1)
def tables():
    try:
        return json.loads((ROOT / "data/disenchant/classic.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=1)
def materials():
    """The names of everything that disenchanting gives, which only Enchanting uses."""
    return frozenset(outcome[0] for group in tables().get("groups", {}).values() for outcome in group)


def enabled(settings):
    return settings.get(SETTING) is True


def outcomes(item, alt=False):
    if item.get("bound") is not False or item.get("quality") not in (2, 3):
        return ()
    data = tables()
    row = data.get("items", {}).get(str(item["id"]))
    if not row:
        return ()
    # Precomputed item-level bands retain weapon/armour exceptions in ClassicDB.
    level, quality, binding, group = row
    if item["quality"] != quality or (alt and binding != 2):
        return ()
    if item.get("item_level", level) != level:
        return ()
    return data["groups"].get(str(group), ())


def estimate(who, bags, reserves):
    protected = {key.lower() for held in reserves.values() for key, qty in held.items() if qty}
    totals = {}
    count = 0
    for owner, inventory in bags.items():
        for item in slots(inventory or {}):
            if (item.get("name") or "").lower() in protected:
                continue
            results = outcomes(item, owner != who)
            if not results:
                continue
            n = item.get("count") or 1
            count += n
            for material, chance, low, high in results:
                row = totals.setdefault(material, [0, 0, 0.0])
                row[0] += n * low if chance == 100 else 0
                row[1] += n * high
                row[2] += n * chance * (low + high) / 200
    return count, totals


def coverage(steps, totals):
    step = next((s for s in steps if s["current"]), None)
    if not step or step["state"] == "manual":
        return "No current material step to compare."
    if not step["short"]:
        return "No current step shortage."
    covered = []
    for name, (low, high, _) in totals.items():
        need = step["short"].get(name.lower(), 0)
        if need:
            covered.append(f"{name} {min(need, low)}–{min(need, high)} of {need}")
    return "Current step shortage covered · " + (", ".join(covered) if covered else "none")


def summary(who, bags, reserves, steps):
    if not tables():
        return "Classic estimate data unavailable."
    count, totals = estimate(who, bags, reserves)
    if not count:
        return "No recognised unbound green or blue gear in bags or bank (alts need BoE)."
    ranges = [f"{name} {low}–{high} (avg {mean:.2f})" for name, (low, high, mean) in sorted(totals.items())]
    return (f"If all {count} eligible items are spare · " + ", ".join(ranges) +
            "\n" + coverage(steps, totals) +
            "\nClassicDB · bags and bank, including alts’ BoE. Outcomes compete. Nothing counted as stock.")


def section(app, who, reserves, steps, reopen):
    """The estimate in an Enchanting plan, and the link that shows or hides it."""
    on = enabled(app.settings)

    def toggle():
        app.settings[SETTING] = not on
        app.saving.persist_settings()
        reopen()

    parts = [("\n" + ("Hide" if on else "Show") + " disenchanting estimate\n", "link", ("call", toggle))]
    return [*parts, (summary(who, app.bags, reserves, steps) + "\n", "dim")] if on else parts
