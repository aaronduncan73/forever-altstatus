"""Details controls and actions for one Forever Alt Status window."""
from functools import partial

import errlog


class RichLinks:
    """Bind each Text link slot once. Redrawing replaces only its destination."""

    def __init__(self, widget, open_link, hide_tip, item_tip):
        self.widget = widget
        self.open_link, self.hide_tip, self.item_tip = open_link, hide_tip, item_tip
        self.bound = set()
        self.targets = {}
        # Clicks go through the widget, not the tags: a tag binding only fires
        # once Tk's "current" mark is on that tag, which can lag behind the
        # pointer (or be unset before the first Enter) on Windows.
        widget.bind("<Button-1>", self.click_at, add="+")

    def enter(self, tag, event):
        target = self.targets.get(tag)
        if target:
            self.widget.configure(cursor="hand2")
            if target[0] == "item":
                self.item_tip(event, target[1])

    def leave(self, _event):
        self.widget.configure(cursor="arrow")
        self.hide_tip()

    def click_at(self, event):
        """Open the link under the click, if any."""
        try:
            here = self.widget.tag_names("@%d,%d" % (event.x, event.y))
        except Exception:
            return
        target = next((self.targets[t] for t in here if t in self.targets), None)
        if target:
            self.hide_tip()
            self.open_link(target)

    def fill(self, parts, note_writer=None):
        widget = self.widget
        widget.configure(state="normal", cursor="arrow")
        widget.delete("1.0", "end")
        self.targets.clear()
        writer = None
        for part in parts:
            text, style = part[:2]
            if style in ("note", "note_head"):
                if writer is None:
                    writer = note_writer(widget)
                writer.insert(text, head=style == "note_head")
                continue
            tags = (style,) if style else ()
            if len(part) > 2 and part[2]:
                tag = "L%d" % len(self.targets)
                self.targets[tag] = part[2]
                if tag not in self.bound:
                    widget.tag_bind(tag, "<Enter>", partial(self.enter, tag))
                    widget.tag_bind(tag, "<Leave>", self.leave)
                    self.bound.add(tag)
                tags += ("link", tag)
            if len(part) > 3:
                tags += (part[3],)
            widget.insert("end", text, tags)
        widget.tag_add("hang", "1.0", "end")
        widget.configure(state="disabled")


def chain_rewards(upgrades, steps, states, current_step, item_name):
    """Use the same character/role results as Zones. Never rescore items on a click."""
    gains = {qid: {} for qid, _ in steps}
    for zone in (upgrades or {}).values():
        for qid, rows in zone["quests"].items():
            if qid in gains:
                for item, gain, _source in rows:
                    if gain > gains[qid].get(item, 0):
                        gains[qid][item] = gain

    inline, best = {}, None
    for qid, step in steps:
        if not gains[qid]:
            continue
        parts = [("      ", "")]
        for index, (item, gain) in enumerate(sorted(gains[qid].items(), key=lambda pair: -pair[1])[:3]):
            if index:
                parts.append((", ", "dim"))
            link = ("%s (+%.1f)" % (item_name(item), gain), "", ("item", item))
            parts.append(link)
            if states[qid] not in ("done", "skipped") and (best is None or gain > best[0]):
                best = gain, step, link
        parts.append(("\n", ""))
        inline[qid] = parts
    if best and current_step and best[1] > current_step:
        return inline, [("\nBest reward: step %d, " % best[1], "gain"), best[2], (".\n", "")]
    return inline, []


def quest_record(quest_id, plan, zx):
    """Full details or a short record using the independently indexed chain and rewards."""
    if plan:
        try:
            details = plan.db.quest_details(quest_id, plan.zones)
            if details:
                return details
        except Exception:
            errlog.note()
    info, zone, rewards = {}, "", []
    if zx:
        try:
            info = zx.info(quest_id) or {}
            if (info.get("zone") or 0) > 0:
                zone = zx.zone_name(info["zone"])
        except Exception:
            errlog.note()
    db = plan.db if plan else getattr(zx, "db", None)
    if db:
        try:
            rewards = db.rewards_of(quest_id)
        except Exception:
            errlog.note()
    return dict(name=info.get("name") or "Quest %d" % quest_id, level=info.get("level") or 0,
                req=info.get("req") or 0, zone=zone, rewards=rewards, partial=True,
                starts=[], ends=[], text=[], targets=[], rep=[], pre=[], next=[])


