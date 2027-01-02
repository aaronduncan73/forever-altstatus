"""The Characters tab: the list of everyone, and the alerts above it."""
from forever_app.legacy import legacy
from forever_app.characters import session
from forever_app.saved import accounts, charread, levelling
from forever_app.start import companion
from forever_app.window import theme
import tkinter as tk
from forever_app.maps import travel
from forever_app.quests import voidquest
from forever_app.saved.altdata import BAGS_WARN_FREE, SECONDARY, money
from forever_altstatus.saved.mail import MAIL_WARN_DAYS, ran_out
from forever_altstatus.professions.training import next_rank
from forever_altstatus.wording import part
from functools import partial
from tkinter import ttk
from forever_app.characters.alerts import STALE_SECONDS, Actions, AlertCells, Known, char_alerts, found, summary_alerts
from forever_app.start import companionnotice
from forever_altstatus import bagsize, todo
from forever_app.characters.classquests import ClassQuests
from forever_app.characters.comingup import ComingUp
from forever_app.characters.flightgaps import FlightGaps
from forever_ui import textlinks
from forever_app.characters.progressui import ProgressBook
from forever_app.characters.todolist import CLOSED, TodoList
from forever_app.window import widgets


COMPACT_HIDES = ("Race", "Full in", "To level", "Played", "XP", "Offline")      # least useful first


def narrow_hides(floors, hidden, room):
    """The columns to leave out so that the rest fit into `room`. `floors`: column -> the least it needs."""
    hidden = set(hidden)
    for name in COMPACT_HIDES:
        if sum(width for column, width in floors.items() if column not in hidden) <= room:
            break
        hidden.add(name)
    return hidden


def rests_slowly(row):
    """True while rested XP builds at a quarter of the speed: they logged out away from an inn or city."""
    return bool(row.get("rest_full_seconds")) and not row.get("rested_logout") and not row.get("online")


def rested(row):
    """The Rested cell."""
    if row["rest_pct_est"] is None:
        return "-"
    return "%.0f%%%s" % (row["rest_pct_est"], " slow" if rests_slowly(row) else "")


def rest_lines(row):
    """Rested XP in the summary."""
    full = row.get("rest_full_seconds")
    parts = [("Rested %s (%.0f%%)%s\n" % (
        format(row.get("rest_xp_est") or 0, ","), row.get("rest_pct_est") or 0,
        ", full" if full == 0 else ", full in %s" % charread.dur(full) if full else ""), "gain" if full == 0 else "")]
    if rests_slowly(row):
        parts.append(("Building at a quarter of the speed: they weren't in a rest area when they logged out. "
                      "Log out at an inn or in a city, where the portrait shows Zzz.\n", "directions"))
    return parts


class CharactersTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.todo = TodoList(self)
        self.progress = ProgressBook(app)
        self.class_quests, self.coming_up, self.flights = ClassQuests(app), ComingUp(app), FlightGaps(app)
        self.fitted = None              # the width the columns were last chosen for

    def bind_navigation(self, nav):
        self.chars_tab.context_menu(self.char_menu)
        nav.on_click(self.chars_tab, lambda iid: self.open_character(self.chars_tab.tree.set(iid, "Character")))
        nav.on_enter(self.todo.table, self.todo.open)
        self.todo.steps.follow()

        for key in ("Up", "Down", "Prior", "Next", "Home", "End", "space"):
            self.chars_tab.tree.bind("<KeyRelease-%s>" % key, self.character_keyed, add="+")
        self.chars_tab.tree.bind("<Double-1>", lambda e: self.chars_tab.tree.identify_row(e.y) and self.app.commands.run(
            "tab:Equipment", self.chars_tab.tree.set(self.chars_tab.tree.identify_row(e.y), "Character")), add="+")


        nav.visit(self.chars_tab.frame, self.select_character_row)

    def select_character_row(self, who):
        if who:
            self.app.layout.select_row(self.chars_tab, who)

    def char_menu(self, iid):
        who = self.chars_tab.tree.set(iid, "Character")
        self.app.who.choose_character(who)          # what the menu opens is for them
        return [("Summary and quest log", lambda: (self.app.panel.nav["stack"].clear(),
                                                    self.open_character(who))),
                *self.app.item_links.tabs(who)]

    def character_keyed(self, _event):
        iid = self.chars_tab.tree.focus()
        if iid and iid in self.chars_tab.tree.selection():
            self.app.who.choose_character(self.chars_tab.tree.set(iid, "Character"))

    def build(self):
        self._build_roster()
        self._build_alerts()
        self._build_notice()
        self._build_todo()
        self._build_publish()

    def _build_roster(self):
        # ---- Characters -------------------------------------------------------
        account_columns = ("Account",) if self.app.show_account else ()
        account_widths = (105,) if self.app.show_account else ()
        self.chars_tab = self.app.layout.Table("Characters",
                          ("Character",) + account_columns + ("Lvl", "Class", "Race", "iLvl", "XP", "To level",
                           "Rested", "Full in", "Gold", "Played", "Offline", "Parked",
                           "Alerts"),
                          (120,) + account_widths + (40, 75, 80, 45, 50, 75, 60, 70, 105, 70, 70, 150, 150),
                          {"Lvl", "iLvl", "XP", "To level", "Rested", "Full in", "Gold",
                           "Played", "Offline"},
                          stretch=("Parked", "Alerts"))
        self.chars_tab.fit_content = True
        self.app.help.add(self.chars_tab.frame, None,
                 "Every character as of their last logout. Click one for a summary in the "
                 "details panel: XP, professions, bags, mail and their quest log. Rested is "
                 "projected forward from logout at vanilla rates, and Full in is how long "
                 "until it reaches the 150%% cap. \"slow\" means they logged out away from an inn or city, "
                 "where it builds at a quarter of the speed. iLvl is the average item level of what they "
                 "wear. Parked is where they logged out (or their hearthstone). Alerts: mail "
                 "running out within %d days, %d or fewer free bag slots, a profession rank "
                 "ready to learn, and rested XP that is full. The strip on top has the picked character's "
                 "alerts in full. Click an alert there or in the Alerts column to see "
                 "its details. Use Back or Alt+Left to return. Double-click a character for "
                 "their equipment, or right-click for more. Characters greyed out haven't "
                 "logged out for over a week." % (MAIL_WARN_DAYS, BAGS_WARN_FREE))
        for cls, colour in theme.CLASS.items():
            self.chars_tab.tree.tag_configure("cls_" + cls, foreground=colour)

        self.account_filter = tk.StringVar(value="All accounts")
        if self.app.show_account:
            filters = ttk.Frame(self.chars_tab.frame)
            filters.pack(fill="x", before=self.chars_tab.body, pady=(0, 5))
            ttk.Label(filters, text="Account").pack(side="left", padx=(0, 7))
            account_box = ttk.Combobox(filters, state="readonly", textvariable=self.account_filter,
                                       values=["All accounts", *(n for n, _ in self.app.folders)], width=20)
            account_box.pack(side="left")
            account_box.bind("<<ComboboxSelected>>", lambda e: self.fill_characters())
            ttk.Label(filters, text="Characters tab only", foreground=theme.DIM).pack(side="left", padx=10)

    def column_menu(self, menu):
        self.compact = tk.BooleanVar(menu, value=self.app.settings.get("compact_characters") is True)
        presets = tk.Menu(menu, tearoff=False)
        menu.add_separator()
        menu.add_cascade(label="Character columns", menu=presets)
        for label, value in (("All columns", False), ("Compact", True)):
            self.app.commands.menu(presets, "columns:" + label, kind="radiobutton",
                                   label=label, variable=self.compact, value=value,
                                   aliases=(label + " character columns",), command=self.save_columns)
        self.apply_columns()

    def apply_columns(self):
        """The chosen columns, less those a narrow table has no room for: Alerts matters more than Race."""
        table = self.chars_tab
        hidden = set(COMPACT_HIDES) if self.compact.get() else set()
        room = table.tree.winfo_width() - 2
        self.fitted = room
        if room > 50 and table.fit_content:
            floors = {name: table._floor(name) for name in table.columns}
            hidden = narrow_hides(floors, hidden, room)
        shown = tuple(name for name in table.columns if name not in hidden) if hidden else "#all"
        if table.tree.cget("displaycolumns") not in (shown, (shown,)):
            table.tree.configure(displaycolumns=shown)
            table.tree.xview_moveto(0)

    def width_changed(self, event):
        if event.width - 2 != self.fitted:
            self.apply_columns()

    def save_columns(self):
        self.apply_columns()
        self.app.settings["compact_characters"] = self.compact.get()
        self.app.saving.persist_settings()

    def _build_alerts(self):
        # The picked character's alerts in full, in a strip above the table. The Alerts column has everyone's.
        self.alert_text = tk.Text(self.chars_tab.frame, height=1, bg=theme.PANEL, fg=theme.TEXT,
                             relief="flat", wrap="word", padx=8, pady=6, cursor="arrow",
                             font=theme.font(-1))
        self.alert_text.tag_configure("warn", foreground=theme.WARN)
        self.alert_text.tag_configure("bad", foreground=theme.BAD)
        self.alert_text.tag_configure("dim", foreground=theme.DIM)
        self.alert_text.tag_configure("who", font=theme.font(-1, True))
        self.alert_links = textlinks.of(self.alert_text)

        for event in ("<Configure>", "<Map>"):          # the first width comes before it can be measured
            self.alert_text.bind(event, self.fit_alerts)
        self.chars_tab.tree.bind("<<TreeviewSelect>>", self.fill_alerts, add="+")
        self.chars_tab.tree.bind("<Configure>", self.width_changed, add="+")

    def _build_notice(self):
        self.session = self.app.session
        if self.session is None:
            self.session = {}
        self.addon_notice = companionnotice.CompanionNotice(self.app.update_bar, self.app.sv_dir, self.app.say, self.session,
                                                            self.addon_arrived)

        self.alert_cells = AlertCells(self.chars_tab.tree, self.app.tooltip, lambda who, link: self.app.panel.follow_alert(who, link))

        self.parked_places = travel.OpenMap(companion.addons_dir(self.app.sv_dir)).subzones

    def _build_todo(self):
        # The table takes the rows it needs and the list has the rest, so neither is below the edge of the window.
        table = self.chars_tab
        table.body.pack_configure(fill="x", expand=False)
        table.footer.pack_configure(side="top", after=table.body)
        links = ttk.Frame(table.footer)
        links.place(relx=1, rely=.5, x=-8, anchor="e")
        self.progress_link = widgets.clickable(links, "Progress this week", self.progress.open)
        self.remind_link = widgets.clickable(links, "Add a reminder", self.todo.reminders.ask)
        self.save_link = widgets.clickable(links, "Saving up", self.todo.savings.open)
        self.game_link = widgets.clickable(links, "Show in the game", self.todo.game.open)
        for link in (self.progress_link, self.remind_link, self.save_link):
            link.pack(side="right", padx=(18, 0))

        def beside_links(_event):
            """The totals go on below, rather than behind the links."""
            table.footer.configure(wraplength=max(120, table.footer.winfo_width() - links.winfo_reqwidth() - theme.dense(24)))
        table.footer.bind("<Configure>", beside_links)
        links.bind("<Configure>", beside_links)
        self.todo.build(table.frame)
        table.frame.bind("<Configure>", lambda _e: self.fit_rows(), add="+")

    def fit_rows(self):
        """Share the height between the characters and what there is to do."""
        frame, table = self.chars_tab.frame, self.chars_tab
        if not frame.winfo_ismapped():
            return
        row, tasks = theme.row_height(), self.todo.rows()
        taken = sum(w.winfo_reqheight() for w in frame.pack_slaves() if w not in (table.body, self.todo.frame))
        heading = table.body.winfo_reqheight() - int(str(table.tree.cget("height"))) * row
        below = self.todo.title.master.winfo_reqheight() + theme.dense(12) + (heading if tasks else 0)
        people = len(table.tree.get_children())
        rows = max(1, todo.share_rows((frame.winfo_height() - taken - heading - below) // row, people, tasks))
        if rows != int(str(table.tree.cget("height"))):
            table.tree.configure(height=rows)

    def _build_publish(self):
        self.app.tab(self.notebook, self.chars_tab.frame, self.refill_characters)

    def refresh_notice(self):
        self.addon_notice.refresh()

    def addon_arrived(self):
        """The companion addon was installed or updated from here."""
        self.app.navigation.mark_empty_tabs()
        self.todo.game.arrived()
        self.show_game_link()

    def show_game_link(self):
        """Not without a game on this computer, such as beside a copy of its files."""
        if self.todo.game.games():
            self.game_link.configure(text="In the game: /fas" if self.todo.game.on() else "Show in the game")
            self.game_link.pack(side="right")
        else:
            self.game_link.pack_forget()

    def go_characters(self, who):
        self.app.navigation.go_to(self.chars_tab.frame, who)

    def alert_scroll(self, *place):
        return self.alert_text.yview(*place)

    def fit_alerts(self, _event=None):
        # One character can have several lines of wrapped alerts.
        if self.alert_text.winfo_ismapped():
            # "update" waits for the wrapping. The answer is a number or a tuple, depending on the version of Python.
            rows = self.alert_text.count("1.0", "end", "update", "displaylines") or 1
            height = max(1, min(6, rows[0] if isinstance(rows, tuple) else rows))
            if height != int(self.alert_text.cget("height")):
                self.alert_text.configure(height=height)

    def pick(self, who):
        """Choose a character and show their summary."""
        self.app.panel.nav["stack"].clear()
        self.select_character_row(who)
        self.open_character(who)

    def parked(self, row):
        return travel.parked(row, self.app.positions.get(accounts.display(row)), self.parked_places)

    def found_for(self, name):
        """Their alerts, with what each is about."""
        return list(found(name, *self.known(name)))

    def alerts_for(self, name):
        return char_alerts(name, *self.known(name))

    def known(self, name):
        app, quests = self.app, self.class_quests
        known = Known(app.by_name.get(name) or {}, app.mail.get(name) or (), app.bags.get(name),
                      app.prof_rows.get(name) or {},
                      [(way.unlock, quests.what(name, way), partial(quests.open_one, name, way.unlock.key)) for way in quests.waiting(name)])
        return known, Actions(app.routes.rank_hint, app.panel.open_training, app.routes.open_rank), app.trainer_data

    def install_companion(self):
        self.addon_notice.install(menu=True)

    def fill_alerts(self, _event=None):
        """The picked character's alerts. Everyone's are in the table's Alerts column."""
        rows = self.alert_cells.rows
        picked = self.chars_tab.tree.selection()
        name = self.chars_tab.tree.set(picked[0], "Character") if picked else self.app.who.current_character()
        self.alert_text.configure(state="normal")
        self.alert_text.delete("1.0", "end")
        self.alert_links.clear()
        if name in rows:
            self.alert_links.insert(name, "who", partial(self.app.panel.follow_alert, name, ("char", name)))
            self.alert_text.insert("end", ":  ", "dim")
            for n, (style, _short, text, *link) in enumerate(rows[name]):
                self.alert_text.insert("end", ("   ·   " if n else ""), "dim")
                action = partial(self.app.panel.follow_alert, name, link[0]) if link else None
                self.alert_links.insert(text, style, action)
            if not rows[name]:
                self.alert_text.insert("end", "no alerts", "dim")
        elif any(rows.values()):
            self.alert_text.insert("end", "Click a character for their alerts in full.", "dim")
        self.alert_text.configure(state="disabled")
        # With one character the to-do list below has the same in full.
        if any(rows.values()) and (len(rows) > 1 or self.app.settings.get(CLOSED)):
            self.alert_text.pack(side="top", fill="x", before=self.chars_tab.body, pady=(0, 4))
            self.app.callbacks.after_idle(self.fit_alerts)
        else:
            self.alert_text.pack_forget()

    def fill_characters(self):
        self.alert_cells.clear()
        self.chars_tab.clear()
        # Keep every alert reachable via the table's existing horizontal scrollbar.
        widths = {col: self.chars_tab._heading_width(col + " ▲") for col in ("Parked", "Alerts")}
        rows = [self.app.by_name[n] for n in self.app.who.visible()]
        if self.app.show_account:
            if self.account_filter.get() != "All accounts":
                rows = [r for r in rows if r["account"] == self.account_filter.get()]
            for col, labels in (("Character", self.app.order), ("Account", [n for n, _ in self.app.folders])):
                widths[col] = max([self.chars_tab._heading_width(col + " ▲")] + [
                    int(self.chars_tab.tree.tk.call("font", "measure", theme.font(), v)) + 16 for v in labels])
        everyone = {}
        for row in rows:
            name = accounts.display(row)
            gear = self.app.equipment.get(name) or {}
            stale = not row.get("online") and row["offline_seconds"] > STALE_SECONDS
            to_level = (row["max_xp"] - row["xp"]) if row.get("max_xp") else None
            full = row.get("rest_full_seconds")
            everyone[name] = self.found_for(name)
            self.alert_cells.rows[name] = alerts = [(a.style, a.short, a.long, a.link) for a in everyone[name]]
            short_alerts = ", ".join(a[1] for a in alerts)
            parked, parked_key = self.parked(row)
            for col, label in (("Parked", parked), ("Alerts", short_alerts)):
                width = int(self.chars_tab.tree.tk.call("font", "measure", theme.font(), label))
                widths[col] = max(widths[col], width + theme.dense(12))
            self.chars_tab.add(
                (name,) + ((row["account"],) if self.app.show_account else ()) + (
                 row["level"], row["class"], row["race"],
                 "%.1f" % gear["ail"] if gear.get("ail") else "-",
                 "%.0f%%" % row["xp_pct"] if row["xp_pct"] is not None else "-",
                 format(to_level, ",") if to_level is not None else "-",
                 rested(row),
                 "-" if full is None else "full" if full == 0 else charread.dur(full),
                 money(row["copper"]), charread.dur(row["played"]),
                 "online" if row.get("online") else charread.dur(row["offline_seconds"]),
                 parked, short_alerts),
                {"Character": name.lower(), "Account": row["account"].lower(), "Lvl": row["level"],
                 "Class": row["class"].lower(), "Race": row["race"].lower(),
                 "iLvl": gear.get("ail") or 0,
                 "XP": row["xp_pct"] or 0, "To level": to_level or 0,
                 "Rested": row["rest_pct_est"] or 0,
                 "Full in": -1 if full is None else full,
                 "Gold": row["copper"], "Played": row["played"],
                 "Offline": row["offline_seconds"],
                 "Parked": parked_key,
                 "Alerts": -len(alerts)},
                tags=("dim",) if stale else ("cls_" + row["class"],))
        widths["Parked"] = min(widths["Parked"], self.app.layout.px(250))
        for col, width in widths.items():
            self.chars_tab.tree.column(col, minwidth=width)
        self.apply_columns()
        self.chars_tab.footer.configure(
            text="%s   ·   %s in total   ·   %s played"
                 % (part(len(rows), len(self.app.characters), "character"),
                    theme.money(sum(r["copper"] for r in rows)),
                    charread.dur(sum(r["played"] for r in rows))))
        self.chars_tab.resort()
        self.fill_alerts()
        self.todo.fill(list(everyone), everyone)
        self.show_game_link()
        self.app.callbacks.after_idle(self.fit_rows)

    def histories(self):
        levels = self.app.loaded.get("levels", {})
        return {n: levels[n] for n in self.app.who.visible() if levels.get(n)}

    def compare_levels(self):
        text = self.app.panel.detail_window(("levelling",), "Compare levelling", self.compare_levels)
        if text is None:
            return
        series = self.histories()
        if len(series) < 2:
            self.app.panel.rich_text(text, [("Two visible characters with level-ups are needed.", "dim")])
            return
        self.app.panel.rich_text(text, [("Total /played at each level  ·  h:mm:ss\n\n\n", "head"),
                         ("A dash means no time was recorded.", "dim")])
        self.app.panel.keep_widget(levelling.grid(text, "2.0", levelling.compare(series), 15))

    def follow_character(self, who):
        """Their page, at the quest log if that is the part on show."""
        text, nav = self.app.panel.drawer_text, self.app.panel.nav
        log = "quest_log" in text.mark_names() and (
            nav.get("show_log", False) or
            text.compare("@0,0", ">=", "quest_log") or
            (text.yview()[0] > 0 and text.dlineinfo("quest_log") is not None))
        self.open_character(who, show_log=log)

    def _character_overview(self, name, row):
        gear = self.app.equipment.get(name) or {}
        parts: list[tuple] = [(name + "\n", "cls")]
        line = "Level %d %s %s" % (row["level"], row["race"], row["class"])
        if gear.get("guild"):
            line += "  <%s>" % gear["guild"]
        parts.append((line + "\n", "dim"))
        snapshot = self.app.loaded["legacies"][row["account"]] if self.app.combined else self.app.legacy_state
        if snapshot.get("achievements"):
            parts.append(("Account Legacy · " + legacy.recorded(snapshot) + "\n",
                          "link", ("call", lambda: self.app.legacy_tab.return_to_legacy(row["account"]))))
        parts.append(("%s\n" % ("Online now" if row.get("online") else
                                 "Logged out %s ago, at %s" % (
                                     charread.dur(row["offline_seconds"]),
                                     row["zone"] or row["bind"] or "?")), "dim"))
        if row.get("max_xp"):
            parts.append(("\n%s / %s XP (%.0f%%), %s to level %d\n" % (
                format(row["xp"], ","), format(row["max_xp"], ","), row["xp_pct"] or 0,
                format(row["max_xp"] - row["xp"], ","), row["level"] + 1), ""))
            parts += rest_lines(row)
        parts.append(("%s   ·   played %s" % (money(row["copper"]),
                                             charread.dur(row["played"])), ""))
        if gear.get("ail"):
            parts.append(("   ·   item level %.1f" % gear["ail"], ""))
        parts.append(("\n", ""))

        parts.extend(session.link(self.app, name))
        return parts

    def _level_links(self, parts, name, row):
        history = self.app.loaded.get("levels", {}).get(name)
        parts += [("\nLevelling", "head"), ("    Progress", "link", ("call", self.progress.open)),
                  ("    Next levels", "link", ("call", partial(self.coming_up.open, name))),
                  ("    Saving up", "link", ("call", self.todo.savings.open))]
        if len(self.histories()) >= 2:
            parts.append(("    Compare alts", "link", ("call", self.compare_levels)))
        parts.append(("\n" + levelling.summary(history, row["level"]) + "\n", "dim"))
        return history

    def open_character(self, name, *, show_log=False):
        """A character at a glance in the details panel."""
        row = self.app.by_name.get(name)
        if not row:
            return
        self.app.who.choose_character(name, follow=False)
        text = self.app.panel.detail_window(("char", name), name, lambda: self.open_character(name, show_log=show_log), who=name,
                                               follow=self.follow_character)
        if text is None:
            if show_log:
                self.app.panel.drawer_scroll("quest_log")
            return
        text.tag_configure("cls", foreground=theme.class_colour(row["class"]),
                           font=theme.font(4, True))
        text.tag_configure("warn", foreground=theme.WARN)
        parts = self._character_overview(name, row)
        history = self._level_links(parts, name, row)
        if history:
            table_line = 1 + sum(part[0].count("\n") for part in parts)
            parts.append(("\n", ""))
        parts.append(("\n", ""))
        parts.append(("Spells to train", "link", ("call", lambda: self.app.panel.open_training(name))))
        parts += [("   ·   " + voidquest.CREDIT + "   ·   ", "dim"), ("Class quests", "link", ("call", partial(self.class_quests.open, name))),
                  ("\n", "")]
        parts += [("Nearest services", "link", ("call", lambda: self.app.panel.open_services(name))), ("   ·   ", "dim"),
                  ("Flight points to pick up", "link", ("call", partial(self.flights.open, name))), ("\n", "")]
        alerts = self.alerts_for(name)
        if alerts:
            parts.append(("\nAlerts\n", "sub"))
            parts.extend(summary_alerts(name, alerts, self.app.panel.follow_alert))

        profs = self.app.prof_rows.get(name) or {}
        self._character_professions(profs, parts, row, name)

        b = self.app.bags.get(name)
        parts.append(("\nBags  ", "sub"))
        parts.append(("show", "", ("bags", name)))
        parts.append(("\n", ""))
        self._character_inventory(b, parts, name)

        parts.append(("\nQuest log (%d)\n" % len(self.app.quest_logs.get(name) or ()), "sub"))
        parts += self.app.panel.quest_log_parts(name)
        parts += self.app.item_links.foot(name)
        self.app.panel.rich_text(text, parts)
        if history:
            self.app.panel.keep_widget(levelling.grid(text, f"{table_line}.0", levelling.detail(history)))
        self.app.panel.nav["show_log"] = show_log
        text.mark_set("quest_log", text.search("\nQuest log (", "1.0") + " + 1c")
        if show_log:
            text.yview("quest_log")

    def refill_characters(self):
        who = self.app.who.current_character()
        if who:
            self.app.who.focus["key"] = self.app.who.char_key(who)  # upgrade a provisional name after Refresh
        self.fill_characters()
        if who:
            self.app.layout.select_row(self.chars_tab, who)

    def _character_professions(self, profs, parts, row, name):
        if profs:
            parts.append(("\nProfessions\n", "sub"))
            for profession, (rank, maximum) in sorted(
                    profs.items(), key=lambda t: (t[0] in SECONDARY, t[0])):
                parts += [("\t", ""), (profession, "", ("call", partial(self.app.item_links.profession, name, profession))),
                          (" %d/%d" % (rank, maximum) if maximum else " %s" % rank, "")]
                step = next_rank(profession, rank, maximum, row["level"])
                if step:
                    parts.append(("  " + step[1].split(": ", 1)[1],
                                  "gain" if step[0] == "ready" else "dim"))
                parts.append(("\n", ""))
                if step and step[0] in ("ready", "level"):
                    hint = self.app.routes.rank_hint(name, profession, maximum)
                    if hint:
                        parts += hint[1]

    def _character_inventory(self, b, parts, name):
        if b:
            free, total = (sum(g[k] for g in bagsize.ordinary(b["bags"])) for k in ("free", "slots"))
            apart = bagsize.apart(b["bags"])
            parts.append(("\t%d of %d bag slots free%s" % (free, total, ", and " + apart if apart else ""),
                          "bad" if free <= BAGS_WARN_FREE else ""))
            if b["bank"] is not None:
                parts.append(("   ·   bank %d of %d free" % (
                    sum(g["free"] for g in b["bank"]),
                    sum(g["slots"] for g in b["bank"])), ""))
            else:
                parts.append(("   ·   bank not opened yet", "dim"))
            parts.append(("\n", ""))
        else:
            parts.append(("\tNot in Syndicator yet\n", "dim"))

        self._character_mail(parts, name)

    def _character_mail(self, parts, name):
        """The letters that run out first, and those that did since the mailbox was last opened."""
        letters, gone = self.app.mail.get(name) or [], self.app.mail_gone.get(name) or []
        if not letters and not gone:
            return
        parts.append(("\nMail (%d)\n" % len(letters), "sub", ("mail", name)))
        for l in letters[:6]:
            self._letter(parts, l)
            left = l["left"]
            parts.append(("  %s%s\n" % ("time left not known" if left is None else "%s left" % charread.dur(left * 86400),
                                        ", then deleted" if l["returned"] else ""),
                          "bad" if left is not None and left <= MAIL_WARN_DAYS else "dim"))
        if len(letters) > 6:
            parts.append(("\t... and %d more\n" % (len(letters) - 6), "dim"))
        for l in gone[:4]:
            self._letter(parts, l)
            parts.append(("  %s\n" % ran_out(l), "bad"))
        if len(gone) > 4:
            parts.append(("\t... and %d more ran out\n" % (len(gone) - 4), "dim"))

    @staticmethod
    def _letter(parts, l):
        parts.append(("\t", ""))
        if l["id"]:
            parts.append((l["name"], "", ("item", l["id"])))
            if l["count"] > 1:
                parts.append((" x%d" % l["count"], ""))
        else:
            parts.append((money(l["money"]) if l["money"] else l["name"], ""))
