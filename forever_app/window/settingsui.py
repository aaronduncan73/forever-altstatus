"""Preferences, cache controls and map sources."""
from forever_app.maps import gamemaps
from forever_app.saved import accounts
import os
from pathlib import Path
import re
from forever_app.window import theme
from forever_altstatus.market import profit as economics
import tkinter as tk
from tkinter import ttk
from forever_app.program import ownfiles
from forever_ui.scrollarea import ScrollArea

from forever_app.online import armory, wowhead


BESIDE = 80                 # what the title bar and the taskbar take of the screen's height


def game_folder(app):
    """The game's folder, or the characters' files themselves when they are a copy that lies in no game's folder."""
    if app.game_addons:
        return Path(app.game_addons).resolve().parents[2]
    if not app.sv_dir:
        raise ValueError("Cannot locate the game directory")
    files = Path(app.sv_dir).resolve()
    in_a_game = [folder.name.lower() for folder in files.parents[1:3]] == ["account", "wtf"]
    return files.parents[4] if in_a_game and len(files.parents) > 4 else files


def keep_on_screen(win, body, close, area):
    """As tall as what is in it, or as the screen has room for: then it scrolls. Its last row is never out of reach.
    It asks once for each size. A Mac may give less than that, and you can make it lower yourself."""
    seen = {"needed": (0, 0)}

    def fit():
        if not win.winfo_exists():
            return
        # There is always room for the scroll bar, so nothing in it changes its width when the bar comes or goes.
        needed = body.winfo_reqwidth() + area.bar.winfo_reqwidth(), body.winfo_reqheight() + close.winfo_reqheight() + theme.dense(22)
        if needed == seen["needed"]:
            return
        seen["needed"] = needed
        room = min(win.winfo_screenheight() - theme.dense(BESIDE), win.maxsize()[1])
        tall = min(needed[1], room)
        x, y = (int(n) for n in re.findall(r"[+](-?\d+)", win.geometry()))
        win.geometry("%dx%d+%d+%d" % (needed[0], tall, x, max(0, min(y, room - tall))))
        area.settle()
    for part in body.winfo_children():
        part.bind("<Configure>", lambda _event: win.after_idle(fit), add="+")       # larger text, or another set of buttons
    win.update_idletasks()
    fit()


