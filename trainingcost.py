"""What training costs a character, whether they can pay for it, and who could send the rest."""
from typing import NamedTuple

import altdata
from forever_altstatus.professions import training
import gearplan
import heldgear
import skillup
import voidquest
import whatstraining


class Bill(NamedTuple):
    """A price against what the character has."""
    cost: int                   # copper
    short: int = 0
    sender: str = ""            # who could send what is missing

    def words(self):
        """After the name of the task: ": 1g 85s, 62s short, Bram can send it"."""
        if not self.cost:
            return ""
        return ": " + altdata.coin(self.cost) + self.missing()

    def missing(self):
        return ("" if not self.short else ", %s short" % altdata.coin(self.short)) + (
            ", %s can send it" % self.sender if self.sender else "")


def cut(app, who):
    """The percentage off at their class trainers, for their standing with the faction."""
    row = app.by_name[who]
    side = "Horde" if row["race"] in gearplan.HORDE_RACES else "Alliance"
    return 10 if whatstraining.discount(app.trainer_data or {}, row["class"].upper(), side, app.reps.get(who, {})) else 0


def against_purse(app, who, cost):
    short = max(0, cost - (app.by_name[who]["copper"] or 0))
    # Whoever has the most left after their own training.
    able = [w for w in heldgear.family(app, who) if (app.by_name[w]["copper"] or 0) >= short] if short else ()
    return Bill(cost, short, max(able, key=lambda w: app.by_name[w]["copper"] - spell_fees(app, w), default=""))


def spell_fees(app, who):
    """For every spell the class trainer has for them now. What has no known price isn't counted."""
    groups = voidquest.training(app.by_name[who], app.trainer_data)
    entries = [e for e in groups["now"] if isinstance(e, tuple)]
    return whatstraining.total(entries, groups.get("lessons", {}), cut(app, who))[0]


def spells(app, who):
    return against_purse(app, who, spell_fees(app, who))


def rank(app, who, profession, maximum):
    """For the next rank of a profession. A book or a quest has no trainer's fee."""
    name = training.NEXT_RANK[maximum][0]
    if (profession, name) in training.RANK_BOOKS or (profession, name) in training.RANK_QUESTS:
        return Bill(0)
    return against_purse(app, who, skillup.rank_fee(skillup.load(app.game_addons), profession, maximum) or 0)
