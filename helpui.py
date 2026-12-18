"""Helpui controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import companion
    import datetime as dt
    import errlog
    import json
    import os
    import questnotes
    import re
    import sys
    import theme
    import threading
    import time
    import tkinter as tk
    from altdata import BUCKETS
    from altgui import ADDONS, HERE, SETTINGS_FILE
    from collections import defaultdict
    from functools import partial
    from tkinter import ttk

    # ---- Help menu: version and updates -----------------------------------
    help_menu = tk.Menu(app.menubar, tearoff=False)
    app.menubar.add_cascade(label="Help", menu=help_menu)
    REPO_PAGE = "https://github.com/%s" % theme.REPO

    def version_tuple(text):
        return tuple(int(x) for x in re.findall(r"\d+", text)[:3])

    INSTALLED = getattr(sys, "frozen", False) and os.path.exists(os.path.join(HERE, "unins000.exe"))
    update = {"latest": None, "setup": None, "page": None}

    notes_check = {"active": False}

    def check_notes():
        if not app.auto_var.get() or notes_check["active"]:
            return
        notes_check["active"] = True

        def apply_notes(data):
            notes_check["active"] = False
            if not data or not app.auto_var.get() or data["version"] <= app.quest_book.shared["version"]:
                return
            app.quest_book.shared = data
            app.planner.pop("nearby", None)
            if app.nav["open"] and app.nav["stack"] and app.nav["stack"][-1][0][0] == "quest":
                if not any(getattr(w, "form", None) is not None for w in app.atlas_widgets):
                    app.nav["stack"].pop()[2]()

        def worker():
            data = None
            try:
                data = questnotes.refresh(app.quest_book.folder, True)
            finally:
                app.callbacks.after(0, apply_notes, data)

        threading.Thread(target=worker, daemon=True).start()

    def check_updates(quiet=False):
        """Ask GitHub for the newest published release (not the code on main,
        which can be ahead of what's released)."""
        check_notes()
        if not quiet:
            app.say("Checking GitHub for a newer version...")

        def work():
            import urllib.request
            try:
                url = "https://api.github.com/repos/%s/releases/latest" % theme.REPO
                request = urllib.request.Request(url, headers={
                    "User-Agent": theme.APP_NAME, "Accept": "application/vnd.github+json"})
                import updater
                with urllib.request.urlopen(request, timeout=15) as response:
                    payload = response.read(2**20 + 1)
                    if len(payload) > 2**20 or response.geturl() != url:
                        raise ValueError("Unexpected release metadata")
                    latest, setup, page = updater.offer(json.loads(payload))
            except Exception as err:
                errlog.note()
                app.callbacks.after(0, lambda e=err: quiet or app.say(
                    "Couldn't check for updates (offline?).", [str(e)]))
                return
            app.callbacks.after(0, lambda: done(latest, setup, page))

        def done(latest, setup, page):
            app.settings["last_update_check"] = time.time()
            app.persist_settings()
            if not latest:
                if not quiet:
                    app.say("Couldn't read the latest version on GitHub.")
                return
            if version_tuple(latest) > version_tuple(theme.VERSION):
                update.update(latest=latest, setup=setup, page=page)
                help_menu.entryconfigure(1, label="Update to version %s" % latest
                                         if INSTALLED and setup else
                                         "Open the download page (%s is out)" % latest)
                app.commands.actions["download"].label = help_menu.entrycget(1, "label")
                # A version skipped from the bar stays quiet at startup;
                # asking from the Help menu always shows it.
                if quiet and app.settings.get("skip_version") == latest:
                    return
                show_update_bar()
            elif not quiet:
                app.say("You have the latest version (%s)." % theme.VERSION)

        threading.Thread(target=work, daemon=True).start()

    def hide_update_bar():
        app.update_bar.clear(app.update_bar.APP)

    def show_update_bar():
        latest = update["latest"]
        one_step = INSTALLED and update["setup"]

        def now():
            hide_update_bar()
            if one_step:
                install_update()
            else:
                open_download_page()

        def skip():
            app.settings["skip_version"] = latest
            app.persist_settings()
            hide_update_bar()
            app.say("Version %s skipped. Help > Check for updates still offers it." % latest)

        message = "Version %s is available (you have %s)." % (latest, theme.VERSION)
        actions = [("Update now" if one_step else "Open the download page", now),
                   ("Not now", hide_update_bar), ("Skip this version", skip)]
        hint = None
        if not one_step:
            hint = ("Run ForeverAltStatus-Setup.exe from the page, or unzip the portable zip over "
                    "this folder (your settings stay)." if getattr(sys, "frozen", False) else
                    "On the page: Code > Download ZIP, then copy the files over these.")
        link = ("What's new", open_download_page) if update["page"] else None
        app.update_bar.show(app.update_bar.APP, message, actions, link=link, hint=hint)

    def install_update():
        import updater
        if update.get("busy"):
            return
        latest, tag = update["latest"], update["setup"]
        if tag != "v" + latest:
            open_download_page()
            return
        update["busy"] = True
        app.say("Downloading and checking version %s before closing..." % latest)

        def fallback(message):
            update["busy"] = False
            app.update_bar.show(app.update_bar.APP, message,
                            [("Open download page", open_download_page), ("Not now", hide_update_bar)])

        def work():
            try:
                target = updater.download(tag)
            except Exception:
                errlog.note()
                app.callbacks.after(0, lambda: fallback("Update could not be verified. Nothing installed."))
                return
            try:
                app.callbacks.after(0, lambda: run(target))
            except (RuntimeError, tk.TclError):
                updater.cleanup(target)

        def run(target):
            update["busy"] = False
            if update["setup"] != tag:
                updater.cleanup(target)
                fallback("The available version changed. Check for updates again.")
                return
            try:
                if not updater.finish(target, app.on_close):
                    fallback("Update cancelled. Save your changes before updating.")
            except Exception:
                errlog.note()
                fallback("Could not start the installer. The app is still open.")

        threading.Thread(target=work, daemon=True).start()

    def open_download_page():
        import webbrowser
        webbrowser.open(update["page"] or
                        REPO_PAGE + ("/releases/latest" if getattr(sys, "frozen", False) else ""))

    def open_repo():
        if update["latest"] and INSTALLED and update["setup"]:
            hide_update_bar()
            install_update()
            return
        # The .exe comes from the Releases page; the scripts from the code.
        open_download_page()

    def startup_update_check():
        """Every start, when "Check for updates when it starts" is on."""
        if not app.settings.get("check_updates_on_start", True):
            return
        check_updates(quiet=True)

    app.callbacks.after(8000, startup_update_check, name="updates")

    app.commands.menu(help_menu, "update", label="Check for updates", command=check_updates)
    app.commands.menu(help_menu, "download", label="Open the download page", command=open_repo)

    def open_error_log():
        if not os.path.exists(errlog.LOG_FILE):
            app.say("Nothing has gone wrong: the error log is empty.")
        elif sys.platform == "win32":
            os.startfile(errlog.LOG_FILE)
        else:
            import webbrowser
            webbrowser.open("file://" + errlog.LOG_FILE)
    app.commands.menu(help_menu, "errors", label="Open the error log", command=open_error_log)

    def report_problem():
        """Open a new GitHub issue with the version filled in, and the newest
        error log entry (home folder hidden) for the reporter to look over."""
        import platform
        import urllib.parse
        import webbrowser
        kind = ".exe" if getattr(sys, "frozen", False) else "scripts"
        lines = ["**What happened?**", "", "", "**What did you expect?**", "", "", "---",
                 "%s %s (%s), %s, Python %s" % (theme.APP_NAME, theme.VERSION, kind,
                                                platform.platform(terse=True),
                                                platform.python_version())]
        try:
            with open(errlog.LOG_FILE, encoding="utf-8", errors="replace") as fh:
                entries = fh.read().strip().split("\n\n")
            last = entries[-1].replace(os.path.expanduser("~"), "~")[-1500:]
            lines += ["", "Newest entry in altstatus-error.log (check it before sending):",
                      "```", last, "```"]
        except OSError:
            pass
        query = urllib.parse.urlencode({"title": "", "body": "\n".join(lines)})
        webbrowser.open("%s/issues/new?%s" % (REPO_PAGE, query))
        app.say("Opened a new problem report on GitHub (you need a free GitHub account to send it).")
    app.commands.menu(help_menu, "report", label="Report a problem...", command=report_problem)

    def text_window(title, width=92, height=30):
        """A child window holding a read-only text area. -> (window, text)."""
        win = app.child_window(title)
        height = min(height, max(12, (app.root.winfo_screenheight() - 160) // theme.row_height()))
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

    setup_expanded = set()

    def toggle_setup(title):
        y = app.drawer_text.yview()[0]
        setup_expanded.symmetric_difference_update({title})
        open_setup_check()
        app.drawer_text.yview_moveto(y)

    def open_setup_check(first=False):
        """Which addons the window can use, which were found, and which
        characters have saved data for each part of the window."""
        import capabilities
        addons = companion.addons_dir(app.sv_dir)
        required = companion.altoholic(app.sv_dir)
        text = app.detail_window(("setup",), "Setup check", open_setup_check)
        if text is None:
            text = app.drawer_text
        parts = [("What you can do now\n", "head"),
                 ("Show opens the list of characters with missing data.\n", "dim")]
        if first:
            parts.append(("Welcome. Reopen this list under Help → Setup check.\n", "dim"))
        states = {"Ready": ("✓ Ready", "gain"), "Partial": ("~ Partial", "sub"),
                  "Missing": ("– Missing", "bad")}
        text.tag_configure("cap", tabs=(app.px(184),), spacing1=6, font=theme.font(0, True))
        for cap in capabilities.rows(addons, app.loaded, app.by_name, app.trainer_data, required):
            parts.extend([(cap.title + "\t", "cap"), states[cap.state]])
            if cap.gaps:
                toggle = "Hide" if cap.title in setup_expanded else "Show"
                parts.append((f"   {toggle} {len(cap.gaps)}", "link",
                              ("call", partial(toggle_setup, cap.title))))
            parts.append(("\n" + cap.source + "\n", "dim"))
            if cap.hint:
                parts.append((cap.hint + ("\n" if cap.action else "  "), ""))
                if cap.action == "companion":
                    parts.append(("Install / update addon", "link", ("call", app.install_companion)))
                elif cap.action:
                    parts.append(("Open download page", "link", ("url", capabilities.PAGES[cap.action])))
                else:
                    parts.append(("Recheck (F5)", "link", ("call", lambda: app.reload())))
                parts.append(("\n", ""))
            if cap.title in setup_expanded:
                previous = None
                for account, who in cap.gaps:
                    if app.combined and previous != account:
                        parts.append(("  " + account + "\n", "b"))
                        previous = account
                    parts.append(("    " + who + " · no record yet\n", "dim"))
        parts.append(("\nSource details\n", "head"))
        app.rich_text(text, parts)
        text.configure(state="normal")
        text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD, spacing1=10)
        text.tag_configure("ok", foreground=theme.GOOD)
        text.tag_configure("b", font=theme.font(0, True))
        text.tag_configure("addon", tabs=(app.px(170), app.px(330)))
        text.tag_configure("chars", tabs=(app.px(170), app.px(290), app.px(390), app.px(470),
                                          app.px(570), app.px(640)))
        text.insert("end", "Completed quests\n", "h")
        text.insert("end", "Each completed quest counts once.\n", "dim")
        for name in app.order:
            sources = app.loaded.get("completion_sources", {}).get(name, {})
            total = len(app.loaded.get("completed", {}).get(name, ()))
            if sources:
                counts = " · ".join(f"{key} {sources[key]:,}" for key in ("Companion", "Questie")
                                    if key in sources)
                text.insert("end", f"{name}    {total:,} total    ", "b")
                text.insert("end", counts + "\n", "dim")
            else:
                text.insert("end", f"{name}    No history recorded yet\n", "dim")
        text.insert("end", "Addons\n", "h")
        for name, folder, saved, need, what in ADDONS:
            installed = capabilities.installed(addons, folder)
            if need == "Older" and not installed:
                continue
            files = [(n, os.path.join(p, saved)) for n, p in app.folders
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
                stamps = [(n + " " if app.combined else "") +
                          dt.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%d %b %H:%M")
                          for n, path in files]
                line += " (saved %s)" % ", ".join(stamps)
            text.insert("end", "    %s\n" % line, "dim")
        addon = companion.status(app.sv_dir)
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
        for name in app.order:
            row = app.by_name[name]
            when = dt.datetime.fromtimestamp(app.logout_time(name)).strftime("%d %b %Y")
            text.insert("end", "%s (%d)\t%s" % (name, row["level"], when), "chars")
            for data in (app.prof_rows, app.recipes, app.reps, app.bags, app.skills):
                got = bool(data.get(name))
                text.insert("end", "\t" + ("\u2713" if got else "\u2013"),
                            ("ok" if got else "dim", "chars"))
            text.insert("end", "\n", "chars")
        text.insert("end", "Bags, bank and mail\n", "h")
        text.insert("end", "Baganator's copy is used where it has one; otherwise "
                    "Altoholic's (no soulbound counts there).\n", "dim")
        sources = defaultdict(lambda: defaultdict(set))
        for row in app.items:
            sources[row["character"]][row.get("source") or "?"].add(row["where"])
        for name in app.order:
            got = sources.get(name)
            if not got:
                text.insert("end", "    %s: nothing saved\n" % name, "dim")
                continue
            parts = ["%s from %s" % (", ".join(b for b in BUCKETS if b in places), src)
                     for src, places in sorted(got.items())]
            text.insert("end", "    %s: %s\n" % (name, "; ".join(parts)), "dim")
        newest = max((r["today"] for r in app.market.values() if r.get("today")),
                     default=None)
        if newest:
            text.insert("end", "Auction prices\n", "h")
            text.insert("end", "    Newest Auctionator scan: %s. Usual prices are the "
                        "median of the daily lows in the 7 days up to it.\n"
                        % newest.strftime("%d %b %Y"),
                        "dim")
        text.insert("end", "\nReading from\n", "h")
        for _, path in app.folders:
            text.insert("end", path + "\n", "dim")
        text.insert("end", "Wrong place? Data > Choose WoW folder...\n", "dim")
        text.configure(state="disabled")
        if first:
            app.settings["setup_shown"] = True
            app.persist_settings()
        text.focus_set()

    def open_about():
        win, text = text_window("About", width=72, height=14)
        text.insert("end", "%s %s\n" % (theme.APP_NAME, theme.VERSION), "h")
        for label, value in (("Account", app.scope), ("Saved data", "\n    ".join(p for _, p in app.folders)),
                             ("Settings", SETTINGS_FILE), ("Error log", errlog.LOG_FILE),
                             ("Home page", REPO_PAGE)):
            text.insert("end", "%s\n" % label, "b")
            text.insert("end", "    %s\n" % value, "dim")
        text.insert("end", "\nFree to use, change and share under the MIT licence.\n", "dim")
        text.configure(state="disabled")

    app.commands.menu(help_menu, "setup", label="Setup check", command=open_setup_check)
    help_menu.add_separator()
    app.commands.menu(help_menu, "about", label="About %s %s" % (theme.APP_NAME, theme.VERSION),
                          command=open_about)

    # Interfaces used by the other pages.
    app.open_setup_check = open_setup_check
    return help_menu, open_setup_check
