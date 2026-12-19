"""Legacy controls and actions for one Forever Alt Status window."""
import accounts
import altdata
import instanceref
import legacy
import legacydata
import os
import theme
import tkinter as tk
from legacyui import LegacyPage
from tkinter import ttk


class LegacyTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def build(self):
        self._build_controls()
        self._build_accounts()
        self._build_publish()

    def _build_controls(self):
        self.legacy_page = LegacyPage(self.notebook, self.follow_legacy)
        self.legacy_page.show_unlisted.set(bool(self.app.settings.get("legacy_show_unlisted", False)))

        self.legacy_page.show_unlisted.trace_add("write", self.remember_unlisted)
        self.notebook.add(self.legacy_page, text="Legacy")
        self.app.add_help(self.legacy_page, "Account Legacy",
                 "Update ForeverAltStatus to 1.6.0, log in and log out or /reload, then press F5. "
                 "The client lists one reward set. Show unlisted reveals the other variants. A plus means "
                 "the record is incomplete. Missing points are never treated as zero.")

    def _build_accounts(self):
        self.app.add_help(self.legacy_page, "Quickest points next",
                 "Click a heading to sort within groups. The shortlist follows your filters. "
                 "It compares remaining criteria, not play time. The suggested character is the "
                 "highest matching level or profession rank among the characters in view. "
                 "Choose a link for details and use Back or Alt+Left to return.")
        self.app.legacy_dirty = True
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
        self.app.tab(self.notebook, self.legacy_page, "legacy", self.fill_legacy)

        # Interfaces used by the other pages.
        self.app.fill_legacy = self.fill_legacy
        self.app.legacy_page = self.legacy_page
        self.app.return_to_legacy = self.return_to_legacy

    def return_to_legacy(self, account=None):
        if self.app.combined and account:
            self.legacy_account.set(account)
            self.change_legacy()
        self.app.clear_alert_return()
        self.app.close_drawer()
        self.notebook.select(self.legacy_page)
        self.legacy_page.tree.focus_set()

    def follow_legacy(self, target):
        kind, value = target[:2]
        self.app.close_drawer()
        self.app.clear_alert_return()
        self.app.nav["stack"].append((("legacy",), "Legacy", self.return_to_legacy))
        if kind == "zone":
            self.app.open_outdoor(zone=value, who=self.app.current_character())
        elif kind == "instance":
            self.app.open_dungeon_named(value, target[2])
        elif kind == "reputation":
            self.app.open_reputation(value, None, target[2])
        elif kind == "plan":
            self.app.open_plan(value, target[2])
        elif kind == "character":
            self.app.go_to(self.app.chars_tab.frame, value)
            self.app.select_row(self.app.chars_tab, value)
        if self.notebook.select() != str(self.legacy_page):
            self.app.nav["stack"].clear()
            self.app.nav["alert_tab"] = self.notebook.select(), self.return_to_legacy
            self.app.alert_back.configure(text="‹  Back to Legacy")
            self.app.alert_back.pack(before=self.app.main_split, anchor="w", padx=8)

    def remember_unlisted(self, *_args):
        self.app.settings["legacy_show_unlisted"] = self.legacy_page.show_unlisted.get()
        self.app.persist_settings()

    def change_legacy(self, _event=None):

        self.app.legacy_dirty = True
        self.legacy_page.character.set("All characters")
        self.fill_legacy()

    def fill_legacy(self):

        if not self.app.legacy_dirty or self.notebook.select() != str(self.legacy_page):
            return
        try:
            data, source = legacydata.catalogue(self.app.game_addons)
        except (OSError, ValueError):
            self.legacy_page.info.configure(text="Legacy catalogue unavailable. Restore data/legacy and refresh.")
            return
        dungeons = self.app.dungeon_list()
        instances = {e["name"]: False for e in dungeons}
        instances.update({r[0]: True for r in instanceref.RAIDS.values()})
        account = self.legacy_account.get()
        people = {name: self.app.by_name[name] for name in self.app.visible() if self.app.by_name[name]["account"] == account}
        state = self.app.loaded["legacies"][account] if self.app.combined else self.app.legacy_state
        if state and "backups" not in state:
            if self.app.combined:
                roster = [r for r in self.app.characters if r["account"] == account]
                state["backups"] = accounts.backups(dict(self.app.folders)[account], roster, self.app.loaded["labels"][account])
            else:
                state["backups"] = altdata.legacy_backups(self.app.sv_dir)
        rows = legacy.challenges(data, state, people, self.app.prof_rows, self.app.factions, instances)
        plan = self.app.quest_planner() if state.get("achievements") else None
        if plan:
            def quest_zone(qid):
                quest = plan.db._safe("Quest-%d-S" % qid)
                return plan.zones.get(quest.get(17)) if isinstance(quest, dict) else None

            ranges = {e["name"]: e["levels"][1:] for e in dungeons}
            legacy.dungeon_evidence(rows, people, plan.completed, quest_zone, ranges)
        self.legacy_page.load(rows, state, f"{source} {data['snapshot']}", people)
        self.app.legacy_dirty = False


def build(app, notebook):
    return LegacyTab(app, notebook).build()
