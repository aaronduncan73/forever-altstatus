"""Legacy controls and actions for one Forever Alt Status window."""


def build(app, notebook):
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

    # ---- Account Legacy ---------------------------------------------------

    def return_to_legacy(account=None):
        if app.combined and account:
            legacy_account.set(account)
            change_legacy()
        app.clear_alert_return()
        app.close_drawer()
        notebook.select(legacy_page)
        legacy_page.tree.focus_set()

    def follow_legacy(target):
        kind, value = target[:2]
        app.close_drawer()
        app.clear_alert_return()
        app.nav["stack"].append((("legacy",), "Legacy", return_to_legacy))
        if kind == "zone":
            app.open_outdoor(zone=value, who=app.current_character())
        elif kind == "instance":
            app.open_dungeon_named(value, target[2])
        elif kind == "reputation":
            app.open_reputation(value, None, target[2])
        elif kind == "plan":
            app.open_plan(value, target[2])
        elif kind == "character":
            app.go_to(app.chars_tab.frame, value)
            app.select_row(app.chars_tab, value)
        if notebook.select() != str(legacy_page):
            app.nav["stack"].clear()
            app.nav["alert_tab"] = notebook.select(), return_to_legacy
            app.alert_back.configure(text="‹  Back to Legacy")
            app.alert_back.pack(before=app.main_split, anchor="w", padx=8)

    legacy_page = LegacyPage(notebook, follow_legacy)
    legacy_page.show_unlisted.set(bool(app.settings.get("legacy_show_unlisted", False)))

    def remember_unlisted(*_args):
        app.settings["legacy_show_unlisted"] = legacy_page.show_unlisted.get()
        app.persist_settings()

    legacy_page.show_unlisted.trace_add("write", remember_unlisted)
    notebook.add(legacy_page, text="Legacy")
    app.add_help(legacy_page, "Account Legacy",
             "Update ForeverAltStatus to 1.6.0, log in and log out or /reload, then press F5. "
             "The client lists one reward set. Show unlisted reveals the other variants. A plus means "
             "the record is incomplete. Missing points are never treated as zero.")
    app.add_help(legacy_page, "Quickest points next",
             "Click a heading to sort within groups. The shortlist follows your filters. "
             "It compares remaining criteria, not play time. The suggested character is the "
             "highest matching level or profession rank among the characters in view. "
             "Choose a link for details and use Back or Alt+Left to return.")
    app.legacy_dirty = True
    anchor_name = next((n for n, p in app.folders if os.path.normcase(os.path.abspath(p))
                        == os.path.normcase(os.path.abspath(app.sv_dir))), app.folders[0][0])
    legacy_account = tk.StringVar(value=anchor_name)

    def change_legacy(_event=None):

        app.legacy_dirty = True
        legacy_page.character.set("All characters")
        fill_legacy()

    if app.combined:
        legacy_bar = ttk.Frame(legacy_page)
        legacy_bar.pack(before=legacy_page.score, fill="x", pady=(0, 5))
        ttk.Label(legacy_bar, text="Account").pack(side="left", padx=(0, 7))
        legacy_box = ttk.Combobox(legacy_bar, state="readonly", textvariable=legacy_account,
                                  values=[n for n, _ in app.folders], width=20)
        legacy_box.pack(side="left")
        legacy_box.bind("<<ComboboxSelected>>", change_legacy)
        ttk.Label(legacy_bar, text="Legacy progress belongs to this account.",
                  foreground=theme.DIM).pack(side="left", padx=10)

    def fill_legacy():

        if not app.legacy_dirty or notebook.select() != str(legacy_page):
            return
        try:
            data, source = legacydata.catalogue(app.game_addons)
        except (OSError, ValueError):
            legacy_page.info.configure(text="Legacy catalogue unavailable. Restore data/legacy and refresh.")
            return
        dungeons = app.dungeon_list()
        instances = {e["name"]: False for e in dungeons}
        instances.update({r[0]: True for r in instanceref.RAIDS.values()})
        account = legacy_account.get()
        people = {name: app.by_name[name] for name in app.visible() if app.by_name[name]["account"] == account}
        state = app.loaded["legacies"][account] if app.combined else app.legacy_state
        if state and "backups" not in state:
            if app.combined:
                roster = [r for r in app.characters if r["account"] == account]
                state["backups"] = accounts.backups(dict(app.folders)[account], roster, app.loaded["labels"][account])
            else:
                state["backups"] = altdata.legacy_backups(app.sv_dir)
        rows = legacy.challenges(data, state, people, app.prof_rows, app.factions, instances)
        plan = app.quest_planner() if state.get("achievements") else None
        if plan:
            def quest_zone(qid):
                quest = plan.db._safe("Quest-%d-S" % qid)
                return plan.zones.get(quest.get(17)) if isinstance(quest, dict) else None

            ranges = {e["name"]: e["levels"][1:] for e in dungeons}
            legacy.dungeon_evidence(rows, people, plan.completed, quest_zone, ranges)
        legacy_page.load(rows, state, f"{source} {data['snapshot']}", people)
        app.legacy_dirty = False

    app.tab(notebook, legacy_page, "legacy", fill_legacy)

    # Interfaces used by the other pages.
    app.fill_legacy = fill_legacy
    app.legacy_page = legacy_page
    app.return_to_legacy = return_to_legacy
