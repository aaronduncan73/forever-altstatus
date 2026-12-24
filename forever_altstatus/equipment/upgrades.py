"""Score an equipment search, given the character's read and scoring policies."""
from collections import defaultdict
from dataclasses import dataclass

from .slots import SLOT_LABEL, Worn


def ranked_places(rows):
    """Each source contributes at most one item per slot, before display limits."""
    places = {}
    for row in rows:
        if not row["best"]:
            continue
        for source in row["sources"]:
            if source["kind"] in ("worn", "held"):
                continue
            key = source["kind"], source["name"]
            place = places.setdefault(key, dict(kind=key[0], name=key[1], detail=source, slots={}))
            slots = place["slots"]
            sid = row["slot_id"]
            slots[sid] = max(slots.get(sid, 0), row["gain"])
    for place in places.values():
        place["total"] = sum(place["slots"].values())
        place["count"] = len(place["slots"])
    return sorted(places.values(), key=lambda p: -p["total"])


def limit_rows(rows, per_slot):
    if per_slot is None:
        return rows
    kept, counts = [], defaultdict(int)
    for row in rows:
        sid = row["slot_id"]
        counts[sid] += 1
        if counts[sid] <= per_slot:
            kept.append(row)
    return kept


@dataclass
class Candidate:
    item: int
    info: dict
    sources: list
    worn_in: set
    factors: dict
    gains: dict

    @classmethod
    def from_options(cls, item, info, sources, here, options, factor):
        factors = {sid: factor(sid, info) for sid, _, _ in options}
        gains = {sid: delta * factors[sid] for sid, delta, _ in options if factors[sid]}
        return cls(item, info, sources, here, factors, gains)

    def penalised(self, sid, weighted, hands):
        if self.factors[sid] != 1:
            return True
        gain = self.gains[sid]
        if gain <= weighted:
            return False
        hand = "main" if sid == 16 else "off"
        return any(h["gain"] == gain and h["gain"] != h["raw_gain"] and h["key"].startswith(hand)
                   for h in hands or ())

    def row(self, option, worn, best_slot, hands):
        sid, direct, base = option
        weighted = direct * self.factors[sid]
        gain = self.gains[sid]
        replaced = worn.info.get(sid)
        return {
            "item": self.item, "slot_id": sid, "slot": SLOT_LABEL.get(sid, "?"), "gain": gain,
            "direct_gain": weighted, "raw_gain": direct,
            "not_preferred": self.penalised(sid, weighted, hands),
            "pct": (gain / base * 100) if base >= 3 and gain == weighted else None,
            "info": self.info, "replaces": worn.items.get(sid), "base": base,
            "replaces_info": replaced, "replaces_random": bool(replaced and replaced["random"]),
            "best": sid == best_slot,
            "swap_from": SLOT_LABEL.get(min(self.worn_in)) if self.worn_in else None,
            "hands": hands, "sources": self.sources}


class Comparison:
    """Evaluate candidates against one equipment snapshot without altering it."""

    def __init__(self, equipped, links, lookup, score, wearable, factor, dual):
        self.links = links
        self.lookup = lookup
        self.wearable = wearable
        self.factor = factor
        self.worn = Worn(equipped, lambda item, sid: lookup(item, links.get(sid)), score, dual)

    def evaluate(self, found, min_gain, per_slot):
        candidates = dict(found)
        for sid in (16, 17):
            item = self.worn.items.get(sid)
            if item:
                candidates.setdefault(item, [])
        rows = []
        for item, sources in candidates.items():
            rows.extend(self.rows(item, sources, min_gain))
        rows.sort(key=lambda r: -r["gain"])
        return limit_rows(rows, per_slot), ranked_places(rows), self.worn.current

    def rows(self, item, sources, min_gain):
        here = self.worn.positions.get(item, set())
        if here and not here & {16, 17}:
            return  # Never suggest moving a ring or trinket to its twin slot.
        if here:
            sources = list(sources) + [dict(kind="worn", name="Worn now",
                                            slot=SLOT_LABEL.get(min(here), "?"))]
        info = self.lookup(item, self.links.get(min(here)) if here else None)
        if not info or not info["slot"] or not self.wearable(info):
            return
        options = self.worn.options(info)
        candidate = Candidate.from_options(item, info, sources, here, options, self.factor)
        gains = candidate.gains
        if not gains:
            return
        hands = self.apply_swaps(candidate)
        best = max(gains, key=gains.get)
        for option in options:
            sid = option[0]
            if sid in gains and gains[sid] >= min_gain and sid not in here:
                yield candidate.row(option, self.worn, best, hands)

    def apply_swaps(self, candidate):
        """Moving a weapon needs both destination slots to pass preferences."""
        scenarios = []
        for scenario in self.worn.swaps(candidate.info, candidate.worn_in):
            sid = 16 if scenario["key"].startswith("main") else 17
            factor = candidate.factors.get(sid, 0)
            if scenario["key"].endswith("+move"):
                factor = min(factor, self.factor(33 - sid, self.worn.info[sid]))
            if factor:
                adjusted = scenario["gain"] * factor
                scenarios.append(dict(scenario, raw_gain=scenario["gain"], gain=adjusted))
                candidate.gains[sid] = max(candidate.gains[sid], adjusted)
        return sorted(scenarios, key=lambda s: -s["gain"]) or None
