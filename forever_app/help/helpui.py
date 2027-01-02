"""Setup diagnostics, help and update commands."""
from forever_app.program import background, errlog, folders
from forever_app.start import companion
import json
from forever_app.program import macupdate, network
import os
from forever_app.quests import questnotes
import re
import sys
from forever_app.window import theme
import time
import tkinter as tk
from forever_app.program import ownfiles
from forever_app.start import plainfacts
from forever_app.start.setupcheck import SetupCheck
from forever_app.help.whatsnew import WhatsNew
from forever_app.window import widgets

AGAIN = 10 * 60 * 1000          # ms until the next look for the files of a release that has only just come out
OFFERS, WEEKLY = "update_offers", "weekly"      # setting: for who doesn't want every version. Without it each one is offered
TOLD = "update_told"            # setting: [this version, when it was new here or the last offer was made]
WEEK = 7 * 24 * 3600            # seconds


class HelpMenu:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook, toggle_page, ask):
        self.app, self.toggle_page, self.ask = app, toggle_page, ask
        self.notebook = notebook

    def build(self):
        self._build_commands()
        self._build_checks()
        self._build_publish()
        return self.help_menu, self.setup.open

    def _build_commands(self):
        # ---- Help menu: version and updates -----------------------------------
        self.app.whats_new = WhatsNew(self.app)
        self.help_menu = tk.Menu(self.app.menubar, tearoff=False)
        self.app.menubar.add_cascade(label="Help", menu=self.help_menu)
        self.REPO_PAGE = "https://github.com/%s" % theme.REPO

        # A copy that can put a newer one in its place: the installed one on Windows, the app on a Mac.
        self.INSTALLED = not folders.EXAMPLE and (macupdate.possible() if folders.MAC_APP else folders.installed())
        self.update = {"latest": None, "setup": None, "page": None}

        self.notes_check = {"active": False}

    def _build_checks(self):
        self.app.callbacks.after(8000, self.startup_update_check, name="updates")
        if folders.MAC_APP and not folders.EXAMPLE:
            self.app.callbacks.after(1000, self.settle_update, name="settle")

        self.app.commands.menu(self.help_menu, "help", label="Help for this page", accelerator="F1", keys=("<F1>",),
                               aliases=("how", "what can i do"), command=self.toggle_page)
        self.app.commands.menu(self.help_menu, "whats-this", label="What's this?", accelerator="Shift+F1",
                               keys=("<Shift-F1>",), aliases=("ask", "point"), command=self.ask)
        self.app.commands.menu(self.help_menu, "whats-new", label="What's new", aliases=("changes", "release notes", "version"),
                               command=self.app.whats_new.open)
        self.help_menu.add_separator()
        self.app.commands.menu(self.help_menu, "update", label="Check for updates", command=self.check_updates)
        self.app.commands.menu(self.help_menu, "download", label="Open the download page", command=self.open_repo)
        self.download_index = self.help_menu.index("end") or 0

        self.app.commands.menu(self.help_menu, "errors", label="Open the error log", command=self.open_error_log)

        self.app.commands.menu(self.help_menu, "report", label="Report a problem...",
                               aliases=("diagnostic report", "log", "bug"), command=self.report_problem)

    def _build_publish(self):
        self.setup = SetupCheck(self.app)
        self.app.commands.menu(self.help_menu, "setup", label="Setup check", command=self.setup.open)
        self.app.commands.menu(self.help_menu, "facts", label=plainfacts.TITLE, aliases=("safe", "privacy", "virus", "personal", "files"),
                               command=self.open_facts)
        self.help_menu.add_separator()
        self.app.commands.menu(self.help_menu, "about", label="About %s %s" % (theme.APP_NAME, theme.VERSION),
                              command=self.open_about)

        # Interfaces used by the other pages.
        self.app.open_setup_check, self.app.welcome = self.setup.open, self.setup.welcome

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
            self.app.gear_tab.planner.nearby = {}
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
            from forever_app.program import updater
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
            if self.version_tuple(offer.version) <= self.version_tuple(theme.VERSION):
                if not quiet:
                    self.app.say("You have the latest version (%s)." % theme.VERSION)
            elif offer.building and folders.FROZEN:         # the scripts need none of its files
                self.wait_for_files(offer.version, quiet)
            else:
                self.offered(offer, quiet)

        background.start(self.app.callbacks, work, done, failed)

    def wait_for_files(self, latest, quiet):
        self.app.callbacks.after(AGAIN, lambda: self.check_updates(quiet=True), name="updates")
        if not quiet:
            self.app.say("Version %s has only just come out, and its download isn't ready yet. "
                         "It will be offered here in a few minutes." % latest)

    def offered(self, offer, quiet):
        latest = offer.version
        self.update.update(latest=latest, setup=offer.tag, page=offer.page)
        self.help_menu.entryconfigure(self.download_index, label="Update to version %s" % latest
                                      if self.INSTALLED and offer.tag else
                                      "Open the download page (%s is out)" % latest)
        self.app.commands.actions["download"].label = self.help_menu.entrycget(self.download_index, "label")
        # A version skipped from the bar stays quiet at startup;
        # asking from the Help menu always shows it.
        if not quiet:
            self.show_update_bar()
        elif self.app.settings.get("skip_version") != latest and not self.told_lately():
            self.show_update_bar()
            self.told()

    def settle_update(self):
        """On a Mac: the app that this one replaced can go now. Or else this is that app, and it was put back."""
        background.start(self.app.callbacks, macupdate.settle, self.tell_put_back)

    def tell_put_back(self, version):
        if not version:
            return
        self.app.settings["skip_version"] = version
        self.app.saving.persist_settings()
        self.app.update_bar.show(self.app.update_bar.APP, "Version %s didn't open on this Mac, so version %s was put back."
                                 % (version, theme.VERSION),
                                 [("Open the download page", self.open_download_page), ("Not now", self.hide_update_bar)])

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
        from forever_app.program import updater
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
        """Every start, unless they want to hear of new versions only when they ask."""
        if self.app.settings.get("check_updates_on_start", True):
            self.check_updates(quiet=True)

    def told(self):
        if self.app.settings.get(OFFERS) == WEEKLY:
            self.app.settings[TOLD] = [theme.VERSION, int(time.time())]
            self.app.saving.persist_settings()

    def told_lately(self):
        """With one offer a week at most: whether the last one was less than a week ago, or this version is new here."""
        if self.app.settings.get(OFFERS) != WEEKLY:
            return False
        last = self.app.settings.get(TOLD)
        if not last or last[0] != theme.VERSION:
            self.told()
            return True
        return 0 <= time.time() - last[1] < WEEK

    def open_error_log(self):
        if not os.path.exists(errlog.LOG_FILE):
            self.app.say("Nothing has gone wrong: the error log is empty.")
            return
        try:
            folders.show(errlog.LOG_FILE)
        except OSError:                         # such as no program for a .log file
            errlog.note()
            self.app.say("It couldn't be opened. The error log is %s" % errlog.LOG_FILE)

    def report_problem(self):
        from forever_app.program import diagnostics
        return diagnostics.open_report(self.app, self.text_window)

    def text_window(self, title, width=92, height=30):
        """A child window holding a read-only text area. -> (window, text)."""
        win = self.app.layout.child_window(title)
        return win, widgets.text_area(win, width, height)

    def open_facts(self):
        return plainfacts.show(self.app.root, [path for _account, path in self.app.folders], companion.addons_dir(self.app.sv_dir))

    def open_about(self):
        win, text = self.text_window("About", width=72, height=16)
        text.insert("end", "%s %s\n" % (theme.APP_NAME, theme.VERSION), "h")
        addon = companion.status(self.app.sv_dir)["installed"]
        for label, value in (("Companion addon", addon or "Not installed"), ("Account", self.app.scope), ("Saved data", "\n    ".join(p for _, p in self.app.folders)),
                             ("Settings", ownfiles.SETTINGS_FILE), ("Error log", errlog.LOG_FILE),
                             ("Home page", self.REPO_PAGE)):
            text.insert("end", "%s\n" % label, "b")
            text.insert("end", "    %s\n" % value, "dim")
        text.insert("end", "\nFree to use, change and share under the MIT licence.\n", "dim")
        text.configure(state="disabled")


def build(app, notebook, toggle_page, ask):
    return HelpMenu(app, notebook, toggle_page, ask).build()
