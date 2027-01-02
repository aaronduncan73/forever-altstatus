"""What the next few levels bring a character: spells and what they cost, dungeons, profession ranks and better gear."""
from collections import defaultdict
from functools import partial

from forever_app.saved import altdata
from forever_altstatus.professions import training
from forever_altstatus.quests.experience import MAX_LEVEL
from forever_altstatus.wording import plural
from forever_app.characters import trainingcost
from forever_app.professions import whatstraining
from forever_app.quests import voidquest

AHEAD = 10                      # levels
PIECES = 3                      # of better gear for one level


class ComingUp:
    """The Next levels page of the details panel."""

    def __init__(self, app):
        self.app = app
        app.commands.add("next-levels", "What the next levels bring", lambda: self.open(app.panel.detail_who()),
                         aliases=("level up", "coming up", "ahead"), enabled=lambda: bool(app.panel.detail_who()))

    def open(self, who):
        panel, row = self.app.panel, self.app.by_name.get(who)
        if not row:
            return
        text = panel.detail_window(("ahead", who), "Next levels", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        level = row["level"]
        parts = [("What the next levels bring %s\n" % who, "head")]
        if level >= MAX_LEVEL:
            panel.rich_text(text, [*parts, ("They are at the level cap.\n", "dim")])
            return
        news = defaultdict(list)
        self.dungeons(news, who, level)
        self.ranks(news, who, level)
        checked = self.gear(news, who, level)
        cost = self.spells(news, who, level)
        last = min(MAX_LEVEL, level + AHEAD)
        open_now = self.app.characters_tab.class_quests.next_levels(news, who, AHEAD)
        if cost:
            parts.append(("Spells up to level %d cost %s in all. They have %s.\n" % (
                last, altdata.coin(cost), altdata.money(row["copper"] or 0)), ""))
        if open_now:
            parts += [("\nOpen now\n", "sub"), *open_now]
        for at in range(level + 1, last + 1):
            if news[at]:
                parts.append(("\nLevel %d\n" % at, "sub"))
                parts += news[at]
        if not any(news.values()) and not open_now:
            parts.append(("Nothing is known for levels %d to %d.\n" % (level + 1, last), "dim"))
        if not checked:
            parts.append(("\nPress Find upgrades on Equipment to add better gear they could soon wear.\n", "dim"))
        panel.rich_text(text, parts)

    # ---- What there is: each adds lines under the level it comes at ----------------------
    def spells(self, news, who, level):
        """-> what all of them cost."""
        groups = voidquest.training(self.app.by_name[who], self.app.trainer_data)
        by_level, cut, everything = defaultdict(list), trainingcost.cut(self.app, who), 0
        for entry in groups.get("later", ()):
            if level < entry[1] <= level + AHEAD:
                by_level[entry[1]].append(entry)
        for at, entries in by_level.items():
            cost, _unpriced = whatstraining.total(entries, groups["lessons"], cut)
            everything += cost
            news[at] += [("\t", ""), ("%s to train" % plural(len(entries), "spell"), "",
                                      ("call", partial(self.app.panel.open_training, who))),
                         ("   %s\n" % altdata.coin(cost) if cost else "\n", "dim")]
        return everything

    def dungeons(self, news, who, level):
        index, links = self.app.dungeons_tab.index, self.app.links
        for e in index.dungeon_list():
            _enter, low, high = e["levels"]
            if level < low <= level + AHEAD and index.can_enter(e, who):
                news[low] += [("\t", ""), links.instance(e["name"], e["name"], who=who),
                              ("  recommended for %d to %d\n" % (low, high), "dim")]

    def ranks(self, news, who, level):
        for profession, (rank, maximum) in sorted((self.app.prof_rows.get(who) or {}).items()):
            step = training.rank_step(profession, maximum)
            if step and level < step[2] <= level + AHEAD:
                news[step[2]] += [("\t%s %s" % (step[0], profession), ""), ("  %s\n" % (
                    "the skill is there" if rank >= step[1] else "needs skill %d, they have %d" % (step[1], rank)), "dim")]

    def gear(self, news, who, level):
        """Better things that wait for a level, from the search the Equipment tab makes. -> whether it was made"""
        gear = self.app.gear_tab
        rows = gear.planner.results.get((who, gear.role_for(who, self.app.by_name[who]["class"]), gear.levels_ahead()))
        for r in rows[0] if rows else ():
            at = r["info"].get("req") or 0
            mine = [s for s in r["sources"] if s["kind"] in ("held", "quest") or s["kind"] == "crafted" and s.get("known", True)]
            if not mine or not r.get("best", True) or not level < at <= level + AHEAD:
                continue
            if sum(1 for part in news[at] if part[1] == "gain") < PIECES:
                news[at] += [("\t", ""), (self.app.panel.item_name(r["item"]), "", ("item", r["item"])), ("  +%.1f" % r["gain"], "gain"),
                             ("  %s\n" % gear.source_text(mine[0]), "dim")]
        return bool(rows)
