"""The Legacy tab: account challenges and the quickest points next."""
from forever_app.panel.panelpages import Page
from forever_app.start.addonhelp import OWN, fix
from forever_app.saved import accounts, altdata
from datetime import date
from forever_app.dungeons import instanceref
from forever_app.legacy import legacy, legacydata
import os
from forever_app.window import theme
import tkinter as tk
from forever_app.legacy.legacyui import LegacyPage
from tkinter import ttk


class LegacyTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def bind_navigation(self, nav):
        """It is about the account, so it follows nobody."""
        nav.empty(lambda _show: self.legacy_page.mark(fix(self.app, OWN)))

    def build(self):
        self._build_controls()
        self._build_accounts()
        self._build_publish()

    def _build_controls(self):
        self.legacy_page = LegacyPage(self.notebook, self.follow_legacy)
        self.legacy_page.show_unlisted.set(bool(self.app.settings.get("legacy_show_unlisted", False)))

        self.legacy_page.show_unlisted.trace_add("write", self.remember_unlisted)
        self.notebook.add(self.legacy_page, text="Legacy")
        self.app.help.add(self.legacy_page, "Account Legacy",
                 "Install the companion addon, log in and log out or /reload, then press F5. "
                 "The client lists one reward set. Show unlisted reveals the other variants. A plus means "
                 "the record is incomplete. Missing points are never treated as zero.")

    def _build_accounts(self):
        self.app.help.add(self.legacy_page, "Quickest points next",
                 "Click a heading to sort within groups. The shortlist follows your filters. "
                 "It compares remaining criteria, not play time. The suggested character is the "
                 "highest matching level or profession rank among the characters in view. "
                 "Choose a link for details and use Back or Alt+Left to return.")
        anchor_name = next((n for n, p in self.app.folders if os.path.normcase(os.path.abspath(p))
                            == os.path.normcase(os.path.abspath(self.app.sv_dir))), self.app.folders[0][0])
        self.legacy_account = tk.StringVar(value=anchor_name)

        if self.app.combined:
            legacy_bar = ttk.Frame(self.legacy_page)
            legacy_bar.pack(before=self.legacy_page.score, fill="x", pady=(0, 5))
            ttk.Label(legacy_bar, text="Account").pack(side="left", padx=(0, 7))
            legacy_box = ttk.Combobox(legacy_bar, state="readonly", textvariable=self.legacy_account,
                                      values=[n for n, _ in self.app.folders], width=20)
            legacy_box.pack(side="left")
            legacy_box.bind("<<ComboboxSelected>>", self.change_legacy)
            ttk.Label(legacy_bar, text="Legacy progress belongs to this account.",
                      foreground=theme.DIM).pack(side="left", padx=10)

    def _build_publish(self):
        self.app.tab(self.notebook, self.legacy_page, self.fill_legacy, ahead=False)

    def return_to_legacy(self, account=None):
        if self.app.combined and account:
            self.legacy_account.set(account)
            self.change_legacy()
        self.app.panel.clear_alert_return()
        self.app.panel.close_drawer()
        self.notebook.select(self.legacy_page)
        self.legacy_page.tree.focus_set()

    def follow_legacy(self, target):
        kind, value = target[:2]
        self.app.panel.close_drawer()
        self.app.panel.clear_alert_return()
        self.app.panel.nav["stack"].append(Page(("legacy",), "Legacy", self.return_to_legacy))
        if kind == "zone":
            self.app.zones_tab.open_outdoor(zone=value, who=self.app.who.current_character())
        elif kind == "instance":
            self.app.dungeons_tab.open_dungeon_named(value, target[2])
        elif kind == "reputation":
            self.app.reputation_tab.open_reputation(value, None, target[2])
        elif kind == "plan":
            self.app.professions_tab.open_plan(value, target[2])
        elif kind == "character":
            self.app.characters_tab.go_characters(value)
            self.app.characters_tab.select_character_row(value)
        if self.notebook.select() != str(self.legacy_page):
            self.app.panel.nav["stack"].clear()
            self.app.panel.tab_return("Legacy", self.return_to_legacy)

    def remember_unlisted(self, *_args):
        self.app.settings["legacy_show_unlisted"] = self.legacy_page.show_unlisted.get()
        self.app.saving.persist_settings()

    def change_legacy(self, _event=None):
        self.legacy_page.character.set("All characters")
        self.app.fills.again(self.legacy_page)

    def fill_legacy(self):
        try:
            data, source = legacydata.catalogue(self.app.game_addons)
        except (OSError, ValueError):
            self.legacy_page.info.configure(text="Legacy catalogue unavailable. Restore data/legacy and refresh.")
            return
        dungeons = self.app.dungeons_tab.index.dungeon_list()
        instances = {e["name"]: False for e in dungeons}
        instances.update({r[0]: True for r in instanceref.RAIDS.values()})
        account = self.legacy_account.get()
        people = {name: self.app.by_name[name] for name in self.app.who.visible() if self.app.by_name[name]["account"] == account}
        state = self.app.loaded["legacies"][account] if self.app.combined else self.app.legacy_state
        if state and "backups" not in state:
            if self.app.combined:
                roster = [r for r in self.app.characters if r["account"] == account]
                state["backups"] = accounts.backups(dict(self.app.folders)[account], roster, self.app.loaded["labels"][account])
            else:
                state["backups"] = altdata.legacy_backups(self.app.sv_dir)
        rows = legacy.challenges(data, state, people, self.app.prof_rows, self.app.factions, instances)
        plan = self.app.reference.plan if state.get("achievements") else None
        if plan:
            def quest_zone(qid):
                quest = plan.db._safe("Quest-%d-S" % qid)
                return plan.zones.get(quest.get(17)) if isinstance(quest, dict) else None

            ranges = {e["name"]: e["levels"][1:] for e in dungeons}
            legacy.dungeon_evidence(rows, people, plan.completed, quest_zone, ranges)
        listed = "Challenges as of " + date.fromisoformat(data["snapshot"]).strftime("%d %b %Y")
        self.legacy_page.load(rows, state, listed if source == "Bundled" else listed + ", from " + source, people)
        self.legacy_page.mark(fix(self.app, OWN))