def build(app, notebook):
    import altdata
    import datetime as dt
    import gearsets
    import instanceref
    import journal
    import mapview
    import os
    import outdoor
    import questnotes
    import re
    import skillup
    import theme
    import tkinter as tk
    import voidquest
    import whatstraining
    from altdata import QUALITY, SLOT_NAMES, money, next_rank
    from altgui import (
        HERE, Image, ImageTk, SETTINGS_FILE, WOWHEAD_ITEM_PAGE, WOWHEAD_QUEST_PAGE, gearplan,
        wowhead)
    from collections import defaultdict
    from strategyui import note_writer
    from tkinter import ttk

    def style_text(widget, dark=True):
        """The tags rich_text() uses."""
        base = 1 if dark else 0
        widget.tag_configure("head", font=theme.font(base + 2 if dark else base + 1, True))
        widget.tag_configure("sub", font=theme.font(base, True))
        widget.tag_configure("gain", foreground=theme.GOOD if dark else "#1a8f2a")
        widget.tag_configure("dim", foreground="#9a9a9a" if dark else "#777777")
        widget.tag_configure("link", foreground=theme.LINK if dark else "#1a5fb4",
                             underline=True)
        widget.tag_configure("bad", foreground=theme.BAD if dark else "#b02020")

    def rich_text(widget, parts):
        """Fill a Text with (text, style[, link]) parts and item tooltips."""
        if not hasattr(widget, "rich_links"):
            widget.rich_links = RichLinks(widget, open_link, app.hide_tip, lambda e, i:
                                          app.show_tip(e, item_lines(i), item_colour(i)))
        widget.rich_links.fill(parts, note_writer)

    style_text(app.place_text)

    def set_place_text(parts):
        rich_text(app.place_text, parts)

    def item_db():
        """foreverbuilds' item database, loaded the first time it's wanted
        (None until Find upgrades has downloaded it)."""
        db = app.planner.get("itemdb")
        if db is None and gearplan and not app.planner.get("itemdb_tried"):
            app.planner["itemdb_tried"] = True
            try:
                db = app.planner["itemdb"] = gearplan.ItemDB(HERE)
            except (OSError, ValueError):
                db = None
        return db or None

    def item_name(item_id):
        """Every offline source first (saved files, the Wowhead cache, the
        item database, Questie), so names show without a connection."""
        name = app.item_names.get(item_id) or \
            ((app.art["cache"] or {}).get(str(item_id)) or {}).get("name")
        if not name:
            db = item_db()
            name = db.name(item_id) if db else None
        if not name:
            questie = app.planner["obj"].db if app.planner.get("obj") else None
            name = (questie.item(item_id) or {}).get("name") if questie else None
        if name:
            app.item_names.setdefault(item_id, name)
            return name
        return "item %d" % item_id

    def item_colour(item_id):
        return QUALITY.get(((app.art["cache"] or {}).get(str(item_id)) or {}).get("quality"),
                           "#ffffff")

    def upgrade_row(who, item_id):
        """This character's upgrade row for an item, from the last check."""
        results = app.planner["results"]
        row = app.by_name.get(who) or {}
        key = (who, app.role_for(who, row["class"]), app.levels_ahead()) if row else None
        keys = ([key] if key in results else []) + [k for k in results if k[0] == who]
        for k in keys:
            for r in results[k][0]:
                if r["item"] == item_id:
                    return r
        return None

    RUN_ON = re.compile(r"(?<=[0-9a-z)])(?=(?:Classes|Races|Requires|Durability|"
                        r"Sell Price|Max Stack|Unique)\b)")

    def tidy_tooltip(lines):
        """Wowhead's sell price line loses its coin pictures and can run on
        from the line before ("Max Stack: 20Sell Price: 1 64"): put it on its
        own line, in gold, silver and copper."""
        out = []
        split = []
        for line in lines:                # "Durability 50 / 50Classes: Warrior"
            split += [bit for bit in RUN_ON.split(line) if bit]
        for line in split:
            at = line.find("Sell Price:")
            if at < 0:
                out.append(line)
                continue
            if line[:at].strip():
                out.append(line[:at].strip())
            copper = altdata.vendor_sell_prices({"0": {"lines": [line[at:]]}}).get(0)
            match = altdata._SELL_PRICE.match(line[at:])
            out.append("Sell price: %s" % money(copper) if copper else line[at:])
            rest = line[at + match.end():].strip() if match else ""
            if rest:
                out.append(rest)
        return out

    def item_lines(item_id, who=None):
        """Tooltip lines for any item: Wowhead's text when cached, else the
        stats we know, plus the upgrade it would be for `who`."""
        who = who or detail_who()
        r = upgrade_row(who, item_id) if who else None
        cached = (app.art["cache"] or {}).get(str(item_id)) or {}
        lines = [item_name(item_id)]
        info = (r or {}).get("info")
        if info is None and app.planner.get("itemdb"):
            try:
                info = app.planner["itemdb"].info(item_id)
            except Exception:
                errlog.note()
                info = None
        if len(cached.get("lines") or []) > 1:
            lines += tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        elif info:
            kind = " ".join(x for x in (info.get("type"), (r or {}).get("slot")) if x)
            if kind:
                lines.append(kind)
            if info.get("dps"):
                lines.append("%.1f damage per second%s" % (
                    info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
            for stat, value in sorted((info.get("stats") or {}).items()):
                if value and stat != "school":      # shown per school instead
                    lines.append("+%g %s" % (value, app.STAT_NAMES.get(stat, stat)))
            if info.get("req"):
                lines.append("Requires level %d" % info["req"])
        else:
            lines.append("(no details cached yet)")
        if r:
            worn = app.equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            pct = " (+%.0f%%)" % r["pct"] if r.get("pct") is not None else ""
            lines += ["", "Upgrade for %s: +%.1f points%s over %s" % (
                who, r["gain"], pct, worn["name"] if worn else "(empty)")]
            lines.append("From:")
            lines += ["  " + app.source_text(x) for x in r["sources"]]
        return lines

    def detail_who():
        """The character the detail windows are about: the one picked on
        whichever of the Equipment or Zones tabs is showing."""
        if notebook.select() == str(app.zone_frame):
            return app.zone_picked() or app.picked_character()
        if notebook.select() == str(app.equip_frame):
            return app.picked_character() or app.zone_picked()
        return app.current_character() or app.picked_character() or app.zone_picked()

    # ---- details panel ------------------------------------------------------
    # Items, quests and places open here, docked on the right of the main
    # window, with Back to retrace the links followed and x (or Escape) to
    # close it again.
    DRAWER_WIDTH = 440
    drawer = tk.Frame(app.main_split, bg=theme.PANEL, highlightthickness=1,
                      highlightbackground=theme.BORDER)
    drawer_head = tk.Frame(drawer, bg=theme.HEAD)
    drawer_head.pack(side="top", fill="x")

    def head_button(text, command):
        label = tk.Label(drawer_head, text=text, bg=theme.HEAD, fg=theme.DIM,
                         font=theme.font(1, True), padx=10, pady=5, cursor="hand2")
        label.bind("<Button-1>", lambda e: command())
        label.bind("<Enter>", lambda e: label.configure(fg=theme.GOLD, bg=theme.HEAD_ACTIVE))
        label.bind("<Leave>", lambda e: label.configure(fg=theme.DIM, bg=theme.HEAD))
        return label

    back_button = head_button("\u2039", lambda: drawer_back())
    close_button = head_button("\u2715", lambda: close_drawer())
    close_button.pack(side="right")
    drawer_title = tk.Frame(drawer_head, bg=theme.HEAD)      # spacer
    drawer_title.pack(side="left", fill="x", expand=True)
    drawer_text = tk.Text(drawer, width=50, wrap="word", relief="flat", padx=14, pady=10,
                          font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                          bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
    drawer_bar = ttk.Scrollbar(drawer, orient="vertical", command=drawer_text.yview)
    drawer_text.configure(yscrollcommand=drawer_bar.set)
    drawer_bar.pack(side="right", fill="y")
    drawer_text.pack(side="left", fill="both", expand=True)
    style_text(drawer_text)
    drawer_text.tag_configure("hang", lmargin2="80p")    # wrapped lines stay in column
    drawer_text.tag_configure("directions", foreground=theme.DIM, lmargin2=0)
    nav = {"stack": [], "open": False}   # stack of (key, title, reopen)

    def wm_geometry():
        """(width, height, x, y) as the window manager has them: placing the
        window with winfo_x/y would creep it down by the title bar."""
        return tuple(int(v.replace("+", "")) for v in re.match(
            r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", app.root.geometry()).groups())

    def open_drawer():
        """Dock the panel on the right. The window grows to make room for it
        where the screen allows, so the tabs keep their width; past that the
        tabs give up the room."""
        if nav["open"]:
            return
        nav["open"] = True
        nav["grown"] = 0
        if app.root.state() == "normal":
            width, height, x, y = wm_geometry()
            room = app.root.winfo_screenwidth() - (x + width) - 8
            if room < DRAWER_WIDTH and x > 0:          # slide left to make room
                shift = min(x, DRAWER_WIDTH - max(room, 0))
                x, room = x - shift, room + shift
            grow = max(0, min(DRAWER_WIDTH, room))
            if grow:
                nav["grown"] = grow
                nav["moved_from"] = wm_geometry()[2]
                app.root.geometry("%dx%d+%d+%d" % (width + grow, height, x, y))
        app.main_split.add(drawer, weight=0)
        app.root.update_idletasks()
        app.main_split.sashpos(0, max(420, app.main_split.winfo_width() - DRAWER_WIDTH))

    # Tk discards embedded windows on Text.delete, but Python still owns
    # their bindings and PhotoImages. Release those before changing pages.
    atlas_widgets = []
    atlas_links = {}

    def clear_atlas():
        atlas_links.clear()
        while atlas_widgets:
            atlas_widgets.pop().destroy()

    def atlas_link(event):
        line = int(drawer_text.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        action = atlas_links.get(line)
        if action:
            action()

    drawer_text.tag_configure("atlas", foreground=theme.LINK, underline=True)
    drawer_text.tag_bind("atlas", "<Button-1>", atlas_link)
    drawer_text.tag_bind("atlas", "<Enter>", lambda e: drawer_text.configure(cursor="hand2"))
    drawer_text.tag_bind("atlas", "<Leave>", lambda e: drawer_text.configure(cursor="arrow"))
    drawer_text.tag_configure("door_choice", background="#4e4031")

    def close_drawer(_event=None):
        app.hide_tip()
        clear_atlas()
        if nav["open"]:
            app.main_split.forget(drawer)
            nav["open"] = False
            if nav.get("grown") and app.root.state() == "normal":
                width, height, _x, y = wm_geometry()
                app.root.geometry("%dx%d+%d+%d" % (width - nav["grown"], height,
                                               nav["moved_from"], y))
            nav["grown"] = 0
        nav["stack"].clear()

    def return_to_alerts(source, who, history, top):
        """Return from a details panel or a tab, including the original summary."""
        clear_alert_return()
        notebook.select(source)
        if who in app.visible():
            app.choose_character(who)
            app.select_row(app.chars_tab, who)
            if history:
                nav["stack"][:] = history[:-1]
                app.open_character(who)
                drawer_text.yview_moveto(top)
                return
        close_drawer()
        app.alert_text.yview_moveto(top)

    def clear_alert_return():
        nav.pop("alert_tab", None)
        alert_back.pack_forget()

    def follow_alert(who, link, summary=False):
        if who not in app.visible():
            return
        app.choose_character(who)
        app.select_row(app.chars_tab, who)
        source = notebook.select()
        history = nav["stack"][:] if summary else []
        top = (drawer_text if summary else app.alert_text).yview()[0]
        restore = partial(return_to_alerts, source, who, history, top)
        if history:
            # Preserve the summary's scroll position as well as its earlier trail.
            nav["stack"][-1] = (("char", who), who, restore)
        else:
            nav["stack"][:] = [(("alerts", who), "Alerts", restore)]
        open_link(link)
        fallback = not nav["open"] and notebook.select() == str(app.prof_frame)
        if link[0] in ("bags", "mail") or fallback:
            # Tab targets need a way back even after the drawer has closed.
            close_drawer()
            nav["alert_tab"] = notebook.select(), restore
            alert_back.configure(text="‹  Back to " + (who if summary else "Alerts"))
            alert_back.pack(before=app.main_split, anchor="w", padx=8)

    def back_from_tab():
        if nav.get("alert_tab"):
            nav["alert_tab"][1]()

    alert_back = ttk.Button(app.root, command=back_from_tab)

    def drawer_back():
        stack = nav["stack"]
        if len(stack) < 2:
            if nav.get("alert_tab"):
                if nav["open"]:
                    close_drawer()
                else:
                    back_from_tab()
            return
        stack.pop()
        _key, _title, reopen = stack.pop()
        reopen()

    app.commands.add("escape", "Close details", lambda: mapview.close(app.root) or close_drawer(),
                 shortcut="Esc", keys=("<Escape>",))
    app.commands.add("back", "Back", drawer_back, shortcut="Alt+Left", keys=("<Alt-Left>",))

    def detail_window(key, title, reopen):
        """Show the details panel for `key`, ready to fill: returns its Text,
        or None when it is already showing that."""
        stack = nav["stack"]
        if nav["open"] and stack and stack[-1][0] == key:
            return None
        clear_atlas()
        stack.append((key, title, reopen))
        del stack[:-40]
        if len(stack) > 1:
            previous = stack[-2][1]
            if len(previous) > 30:
                previous = previous[:29] + "\u2026"
            back_button.configure(text="\u2039  " + previous)
            back_button.pack(side="left", before=drawer_title)
        else:
            back_button.pack_forget()
        open_drawer()
        app.hide_tip()
        drawer_text.yview_moveto(0)
        return drawer_text

    def open_link(link):
        kind, value = link[0], link[1]
        if kind == "item":
            open_item(value)
        elif kind == "quest":
            open_quest(value)
        elif kind == "compare":
            app.compare_selected(picked=[value])
        elif kind == "char":
            app.open_character(value)
        elif kind == "bags":
            app.open_baganator(value)
        elif kind == "mail":
            close_drawer()
            app.open_baganator(value, to_mail=True)
        elif kind == "equip":
            app.go_to(app.equip_frame, value)
        elif kind == "zones":
            app.go_to(app.zone_frame, value)
        elif kind == "call":
            value()
        elif kind == "url":
            import webbrowser
            webbrowser.open(value)

    big_photos = {}

    def big_icon(item_id):
        """The item's icon at full size (56px) for the details panel."""
        if not (wowhead and ImageTk):
            return None
        if big_photos.get(item_id) is None:
            path = wowhead.icon_file(item_id, app.art["cache"])
            if path:
                try:
                    big_photos[item_id] = ImageTk.PhotoImage(
                        Image.open(path).resize((56, 56), Image.LANCZOS))
                except Exception:
                    errlog.note()
                    pass
        return big_photos.get(item_id)

    def add_item_picture(text, item_id, key):
        """Put the item's icon, framed in its quality colour, before the
        name at the top of the panel. If it isn't downloaded yet, fetch it
        and redraw the panel when it arrives (if it still shows this)."""
        photo = big_icon(item_id)
        if photo is None:
            if wowhead and ImageTk and app.auto_var.get() and not app.fetching["busy"]:
                app.run_fetch([item_id], True, True)
                waited = {"n": 0}

                def check():
                    waited["n"] += 1
                    stack = nav["stack"]
                    if not (nav["open"] and stack and stack[-1][0] == key):
                        return
                    if big_icon(item_id) is not None:
                        _k, _t, reopen = stack.pop()
                        reopen()
                    elif waited["n"] < 20:
                        app.callbacks.after(500, check)
                app.callbacks.after(500, check)
            return
        frame = tk.Label(text, image=photo, bd=0, bg=theme.ICON_BG,
                         highlightthickness=2,
                         highlightbackground=item_colour(item_id))
        frame.image = photo
        text.configure(state="normal")
        text.window_create("1.0", window=frame, align="center", padx=0, pady=2)
        text.insert("1.0 + 1 chars", "  ")
        text.configure(state="disabled")

    def set_summary(who, item):
        found = [s for s in gearsets.catalogue() if any(p[0] == item for p in s[6])]
        if not found or who not in app.by_name:
            return []
        stock = gearsets.holdings(who, app.equipment, app.items)
        parts = [("\nGear sets · " + who + "\n", "sub")]
        for row in found:
            parts.append((gearsets.label(row), "link", ("call", partial(open_sets, who, gearsets.label(row)))))
            parts.append(("  ·  " + gearsets.progress(row, stock) + "\n", "dim"))
            for piece in row[6]:
                if stock.get(piece[0]):
                    parts.append((piece[2] + " · " + stock[piece[0]] + "\n", "gain"))
        return parts

    def set_boss(place, boss):
        plan = app.quest_planner()
        raids = instanceref.raid_entries(app.the_journal(), plan.dungeons if plan else ())
        matches = [e for e in app.dungeon_list() + raids if journal.same_place(e["name"], place)]
        if not matches:
            app.say("No journal entry for " + place)
            return
        entry = next((e for e in matches if any(b["name"] == boss for b in app.bosses_of(e))), matches[0])
        close_drawer()
        app.open_dungeon_named(entry["name"], bool(entry.get("raid")))
        if app.picked_entry():
            names = [b["name"] for b in app.bosses_of(app.picked_entry())]
            app.dungeon_state["boss"] = boss if boss in names else next(
                (n for n in names if boss in n or n in boss), None)
            if app.dungeon_state["boss"]:
                app.show_bosses(app.picked_entry())
                app.dj_pages.select(app.dj_boss_page)
                if app.dj_boss_tab.tree.selection():
                    app.dj_boss_tab.tree.see(app.dj_boss_tab.tree.selection()[0])
            else:
                app.dj_pages.select(app.dj_over_box)
                app.say(f"{boss} is not listed separately in {entry['name']}.")

    def set_vendor(who, name):
        db, zones = app.questie_db()
        if not db:
            app.say("Install QuestieDB to locate " + name)
            return
        cache = app.planner.setdefault("nearby", {})
        if "set_npcs" not in cache:
            names = defaultdict(list)
            for key in db.npc_meta:
                if key.startswith("Npc-") and key.endswith("-S") and key[4:-2].isdigit():
                    npc = int(key[4:-2])
                    names[db.npc(npc).get(1)].append(npc)
            cache["set_npcs"] = names
        access = app.access_for(who)
        places = access.vendors(db, zones, cache["set_npcs"].get(name, ()))
        if not places:
            app.say("No reachable location recorded for " + name)
            return
        place = access.visit(places[0])
        stop = place["x"] * 100, place["y"] * 100, place["journey"], name, "Gear sets"
        app.open_outdoor(zone=place["zone"], who=who, stop=stop)

    def open_sets(who, selected=None, all_classes=False, replace=False):
        if who not in app.by_name:
            close_drawer()
            return
        cls = app.by_name[who]["class"]
        choices = gearsets.choices(None if all_classes else cls)
        if selected and not replace and not any(gearsets.label(s) == selected for s in choices):
            choices, all_classes = gearsets.choices(None), True
        stock = gearsets.holdings(who, app.equipment, app.items)
        choices.sort(key=lambda s: not any(stock.get(p[0]) for p in s[6]))
        row = next((s for s in choices if gearsets.label(s) == selected), choices[0] if choices else None)
        selected = gearsets.label(row) if row else ""
        key = ("sets", who, selected, all_classes)
        if replace and nav["stack"] and nav["stack"][-1][0][0] == "sets":
            nav["stack"].pop()
        text = detail_window(key, "Gear sets · " + who, partial(open_sets, *key[1:]))
        if text is None:
            return
        if not row:
            rich_text(text, [("Gear set catalogue unavailable.\n", "dim")])
            return
        parts = [(f"Gear sets  ·  {who}\n", "head"), ("\n", ""),
                 (selected + "\n", "sub"), (gearsets.progress(row, stock) + "  ·  ", "gain"),
                 (row[5] or "All classes", "dim"), ("\n", "")]
        db, _ = app.questie_db()
        for item, slot, name, quality, *codes in row[6]:
            slot = slot.removeprefix("INVTYPE_").replace("WEAPONMAINHAND", "Main hand").replace(
                "WEAPONOFFHAND", "Off hand").title()
            parts.extend([("\n" + slot + "  ·  ", "dim"), (name, "", ("item", item)),
                          ("  ·  " + stock.get(item, "missing") + "\n", "gain" if stock.get(item) else "warn")])
            count = 0
            for code in codes:
                source = gearsets.source(code, app.faction_of(who))
                if not source:
                    continue
                count += 1
                label, target = source
                if not target:
                    parts.append((label + "\n", "dim"))
                    continue
                if target[0] == "boss":
                    target = ("call", partial(set_boss, *target[1:]))
                elif target[0] == "npc":
                    target = ("call", partial(set_vendor, who, target[1]))
                elif target[0] == "quest" and db:
                    title = db._small(f"Quest-{target[1]}-S").get(1)
                    if title:
                        label += " · " + title
                parts.append((label, "link", target))
                parts.append(("\n", ""))
            if not count:
                parts.append(("No source recorded for this faction.\n", "dim"))
        parts.append(("\n" + voidquest.CREDIT + "  ·  ForeverGearSets\n", "dim"))
        rich_text(text, parts)
        controls = ttk.Frame(text)
        pick = ttk.Combobox(controls, width=28, values=list(map(gearsets.label, choices)), state="readonly")
        pick.set(selected)
        pick.pack(anchor="w")
        pick.bind("<<ComboboxSelected>>", lambda _: open_sets(who, pick.get(), all_classes, True))
        ttk.Button(controls, text="Only " + cls if all_classes else "All classes",
                   command=partial(open_sets, who, selected, not all_classes, True)).pack(anchor="w", pady=3)
        text.configure(state="normal")
        text.window_create("2.0", window=controls)
        text.configure(state="disabled")

    def open_item(item_id):
        """A window with an item's full details; Wowhead link at the foot."""
        text = detail_window(("item", item_id), item_name(item_id),
                             lambda: open_item(item_id))
        if text is None:
            return
        text.tag_configure("q", foreground=item_colour(item_id),
                           font=theme.font(3, True))
        lines = item_lines(item_id)
        parts = [(lines[0] + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]
        parts += set_summary(detail_who(), item_id)
        parts += item_research(item_id)
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        rich_text(text, parts)
        add_item_picture(text, item_id, ("item", item_id))

    def item_research(item_id):
        """Parts for the item panel: who holds it, how it's found, and goals."""
        parts = []
        held = defaultdict(lambda: defaultdict(int))
        for r in app.items:
            if r.get("id") == item_id:
                held[r["character"]][r["where"]] += r["count"]
        if held:
            parts.append(("\nHeld by\n", "sub"))
            for who in sorted(held):
                parts.append((who, "", ("char", who)))
                parts.append((": %s\n" % ", ".join(
                    "%d in %s" % (n, where) for where, n in held[who].items()), ""))
        try:
            _kind, where_lines = app.item_where(item_id)
        except Exception:
            errlog.note()
            where_lines = []
        if where_lines:
            parts.append(("\nHow to get it (Questie)\n", "sub"))
            parts += [(line + "\n", "") for line in where_lines[:6]]
        goals = [g for g in goal_list() if g["item"] == item_id]
        parts.append(("\nGoal\n", "sub"))
        for g in goals:
            parts.append(("A goal for %s since %s  " % (g["who"], g.get("added", "?")), "gain"))
            parts.append(("unpin", "", ("call", lambda g=g: set_goal(g["who"], item_id, False))))
            parts.append(("\n", ""))
        who = detail_who()
        if who and not any(g["who"] == who for g in goals):
            parts.append(("Pin as a goal for %s" % who, "", (
                "call", lambda: set_goal(who, item_id, True))))
            parts.append(("  (goals are listed under Search, Ctrl+K)\n", "dim"))
        return parts

    def goal_list():
        """Saved goals whose character is one of those read, with "who" set
        to the name shown now (goals are saved by character GUID)."""
        out = []
        for g in app.settings.get("goals", []):
            if not isinstance(g, dict) or not g.get("item"):
                continue
            who = app.owner_of(g.get("char") or g.get("who"))
            if who:
                out.append(dict(g, who=who))
        return out

    def goal_has(who, item_id):
        """'worn', 'held' or None: whether the character has the goal item."""
        worn = (app.equipment.get(who) or {}).get("slots", {})
        if any(i.get("item_id") == item_id for i in worn.values()):
            return "worn"
        if any(r.get("id") == item_id and r["character"] == who for r in app.items):
            return "held"
        return None

    def set_goal(who, item_id, on):
        key = app.char_key(who)
        goals = [g for g in app.settings.get("goals", []) if not (
            g.get("item") == item_id and
            (g.get("char") == key or app.owner_of(g.get("char") or g.get("who")) == who))]
        if on:
            goals.append({"char": key, "who": who, "item": item_id,
                          "added": dt.date.today().strftime("%d %b %Y")})
        app.settings["goals"] = goals
        app.persist_settings()
        if nav["stack"] and nav["stack"][-1][0] == ("item", item_id):
            nav["stack"].pop()
        open_item(item_id)

    def open_worn(who, slot_id):
        """A worn item in the details panel: its tooltip, the random bonus
        it rolled and its enchant, then the best upgrades found for that slot."""
        item = (app.equipment.get(who) or {}).get("slots", {}).get(slot_id)
        if not item:
            return
        item_id = item["item_id"]
        key = ("worn", who, slot_id)
        text = detail_window(key, item["name"], lambda: open_worn(who, slot_id))
        if text is None:
            return
        db = item_db()                    # None until Find upgrades has downloaded it
        colour = QUALITY.get(item["quality"], "#ffffff")
        text.tag_configure("q", foreground=colour, font=theme.font(3, True))
        text.tag_configure("ench", foreground=theme.GOOD)
        parts = [(item["name"] + "\n", "q")]
        cached = (app.art["cache"] or {}).get(str(item_id)) or {}
        lines = cached.get("lines") or []
        if len(lines) > 1:
            parts += [(line + "\n", "") for line in tidy_tooltip(lines[1:])
                      if "<Random enchantment>" not in line]
        else:
            parts += [(line + "\n", "") for line in item_lines(item_id, who)[1:]
                      if line and not line.startswith(("Upgrade for", "From:", "  "))]
        # The random bonus ("of the Monkey"): its stats, from the bonus ID in
        # the item link, worked out as the game does.
        if db and gearplan:
            try:
                bonus = gearplan.link_bonus_ids(item.get("link"))
                with_bonus = db.info(item_id, bonus) if bonus else None
                plain = db.info(item_id) if with_bonus else None
            except Exception:
                errlog.note()
                with_bonus = None
            if with_bonus and with_bonus.get("suffix"):
                extra = []
                for stat, value in sorted(with_bonus["stats"].items()):
                    gained = value - (plain["stats"].get(stat, 0) if plain else 0)
                    if gained >= 0.5 and stat != "school":
                        extra.append("+%g %s" % (round(gained, 1), app.STAT_NAMES.get(stat, stat)))
                if extra:
                    parts.append(("Random bonus (%s): %s\n"
                                  % (with_bonus["suffix"], ", ".join(extra)), "ench"))
        if item["enchant"]:
            parts.append(("Enchanted: %s\n" % (item["enchant_name"]
                                               or "enchant %d" % item["enchant"]), "ench"))
        parts.append(("\nWorn by %s in the %s slot.\n" % (who, SLOT_NAMES[slot_id]), "dim"))

        parts += set_summary(who, item_id)

        # The best upgrades already found for this slot, if Find upgrades ran.
        row = app.by_name.get(who) or {}
        found_key = (who, app.role_for(who, row["class"]), app.levels_ahead()) if row else None
        results = app.planner["results"].get(found_key)
        if results is None:
            results = next((v for k, v in app.planner["results"].items() if k[0] == who), None)
        if results is not None:
            better = [r for r in results[0] if r.get("slot_id") == slot_id][:5]
            parts.append(("\nBetter for this slot\n", "sub"))
            if not better:
                parts.append(("Nothing better found with the current choices.\n", "dim"))
            for r in better:
                parts.append((item_name(r["item"]), "", ("item", r["item"])))
                parts.append(("  +%.1f\n" % r["gain"], "gain"))
                if r.get("sources"):
                    parts.append(("    " + app.source_text(r["sources"][0]) + "\n", "dim"))
        else:
            parts.append(("\nFind upgrades lists better choices for this slot.\n", "dim"))
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        rich_text(text, parts)
        add_item_picture(text, item_id, key)

    quest_book = questnotes.Book(os.path.dirname(SETTINGS_FILE))

    def retry_personal(book):
        try:
            return book.retry()
        except ValueError as error:
            app.say(str(error))
            return False

    quest_book.notify = lambda dirty: app.track_save("quest notes", quest_book, retry_personal, not dirty)

    def open_quest(quest_id):
        """Prepare the panel before committing its key to the Back stack."""
        key = ("quest", quest_id)
        if nav["open"] and nav["stack"] and nav["stack"][-1][0] == key:
            return
        plan = app.planner.get("obj")
        q = quest_record(quest_id, plan, app.quest_zone_xp())
        who = detail_who()
        row = app.by_name.get(who) or {}
        parts = [(q["name"] + "\n", "head")]
        where = "Level %d" % q["level"] if q["level"] else "Level ?"
        if q["req"] and q["req"] != q["level"]:
            where += " (can start at %d)" % q["req"]
        if q["zone"]:
            where += "  -  %s" % q["zone"]
        parts.append((where + "\n", "dim"))
        if q.get("partial"):
            parts.append(("Full Questie details unavailable for quest %d.\n" % quest_id, "dim"))
        done = plan.completed.get(who, set()) if who and plan else set()
        in_log = app.quest_logs.get(who, set()) if who else set()
        if who and quest_id in done:
            parts.append(("%s has done this quest.\n" % who, "gain"))
        elif who and (not plan or who not in plan.completed):
            parts.append(("No quest history recorded for %s, so whether it's done "
                          "isn't known.\n" % who, "dim"))
        elif who and quest_id in in_log:
            parts.append(("In %s's quest log.\n" % who, "gain"))
        elif who and row and app.zone_state.get("obj") is not None:
            base = app.zone_state["obj"].base_xp.get(quest_id)
            if base:
                xp = gearplan.quest_xp(base[1], base[0] or q["level"],
                                       max(row["level"], q["req"]))
                if xp:
                    parts.append(("Worth %s XP to %s at level %d\n"
                                  % (format(xp, ","), who, row["level"]), ""))

        def show_spot(zone, spot):
            label = spot.get("label") or q["name"]
            app.open_outdoor(zone=zone, who=who, stop=(spot["x"], spot["y"], None, label, "Quest notes"))

        parts.extend(quest_book.details(quest_id, show_spot))
        editor_index = "%d.0" % (1 + sum(p[0].count("\n") for p in parts))
        parts.append(("\n", ""))

        def people(label, givers):
            if not givers:
                return
            parts.append(("\n%s: " % label, "sub"))
            for n, (kind, _x, name, zone) in enumerate(givers[:4]):
                text_ = name + (" (%s)" % zone if zone and zone != q["zone"] else "")
                if kind == "object":
                    text_ += " (object)"
                elif kind == "item":
                    text_ += " (item)"
                parts.append(((", " if n else "") + text_, ""))
            parts.append(("\n", ""))
        # The chain first: where the character is up to and what's next.
        chain = quest_chain(quest_id, who, done, in_log)
        parts += chain
        people("Starts with", q["starts"])
        people("Hand in to", q["ends"])
        if q["text"]:
            parts.append(("\nObjectives\n", "sub"))
            for line in q["text"]:
                parts.append((line + "\n", ""))
        if q["targets"]:
            verbs = {"kill": "Kill", "credit": "Kill or do", "object": "Use",
                     "item": "Collect"}
            for kind, x, name in q["targets"]:
                if kind == "item":
                    parts.append(("\t%s " % verbs[kind], "dim"))
                    parts.append((name, "", ("item", x)))
                    parts.append(("\n", ""))
                else:
                    parts.append(("\t%s %s\n" % (verbs.get(kind, ""), name), "dim"))
        if q["rewards"]:
            needs = plan.reward_needs(who, quest_id) if plan else ""
            parts.append(("\nRewards\n", "sub"))
            if needs:
                parts.append(("Reward needs " + needs + " · excluded from upgrades.\n", "bad"))
            for item_id in sorted(q["rewards"], key=lambda i: -((upgrade_row(who, i)
                                                                  or {}).get("gain") or 0)):
                parts.append(("\t", ""))
                parts.append((item_name(item_id), "", ("item", item_id)))
                r = upgrade_row(who, item_id) if who and not needs else None
                if r:
                    parts.append(("  +%.1f upgrade (%s)" % (r["gain"], r["slot"]), "gain"))
                parts.append(("\n", ""))
        if q["rep"]:
            parts.append(("\nReputation\n", "sub"))
            for faction, value in q["rep"]:
                parts.append(("\t%+g %s\n" % (value, app.factions.get(faction)
                                               or "faction %d" % faction),
                              "gain" if value > 0 else "bad"))
        for label, quests in (() if chain else
                              (("Comes after", q["pre"]), ("Leads to", q["next"]))):
            if quests:
                parts.append(("\n%s: " % label, "sub"))
                for n, (qid, name) in enumerate(quests):
                    parts.append((", " if n else "", ""))
                    parts.append((name, "", ("quest", qid)))
                    if qid in done:
                        parts.append((" (done)", "dim"))
                parts.append(("\n", ""))
        parts += [("\n", ""), ("Open on Wowhead", "",
                                ("url", WOWHEAD_QUEST_PAGE % quest_id))]
        text = detail_window(key, q["name"], lambda: open_quest(quest_id))
        if text is not None:
            rich_text(text, parts)
            from questnotesui import Editor, embed

            def redraw():
                app.planner.pop("nearby", None)
                nav["stack"].pop()
                open_quest(quest_id)

            candidates = quest_book.suggestions(quest_id, app.quest_spots.get(quest_id),
                                                app.quest_zone_xp(), q["targets"])
            editor = Editor(text, quest_book, quest_id, app.positions.get(who), redraw, candidates)
            atlas_widgets.append(editor)
            embed(text, editor, editor_index)

    def quest_chain(quest_id, who, done, in_log):
        """The 'Quest chain' part of a quest's details: every step with where
        `who` is up to, then how to carry on (or pick the chain up)."""
        zx = app.quest_zone_xp()
        row = app.by_name.get(who) or {}
        if zx is None:
            return []
        try:
            line = zx.chain_line(quest_id, row.get("class"), row.get("race"))
            others = zx.other_endings(quest_id, row.get("class"), row.get("race"))
        except Exception:
            errlog.note()
            return []
        if not line:
            return []
        steps = [(qid, step) for qid, step, _kind in line]
        kind_of = {qid: kind for qid, _step, kind in line}
        choices = defaultdict(list)                  # step -> its "one of" quests
        for qid, step, kind in line:
            if kind in ("any", "all"):
                choices[step].append(qid)
        level = row.get("level") or 0

        def state(qid):
            info = zx.info(qid) or {}
            if qid in done:
                return "done"
            if qid in in_log:
                return "log"
            kind = kind_of.get(qid)
            step = dict(steps).get(qid)
            if kind == "any" and any(x in done for x in choices[step]):
                return "skipped"
            if kind == "lead":
                target = (info.get("breadcrumb_for") or info.get("next"))
                if target in done or target in in_log or \
                        any(x in done for x in choices.get(step, ())):
                    return "skipped"
            if any(x in done for x in (info.get("exclusive") or ())):
                return "skipped"
            if info.get("pre_all") and not all(x in done for x in info["pre_all"]):
                return "locked"
            if info.get("pre_any") and not any(x in done for x in info["pre_any"]):
                return "locked"
            if level and info.get("req", 0) > level:
                return "level"
            return "open"

        marks = {"done": ("\u2713", "gain"), "log": ("\u25b6", "gain"),
                 "open": ("\u25cb", ""), "level": ("\u25cb", "dim"),
                 "locked": ("\u00b7", "dim"), "skipped": ("\u2013", "dim")}
        notes = {"done": "done", "log": "in the log", "open": "can take it now",
                 "skipped": "not needed: another choice was taken"}
        states = {qid: state(qid) for qid, _step in steps}
        count = len({step for _q, step in steps})
        current_step = dict(steps).get(quest_id)
        upgrades = app.zone_upgrades(who)[0] if row else None
        inline, payoff = chain_rewards(upgrades, steps, states, current_step, item_name)
        parts = [("\nQuest chain", "sub")]
        if current_step:
            parts.append(("  \u00b7  Step %d of %d" % (current_step, count), "gain"))
        if who:
            parts.append(("  for %s" % who, "dim"))
        parts.append(("\n", ""))
        shown_choice = set()
        for qid, step in steps:
            info = zx.info(qid) or {}
            kind = kind_of.get(qid)
            mark, style = marks[states[qid]]
            indent = ""
            if kind in ("any", "all"):
                if step not in shown_choice:
                    shown_choice.add(step)
                    parts.append(("    %d. %s\n" % (step, "One of these (each opens the "
                                                     "next step):" if kind == "any" else
                                                     "All of these:"), "dim"))
                indent = "      "
            if kind == "lead":
                target = info.get("breadcrumb_for") or info.get("next")
                parts.append(("%s      optional: " % mark, style))
                parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                parts.append(("  [%d]  sends you on to %s%s\n" % (
                    info.get("level") or 0,
                    (zx.info(target) or {}).get("name") or "the next step",
                    ", " + notes["done"] if states[qid] == "done" else ""), "dim"))
                parts.extend(inline.get(qid, ()))
                continue
            parts.append(("%s  %s" % (mark, indent or "%d. " % step), style))
            parts.append((info.get("name") or "quest %d" % qid,
                          "sub" if qid == quest_id else "", ("quest", qid)))
            note = notes.get(states[qid])
            if states[qid] == "level":
                note = "needs level %d" % info["req"]
            elif states[qid] == "locked":
                note = "after the steps before it"
            if states[qid] == "skipped" and kind == "any":
                note = "not needed: another one was done"
            parts.append(("  [%d]  %s\n" % (info.get("level") or 0, note), "dim"))
            parts.extend(inline.get(qid, ()))
        parts.extend(payoff)
        if others:
            parts.append(("The same start also leads to ", "dim"))
            for n, qid in enumerate(others[:4]):
                if n:
                    parts.append((" and " if n == len(others[:4]) - 1 else ", ", "dim"))
                info = zx.info(qid) or {}
                parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
                zone = zx.zone_name(info["zone"]) if (info.get("zone") or 0) > 0 else ""
                if zone:
                    parts.append((" (%s)" % zone, "dim"))
            parts.append((": the same chain in other places, each with its own "
                          "rewards.\n", "dim"))

        # Where to go from here.
        plan = app.planner["obj"]
        current = [qid for qid, _s in steps if states[qid] == "log"]
        ready = [qid for qid, _s in steps if states[qid] == "open" and kind_of[qid] != "lead"]
        ready += [qid for qid, _s in steps if states[qid] == "open" and kind_of[qid] == "lead"]
        waiting = [qid for qid, _s in steps if states[qid] == "level"]
        parts.append(("\nWhat next\n", "sub"))

        def where(givers):
            bits = []
            for kind, _x, name, zone in givers[:3]:
                if kind == "item":
                    bits.append("the item %s (it starts the quest when you loot "
                                "and read it)" % name)
                elif kind == "object":
                    bits.append("%s, an object you click%s" % (
                        name, " in %s" % zone if zone else ""))
                else:
                    bits.append(name + (" in %s" % zone if zone else ""))
            if len(givers) > 3:
                bits.append("or %d others" % (len(givers) - 3))
            return ", ".join(bits) if bits else "someone Questie doesn't know"

        def details(qid):
            if not plan:
                return zx.info(qid) or {}
            try:
                return plan.db.quest_details(qid, plan.zones) or {}
            except Exception:
                errlog.note()
                return {}
        if current:
            for qid in current:
                d = details(qid)
                parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
                parts.append((" is in the log. ", ""))
                if d.get("ends"):
                    parts.append(("Finish it and hand it in to %s.\n" % where(d["ends"]), ""))
                else:
                    parts.append(("\n", ""))
        if ready and not current:
            qid = ready[0]
            d = details(qid)
            first = all(states[x] != "done" for x, _s in steps)
            parts.append(("To %s the chain, pick up " % ("start" if first else "carry on"), ""))
            parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
            parts.append((" from %s." % where(d.get("starts") or []), ""))
            req = (zx.info(qid) or {}).get("req") or 0
            if req > 1:
                parts.append((" It needs level %d." % req, "dim"))
            parts.append(("\n", ""))
            for extra in ready[1:3]:
                d = details(extra)
                parts.append(("Also open: ", "dim"))
                parts.append((d.get("name") or "quest %d" % extra, "", ("quest", extra)))
                parts.append((" from %s.\n" % where(d.get("starts") or []), "dim"))
        elif not current and waiting:
            qid = waiting[0]
            info = zx.info(qid) or {}
            parts.append(("The next step, ", ""))
            parts.append((info.get("name") or "quest %d" % qid, "", ("quest", qid)))
            parts.append((", needs level %d (%s is %d).\n" % (info["req"], who, level), ""))
        elif not current and all(states[x] in ("done", "skipped") or kind_of[x] == "lead"
                                 for x, _s in steps):
            parts.append(("%s has finished this chain.\n" % who, "gain"))
        elif not current:
            parts.append(("Nothing in the chain can be picked up yet.\n", "dim"))
        return parts

    def quest_log_parts(who):
        """The character's quest log for the details panel, by zone: each
        quest with its place in a chain and who to hand it in to."""
        log = sorted(app.quest_logs.get(who) or ())
        if not log:
            return [("No quests in the log (or Questie and DataStore_Quests "
                     "haven't seen it).\n", "dim")]
        plan = app.quest_planner()
        zx = app.quest_zone_xp() if plan else None
        if plan is None:
            return [("%d quests in the log; Questie is needed to name them.\n" % len(log),
                     "dim")]
        row = app.by_name.get(who) or {}
        done = plan.completed.get(who, set())
        by_zone = defaultdict(list)
        for qid in log:
            try:
                d = plan.db.quest_details(qid, plan.zones) or {}
            except Exception:
                errlog.note()
                d = {}
            by_zone[d.get("zone") or "Elsewhere"].append((qid, d))
        parts = []
        for zone in sorted(by_zone, key=lambda z: (z == "Elsewhere", z)):
            parts.append(("%s\n" % zone, "sub"))
            for qid, d in sorted(by_zone[zone], key=lambda t: t[1].get("level") or 0):
                parts.append(("\t", ""))
                parts.append((d.get("name") or "quest %d" % qid, "", ("quest", qid)))
                bits = ["[%d]" % d["level"]] if d.get("level") else []
                try:
                    steps = zx.chain(qid, row.get("class"), row.get("race")) if zx else []
                except Exception:
                    errlog.note()
                    steps = []
                if steps:
                    depth = dict(steps)
                    bits.append("step %d of %d" % (depth.get(qid, 1), max(depth.values())))
                ends = [name for kind, _x, name, _z in (d.get("ends") or [])
                        if kind == "npc"][:1]
                if ends:
                    bits.append("hand in to %s" % ends[0])
                if qid in done:
                    bits.append("done")
                state = (app.quest_progress.get(who) or {}).get(qid)
                if state == 1:
                    bits.append("probably done, hand in (incomplete log read)"
                                if who in app.loaded.get("quest_partial", {}) else "objectives done: hand it in")
                elif state == -1:
                    bits.append("failed")
                parts.append(("  " + "  ·  ".join(bits) + "\n", "dim"))
        return parts

    def item_sources(item):
        db, _ = app.questie_db()
        if not item or not db:
            return {}
        cache = app.planner.setdefault("nearby", {})
        key = ("sources", item)
        if key not in cache:
            cache[key] = db.item_sources(item)
        return cache[key]

    def vendor_places(who, item):
        sellers = item_sources(item).get("vendors")
        if not sellers:
            return []
        cache = app.planner.setdefault("nearby", {})
        key = ("vendors", who, item)
        if key not in cache:
            db, zones = app.questie_db()
            cache[key] = app.access_for(who).vendors(db, zones, sellers)
        return cache[key]

    def service_line(parts, who, place, details=None):
        import travel
        x, y = place["x"] * 100, place["y"] * 100
        dest = (x, y, place["journey"], place["name"], place["source"])
        trip = place["journey"] or {}
        seconds = trip.get("seconds")
        duration = ("travel time unknown" if seconds is None else
                    travel.minutes(seconds) if seconds >= 60 else "under 1 min")
        for leg in trip.get("legs", ()):
            if leg["kind"] == "teleport":
                duration += " via " + leg["action"].removeprefix("Teleport to ")
                if leg["reagents"]:
                    duration += " (1 rune)"
                if leg["cooldown"]:
                    duration += " if ready"
        name = (place["name"] + "   ", "link", ("call", details)) if details else (place["name"] + "   ", "")
        parts.extend([name,
                      ("Map", "link", ("call", lambda: app.open_outdoor(
                          zone=place["zone"], who=who, stop=dest))),
                      (f"\n{place['zone']}  {x:.1f}, {y:.1f}   ·   {duration}\n", "dim")])

    def profession_trainers(who, profession, rank=None, teachers=()):
        key = ("teachers", who, profession, rank, tuple(teachers))
        cache = app.planner.setdefault("nearby", {})
        if key not in cache:
            db, zones = app.questie_db()
            cache[key] = app.access_for(who).trainers(profession, db, zones, rank=rank, teachers=teachers)
        return cache[key]

    def trainer_line(parts, who, profession, rank=None):
        places = profession_trainers(who, profession, rank)
        if places:
            service_line(parts, who, app.access_for(who).visit(places[0]),
                         partial(open_trainer, who, profession, rank=rank))
        return bool(places)

    def fee_text(value):
        return "no price" if value is None else altdata.coin(value) if value else "0c"

    def open_trainer(who, profession, craft=None, rank=None, npc=None):
        import services
        if who not in app.by_name:
            close_drawer()
            return
        data = skillup.load(app.game_addons)
        lesson = data.get("recipes", {}).get(profession, {}).get((craft or "").lower(), {})
        teachers = skillup.teachers(data, lesson)
        # An old or incomplete catalogue cannot identify a specific recipe teacher.
        places = [] if craft and not teachers else profession_trainers(who, profession, rank, teachers)
        chosen = next((p for p in places if p["npc"] == npc), places[0] if places else None)
        key = ("trainer", who, profession, craft, rank, npc)
        text = detail_window(key, profession + " trainer", partial(open_trainer, *key[1:]))
        if text is None:
            return
        current, maximum = app.prof_rows.get(who, {}).get(profession, (0, 0))
        parts = [(f"{who}  ·  {profession} {current}/{maximum}\n", "dim")]
        if craft:
            parts.append((f"Learn {craft}  ·  {fee_text(lesson.get('fee'))}\n", "head"))
            if "skill" in lesson:
                need = lesson["skill"]
                parts.append((f"Requires {profession} {need}\n", "gain" if current >= need else "warn"))
        if rank:
            parts.append((f"Next rank  ·  {rank}\n", "head"))
            step = next_rank(profession, current, maximum, app.by_name[who]["level"])
            if step and altdata.NEXT_RANK[maximum][0] == rank:
                parts.append((("Ready to learn" if step[0] == "ready" else step[1]) + "\n", "dim"))
        if not chosen:
            parts.append(("No suitable trainer located for this character.\n", "dim"))
            rich_text(text, parts)
            return
        title = chosen["title"] or profession + " trainer"
        parts.append(("\n" + title + "\n", "sub"))
        service_line(parts, who, app.access_for(who).visit(chosen))
        side = "Horde" if app.access_for(who).side == 2 else "Alliance"
        parts.append((f"For {side}  ·  {chosen['source']}\n", "dim"))
        if not app.taxi.get(who):
            parts.append(("Travel assumes friendly flight points are known.\n", "dim"))
        parts.append(("SkillUp base fees · personal discount unknown\n", "dim"))
        alternatives = [p for p in places if p != chosen]
        if alternatives:
            parts.append(("\nAlso  ", "dim"))
            for i, other in enumerate(alternatives):
                if i:
                    parts.append(("  ·  ", "dim"))
                parts.append((other["name"], "link", ("call", partial(
                    open_trainer, who, profession, craft, rank, other["npc"]))))
            parts.append(("\n", ""))
        parts.append(("\nRank training  ·  estimated from title\n", "sub"))
        cap = services.trainer_cap(title)
        for old, (name, need, level) in altdata.NEXT_RANK.items():
            if (gearplan.RANK_STEP[name] > cap or (profession, name) in gearplan.RANK_BOOKS
                    or (profession, name) in gearplan.RANK_QUESTS):
                continue
            fee = skillup.rank_fee(data, profession, old)
            tag = "  ·  known" if maximum > old else ""
            parts.append((f"{name}  ·  skill {need}, level {level}  ·  {fee_text(fee)}{tag}\n",
                          "gain" if tag else ""))
        known = [r.get("name") for r in (app.recipes.get(who, {}).get(profession) or {}).get("recipes", ())]
        lessons = skillup.syllabus(data, profession, chosen["npc"], known)
        parts.append(("\nRecipes taught here  ·  skill and base fee\n", "sub"))
        if not lessons:
            parts.append(("No recipe list recorded for this trainer.\n", "dim"))
        for required, name, fee, level, learned in lessons:
            tag = "  ·  known" if learned else ""
            level_text = f", level {level}" if level else ""
            parts.append((f"{required}{level_text}   {name}  ·  {fee_text(fee)}{tag}\n",
                          "gain" if learned else "sub" if name.lower() == (craft or "").lower() else ""))
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_recipe_source(who, craft, item):
        if who not in app.by_name:
            close_drawer()
            return
        key = ("recipe_source", who, craft, item)
        text = detail_window(key, "Recipe sources", partial(open_recipe_source, *key[1:]))
        if text is None:
            return
        data = skillup.load(app.game_addons)
        db, zones = app.questie_db()
        info = item_sources(item)
        label = (db.item(item) or {}).get("name") if db else None
        label = label or item_name(item)
        parts = [(f"Learn {craft}\n", "head"), (label + "\n", "", ("item", item))]
        if label.startswith(("Recipe:", "Formula:", "Plans:", "Pattern:")) and craft.lower() not in label.lower():
            parts.append(("Source names differ. Verify the recipe before buying.\n", "warn"))
        sellers = vendor_places(who, item)
        base = next((fee for i, fee in data.get("vendors", {}).values() if i == item), None)
        cost = app.vendor_prices.get(item, base)
        if sellers or cost is not None or info.get("vendors"):
            basis = "observed" if item in app.vendor_prices else "base"
            parts.append((f"\nVendors  ·  {fee_text(cost)} ({basis})\n", "sub"))
            if not sellers:
                parts.append(("No suitable vendor located.\n", "dim"))
            for seller in sellers[:3]:
                service_line(parts, who, app.access_for(who).visit(seller))
            parts.append(("Stock and personal discounts may vary.\n", "dim"))
        source = data.get("sources", {}).get(str(item), {})
        rates = dict(source.get("drops", ()))
        drops = list(dict.fromkeys([*rates, *info.get("drops", ())]))
        if drops or source.get("world"):
            parts.append(("\nDrops\n", "sub"))
            if source.get("world"):
                parts.append(("World drop · chance unknown\n", "dim"))
            for enemy in drops:
                name = (db.npc(enemy).get(1) if db else None) or f"NPC {enemy}"
                place = ""
                if db:
                    spots = db.npc_places(enemy, most=1)
                    if spots and zones.get(spots[0][0]):
                        place = "  ·  " + zones[spots[0][0]]
                rate = f"  ·  {rates[enemy]:g}%" if enemy in rates else ""
                parts.append((name + place + rate + "\n", ""))
        if info.get("quests"):
            parts.append(("\nQuest rewards\n", "sub"))
            for qid in info["quests"]:
                title = (db.quest_details(qid, zones) or {}).get("name") or f"Quest {qid}"
                parts.append((f"{title}\n", "link", ("quest", qid)))
        for obj in info.get("objects", ()):
            parts.append((f"Object · {db.object_name(obj) or obj}\n", ""))
        if not (sellers or cost is not None or any(info.values()) or source):
            parts.append(("No source recorded. Check QuestieDB and SkillUp data.\n", "dim"))
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_services(who):
        import services
        row = app.by_name.get(who)
        if not row:
            return
        text = detail_window(("services", who), "Nearest services", lambda: open_services(who))
        if text is None:
            return
        found, origin = app.nearby(who)
        parts = [(who + "  ·  Nearest services\n", "head")]
        if not found:
            parts.append(("No reachable services from the recorded position. Check the logout zone "
                          "and travel data.\n", "dim"))
        else:
            parts.append(("Travel from " + origin + ". Select Map for directions.\n", "dim"))
            if not app.taxi.get(who):
                parts.append(("Assumes all friendly flight points are known.\n", "dim"))
            parts.append((next(iter(found.values()))["source"] + "\n", "dim"))
            for kind in (*services.COMMON, row["class"], *sorted(services.PROFESSIONS.values())):
                if kind in found:
                    title = kind if kind in services.COMMON else kind + " trainer"
                    parts.append(("\n" + title + "\n", "sub"))
                    if kind == row["class"]:
                        service_line(parts, who, found[kind], partial(open_training, who))
                    elif kind in services.COMMON or not trainer_line(parts, who, kind):
                        service_line(parts, who, found[kind])
        rich_text(text, parts)
        text.tag_remove("hang", "1.0", "end")

    def open_training(who):
        from pathlib import Path
        import travel
        row = app.by_name.get(who)
        if not row:
            return
        text = detail_window(("training", who), "Spells to train", lambda: open_training(who))
        if text is None:
            return
        visit = nav["stack"][-1]
        cls, level = row["class"], row["level"]
        catalogue = app.trainer_data
        groups = voidquest.training(row, catalogue)
        lessons = groups["lessons"]
        side = 2 if gearplan and row["race"] in gearplan.HORDE_RACES else 1
        faction = "Horde" if side == 2 else "Alliance"
        required_at = {spell: s["level"] for spell, s in lessons.items()}
        trainers = voidquest.candidates(cls, side)
        places, origin = app.nearby(who)
        closest = places.get(cls)
        start = app.journey_position(who) if trainers and not closest else None
        addons = Path(app.game_addons) if app.game_addons else None
        route = None
        pending = bool(start)
        flights = app.taxi.get(who)
        headings = [("now", "Train now"), ("later", "Next 10 levels"),
                    ("blocked", "Earlier rank needed")]
        if not row.get("known_spells"):
            headings = [("later", "Next 10 levels")]
        headings.extend([("conditional", "Check skill or talent"),
                         ("pet", "Pet abilities · check Beast Training"),
                         ("extra", "Other spells · trainer availability unconfirmed")])
        wanted = {i for group, _ in headings for spell, _, prev in groups[group]
                  for i in (spell, prev) if i}

        wanted.update(t["spell"] for t in groups["tomes"])

        def location(parts, trainer, journey):
            name, mid, x, y, _ = trainer
            zone = outdoor.ZONES.get(mid, ("",))[0]
            parts.extend([(name + "  ", "sub"),
                          (f"{zone or mid}  {x*100:.1f}, {y*100:.1f}  ", "")])
            if zone:
                stop = (x * 100, y * 100, journey, name)
                parts.append(("Map", "link", ("call", lambda: app.open_outdoor(
                    zone=zone, who=who, stop=stop))))
            parts.append(("\n", ""))

        def render():
            if not nav["open"] or not nav["stack"] or nav["stack"][-1] is not visit:
                return
            top = text.yview()[0]
            cache = wowhead.load_cache(wowhead.SPELL_CACHE) if wowhead else {}

            def spell_name(i):
                return (cache.get(str(i)) or {}).get("name") or f"spell {i}"

            parts = [(f"{who}  ·  {cls} {level}\n", "head"),
                     (voidquest.CREDIT +
                      ("   ·   What's Training? (MIT)" if catalogue else "") + "\n", "dim")]
            if not lessons:
                parts.append(("\nNo training data for this class.\n", "dim"))
                rich_text(text, parts)
                return
            if closest:
                parts.append(("\nQuickest trainer from " + origin + "\n", "gain"))
                if closest.get("title"):
                    parts.append((closest["title"] + "\n", "sub"))
                service_line(parts, who, closest)
                parts.append((closest["source"] + "\n", "dim"))
                if not flights:
                    parts.append(("Assumes all friendly flight points are known.\n", "dim"))
            elif route:
                trainer, journey = route
                parts.append(("\nQuickest trainer  ·  " + travel.minutes(journey["seconds"])
                              + " from " + app.origin_label(who, "last quest position") + "\n", "gain"))
                location(parts, trainer, journey)
                if not flights:
                    parts.append(("Assumes all flight points are known.\n", "dim"))
            elif pending:
                parts.append(("\nChecking routes…\n", "dim"))
            elif trainers:
                parts.append(("\nNo route estimate. See trainer locations below.\n", "dim"))
            if not row.get("known_spells"):
                parts.append(("\nNo usable DataStore spellbook. Log in with DataStore_Spells "
                              "enabled and log out before refreshing.\n", "dim"))
            else:
                parts.append((f"\n{len(groups['known'])} known trainer spells hidden\n", "dim"))
            def amount(cost, pct):
                if cost is None:
                    return "no price"
                return altdata.coin(whatstraining.price(cost, pct)) if cost else "0c"

            def rate(role):
                fid = whatstraining.discount(catalogue, role, faction, app.reps.get(who, {}))
                if not fid:
                    return 0
                name = app.factions.get(fid) or f"Faction {fid}"
                standing = altdata.standing(app.reps[who][fid])[0]
                parts.append((f"10% off at {name} trainers ({standing}).\n", "gain"))
                return 10

            pct = rate(cls.upper())
            if groups["pet"]:
                parts.append(("Check learned pet abilities separately. ", "dim"))
                pet_pct = rate("PET")
                if not pet_pct:
                    parts.append(("Base prices.\n", "dim"))
            for group, title in headings:
                entries = groups[group]
                if not entries and group not in ("now", "later"):
                    continue
                header = f"\n{title}  ·  {len(entries)}"
                if group == "now":
                    cost, missing = whatstraining.total(entries, lessons, pct)
                    header += ("  ·  Subtotal " if missing else "  ·  Total ") + amount(cost, 0)
                    if missing:
                        header += f" + {missing} unpriced"
                parts.append((header + "\n", "sub"))
                for spell, at, prev in entries:
                    lesson = lessons[spell]
                    cost = amount(lesson.get("cost"), pet_pct if group == "pet" else pct)
                    parts.extend([(f"Lv {at}    ", "dim"),
                                  (spell_name(spell), "", ("url",
                                   f"https://www.wowhead.com/forever/spell={spell}")),
                                  ("   " + cost, "gain" if "cost" in lesson else "dim")])
                    if lesson.get("skills"):
                        for skill, rank in lesson["skills"]:
                            label = "Poisons" if skill == 40 else f"skill {skill}"
                            parts.append((f"   needs {label} {rank}", "dim"))
                    if lesson.get("talent") and group == "conditional":
                        parts.append(("   talent " + spell_name(lesson["talent"]), "dim"))
                    if prev and row.get("known_spells"):
                        prerequisite = spell_name(prev)
                        if prerequisite == spell_name(spell):
                            prerequisite = (f"Lv {required_at[prev]} rank" if prev in required_at
                                            else f"earlier rank (spell {prev})")
                        parts.append(("   needs " + prerequisite, "dim"))
                    parts.append(("\n", ""))
            if groups["tomes"]:
                parts.append(("\nPet tomes by family · full price, separate purchases\n", "sub"))
                parts.append(("Check your demon’s abilities before buying.\n", "dim"))
                for tome in sorted(groups["tomes"], key=lambda t: (t["family"], t["level"])):
                    item = tome["item"]
                    parts.extend([(f"Lv {tome['level']}   {tome['family']}   ", "dim"),
                                  (spell_name(tome["spell"]), "", ("item", item)),
                                  ("   " + amount(tome["cost"], 0) + "\n", "gain")])
            if not route and not pending:
                parts.append(("\nClass trainers\n", "sub"))
                for trainer in trainers:
                    location(parts, trainer, None)
            rich_text(text, parts)
            text.yview_moveto(top)

        def compare():
            om = travel.OpenMap(addons)
            known = om.known_ids(flights[0]) if flights and om else None
            return voidquest.quickest(om, trainers, start, app.outdoor_name(start) or "last position",
                                      side, level, known)

        def found(result):
            nonlocal pending, route
            pending, route = False, result
            render()

        render()
        if pending:
            app.map_task(compare, found)
        if wanted and wowhead and app.auto_var.get():
            cache = wowhead.load_cache(wowhead.SPELL_CACHE)
            missing = [i for i in sorted(wanted) if str(i) not in cache]
            if missing:
                app.run_fetch(missing, False, True, refresh=render, spells=True)

    # Interfaces used by the other pages.
    app.add_item_picture = add_item_picture
    app.alert_back = alert_back
    app.atlas_links = atlas_links
    app.atlas_widgets = atlas_widgets
    app.clear_alert_return = clear_alert_return
    app.close_drawer = close_drawer
    app.detail_who = detail_who
    app.detail_window = detail_window
    app.drawer_back = drawer_back
    app.drawer_text = drawer_text
    app.follow_alert = follow_alert
    app.goal_has = goal_has
    app.goal_list = goal_list
    app.item_colour = item_colour
    app.item_db = item_db
    app.item_lines = item_lines
    app.item_name = item_name
    app.item_sources = item_sources
    app.nav = nav
    app.open_item = open_item
    app.open_link = open_link
    app.open_quest = open_quest
    app.open_recipe_source = open_recipe_source
    app.open_services = open_services
    app.open_sets = open_sets
    app.open_trainer = open_trainer
    app.open_training = open_training
    app.open_worn = open_worn
    app.profession_trainers = profession_trainers
    app.quest_book = quest_book
    app.quest_chain = quest_chain
    app.quest_log_parts = quest_log_parts
    app.rich_text = rich_text
    app.service_line = service_line
    app.set_place_text = set_place_text
    app.style_text = style_text
    app.tidy_tooltip = tidy_tooltip
    app.trainer_line = trainer_line
    app.vendor_places = vendor_places
    app.wm_geometry = wm_geometry
    return close_drawer, drawer_back, drawer_text, follow_alert, nav, open_link
