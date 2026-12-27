"""The Progress page: what each character gained this week or month, and the file it is worked out from."""
import datetime as dt
from functools import partial
import os
import time

from forever_app.program import errlog
from forever_app.saved import charread
from forever_altstatus.saved import golddays, progress
from forever_app.program import ownfiles, safefile
from forever_app.window import theme

FILE = "progress.json"
SPANS = (("Today", 1), ("7 days", 7), ("30 days", 30))


def path():
    return os.path.join(ownfiles.HERE, FILE)


class ProgressBook:
    """Own the records and their page."""

    def __init__(self, app):
        self.app = app
        self.read, self.days = None, 7
        self.last = {}                            # {owner: State} at the last read, for `news`
        app.commands.add("progress", "Progress this week", self.open, aliases=("gold", "gained", "history"))

    # ---- The file ---------------------------------------------------------------------
    def keep(self):
        """Add how everyone was at their last logout, once each time the saved data is read."""
        if self.read is self.app.loaded:
            return
        self.read = self.app.loaded
        self.last = {self.app.who.char_key(who): self.state(who) for who in self.app.by_name}
        book = self.stored()
        new = dict(book)
        for who in self.app.by_name:
            owner = self.app.who.char_key(who)
            new[owner] = progress.added(book.get(owner, []), self.state(who))
        if new != book:
            safefile.write_json(path(), progress.document(new))

    @staticmethod
    def stored():
        return progress.valid(safefile.load(path()))

    def state(self, who):
        row = self.app.by_name[who]
        now = time.time()
        return progress.State(int(now if row.get("online") else now - (row["offline_seconds"] or 0)), row["level"] or 1,
                              round(row["xp_pct"] or 0, 1), row["copper"] or 0, int(row["played"] or 0),
                              {name: rank for name, (rank, _most) in (self.app.prof_rows.get(who) or {}).items()})

    def news(self):
        """One phrase for each character who did something since the read before this one. `keep` ends that."""
        found = []
        for who in self.app.by_name:
            then, now = self.last.get(self.app.who.char_key(who)), self.state(who)
            words = progress.news(progress.Gain(then, now, None, then.level)) if then else ""
            if words:
                found.append("%s: %s" % (who, words))
        return found

    # ---- The page ---------------------------------------------------------------------
    def first(self):
        """The first day that counts. "Today" starts at midnight."""
        return dt.date.today() - dt.timedelta(days=self.days - 1)

    def gains(self):
        """{character: Gain} for the characters shown."""
        book, ups = self.stored(), self.app.loaded.get("levels", {})
        start = int(dt.datetime.combine(self.first(), dt.time()).timestamp())
        found = {who: progress.gain(book.get(self.app.who.char_key(who), []), start, (ups.get(who) or {}).get("rows"))
                 for who in self.app.who.visible()}
        return {who: g for who, g in found.items() if g}

    def show(self, days):
        """The same page for another span, in place of the one on show."""
        self.days = days
        stack = self.app.panel.nav["stack"]
        if stack and stack[-1].key == ("progress",):
            stack.pop()
        self.open()

    def open(self):
        text = self.app.panel.detail_window(("progress",), "Progress", self.open)
        if text is None:
            return
        try:
            self.keep()
        except (OSError, ValueError):
            errlog.note()
        gains = self.gains()
        parts = [("Progress\n", "head")]
        for title, days in SPANS:
            parts += [(title, "sub" if days == self.days else "link", None if days == self.days else ("call", partial(self.show, days))),
                      ("     ", "")]
        parts.append(("\n", ""))
        total = golddays.total(gains, self.app.loaded.get("gold_days", ()), self.first())
        self.together(parts, gains, total)
        busy = sorted((w for w, g in gains.items() if g.any), key=lambda w: (-gains[w].levels, -gains[w].played, w))
        for who in busy:
            self.one(parts, who, gains[who])
        idle = [w for w in gains if w not in busy]
        if idle:
            parts += [("\nNo change\n", "sub"), (", ".join(idle) + "\n", "dim")]
        late = [g.since for g in gains.values() if g.since]
        if late:
            parts.append(("\nThe first record is from %s, so gold, skills and time played count from then. Levels go "
                          "further back where the companion addon noted them.%s\n" % (
                              self.when(min(late)), " So does everyone's gold together, which is Alts Forever's count."
                              if total.kept else ""), "directions"))
        parts.append(("\nEach character counts up to their last logout. Gold sent between your characters evens out in the total.\n",
                      "directions"))
        self.app.panel.rich_text(text, parts)

    @staticmethod
    def when(at):
        day = at if isinstance(at, dt.date) else progress.day(at)
        return day.strftime("%d %b").lstrip("0")

    @staticmethod
    def gold(copper):
        return ("+" if copper > 0 else "-") + theme.money(abs(copper))

    def together(self, parts, gains, total):
        gold = total.gold
        levels, played = sum(max(0, g.levels) for g in gains.values()), sum(g.played for g in gains.values())
        parts.append(("\nTogether\n", "sub"))
        parts.append(("\tGold\t", "dim"))
        parts.append((self.gold(gold) if gold else "no change", "gain" if gold > 0 else "bad" if gold < 0 else ""))
        parts.append((" since " + self.when(total.since) if total.since else "", "dim"))
        parts.append(("  ·  %s now\n" % theme.money(sum(g.now.gold for g in gains.values())), "dim"))
        parts += [("\tLevels\t", "dim"), ("%.1f\n" % levels if levels else "no change\n", "gain" if levels else ""),
                  ("\tPlayed\t", "dim"), (charread.dur(played) + "\n", "")]

    def one(self, parts, who, gain):
        parts += [("\n", ""), (who, "link", ("char", who)), ("\n", "")]
        if gain.levels > 0:
            whole = gain.now.level - gain.first_level
            parts += [("\tLevel\t", "dim"), (("%d to %d" % (gain.first_level, gain.now.level) if whole else "%d" % gain.now.level), "gain"),
                      ("  ·  +%.1f level%s\n" % (gain.levels, "" if round(gain.levels, 1) == 1 else "s") if gain.exact else "\n", "dim")]
        if gain.gold:
            parts += [("\tGold\t", "dim"), (self.gold(gain.gold), "gain" if gain.gold > 0 else "bad"),
                      ("  ·  %s now\n" % theme.money(gain.now.gold), "dim")]
        for name, before, now in gain.skills:
            parts += [("\t%s\t" % name if len(name) < 11 else "\t%s  " % name, "dim"),
                      ("%d to %d\n" % (before, now) if before else "learned, now %d\n" % now, "gain")]
        if gain.played:
            parts += [("\tPlayed\t", "dim"), (charread.dur(gain.played) + "\n", "")]