class SettingsWindow:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def build(self):
        self._build_commands()

    def _build_commands(self):
        self.app.view_menu.add_separator()
        self.app.commands.menu(self.app.view_menu, "world", aliases=("outdoor", "atlas", "map"),
                      label="World map", command=lambda: self.app.zones_tab.open_world(who=self.app.who.picked()))
        self.app.commands.menu(self.app.view_menu, "settings", keys=("<Control-comma>",), aliases=("options", "preferences"),
                      label="Settings...", accelerator="Ctrl+,", command=self.open_settings)

    # ---- Settings window: every setting in one place -----------------------
    def toggle_market_tips(self):
        self.app.settings["market_tooltips"] = bool(self.app.market_tab.market_tips_var.get())
        self.app.saving.persist_settings()
        self.app.market_tab.market_leave()

    def map_cache_controls(self, parent):
        summary = ttk.Label(parent, text="Measuring game map pictures…")
        summary.pack(anchor="w", pady=(5, 2))
        actions = ttk.Frame(parent)
        actions.pack(anchor="w")

        def size(n):
            if n < 1024:
                return f"{n} B"
            if n < 1024 ** 2:
                return f"{n / 1024:.1f} KiB"
            return f"{n / 1024 ** 2:.1f} MiB"

        def reset():
            for child in actions.winfo_children():
                child.destroy()

        def button(label, command):
            b = ttk.Button(actions, text=label, command=command)
            b.pack(side="left", padx=(0, 6))
            return b

        def confirm(info):
            reset()
            ttk.Label(actions, text="Clear all game map pictures? They rebuild on next view.").pack(
                side="left", padx=(0, 8))
            button("Clear all", lambda: start("all"))
            button("Cancel", lambda: show(info)).focus_set()

        def show(info):
            if not actions.winfo_exists():
                return
            reset()
            if info is None:
                summary.configure(text="Could not check or clear game map pictures. See the log.")
                button("Retry", start)
                return
            total = sum(f.size for f in info.folders)
            current = sum(f.size for f in info.folders if f.current)
            if info.active:
                detail = (f"{size(current)} current ({info.active.name})   ·   "
                          f"{size(total - current)} other builds or languages")
            else:
                detail = f"{size(total)} total   ·   Current game version unavailable"
            summary.configure(text="Game map pictures   " + detail)
            if info.active and any(not f.current for f in info.folders):
                button("Clear old versions", lambda: start("old"))
            clear = button("Clear all…", lambda: confirm(info))
            if not info.folders:
                clear.state(["disabled"])
            if info.incomplete:
                ttk.Label(actions, text="Some items were skipped. See the log.").pack(side="left")
            elif info.removed:
                ttk.Label(actions, text=f"Removed {size(info.removed)}.").pack(side="left")

        def start(mode=None):
            def work():
                game = game_folder(self.app)
                if mode is None:
                    return gamemaps.cache_info(ownfiles.HERE, game)
                return gamemaps.clear_cache(ownfiles.HERE, game, all_versions=mode == "all")

            def done(info):
                if mode:
                    # Even if Settings closed or only part of the cache was cleared,
                    # retry on the next view. Keep any displayed source and route.
                    j = self.app.dungeons_tab.book.the_journal()
                    if j:
                        j.game_requests = set()
                show(info)

            reset()
            if mode:
                ttk.Label(actions, text="Clearing game map pictures…").pack(side="left")
            self.app.zones_tab.map_task(work, done)

        start()

    def open_settings(self):
        win = self.app.layout.child_window("Settings")
        win.resizable(False, True)
        close = ttk.Button(win, text="Close", command=win.destroy)
        close.pack(side="bottom", anchor="e", padx=18, pady=(8, 14))
        area = ScrollArea(win, lambda _width, _height: body.winfo_reqheight(), theme.BG)
        area.pack(fill="both", expand=True)
        body = ttk.Frame(area.content, padding=(18, 14, 4, 0))
        body.pack(fill="both", expand=True)

        def section(text):
            ttk.Label(body, text=text, foreground=theme.GOLD,
                      font=theme.font(1, True)).pack(anchor="w", pady=(10, 4))

        def tick(text, variable, command):
            box = ttk.Checkbutton(body, text=text, variable=variable, command=command)
            box.pack(anchor="w", pady=2)
            return box

        section("Data")
        tick("Refresh when the game saves new data", self.app.autorefresh_var, self.app.toggle_autorefresh)
        account_show_var = tk.BooleanVar(value=bool(self.app.settings.get("show_account")))

        def toggle_show_account():
            self.app.settings["show_account"] = bool(account_show_var.get())
            self.app.saving.persist_settings()
            if not self.app.combined:
                # The Characters columns are built when the window opens.
                self.app.on_close(next_sv=accounts.restored(self.app.settings, self.app.sv_dir))
        tick("Show the account even when there is only one (reopens the window)",
             account_show_var, toggle_show_account)
        self._list_in_the_game(tick)
        section("Internet")
        self.app.internet.section(body, tick, wowhead, armory)
        self._tooltip_settings(section, tick, body)
        self._market_settings(section, body)
        self._map_settings(section, body)

        self._strategy_settings(section, body)
        section("Text size")
        sizes = ttk.Frame(body)
        sizes.pack(anchor="w")
        for size in theme.SIZES:
            ttk.Radiobutton(sizes, text=str(size), value=size, variable=self.app.layout.size_var,
                            command=lambda s=size: self.app.layout.set_text_size(s)).pack(
                side="left", padx=(0, 12))
        ttk.Label(body, text="Saved in %s" % os.path.basename(ownfiles.SETTINGS_FILE),
                  foreground=theme.FAINT, font=theme.font(-1)).pack(anchor="w",
                                                                    pady=(14, 0))

        keep_on_screen(win, body, close, area)
        win.focus_set()

    def _market_settings(self, section, body):
        section("Market tab")
        ttk.Label(body, text="Above vendor price shows items whose auction price is:",
                  padding=(0, 6, 0, 2)).pack(anchor="w")
        markup_now, profit_now = self.app.market_tab.flip_limits()
        markup_var = tk.StringVar(value="%g" % round(markup_now * 100))
        profit_var = tk.StringVar(value="%g" % (profit_now / 100))

        def save_flip(*_):
            try:
                self.app.settings["flip_markup"] = max(0.0, float(markup_var.get()))
                self.app.settings["flip_min_profit"] = max(0.0, float(profit_var.get()))
            except ValueError:
                return                        # half-typed number: wait for the rest
            self.app.saving.persist_settings()
            self.app.market_tab.refresh_markup()

        for label, variable, unit, top in (
                ("at least", markup_var, "% above the vendor's price", 500),
                ("and makes at least", profit_var, f"silver profit each (after the {economics.CUT_LABEL} cut)",
                 100000)):
            row = ttk.Frame(body)
            row.pack(anchor="w", pady=2, padx=(20, 0))
            ttk.Label(row, text=label).pack(side="left")
            ttk.Spinbox(row, from_=0, to=top, increment=10 if top == 500 else 5,
                        textvariable=variable, width=7,
                        command=save_flip).pack(side="left", padx=6)
            ttk.Label(row, text=unit).pack(side="left")
            variable.trace_add("write", save_flip)

    def _strategy_settings(self, section, body):
        section("Strategy shown in dungeons and raids")
        # This follows the last set picked on a Strategy page, which can have any name.
        default = self.app.settings.get("first_strategy") == "Default"
        first = tk.StringVar(value="Default" if default else "Personal")
        choices = ttk.Frame(body)
        choices.pack(anchor="w")

        def first_strategy():
            self.app.settings["first_strategy"] = first.get()
            self.app.saving.persist_settings()

        for value, label in (("Default", "Default"),
                             ("Personal", "Your own where you have written one, otherwise Default")):
            ttk.Radiobutton(choices, text=label, value=value, variable=first,
                            command=first_strategy).pack(side="left", padx=(0, 12))

    def _list_in_the_game(self, tick):
        game = self.app.characters_tab.todo.game
        shown = tk.BooleanVar(value=game.on())
        box = tick("Show the to-do list in the game (type /fas there)", shown, lambda: shown.set(game.turn(shown.get())))
        box.state(["!disabled" if game.games() else "disabled"])

    def _tooltip_settings(self, section, tick, body):
        section("Tooltips")
        button_tips = tk.BooleanVar(value=self.app.tooltip.controls)

        def toggle_button_tips():
            self.app.tooltip.controls = self.app.settings["button_tooltips"] = bool(button_tips.get())
            self.app.saving.persist_settings()
        tick("Say what a button does when the mouse is over it", button_tips, toggle_button_tips)
        tick("Show details over the Market tab's Item, Profession and How to learn columns",
             self.app.market_tab.market_tips_var, self.toggle_market_tips)
        ttk.Button(body, text="Show the line about each tab again", command=self.app.tab_notes.bring_back).pack(anchor="w", pady=4)

    def _map_settings(self, section, body):
        section("Outdoor maps")
        style_var = tk.StringVar(value=self.app.zones_tab.map_style())
        styles = ttk.Frame(body)
        styles.pack(anchor="w")
        for value, text in (("game", "Game (in-game map)"),
                            ("clean", "Clean (drawn, easy to read)"),
                            ("terrain", "Terrain (OpenMap's painted terrain)")):
            ttk.Radiobutton(styles, text=text, value=value, variable=style_var,
                            command=lambda: self.app.zones_tab.set_map_style(style_var.get())).pack(side="left", padx=(0, 12))
        self.map_cache_controls(body)
        section("Dungeon maps")
        prefer_var = tk.StringVar(value=gamemaps.preference(self.app.settings, self.app.dungeons_tab.book.the_journal().installed))
        prefers = ttk.Frame(body)
        prefers.pack(anchor="w")
        for value, text in (("game", "Game maps first"),
                            ("journal", "Dungeon Journal's maps first"),
                            ("atlas", "Atlas maps first")):
            ttk.Radiobutton(prefers, text=text, value=value, variable=prefer_var,
                            command=lambda: self.app.zones_tab.set_map_prefer(prefer_var.get())).pack(side="left", padx=(0, 12))
        ttk.Label(body, text="Pick another map for one dungeon with Map on its Map page.",
                  foreground=theme.FAINT, font=theme.font(-1)).pack(anchor="w")


def build(app, notebook):
    return SettingsWindow(app, notebook).build()
