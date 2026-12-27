"""What training costs a character, whether they can pay for it, and who could send the rest."""
from functools import partial
from typing import NamedTuple

from forever_app.saved import altdata
from forever_altstatus import todo
from forever_altstatus.professions import training
from forever_altstatus.purses import Purses
from forever_app.equipment import gearplan, heldgear
from forever_app.professions import skillup, whatstraining
from forever_app.quests import voidquest

KINDS = todo.SPELLS, todo.RANK          # what a trainer asks gold for


def missing(bill):
    """", 62s short, Bram can send it", or nothing."""
    return ("" if not bill.short else ", %s short" % altdata.coin(bill.short)) + (
        ", %s can send it" % bill.sender if bill.sender else "")


def cut(app, who):
    """The percentage off at their class trainers, for their standing with the faction."""
    row = app.by_name[who]
    side = "Horde" if row["race"] in gearplan.HORDE_RACES else "Alliance"
    return 10 if whatstraining.discount(app.trainer_data or {}, row["class"].upper(), side, app.reps.get(who, {})) else 0


def spell_fees(app, who):
    """For every spell the class trainer has for them now. What has no known price isn't counted."""
    groups = voidquest.training(app.by_name[who], app.trainer_data)
    entries = [e for e in groups["now"] if isinstance(e, tuple)]
    return whatstraining.total(entries, groups.get("lessons", {}), cut(app, who))[0]


def rank_fee(app, profession, maximum):
    """For the next rank of a profession. A book or a quest has no trainer's fee."""
    name = training.NEXT_RANK[maximum][0]
    if (profession, name) in training.RANK_BOOKS or (profession, name) in training.RANK_QUESTS:
        return 0
    return skillup.rank_fee(skillup.load(app.game_addons), profession, maximum) or 0


def fee(app, task):
    """What one line of the to-do list costs in copper, for those of KINDS. A rank is as pressing as the maximum they
    have now."""
    return spell_fees(app, task.who) if task.kind == todo.SPELLS else rank_fee(app, task.about, int(task.pressing))


class Budget(NamedTuple):
    """The training in the to-do list, with what it costs and who pays."""
    purses: Purses
    costs: dict                 # (character, the line's key) -> copper
    first: dict                 # character -> the key of their topmost line that costs anything

    def words(self, task):
        """After the name of a line: ": 5s". The first one of a character has their total too, with what is missing."""
        cost = self.costs.get((task.who, task.key))
        if not cost:
            return ""
        text = ": " + altdata.coin(cost)
        if self.first[task.who] != task.key:
            return text
        bill = self.purses.bills[task.who]
        return text + ("" if bill.cost == cost else "  ·  %s in all" % altdata.coin(bill.cost)) + missing(bill)

    def total(self, who):
        """"30s, 27s 93c short, Ada can send it" for everything they can learn now, or nothing."""
        bill = self.purses.bills.get(who)
        return altdata.coin(bill.cost) + missing(bill) if bill else ""

    def spells(self, who, cost):
        """What to say on the training page, where `cost` is for the spells alone: (after it, on a line of its own)."""
        if (who, todo.SPELLS) not in self.costs:
            return missing(self.purses.quote(who, cost)), ""
        bill = self.purses.bills[who]
        return (missing(bill), "") if bill.cost == cost else ("", "With their profession ranks: %s\n" % self.total(who))


NOTHING = Budget(Purses({}, (), {}, lambda _who: ()), {}, {})           # before the characters are read


def budget(app, tasks, savings):
    """Everyone's `savings` and what the lines `tasks` cost, from the top of the to-do list down."""
    costs = {(task.who, task.key): cost for task in tasks if (cost := fee(app, task))}
    first, totals = {}, {}
    for (who, key), cost in costs.items():
        first.setdefault(who, key)
        totals[who] = totals.get(who, 0) + cost
    gold = {who: row["copper"] or 0 for who, row in app.by_name.items()}
    return Budget(Purses(gold, savings, totals, partial(heldgear.family, app)), costs, first)
