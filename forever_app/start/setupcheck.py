"""Setup check: what to do, what works, and what was found of each addon and each character."""
from collections import defaultdict
import datetime as dt
from functools import partial
import os

from forever_app.start.addonhelp import MISSING, OWN, fix
from forever_app.saved.addonsource import installed
from forever_app.saved.altdata import BUCKETS
from forever_app.start import capabilities, companion
from forever_altstatus.wording import listed, plural
from forever_app.panel import panelpages
from forever_app.window import theme

STATES = {"Ready": ("✓ Ready", "gain"), "Partial": ("~ Partial", "sub"), "Missing": ("– Missing", "bad")}
FEW = 3         # as many names fit on the line itself
PARTS = (("professions", "prof_rows"), ("recipes", "recipes"), ("reputations", "reps"), ("bags", "bags"), ("weapon skills", "skills"))


class SetupCheck:
    """Own the page and which of its lines are unfolded."""

    def __init__(self, app):
        self.app, self.unfolded = app, set()

    def open(self):
        text = self.app.panel.detail_window(("setup",), "Setup check", self.open, refresh=True, after=panelpages.in_place)
        if text is None:
            return
        text.tag_configure("cap", tabs=(self.app.layout.px(184),), spacing1=theme.dense(6), font=theme.font(0, True))
        addons, rows, asked, steps = self.look()
        self.app.panel.rich_text(text, [("Setup check\n", "head"), *self.to_do(asked, steps), *self.recording_health(), *self.features(rows),
                                        *self.found(addons, asked), *self.characters(), *self.sources()])
        text.focus_set()

    def recording_health(self):
        for report in self.app.loaded.get("diagnostics", ()):
            heading = f"Companion {report['addon']} · game {report['game']}"
            lines = [heading]
            yield "\n" + heading + "\n", "sub"
            for e in report["errors"]:
                when = e.get("last") or e.get("at", 0)
                stamp = dt.datetime.fromtimestamp(when).strftime("%Y-%m-%d") if 0 < when < 4102444800 else "Unknown date"
                line = f"{stamp} · {e['job']} ({e['count']}) · {e['message']}"
                lines.append(line)
                yield line + "\n", "bad"
            if report["off"]:
                yield f"Switched off in the game: {', '.join(report['off'])}. Type /fas options there to change that.\n", "dim"
            if report["errors"]:
                yield "Copy diagnostic report\n", "link", ("call", partial(self.copy_report, "\n".join(lines)))
            else:
                yield "No recorded errors.\n", "dim"

    def copy_report(self, value):
        self.app.root.clipboard_clear()
        self.app.root.clipboard_append(value)

    def look(self):
        """(the game's folder of addons, what each feature can work from, the addons and the steps in the game that are missing)"""
        addons = companion.addons_dir(self.app.sv_dir)
        rows = capabilities.rows(addons, self.app.loaded, self.app.by_name, self.app.trainer_data)
        asked, steps = capabilities.to_do(rows)
        if fix(self.app, OWN).button:
            asked.setdefault(OWN, [])
        return addons, rows, asked, steps

    def welcome(self):
        """It opens by itself for somebody who has just started, with nothing but what fills these tabs."""
        text = self.app.panel.detail_window(("welcome",), "Welcome", self.welcome, refresh=True, after=panelpages.in_place)
        if text is None:
            return
        addon, steps = fix(self.app, OWN), self.look()[-1]
        first = []
        if addon.button:
            first += [(addon.button, "link", ("call", addon.run)),
                      ("\n    The companion addon notes everything about your characters for this program.\n", "dim")]
        if capabilities.ONCE in steps:
            first += [("In the game, type /reload. Then log each character in and out once.\n", ""),
                      ("    The game saves a character at logout, and this window follows by itself.\n", "dim")]
        self.app.panel.rich_text(text, [
            ("Welcome\n", "head"), ("These are your characters, as the game last saved them.\n", ""),
            *([("\nTo do first\n", "sub"), *first] if first else []), ("\nWhenever you like\n", "sub"),
            ("Setup check", "link", ("call", self.open)),
            ("\n    What works already, and what other addons would add. It is always in the Help menu.\n", "dim"),
            ("Help", "link", ("call", self.app.help.toggle)), ("\n    What each tab is for, and what you can do there (F1).\n", "dim")])
        self.app.settings["setup_shown"] = True
        self.app.settings.setdefault("update_offers", "weekly")     # View > Settings has it, for who wants every version
        self.app.saving.persist_settings()
        text.focus_set()

    # ---- What to do, and what works ---------------------------------------------------
    def to_do(self, asked, steps):
        """Each missing addon once, with everything it is for. Then what is left to do in the game."""
        if not asked and not steps:
            return [("Everything it can use is there.\n", "gain")]
        parts = [("\nTo do\n", "sub")]
        for addon, titles in asked.items():
            help_with = fix(self.app, addon)
            what = "The companion addon." if addon == OWN else ""
            why = help_with.words if help_with.words != MISSING else ""
            words = filter(None, (what, why, "For %s." % listed(titles) if titles else ""))
            parts += [(help_with.button, "link", ("call", help_with.run)) if help_with.button else (capabilities.BY_FOLDER[addon].name, ""),
                      ("\n    %s\n" % " ".join(words), "dim")]
        for step, titles in steps.items():
            parts += [(step + "\n", ""), ("    For %s.\n" % listed(titles), "dim")]
        return parts

    def features(self, rows):
        parts = [("\nWhat works\n", "sub")]
        for row in rows:
            parts += [(row.title + "\t", "cap"), STATES[row.state], ("\n", "")]
            if row.state != "Missing":
                parts += [(row.source + ". ", "dim"), *self.without(row), ("\n", "")]
        return parts

    def without(self, row):
        """Who nothing is known of. A long list stays folded until it is asked for."""
        if not row.gaps:
            return []
        long, unfolded = len(row.gaps) > FEW, row.title in self.unfolded
        link = [(" Hide" if unfolded else " Show", "link", ("call", partial(self.unfold, row.title)))] if long else []
        if long and not unfolded:
            return [("Not yet for %d characters." % len(row.gaps), "dim"), *link]
        accounts = defaultdict(list)
        for account, who in row.gaps:
            accounts[account].append(who)
        return [("Not yet for %s." % "; ".join((account + ": " if self.app.combined else "") + listed(names)
                                               for account, names in accounts.items()), "dim"), *link]

    def unfold(self, title):
        y = self.app.panel.drawer_scroll()[0]
        self.unfolded.symmetric_difference_update({title})
        self.open()
        self.app.panel.drawer_scroll("moveto", y)

    # ---- What was found ---------------------------------------------------------------
    def saved(self, file):
        """When the game last wrote this addon's file, for each account that has one."""
        return [(account + " " if self.app.combined else "") + dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d %b %H:%M")
                for account, folder in self.app.folders if os.path.isfile(path := os.path.join(folder, file))]

    def found(self, addons, asked):
        """The addons it reads, then the ones that aren't there. A missing one is named once, so not if it is under To do."""
        here, missing = [("\nAddons\n", "sub")], []
        for addon in capabilities.ADDONS:
            there, saved = installed(addons, addon.folder), self.saved(addon.saved) if addon.saved else []
            if not there and addon.folder in asked:
                continue
            if there or saved:
                state = ("✓ found", "gain") if there and (saved or not addon.saved) else (
                    ("nothing saved yet", "dim") if there else ("only what it saved earlier", "dim"))
                here += [(addon.name + "\t", "cap"), state, ("\n", "")]
                here.append((addon.gives + (" Saved %s." % ", ".join(saved) if saved else "") + "\n", "dim"))
            elif addon.need != "Older":
                missing += [(addon.name, "link", ("url", addon.page)) if addon.page else (addon.name, ""),
                            ("\n    " + addon.gives + "\n", "dim")]
        return [*here, *([("\nNot installed\n", "sub"), *missing] if missing else [])]

    def characters(self):
        app = self.app
        parts = [("\nCharacters\n", "sub"), ("Log each character in and out once after installing an addon.\n", "dim")]
        places = defaultdict(lambda: defaultdict(set))
        for row in app.items:
            places[row["character"]][row.get("source") or "?"].add(row["where"])
        for name in app.order:
            when = dt.datetime.fromtimestamp(app.gear_tab.logout_time(name)).strftime("%d %b %Y")
            without = [words for words, data in PARTS if not getattr(app, data).get(name)]
            parts += [("%s (%d)" % (name, app.by_name[name]["level"]), "cap"), ("  ·  %s" % when, "dim"),
                      ("  ·  nothing yet for %s\n" % listed(without) if without else "  ·  ✓\n", "sub" if without else "gain")]
            counts = app.loaded.get("completion_sources", {}).get(name, {})
            done = len(app.loaded.get("completed", {}).get(name, ()))
            by = ", ".join("%s %s" % (source, f"{count:,}") for source, count in sorted(counts.items()))
            parts.append(("    %s\n" % ("%s done (%s)" % (plural(done, "quest"), by) if counts else "No completed quests recorded yet"), "dim"))
            if places[name]:
                parts.append(("    %s\n" % "; ".join("%s from %s" % (listed([b for b in BUCKETS if b in kinds]), source)
                                                    for source, kinds in sorted(places[name].items())), "dim"))
        return parts

    def sources(self):
        parts, age = [], self.app.auctions.age()
        if age:
            parts += [("\nAuction prices\n", "sub"), ("%s%s. Usual prices are the median of the daily lows in the 7 days up to it.\n" % (
                age[0].upper(), age[1:]), "dim")]
        parts.append(("\nReading from\n", "sub"))
        parts += [(path + "\n", "dim") for _account, path in self.app.folders]
        return [*parts, ("Choose WoW folder…", "link", ("call", partial(self.app.commands.run, "folder"))), ("\n", "")]
