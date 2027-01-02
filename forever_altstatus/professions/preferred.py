"""Crafts a player would rather level with: how long each stays in a plan, and where it fits."""
from dataclasses import dataclass
import math
import re

# How long a craft stays preferred: (saved word, words for a menu, index of the level that ends it)
SPANS = (("orange", "while orange", 1), ("yellow", "while orange or yellow", 2), ("grey", "until grey", 3))
USUAL = "yellow"
END = {word: index for word, _label, index in SPANS}
TURNS = {"orange": "yellow", "yellow": "green", "grey": "grey"}       # what a craft becomes when its span ends
LABEL = {word: label for word, label, _index in SPANS}

# The chance of a skill point by colour. Checked against the craft counts of the levelling
# guides: 195 to 235 with a potion that turns green at 230 comes to 62, and the guide says 67.
CHANCE = (1.0, .75, .25, 0.0)

BAG = re.compile(r"\b(bag|pack|backpack)$", re.I)
# Bags for one kind of thing, and those that wait days for each piece of cloth.
SPECIAL = re.compile(r"\b(felcloth|soul|herb|cenari|enchant\w*|mooncloth|bottomless|quiver|ammo)\b", re.I)


@dataclass(frozen=True)
class Pick:
    """One preferred craft, ready for a plan."""
    entry: dict         # a route step without its range or count
    levels: tuple       # orange, yellow, green, grey
    learn: int          # the skill it can be made from
    until: str = USUAL
    cost: float = 0.0   # materials for one, to settle a tie
    limit: int | None = None  # an earlier stop when only part of the range is affordable

    @property
    def ends(self):
        end = self.levels[END[self.until]]
        return end if self.limit is None else min(end, self.limit)

    def chance(self, skill):
        _, yellow, green, grey = self.levels
        return CHANCE[0 if skill < yellow else 1 if skill < green else 2 if skill < grey else 3]

    def fits(self, skill):
        return self.learn <= skill < self.ends


def is_bag(name):
    return bool(BAG.search(name) and not SPECIAL.search(name))


def best(picks, skill):
    """The pick for the next point: the likeliest to give it, then the cheapest."""
    fitting = [p for p in picks if p.fits(skill)]
    return min(fitting, key=lambda p: (-p.chance(skill), p.cost, p.entry["craft"])) if fitting else None


def crafts(pick, low, high):
    """About how many are needed to get from one skill to another."""
    return math.ceil(sum(1 / pick.chance(skill) for skill in range(low, high)) - 1e-9)


def _runs(low, high, picks, start):
    """[(from, to, pick or None)] covering low to high."""
    runs = []
    for skill in range(low, high):
        pick = best(picks, skill) if skill >= start else None
        if runs and runs[-1][2] is pick:
            runs[-1][1] = skill + 1
        else:
            runs.append([skill, skill + 1, pick])
    return runs


def _part(step, low, high):
    """The part of a guide's step from low to high, with its share of the crafts."""
    if (low, high) == (step["from"], step["to"]):
        return step
    share = (high - low) / (step["to"] - step["from"])
    return dict(step, **{"from": low, "to": high, "crafts": math.ceil(step["crafts"] * share)})


def rework(steps, picks, start):
    """The steps with the picks in place of the guide's own from `start` on. Every point stays covered."""
    out = []
    for step in steps:
        if step.get("tool"):
            out.append(step)
            continue
        for low, high, pick in _runs(step["from"], step["to"], picks, start):
            if pick is None:
                out.append(_part(step, low, high))
            elif out and out[-1].get("pick") is pick:        # it carries on across the guide's own boundary
                first = out[-1]["from"]
                out[-1] = dict(out[-1], to=high, crafts=crafts(pick, first, high))
            else:
                out.append(dict(pick.entry, kind="step", pick=pick, crafts=crafts(pick, low, high),
                                **{"from": low, "to": high}))
    return out
