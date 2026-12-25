"""Setup diagnostics, help and update commands."""
import panelpages
import addonsource
import background
import companion
import datetime as dt
import errlog
import folders
import json
import macupdate
import network
import os
import questnotes
import re
import sys
import theme
import time
import tkinter as tk
from altdata import BUCKETS
from collections import defaultdict
from functools import partial
from tkinter import ttk
import ownfiles
from whatsnew import WhatsNew


class HelpMenu:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook, toggle_page, ask):
        self.app, self.toggle_page, self.ask = app, toggle_page, ask
        self.notebook = notebook

    def build(self):
        self._build_commands()
        self._build_checks()
        self._build_setup()
        self._build_publish()
        return self.help_menu, self.open_setup_check

    def _build_commands(self):
        # ---- Help menu: version and updates -----------------------------------
        self.app.whats_new = WhatsNew(self.app)
        self.help_menu = tk.Menu(self.app.menubar, tearoff=False)
        self.app.menubar.add_cascade(label="Help", menu=self.help_menu)
        self.REPO_PAGE = "https://github.com/%s" % theme.REPO

        # A copy that can put a newer one in its place: the installed one on Windows, the app on a Mac.
        self.INSTALLED = (macupdate.possible() if folders.MAC_APP else
                          getattr(sys, "frozen", False) and os.path.exists(os.path.join(ownfiles.HERE, "unins000.exe")))
        self.update = {"latest": None, "setup": None, "page": None}

        self.notes_check = {"active": False}

    def _build_checks(self):
        self.app.callbacks.after(8000, self.startup_update_check, name="updates")

        self.app.commands.menu(self.help_menu, "help", label="Help for this page", accelerator="F1", keys=("<F1>",),
                               aliases=("how", "what can i do"), command=self.toggle_page)
        self.app.commands.menu(self.help_menu, "whats-this", label="What's this?", accelerator="Shift+F1",
                               keys=("<Shift-F1>",), aliases=("ask", "point"), command=self.ask)
        self.app.commands.menu(self.help_menu, "whats-new", label="What's new", aliases=("changes", "release notes", "version"),
                               command=self.app.whats_new.open)
        self.help_menu.add_separator()
        self.app.commands.menu(self.help_menu, "update", label="Check for updates", command=self.check_updates)
        self.app.commands.menu(self.help_menu, "download", label="Open the download page", command=self.open_repo)
        self.download_index = self.help_menu.index("end")

        self.app.commands.menu(self.help_menu, "errors", label="Open the error log", command=self.open_error_log)

        self.app.commands.menu(self.help_menu, "report", label="Report a problem...", command=self.report_problem)
        self.app.commands.menu(self.help_menu, "diagnostics", aliases=("log", "bug"),
                              label="Diagnostic report…", command=self.open_report)

    def _build_setup(self):
        self.setup_expanded = set()

    def _build_publish(self):
        self.app.commands.menu(self.help_menu, "setup", label="Setup check", command=self.open_setup_check)
        self.help_menu.add_separator()
        self.app.commands.menu(self.help_menu, "about", label="About %s %s" % (theme.APP_NAME, theme.VERSION),
                              command=self.open_about)

        # Interfaces used by the other pages.
        self.app.open_setup_check = self.open_setup_check

    def version_tuple(self, text):
        return tuple(int(x) for x in re.findall(r"\d+", text)[:3])

    def wants_notes(self):
        return self.app.internet.auto_var.chosen() and network.allowed("notes")

    def check_notes(self):
        if not self.wants_notes() or self.notes_check["active"]:
            return
        self.notes_check["active"] = True

        def apply_notes(data):
            self.notes_check["active"] = False
            if not data or not self.wants_notes() or data["version"] <= self.app.panel.quest_book.shared["version"]:
                return
            self.app.panel.quest_book.shared = data
            self.app.gear_tab.planner.pop("nearby", None)
            if self.app.panel.nav["open"] and self.app.panel.nav["stack"] and self.app.panel.nav["stack"][-1][0][0] == "quest":
                if not self.app.panel.editing_form():
                    self.app.panel.nav["stack"].pop().reopen()

        folder = self.app.panel.quest_book.folder

        background.start(self.app.callbacks, lambda: questnotes.refresh(folder, True),
                         apply_notes, lambda _err: apply_notes(None))

    def check_updates(self, quiet=False):
        """Ask GitHub for the newest published release (not the code on main,
        which can be ahead of what's released)."""
        self.check_notes()
        if not network.allowed("updates"):
            if not quiet:
                self.app.say(network.message("updates"))
            return
        request = self.latest_check = object()
        if not quiet:
            self.app.say("Checking GitHub for a newer version...")

        def work():
            import urllib.request
            import updater
            url = "https://api.github.com/repos/%s/releases/latest" % theme.REPO
            asked = urllib.request.Request(url, headers={
                "User-Agent": theme.APP_NAME, "Accept": "application/vnd.github+json"})
            network.check("updates")
            with urllib.request.urlopen(asked, timeout=15) as response:
                payload = response.read(2**20 + 1)
                if len(payload) > 2**20 or response.geturl() != url:
                    raise ValueError("Unexpected release metadata")
                return updater.offer(json.loads(payload))

        def failed(err):
            if self.latest_check is request and not quiet:
                self.app.say("Couldn't check for updates (offline?).", [str(err)])

        def done(offer):
            if self.latest_check is not request:
                return
            latest, setup, page = offer
            self.app.settings["last_update_check"] = time.time()
            self.app.saving.persist_settings()
            if not latest:
                if not quiet:
                    self.app.say("Couldn't read the latest version on GitHub.")
                return
            if self.version_tuple(latest) > self.version_tuple(theme.VERSION):
                self.update.update(latest=latest, setup=setup, page=page)
                self.help_menu.entryconfigure(self.download_index, label="Update to version %s" % latest
                                         if self.INSTALLED and setup else
                                         "Open the download page (%s is out)" % latest)
                self.app.commands.actions["download"].label = self.help_menu.entrycget(self.download_index, "label")
                # A version skipped from the bar stays quiet at startup;
                # asking from the Help menu always shows it.
                if quiet and self.app.settings.get("skip_version") == latest:
                    return
                self.show_update_bar()
            elif not quiet:
                self.app.say("You have the latest version (%s)." % theme.VERSION)

        background.start(self.app.callbacks, work, done, failed)

    def hide_update_bar(self):
        self.app.update_bar.clear(self.app.update_bar.APP)

    def show_update_bar(self):
        latest = self.update["latest"]
        one_step = self.INSTALLED and self.update["setup"]

        def now():
            self.hide_update_bar()
            if one_step:
                self.install_update()
            else:
                self.open_download_page()

        def skip():
            self.app.settings["skip_version"] = latest
            self.app.saving.persist_settings()
            self.hide_update_bar()
            self.app.say("Version %s skipped. Help > Check for updates still offers it." % latest)

        message = "Version %s is available (you have %s)." % (latest, theme.VERSION)
        actions = [("Update now" if one_step else "Open the download page", now),
                   ("Not now", self.hide_update_bar), ("Skip this version", skip)]
        hint = None
        if not one_step:
            hint = ("Open ForeverAltStatus-Mac.dmg from the page, then drag the app over the old one in Applications. "
                    "From there it can update itself."
                    if folders.MAC_APP else
                    "Run ForeverAltStatus-Setup.exe from the page, or unzip the portable zip over "
                    "this folder (your settings stay)." if getattr(sys, "frozen", False) else
                    "On the page: Code > Download ZIP, then copy the files over these.")
        link = ("What's new", self.open_download_page) if self.update["page"] else None
        self.app.update_bar.show(self.app.update_bar.APP, message, actions, link=link, hint=hint)

    def install_update(self):
        import updater
        steps = macupdate if folders.MAC_APP else updater
        if self.update.get("busy"):
            return
        if not network.allowed("updates"):
            self.app.say(network.message("updates"))
            self.show_update_bar()
            return
        latest, tag = self.update["latest"], self.update["setup"]
        if tag != "v" + latest:
            self.open_download_page()
            return
        self.update["busy"] = True
        self.app.say("Downloading and checking version %s before closing..." % latest)

        def fallback(message):
            self.update["busy"] = False
            self.app.update_bar.show(self.app.update_bar.APP, message,
                            [("Open download page", self.open_download_page), ("Not now", self.hide_update_bar)])

        def refused(error):
            if folders.MAC_APP and isinstance(error, PermissionError):
                return ("macOS didn't let the app be replaced. Allow it in System Settings > Privacy & Security > "
                        "App Management, then try again.")
            return None

        def run(target):
            self.update["busy"] = False
            if self.update["setup"] != tag:
                steps.cleanup(target)
                fallback("The available version changed. Check for updates again.")
                return
            try:
                if not steps.finish(target, self.app.on_close):
                    fallback("Update cancelled. Save your changes before updating.")
            except Exception as error:
                errlog.note()
                fallback(refused(error) or "Could not start the installer. The app is still open.")

        background.start(self.app.callbacks, lambda: steps.download(tag), run,
                         lambda error: fallback(refused(error) or "Update could not be verified. Nothing installed."),
                         dropped=steps.cleanup)

    def open_download_page(self):
        import webbrowser
        webbrowser.open(self.update["page"] or
                        self.REPO_PAGE + ("/releases/latest" if getattr(sys, "frozen", False) else ""))

    def open_repo(self):
        if self.update["latest"] and self.INSTALLED and self.update["setup"]:
            self.hide_update_bar()
            self.install_update()
            return
        # The .exe comes from the Releases page; the scripts from the code.
        self.open_download_page()

    def startup_update_check(self):
        """Every start, when "Check for updates when it starts" is on."""
        if not self.app.settings.get("check_updates_on_start", True):
            return
        self.check_updates(quiet=True)

    def open_error_log(self):
        if not os.path.exists(errlog.LOG_FILE):
            self.app.say("Nothing has gone wrong: the error log is empty.")
        elif sys.platform == "win32":
            os.startfile(errlog.LOG_FILE)
        else:
            import webbrowser
            webbrowser.open("file://" + errlog.LOG_FILE)

    def report_problem(self):
        """Open a new GitHub issue with the version filled in, and the newest
        error log entry (folders and local names taken out) for the reporter to look over."""
        import diagnostics
        import urllib.parse
        import webbrowser
        lines = ["**What happened?**", "", "", "**What did you expect?**", "", "", "---", diagnostics.about()]
        try:
            newest = [diagnostics.masker(self.app.local_names())(e) for e in diagnostics.recent_errors(most=1)]
        except (OSError, ValueError, TypeError, AttributeError):
            newest = []                 # names could not be checked, so send no log
        if newest:
            lines += ["", "Newest entry in altstatus-error.log (check it before sending):",
                      "```", newest[0][-1500:], "```"]
        query = urllib.parse.urlencode({"title": "", "body": "\n".join(lines)})
        webbrowser.open("%s/issues/new?%s" % (self.REPO_PAGE, query))
        self.app.say("Opened a new problem report on GitHub (you need a free GitHub account to send it).")

    def open_report(self):
        import diagnostics
        return diagnostics.open_report(self.app, self.text_window)

    def text_window(self, title, width=92, height=30):
        """A child window holding a read-only text area. -> (window, text)."""
        win = self.app.layout.child_window(title)
        height = min(height, max(12, (self.app.root.winfo_screenheight() - 160) // theme.row_height()))
        box = ttk.Frame(win)
        box.pack(fill="both", expand=True, padx=10, pady=10)
        text = tk.Text(box, width=width, height=height, wrap="word", bg=theme.PANEL,
                       fg=theme.TEXT, relief="flat", padx=14, pady=10,
                       font=theme.font(), cursor="arrow", highlightthickness=0)
        bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD,
                           spacing1=10, spacing3=4)
        text.tag_configure("ok", foreground=theme.GOOD)
        text.tag_configure("bad", foreground=theme.BAD)
        text.tag_configure("dim", foreground=theme.DIM)
        text.tag_configure("b", font=theme.font(0, True))
        return win, text

    def toggle_setup(self, title):
        y = self.app.panel.drawer_scroll()[0]
        self.setup_expanded.symmetric_difference_update({title})
        self.open_setup_check()
        self.app.panel.drawer_scroll("moveto", y)

    def open_setup_check(self, first=False):
        """Which addons the window can use, which were found, and which
        characters have saved data for each part of the window."""
        import capabilities
        addons = companion.addons_dir(self.app.sv_dir)
        required = companion.altoholic(self.app.sv_dir)
        text = self.app.panel.detail_window(("setup",), "Setup check", self.open_setup_check, refresh=True,
                                               after=panelpages.in_place)
        if text is None:
            return
        parts = [("What you can do now\n", "head"),
                 ("Show opens the list of characters with missing data.\n", "dim")]
        if first:
            parts.append(("Welcome. Reopen this list under Help → Setup check.\n", "dim"))
        states = {"Ready": ("✓ Ready", "gain"), "Partial": ("~ Partial", "sub"),
                  "Missing": ("– Missing", "bad")}
        text.tag_configure("cap", tabs=(self.app.layout.px(184),), spacing1=6, font=theme.font(0, True))
        self._capability_sections(capabilities, addons, required, parts, states)

        self.app.panel.rich_text(text, parts)
        text.configure(state="normal")
        text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD, spacing1=10)
        text.tag_configure("ok", foreground=theme.GOOD)
        text.tag_configure("b", font=theme.font(0, True))
        text.tag_configure("addon", tabs=(self.app.layout.px(170), self.app.layout.px(330)))
        text.tag_configure("chars", tabs=(self.app.layout.px(170), self.app.layout.px(290), self.app.layout.px(390), self.app.layout.px(470),
                                          self.app.layout.px(570), self.app.layout.px(640)))
        text.insert("end", "Completed quests\n", "h")
        text.insert("end", "Each completed quest counts once.\n", "dim")
        for name in self.app.order:
            sources = self.app.loaded.get("completion_sources", {}).get(name, {})
            total = len(self.app.loaded.get("completed", {}).get(name, ()))
            if sources:
                counts = " · ".join(f"{key} {sources[key]:,}" for key in ("Companion", "Questie")
                                    if key in sources)
                text.insert("end", f"{name}    {total:,} total    ", "b")
                text.insert("end", counts + "\n", "dim")
            else:
                text.insert("end", f"{name}    No history recorded yet\n", "dim")
        text.insert("end", "Addons\n", "h")
        self._addon_sections(capabilities, addons, required, text)

        addon = companion.status(self.app.sv_dir)
        words = {"missing": "not installed: Data > Install companion addon installs it",
                 "older": "version %s installed: Data > Install companion addon updates it "
                          "to %s" % (addon["installed"], addon["bundled"]),
                 "same": "version %s, up to date" % addon["installed"],
                 "newer": "version %s installed, newer than this program's %s"
                          % (addon["installed"], addon["bundled"]),
                 "linked": "version %s, linked to another copy (left alone)" % addon["installed"],
                 "no-game": "the game's AddOns folder wasn't found next to your saved data",
                 "no-bundle": "this copy of the program doesn't carry it"}
        text.insert("end", "Companion addon: %s\n" % words.get(addon["state"], "?"),
                    "bad" if addon["state"] in ("missing", "older") else "dim")
        text.insert("end", "Characters\n", "h")
        text.insert("end", "Log each character in and out once after installing an addon, "
                    "and its data appears here.\n\n", "dim")
        text.insert("end", "Character\tLast logout\tProfessions\tRecipes\t"
                    "Reputations\tBags\tSkills\n", ("b", "chars"))
        self._character_checks(text)

        newest = max((r["today"] for r in self.app.market.values() if r.get("today")),
                     default=None)
        if newest:
            text.insert("end", "Auction prices\n", "h")
            text.insert("end", "    Newest Auctionator scan: %s. Usual prices are the "
                        "median of the daily lows in the 7 days up to it.\n"
                        % newest.strftime("%d %b %Y"),
                        "dim")
        text.insert("end", "\nReading from\n", "h")
        for _, path in self.app.folders:
            text.insert("end", path + "\n", "dim")
        text.insert("end", "Wrong place? Data > Choose WoW folder...\n", "dim")
        text.configure(state="disabled")
        if first:
            self.app.settings["setup_shown"] = True
            self.app.saving.persist_settings()
        text.focus_set()

    def open_about(self):
        win, text = self.text_window("About", width=72, height=14)
        text.insert("end", "%s %s\n" % (theme.APP_NAME, theme.VERSION), "h")
        for label, value in (("Account", self.app.scope), ("Saved data", "\n    ".join(p for _, p in self.app.folders)),
                             ("Settings", ownfiles.SETTINGS_FILE), ("Error log", errlog.LOG_FILE),
                             ("Home page", self.REPO_PAGE)):
            text.insert("end", "%s\n" % label, "b")
            text.insert("end", "    %s\n" % value, "dim")
        text.insert("end", "\nFree to use, change and share under the MIT licence.\n", "dim")
        text.configure(state="disabled")

    def _capability_sections(self, capabilities, addons, required, parts, states):
        for cap in capabilities.rows(addons, self.app.loaded, self.app.by_name, self.app.trainer_data, required):
            parts.extend([(cap.title + "\t", "cap"), states[cap.state]])
            if cap.gaps:
                toggle = "Hide" if cap.title in self.setup_expanded else "Show"
                parts.append((f"   {toggle} {len(cap.gaps)}", "link",
                              ("call", partial(self.toggle_setup, cap.title))))
            parts.append(("\n" + cap.source + "\n", "dim"))
            if cap.hint:
                parts.append((cap.hint + ("\n" if cap.action else "  "), ""))
                if cap.action == "companion":
                    parts.append(("Install / update addon", "link", ("call", self.app.characters_tab.install_companion)))
                elif cap.action:
                    parts.append(("Open download page", "link", ("url", capabilities.PAGES[cap.action])))
                else:
                    parts.append(("Recheck (F5)", "link", ("call", lambda: self.app.reload())))
                parts.append(("\n", ""))
            if cap.title in self.setup_expanded:
                previous = None
                for account, who in cap.gaps:
                    if self.app.combined and previous != account:
                        parts.append(("  " + account + "\n", "b"))
                        previous = account
                    parts.append(("    " + who + " · no record yet\n", "dim"))
        parts.append(("\nSource details\n", "head"))

    def _addon_sections(self, capabilities, addons, required, text):
        for name, folder, saved, need, what in capabilities.ADDONS:
            installed = addonsource.installed(addons, folder)
            if need == "Older" and not installed:
                continue
            files = [(n, os.path.join(p, saved)) for n, p in self.app.folders
                     if saved and os.path.isfile(os.path.join(p, saved))]
            has_data = bool(files)
            if name == "Altoholic":
                mark = required["message"].split(" · ", 1)[-1]
                tag = "ok" if required["state"] == "installed" else "bad"
                if has_data and required["state"] == "missing":
                    mark += " · saved data from an earlier install"
            elif has_data and not installed:
                mark, tag = "saved data from an earlier install", "dim"
            elif has_data or (installed and not saved):
                mark, tag = "\u2713 found", "ok"
            elif installed:
                mark, tag = "installed, nothing saved yet", "dim"
            else:
                mark, tag = "not found", "bad" if need == "Required" else "dim"
            text.insert("end", name, ("b", "addon"))
            text.insert("end", "\t%s\t" % need, ("dim", "addon"))
            text.insert("end", mark + "\n", (tag, "addon"))
            line = what
            if name == "Altoholic" and tag == "bad":
                line += "\n" + required["hint"] + "\nUse Data > Check Altoholic installation."
            if has_data:
                stamps = [(n + " " if self.app.combined else "") +
                          dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d %b %H:%M")
                          for n, path in files]
                line += " (saved %s)" % ", ".join(stamps)
            text.insert("end", "    %s\n" % line, "dim")

    def _character_checks(self, text):
        for name in self.app.order:
            row = self.app.by_name[name]
            when = dt.datetime.fromtimestamp(self.app.gear_tab.logout_time(name)).strftime("%d %b %Y")
            text.insert("end", "%s (%d)\t%s" % (name, row["level"], when), "chars")
            for data in (self.app.prof_rows, self.app.recipes, self.app.reps, self.app.bags, self.app.skills):
                got = bool(data.get(name))
                text.insert("end", "\t" + ("\u2713" if got else "\u2013"),
                            ("ok" if got else "dim", "chars"))
            text.insert("end", "\n", "chars")
        text.insert("end", "Bags, bank and mail\n", "h")
        text.insert("end", "Baganator's copy is used where it has one; otherwise "
                    "Altoholic's (no soulbound counts there).\n", "dim")
        sources = defaultdict(lambda: defaultdict(set))
        for row in self.app.items:
            sources[row["character"]][row.get("source") or "?"].add(row["where"])
        for name in self.app.order:
            got = sources.get(name)
            if not got:
                text.insert("end", "    %s: nothing saved\n" % name, "dim")
                continue
            parts = ["%s from %s" % (", ".join(b for b in BUCKETS if b in places), src)
                     for src, places in sorted(got.items())]
            text.insert("end", "    %s: %s\n" % (name, "; ".join(parts)), "dim")


def build(app, notebook, toggle_page, ask):
    return HelpMenu(app, notebook, toggle_page, ask).build()
