"""Spend spare materials on known crafts before resuming a profession guide."""
from collections import Counter
from dataclasses import dataclass, replace

from forever_altstatus.professions import preferred


@dataclass(frozen=True)
class Demand:
    """Full-route requirements, including steps after the first shortage."""
    short: Counter
    sent: Counter
    cost: float
    unpriced: Counter

    def allows(self, trial):
        # An unchanged unknown cost cancels. A changed one prevents a price comparison.
        return (trial.short <= self.short and trial.sent <= self.sent
                and (trial.unpriced != self.unpriced or trial.cost <= self.cost))


def eligible(recipe, facts, skill):
    """Colour thresholds belong to the catalogue, even for a recipe read in game."""
    levels = facts.get("levels")
    names = (recipe.get("name"), recipe.get("category"), facts.get("recipe_name"), facts.get("name"))
    return bool(levels and levels[0] <= skill < levels[2]
            and not any("transmut" in (name or "").lower() for name in names)
            and facts.get("item") and facts.get("reagents")
            and all(n > 0 for _, n in facts["reagents"]))


def _end(steps, pick, skill):
    """Stay before the next chosen craft and never displace this craft with itself."""
    end = min(pick.ends, steps[-1]["to"])
    for step in steps:
        if step["to"] > skill and (step.get("pick") or step["makes"] == pick.entry["makes"]):
            return min(end, step["from"])
    return end


def choose(steps, start, own, bought, candidates, demand):
    """Return one prefix. Try shorter ranges in order, as intermediate yields round in batches."""
    steps = [s for s in steps if s["kind"] != "extra" and s["to"] > start]
    if not steps or steps[0].get("pick"):
        return []
    stock, skill = Counter(own), start
    used, baseline = [], None
    for pick in sorted(candidates, key=lambda p: (p.ends, p.entry["craft"])):
        if pick.entry["makes"] == steps[0]["makes"]:
            continue
        inputs = {k: n for k, n in pick.entry["reagents"].items() if k not in bought}
        available = min((stock[k] // n for k, n in inputs.items()), default=0)
        end = min(_end(steps, pick, skill), skill + available)
        for high in range(end, skill, -1):
            count = preferred.crafts(pick, skill, high)
            if count > available:
                continue
            if baseline is None:
                baseline = demand([])
            block = replace(pick, learn=skill, limit=high)
            trial = demand([*used, block])
            if baseline.allows(trial):
                used.append(block)
                stock.subtract({k: n * count for k, n in inputs.items()})
                skill, baseline = high, trial
                break
    return used
