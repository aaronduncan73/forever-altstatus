"""Characters controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import accounts
    import altstatus
    import companion
    import legacy
    import levelling
    import theme
    import tkinter as tk
    import travel
    import voidquest
    from altdata import BAGS_WARN_FREE, MAIL_WARN_DAYS, SECONDARY, money, next_rank
    from altgui import (
        AlertCells, AlertLinks, CompanionNotice, altoholic_page, char_alerts, summary_alerts)
    from functools import partial
    from tkinter import ttk

    # ---- Characters -------------------------------------------------------
    account_columns = ("Account",) if app.show_account else ()
    account_widths = (105,) if app.show_account else ()
    chars_tab = app.Table("Characters",
                      ("Character",) + account_columns + ("Lvl", "Class", "Race", "iLvl", "XP", "To level",
                       "Rested", "Full in", "Gold", "Played", "Offline", "Parked",
                       "Alerts"),
                      (120,) + account_widths + (40, 75, 80, 45, 50, 75, 60, 70, 105, 70, 70, 150, 150),
                      {"Lvl", "iLvl", "XP", "To level", "Rested", "Full in", "Gold",
                       "Played", "Offline"},
                      stretch=("Parked", "Alerts"))
    app.add_help(chars_tab.frame, None,
             "Every character as of their last logout. Click one for a summary in the "
             "details panel: XP, professions, bags, mail and their quest log. Rested is "
             "projected forward from logout at vanilla rates, and Full in is how long "
             "until it reaches the 150%% cap. iLvl is the average item level of what they "
             "wear. Parked is where they logged out (or their hearthstone). Alerts: mail "
             "running out within %d days, %d or fewer free bag slots, a profession rank "
             "ready to learn, and rested XP that is full. Click an alert in the strip or Alerts column to see "
             "its details. Use Back or Alt+Left to return. Double-click a character for "
             "their equipment, or right-click for more. Characters greyed out haven't "
             "logged out for over a week." % (MAIL_WARN_DAYS, BAGS_WARN_FREE))
    for cls, colour in theme.CLASS.items():
        chars_tab.tree.tag_configure("cls_" + cls, foreground=colour)

    account_filter = tk.StringVar(value="All accounts")
    if app.show_account:
        filters = ttk.Frame(chars_tab.frame)
        filters.pack(fill="x", before=chars_tab.body, pady=(0, 5))
        ttk.Label(filters, text="Account").pack(side="left", padx=(0, 7))
        account_box = ttk.Combobox(filters, state="readonly", textvariable=account_filter,
                                   values=["All accounts", *(n for n, _ in app.folders)], width=20)
        account_box.pack(side="left")
        account_box.bind("<<ComboboxSelected>>", lambda e: fill_characters())
        ttk.Label(filters, text="Characters tab only", foreground=theme.DIM).pack(side="left", padx=10)

    # The alerts for every shown character, in a strip above the table.
    alert_text = tk.Text(chars_tab.frame, height=1, bg=theme.PANEL, fg=theme.TEXT,
                         relief="flat", wrap="word", padx=8, pady=6, cursor="arrow",
                         font=theme.font(-1))
    alert_text.tag_configure("warn", foreground=theme.WARN)
    alert_text.tag_configure("bad", foreground=theme.BAD)
    alert_text.tag_configure("dim", foreground=theme.DIM)
    alert_text.tag_configure("who", font=theme.font(-1, True))
    alert_links = AlertLinks(alert_text)

    def fit_alerts(_event=None):
        # One character can have several lines of wrapped alerts.
        if alert_text.winfo_ismapped():
            rows = alert_text.count("1.0", "end", "displaylines")
            height = max(1, min(6, rows[0] if rows else 1))
            if height != int(alert_text.cget("height")):
                alert_text.configure(height=height)

    alert_text.bind("<Configure>", fit_alerts)

    def alerts_for(name):
        return char_alerts(name, app.by_name.get(name) or {}, app.mail.get(name) or (),
                           app.bags.get(name), app.prof_rows.get(name) or {}, app.rank_hint,
                           app.open_training, app.open_rank, app.trainer_data)

    session = app.session
    if session is None:
        session = {}
    addon_notice = CompanionNotice(app.update_bar, app.sv_dir, app.say, session)

    def defer_required():
        session["altoholic_later"] = True
        app.update_bar.clear(app.update_bar.REQUIRED)

    def check_required(manual=False):
        if manual:
            session.pop("altoholic_later", None)
        elif session.get("altoholic_later"):
            return
        info = companion.altoholic(app.sv_dir)
        if info["state"] == "installed":
            app.update_bar.clear(app.update_bar.REQUIRED)
            if manual:
                app.say(info["message"])
            return
        actions = [("Open download page", altoholic_page), ("Check again", partial(check_required, True)),
                   ("Not now", defer_required)]
        app.update_bar.show(app.update_bar.REQUIRED, info["message"], actions, hint=info["hint"])

    def install_companion():
        addon_notice.install(menu=True)

    def fill_alerts(names):
        alert_text.configure(state="normal")
        alert_text.delete("1.0", "end")
        alert_links.reset()
        lines = 0
        for name in names:
            found = alerts_for(name)
            if not found:
                continue
            if lines:
                alert_text.insert("end", "\n")
            alert_links.insert(name, "who", partial(app.follow_alert, name, ("char", name)))
            alert_text.insert("end", ":  ", "dim")
            for n, (style, _short, text, *link) in enumerate(found):
                alert_text.insert("end", ("   ·   " if n else ""), "dim")
                action = partial(app.follow_alert, name, link[0]) if link else None
                alert_links.insert(text, style, action)
            lines += 1
        alert_text.configure(state="disabled", height=min(max(lines, 1), 6))
        if lines:
            alert_text.pack(side="top", fill="x", before=chars_tab.body, pady=(0, 4))
            app.callbacks.after_idle(fit_alerts)
        else:
            alert_text.pack_forget()

    alert_cells = AlertCells(chars_tab.tree, app.tooltip, lambda who, link: app.follow_alert(who, link))

    parked_places = travel.OpenMap(companion.addons_dir(app.sv_dir)).subzones

    def fill_characters():
        alert_cells.clear()
        chars_tab.clear()
        # Keep every alert reachable via the table's existing horizontal scrollbar.
        widths = {col: chars_tab._heading_width(col + " ▲") for col in ("Parked", "Alerts")}
        rows = [app.by_name[n] for n in app.visible()]
        if app.show_account:
            if account_filter.get() != "All accounts":
                rows = [r for r in rows if r["account"] == account_filter.get()]
            for col, labels in (("Character", app.order), ("Account", [n for n, _ in app.folders])):
                widths[col] = max([chars_tab._heading_width(col + " ▲")] + [
                    int(chars_tab.tree.tk.call("font", "measure", theme.font(), v)) + 16 for v in labels])
        for row in rows:
            name = accounts.display(row)
            gear = app.equipment.get(name) or {}
            stale = not row.get("online") and row["offline_seconds"] > app.STALE_SECONDS
            to_level = (row["max_xp"] - row["xp"]) if row.get("max_xp") else None
            full = row.get("rest_full_seconds")
            alerts = alerts_for(name)
            alert_cells.rows[name] = alerts
            short_alerts = ", ".join(a[1] for a in alerts)
            parked, parked_key = travel.parked(row, app.positions.get(name), parked_places)
            for col, label in (("Parked", parked), ("Alerts", short_alerts)):
                width = int(chars_tab.tree.tk.call("font", "measure", theme.font(), label))
                widths[col] = max(widths[col], width + 12)
            chars_tab.add(
                (name,) + ((row["account"],) if app.show_account else ()) + (
                 row["level"], row["class"], row["race"],
                 "%.1f" % gear["ail"] if gear.get("ail") else "-",
                 "%.0f%%" % row["xp_pct"] if row["xp_pct"] is not None else "-",
                 format(to_level, ",") if to_level is not None else "-",
                 "%.0f%%" % row["rest_pct_est"] if row["rest_pct_est"] is not None else "-",
                 "-" if full is None else "full" if full == 0 else altstatus.dur(full),
                 money(row["copper"]), altstatus.dur(row["played"]),
                 "online" if row.get("online") else altstatus.dur(row["offline_seconds"]),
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
        widths["Parked"] = min(widths["Parked"], app.px(250))
        for col, width in widths.items():
            chars_tab.tree.column(col, minwidth=width)
        chars_tab.footer.configure(
            text="%d of %d characters   ·   %s in total   ·   %s played"
                 % (len(rows), len(app.characters),
                    theme.money(sum(r["copper"] for r in rows)),
                    altstatus.dur(sum(r["played"] for r in rows))))
        chars_tab.resort()
        fill_alerts([accounts.display(r) for r in rows])

    def histories():
        levels = app.loaded.get("levels", {})
        return {n: levels[n] for n in app.visible() if levels.get(n)}

    def compare_levels():
        text = app.detail_window(("levelling",), "Compare levelling", compare_levels)
        if text is None:
            return
        series = histories()
        if len(series) < 2:
            app.rich_text(text, [("Two visible characters with level-ups are needed.", "dim")])
            return
        app.rich_text(text, [("Total /played at each level  ·  h:mm:ss\n\n\n", "head"),
                         ("A dash means no time was recorded.", "dim")])
        app.atlas_widgets.append(levelling.grid(text, "2.0", levelling.compare(series), 15))

    def open_character(name, *, show_log=False):
        """A character at a glance in the details panel."""
        row = app.by_name.get(name)
        if not row:
            return
        app.choose_character(name, follow=False)
        text = app.detail_window(("char", name), name, lambda: open_character(name, show_log=show_log))
        if text is None:
            if show_log:
                app.drawer_text.yview("quest_log")
            return
        text.tag_configure("cls", foreground=theme.class_colour(row["class"]),
                           font=theme.font(4, True))
        text.tag_configure("warn", foreground=theme.WARN)
        gear = app.equipment.get(name) or {}
        parts = [(name + "\n", "cls")]
        line = "Level %d %s %s" % (row["level"], row["race"], row["class"])
        if gear.get("guild"):
            line += "  <%s>" % gear["guild"]
        parts.append((line + "\n", "dim"))
        snapshot = app.loaded["legacies"][row["account"]] if app.combined else app.legacy_state
        if snapshot.get("achievements"):
            parts.append(("Account Legacy · " + legacy.recorded(snapshot) + "\n",
                          "link", ("call", lambda: app.return_to_legacy(row["account"]))))
        parts.append(("%s\n" % ("Online now" if row.get("online") else
                                 "Logged out %s ago, at %s" % (
                                     altstatus.dur(row["offline_seconds"]),
                                     row["zone"] or row["bind"] or "?")), "dim"))
        if row.get("max_xp"):
            parts.append(("\n%s / %s XP (%.0f%%), %s to level %d\n" % (
                format(row["xp"], ","), format(row["max_xp"], ","), row["xp_pct"] or 0,
                format(row["max_xp"] - row["xp"], ","), row["level"] + 1), ""))
            full = row.get("rest_full_seconds")
            parts.append(("Rested %s (%.0f%%)%s\n" % (
                format(row.get("rest_xp_est") or 0, ","), row.get("rest_pct_est") or 0,
                ", full" if full == 0 else ", full in %s" % altstatus.dur(full)
                if full else ""), "gain" if full == 0 else ""))
        parts.append(("%s   ·   played %s" % (money(row["copper"]),
                                             altstatus.dur(row["played"])), ""))
        if gear.get("ail"):
            parts.append(("   ·   item level %.1f" % gear["ail"], ""))
        parts.append(("\n", ""))

        history = app.loaded.get("levels", {}).get(name)
        parts.append(("\nLevelling", "head"))
        if len(histories()) >= 2:
            parts.append(("    Compare alts", "link", ("call", compare_levels)))
        parts.append(("\n" + levelling.summary(history, row["level"]) + "\n", "dim"))
        if history:
            table_line = 1 + sum(part[0].count("\n") for part in parts)
            parts.append(("\n", ""))
        parts.append(("\n", ""))
        parts.append(("Spells to train", "link", ("call", lambda: app.open_training(name))))
        parts.append(("   ·   " + voidquest.CREDIT + "\n", "dim"))
        parts.append(("Nearest services\n", "link", ("call", lambda: app.open_services(name))))
        alerts = alerts_for(name)
        if alerts:
            parts.append(("\nAlerts\n", "sub"))
            parts.extend(summary_alerts(name, alerts, app.follow_alert))

        profs = app.prof_rows.get(name) or {}
        if profs:
            parts.append(("\nProfessions\n", "sub"))
            for profession, (rank, maximum) in sorted(
                    profs.items(), key=lambda t: (t[0] in SECONDARY, t[0])):
                parts.append(("\t%s %s" % (profession, "%d/%d" % (rank, maximum)
                                            if maximum else rank), ""))
                step = next_rank(profession, rank, maximum, row["level"])
                if step:
                    parts.append(("  " + step[1].split(": ", 1)[1],
                                  "gain" if step[0] == "ready" else "dim"))
                parts.append(("\n", ""))
                if step and step[0] in ("ready", "level"):
                    hint = app.rank_hint(name, profession, maximum)
                    if hint:
                        parts += hint[1]

        b = app.bags.get(name)
        parts.append(("\nBags  ", "sub"))
        parts.append(("show", "", ("bags", name)))
        parts.append(("\n", ""))
        if b:
            free = sum(g["free"] for g in b["bags"])
            total = sum(g["slots"] for g in b["bags"])
            parts.append(("\t%d of %d bag slots free" % (free, total),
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

        letters = app.mail.get(name) or []
        if letters:
            parts.append(("\nMail (%d)\n" % len(letters), "sub", ("mail", name)))
            for l in letters[:6]:
                parts.append(("\t", ""))
                if l["item_id"]:
                    parts.append((l["name"], "", ("item", l["item_id"])))
                    if l["count"] > 1:
                        parts.append((" x%d" % l["count"], ""))
                elif l["money"]:
                    parts.append((money(l["money"]), ""))
                else:
                    parts.append((l["name"], ""))
                left = l["left"]
                parts.append(("  %s%s\n" % (
                    "may have run out" if left <= 0 else
                    "%s left" % altstatus.dur(left * 86400),
                    ", then deleted" if l["returned"] else ""),
                    "bad" if left <= MAIL_WARN_DAYS else "dim"))
            if len(letters) > 6:
                parts.append(("\t... and %d more\n" % (len(letters) - 6), "dim"))

        parts.append(("\nQuest log (%d)\n" % len(app.quest_logs.get(name) or ()), "sub"))
        parts += app.quest_log_parts(name)
        parts += [("\n", ""), ("Equipment", "", ("equip", name)), ("   ·   ", "dim"),
                  ("Zones", "", ("zones", name)), ("   ·   ", "dim"),
                  (app.bag_label, "", ("bags", name))]
        app.rich_text(text, parts)
        if history:
            app.atlas_widgets.append(levelling.grid(text, f"{table_line}.0", levelling.detail(history)))
        app.nav["show_log"] = show_log
        text.mark_set("quest_log", text.search("\nQuest log (", "1.0") + " + 1c")
        if show_log:
            text.yview("quest_log")

    def refill_characters():
        who = app.current_character()
        if who:
            app.focus["key"] = app.char_key(who)  # upgrade a provisional name after Refresh
        fill_characters()
        if who:
            app.select_row(chars_tab, who)

    app.tab(notebook, chars_tab.frame, "characters", refill_characters)

    # Interfaces used by the other pages.
    app.addon_notice = addon_notice
    app.alert_text = alert_text
    app.chars_tab = chars_tab
    app.check_required = check_required
    app.install_companion = install_companion
    app.open_character = open_character
    return alerts_for,
