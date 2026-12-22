"""Window actions for DetailsPanel."""
import altdata
from forever_altstatus.market import prices as market_prices
import errlog
import datetime as dt
import gearsets
import journal
import mapview
import os
import questiedb
import questnotes
import re
import theme
import tkinter as tk
import voidquest
from altdata import QUALITY, SLOT_NAMES, money
from collections import defaultdict
from strategyui import note_writer
from tkinter import ttk
import altgui

try:
    import gearplan
except ImportError:
    gearplan = None

try:
    import wowhead
except ImportError:
    wowhead = None

try:
    from PIL import ImageTk
except ImportError:
    ImageTk = None

try:
    from PIL import Image
except ImportError:
    Image = None
from details import RichLinks
from forever_ui.visits import Visits
from functools import partial
from questdetails import QuestDetails
from trainerdetails import TrainerDetails


class DetailsPanel(QuestDetails, TrainerDetails):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.trip_wishes = {}       # (character key, quest ID) -> the order chosen for its trip

    def build(self):
        self._build_styles()
        self._build_drawer()
        self._build_links()
        self._build_actions()
        self._build_quest_book()
        self._build_publish()

    def _build_styles(self):
        self.RUN_ON = re.compile(r"(?<=[0-9a-z)])(?=(?:Classes|Races|Requires|Durability|"
                            r"Sell Price|Max Stack|Unique)\b)")

    def _build_drawer(self):
        # ---- details panel ------------------------------------------------------
        # Items, quests and places open here, docked on the right of the main
        # window, with Back to retrace the links followed and x (or Escape) to
        # close it again.
        self.DRAWER_WIDTH = 440
        self.drawer = tk.Frame(self.app.main_split, bg=theme.PANEL, highlightthickness=1,
                          highlightbackground=theme.BORDER)
        self.drawer_head = tk.Frame(self.drawer, bg=theme.HEAD)
        self.drawer_head.pack(side="top", fill="x")

        self.back_button = self.head_button("\u2039", lambda: self.drawer_back())
        close_button = self.head_button("\u2715", lambda: self.close_drawer())
        close_button.pack(side="right")
        self.drawer_title = tk.Frame(self.drawer_head, bg=theme.HEAD)      # spacer
        self.drawer_title.pack(side="left", fill="x", expand=True)
        self.drawer_text = tk.Text(self.drawer, width=50, wrap="word", relief="flat", padx=14, pady=10,
                              font=theme.font(1), cursor="arrow", tabs=("14p", "80p"),
                              bg=theme.PANEL, fg=theme.TEXT, insertbackground=theme.TEXT)
        drawer_bar = ttk.Scrollbar(self.drawer, orient="vertical", command=self.drawer_text.yview)
        self.drawer_text.configure(yscrollcommand=drawer_bar.set)
        drawer_bar.pack(side="right", fill="y")
        self.drawer_text.pack(side="left", fill="both", expand=True)
        self.style_text(self.drawer_text)
        self.drawer_text.tag_configure("hang", lmargin2="80p")    # wrapped lines stay in column
        self.drawer_text.tag_configure("directions", foreground=theme.DIM, lmargin2=0)
        self.nav = {"stack": [], "open": False}   # stack of (key, title, reopen)
        self.visits = Visits()                    # one per page opened, Back included

        # Tk discards embedded windows on Text.delete, but Python still owns
        # their bindings and PhotoImages. Release those before changing pages.
        self.atlas_widgets = []

    def _build_links(self):
        self.atlas_links = {}

        self.drawer_text.tag_configure("atlas", foreground=theme.LINK, underline=True)
        self.drawer_text.tag_bind("atlas", "<Button-1>", self.atlas_link)
        self.drawer_text.tag_bind("atlas", "<Enter>", lambda e: self.drawer_text.configure(cursor="hand2"))
        self.drawer_text.tag_bind("atlas", "<Leave>", lambda e: self.drawer_text.configure(cursor="arrow"))
        self.drawer_text.tag_configure("door_choice", background="#4e4031")

        self.alert_back = ttk.Button(self.app.root, command=self.back_from_tab)

        self.app.commands.add("escape", "Close details", lambda: mapview.close(self.app.root) or self.close_drawer(),
                     shortcut="Esc", keys=("<Escape>",))

    def _build_actions(self):
        self.app.commands.add("back", "Back", self.drawer_back, shortcut="Alt+Left", keys=("<Alt-Left>",))

        self.big_photos = {}

        self.quest_book = questnotes.Book(os.path.dirname(altgui.SETTINGS_FILE))

    def _build_quest_book(self):
        self.quest_book.notify = lambda dirty: self.app.track_save("quest notes", self.quest_book, self.retry_personal, not dirty)

    def _build_publish(self):
        # Interfaces used by the other pages.
        self.app.add_item_picture = self.add_item_picture
        self.app.bind_atlas_link = self.bind_atlas_link
        self.app.keep_widget = self.atlas_widgets.append
        self.app.keep_widgets = self.atlas_widgets.extend
        self.app.editing_form = self.editing_form
        self.app.clear_alert_return = self.clear_alert_return
        self.app.close_drawer = self.close_drawer
        self.app.detail_who = self.detail_who
        self.app.detail_window = self.detail_window
        self.app.drawer_back = self.drawer_back
        self.app.follow_alert = self.follow_alert
        self.app.goal_has = self.goal_has
        self.app.goal_list = self.goal_list
        self.app.item_colour = self.item_colour
        self.app.item_db = self.item_db
        self.app.item_lines = self.item_lines
        self.app.item_name = self.item_name
        self.app.item_sources = self.item_sources
        self.app.nav = self.nav
        self.app.callbacks.on_close(self.visits.end)
        self.app.open_item = self.open_item
        self.app.open_link = self.open_link
        self.app.open_quest = self.open_quest
        self.app.open_recipe_source = self.open_recipe_source
        self.app.open_services = self.open_services
        self.app.open_sets = self.open_sets
        self.app.open_trainer = self.open_trainer
        self.app.open_training = self.open_training
        self.app.open_worn = self.open_worn
        self.app.profession_trainers = self.profession_trainers
        self.app.quest_book = self.quest_book
        self.app.quest_chain = self.quest_chain
        self.app.quest_log_parts = self.quest_log_parts
        self.app.rich_text = self.rich_text
        self.app.service_line = self.service_line
        self.app.tidy_tooltip = self.tidy_tooltip
        self.app.trainer_line = self.trainer_line
        self.app.vendor_places = self.vendor_places
        self.app.wm_geometry = self.wm_geometry
        self.app.style_text = self.style_text
        self.app.drawer_scroll = self.drawer_text.yview
        self.app.tab_return = self.tab_return
        self.app.follow_drawer = self.follow_drawer

    def follow_drawer(self, who):
        altgui.follow_character(self.nav, who, self.drawer_text, self.app.open_next, self.app.open_character)

    def tab_return(self, title, restore):
        self.nav["alert_tab"] = self.notebook.select(), restore
        self.alert_back.configure(text="‹  Back to " + title)
        self.alert_back.pack(before=self.app.main_split, anchor="w", padx=8)

    def style_text(self, widget, dark=True):
        """The tags rich_text() uses."""
        base = 1 if dark else 0
        widget.tag_configure("head", font=theme.font(base + 2 if dark else base + 1, True))
        widget.tag_configure("sub", font=theme.font(base, True))
        widget.tag_configure("gain", foreground=theme.GOOD if dark else "#1a8f2a")
        widget.tag_configure("dim", foreground="#9a9a9a" if dark else "#777777")
        widget.tag_configure("link", foreground=theme.LINK if dark else "#1a5fb4",
                             underline=True)
        widget.tag_configure("bad", foreground=theme.BAD if dark else "#b02020")

    def rich_text(self, widget, parts):
        """Fill a Text with (text, style[, link]) parts and item tooltips."""
        if not hasattr(widget, "rich_links"):
            widget.rich_links = RichLinks(widget, self.open_link, self.app.hide_tip, lambda e, i:
                                          self.app.show_tip(e, self.item_lines(i), self.item_colour(i)))
        widget.rich_links.fill(parts, note_writer)

    def item_db(self):
        """foreverbuilds' item database, loaded the first time it's wanted
        (None until Find upgrades has downloaded it)."""
        db = self.app.planner.get("itemdb")
        if db is None and gearplan and not self.app.planner.get("itemdb_tried"):
            self.app.planner["itemdb_tried"] = True
            try:
                db = self.app.planner["itemdb"] = gearplan.ItemDB(altgui.HERE)
            except (OSError, ValueError):
                db = None
        return db or None

    def item_name(self, item_id):
        """Every offline source first (saved files, the Wowhead cache, the
        item database, Questie), so names show without a connection."""
        names = self.app.item_names
        name = names.get(item_id) or \
            ((self.app.art["cache"] or {}).get(str(item_id)) or {}).get("name")
        if not name:
            db = self.item_db()
            name = db.name(item_id) if db else None
        if not name:
            questie = self.app.planner["obj"].db if self.app.planner.get("obj") else None
            name = (questie.item(item_id) or {}).get("name") if questie else None
        if name:
            names.setdefault(item_id, name)
            return name
        return "item %d" % item_id

    def item_colour(self, item_id):
        return QUALITY.get(((self.app.art["cache"] or {}).get(str(item_id)) or {}).get("quality"),
                           "#ffffff")

    def upgrade_row(self, who, item_id):
        """This character's upgrade row for an item, from the last check."""
        results = self.app.planner["results"]
        row = self.app.by_name.get(who) or {}
        key = (who, self.app.role_for(who, row["class"]), self.app.levels_ahead()) if row else None
        keys = ([key] if key in results else []) + [k for k in results if k[0] == who]
        for k in keys:
            for r in results[k][0]:
                if r["item"] == item_id:
                    return r
        return None

    def tidy_tooltip(self, lines):
        """Wowhead's sell price line loses its coin pictures and can run on
        from the line before ("Max Stack: 20Sell Price: 1 64"): put it on its
        own line, in gold, silver and copper."""
        out = []
        split = []
        for line in lines:                # "Durability 50 / 50Classes: Warrior"
            split += [bit for bit in self.RUN_ON.split(line) if bit]
        for line in split:
            at = line.find("Sell Price:")
            if at < 0:
                out.append(line)
                continue
            if line[:at].strip():
                out.append(line[:at].strip())
            copper = market_prices.vendor_sell_prices({"0": {"lines": [line[at:]]}}).get(0)
            match = altdata._SELL_PRICE.match(line[at:])
            out.append("Sell price: %s" % money(copper) if copper else line[at:])
            rest = line[at + match.end():].strip() if match else ""
            if rest:
                out.append(rest)
        return out

    def item_lines(self, item_id, who=None):
        """Tooltip lines for any item: Wowhead's text when cached, else the
        stats we know, plus the upgrade it would be for `who`."""
        who = who or self.detail_who()
        r = self.upgrade_row(who, item_id) if who else None
        cached = (self.app.art["cache"] or {}).get(str(item_id)) or {}
        lines = [self.item_name(item_id)]
        info = (r or {}).get("info")
        if info is None and self.app.planner.get("itemdb"):
            try:
                info = self.app.planner["itemdb"].info(item_id)
            except Exception:
                errlog.note()
                info = None
        if len(cached.get("lines") or []) > 1:
            lines += self.tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        elif info:
            kind = " ".join(x for x in (info.get("type"), (r or {}).get("slot")) if x)
            if kind:
                lines.append(kind)
            if info.get("dps"):
                lines.append("%.1f damage per second%s" % (
                    info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
            for stat, value in sorted((info.get("stats") or {}).items()):
                if value and stat != "school":      # shown per school instead
                    lines.append("+%g %s" % (value, self.app.STAT_NAMES.get(stat, stat)))
            if info.get("req"):
                lines.append("Requires level %d" % info["req"])
        else:
            lines.append("(no details cached yet)")
        if r:
            worn = self.app.equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            pct = " (+%.0f%%)" % r["pct"] if r.get("pct") is not None else ""
            lines += ["", "Upgrade for %s: +%.1f points%s over %s" % (
                who, r["gain"], pct, worn["name"] if worn else "(empty)")]
            lines.append("From:")
            lines += ["  " + self.app.source_text(x) for x in r["sources"]]
        return lines

    def detail_who(self):
        """The character the detail windows are about: the one picked on
        whichever of the Equipment or Zones tabs is showing."""
        if self.app.in_zones():
            return self.app.zone_picked() or self.app.picked_character()
        if self.app.in_equipment():
            return self.app.picked_character() or self.app.zone_picked()
        return self.app.current_character() or self.app.picked_character() or self.app.zone_picked()

    def head_button(self, text, command):
        label = tk.Label(self.drawer_head, text=text, bg=theme.HEAD, fg=theme.DIM,
                         font=theme.font(1, True), padx=10, pady=5, cursor="hand2")
        label.bind("<Button-1>", lambda e: command())
        label.bind("<Enter>", lambda e: label.configure(fg=theme.GOLD, bg=theme.HEAD_ACTIVE))
        label.bind("<Leave>", lambda e: label.configure(fg=theme.DIM, bg=theme.HEAD))
        return label

    def wm_geometry(self):
        """(width, height, x, y) as the window manager has them: placing the
        window with winfo_x/y would creep it down by the title bar."""
        return tuple(int(v.replace("+", "")) for v in re.match(
            r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", self.app.root.geometry()).groups())

    def open_drawer(self):
        """Dock the panel on the right. The window grows to make room for it
        where the screen allows, so the tabs keep their width; past that the
        tabs give up the room."""
        if self.nav["open"]:
            return
        self.nav["open"] = True
        self.nav["grown"] = 0
        if self.app.root.state() == "normal":
            width, height, x, y = self.wm_geometry()
            room = self.app.root.winfo_screenwidth() - (x + width) - 8
            if room < self.DRAWER_WIDTH and x > 0:          # slide left to make room
                shift = min(x, self.DRAWER_WIDTH - max(room, 0))
                x, room = x - shift, room + shift
            grow = max(0, min(self.DRAWER_WIDTH, room))
            if grow:
                self.nav["grown"] = grow
                self.nav["moved_from"] = self.wm_geometry()[2]
                self.app.root.geometry("%dx%d+%d+%d" % (width + grow, height, x, y))
        self.app.main_split.add(self.drawer, weight=0)
        self.app.root.update_idletasks()
        self.app.main_split.sashpos(0, max(420, self.app.main_split.winfo_width() - self.DRAWER_WIDTH))

    def bind_atlas_link(self, line, action):
        self.atlas_links[line] = action

    def editing_form(self):
        return any(getattr(w, "form", None) is not None for w in self.atlas_widgets)

    def clear_atlas(self):
        self.atlas_links.clear()
        while self.atlas_widgets:
            self.atlas_widgets.pop().destroy()

    def atlas_link(self, event):
        line = int(self.drawer_text.index("@%d,%d" % (event.x, event.y)).split(".")[0])
        action = self.atlas_links.get(line)
        if action:
            action()

    def close_drawer(self, _event=None):
        self.app.hide_tip()
        self.visits.end()
        self.clear_atlas()
        if self.nav["open"]:
            self.app.main_split.forget(self.drawer)
            self.nav["open"] = False
            if self.nav.get("grown") and self.app.root.state() == "normal":
                width, height, _x, y = self.wm_geometry()
                self.app.root.geometry("%dx%d+%d+%d" % (width - self.nav["grown"], height,
                                               self.nav["moved_from"], y))
            self.nav["grown"] = 0
        self.nav["stack"].clear()

    def return_to_alerts(self, source, who, history, top):
        """Return from a details panel or a tab, including the original summary."""
        self.clear_alert_return()
        self.notebook.select(source)
        if who in self.app.visible():
            self.app.choose_character(who)
            self.app.select_character_row(who)
            if history:
                self.nav["stack"][:] = history[:-1]
                self.app.open_character(who)
                self.drawer_text.yview_moveto(top)
                return
        self.close_drawer()
        self.app.alert_scroll("moveto", top)

    def clear_alert_return(self):
        self.nav.pop("alert_tab", None)
        self.alert_back.pack_forget()

    def follow_alert(self, who, link, summary=False):
        if link[0] == "equip":
            who = self.app.reveal_owner(who)
        if who not in self.app.visible():
            return
        self.app.choose_character(who)
        self.app.select_character_row(who)
        source = self.notebook.select()
        history = self.nav["stack"][:] if summary else []
        top = (self.drawer_text.yview if summary else self.app.alert_scroll)()[0]
        restore = partial(self.return_to_alerts, source, who, history, top)
        if history:
            # Preserve the summary's scroll position as well as its earlier trail.
            self.nav["stack"][-1] = (("char", who), who, restore)
        else:
            self.nav["stack"][:] = [(("alerts", who), "Alerts", restore)]
        self.open_link(link)
        fallback = not self.nav["open"] and self.app.in_professions()
        if link[0] in ("bags", "mail", "equip") or fallback:
            # Tab targets need a way back even after the drawer has closed.
            self.close_drawer()
            self.tab_return(who if summary else "Alerts", restore)

    def back_from_tab(self):
        if self.nav.get("alert_tab"):
            self.nav["alert_tab"][1]()

    def drawer_back(self):
        stack = self.nav["stack"]
        if len(stack) < 2:
            if self.nav.get("alert_tab"):
                if self.nav["open"]:
                    self.close_drawer()
                else:
                    self.back_from_tab()
            return
        stack.pop()
        _key, _title, reopen = stack.pop()
        reopen()

    def detail_window(self, key, title, reopen, *, refresh=False):
        """Show the details panel for `key`, ready to fill: returns its Text,
        or None when it is already showing that."""
        stack = self.nav["stack"]
        if self.nav["open"] and stack and stack[-1][0] == key:
            return self.drawer_text if refresh else None
        self.clear_atlas()
        entry = key, title, reopen
        epoch = self.app.snapshot.epoch
        self.nav["visit"] = self.visits.begin(
            lambda: self.nav["open"] and stack and stack[-1] is entry and epoch == self.app.snapshot.epoch)
        stack.append(entry)
        del stack[:-40]
        if len(stack) > 1:
            previous = stack[-2][1]
            if len(previous) > 30:
                previous = previous[:29] + "\u2026"
            self.back_button.configure(text="\u2039  " + previous)
            self.back_button.pack(side="left", before=self.drawer_title)
        else:
            self.back_button.pack_forget()
        self.open_drawer()
        self.app.hide_tip()
        self.drawer_text.yview_moveto(0)
        return self.drawer_text

    def open_link(self, link):
        kind, value = link[0], link[1]
        if kind == "item":
            self.open_item(value)
        elif kind == "quest":
            self.open_quest(value)
        elif kind == "compare":
            self.app.compare_selected(picked=[value])
        elif kind == "char":
            self.app.open_character(value)
        elif kind == "bags":
            self.app.open_baganator(value)
        elif kind == "mail":
            self.close_drawer()
            self.app.open_baganator(value, to_mail=True)
        elif kind == "equip":
            self.app.commands.run("tab:Equipment", *link[1:])
        elif kind == "zones":
            self.app.go_zones(value)
        elif kind == "call":
            value()
        elif kind == "url":
            import webbrowser
            webbrowser.open(value)

    def big_icon(self, item_id):
        """The item's icon at full size (56px) for the details panel."""
        if not (wowhead and ImageTk):
            return None
        if self.big_photos.get(item_id) is None:
            path = wowhead.icon_file(item_id, self.app.art["cache"])
            if path:
                try:
                    self.big_photos[item_id] = ImageTk.PhotoImage(
                        Image.open(path).resize((56, 56), Image.LANCZOS))
                except Exception:
                    errlog.note()
                    pass
        return self.big_photos.get(item_id)

    def add_item_picture(self, text, item_id, key):
        """Put the item's icon, framed in its quality colour, before the
        name at the top of the panel. If it isn't downloaded yet, fetch it
        and redraw the panel when it arrives (if it still shows this)."""
        photo = self.big_icon(item_id)
        if photo is None:
            if wowhead and ImageTk and self.app.auto_var.get() and not self.app.fetch_busy():
                self.app.run_fetch([item_id], True, True)
                waited = {"n": 0}

                def check():
                    waited["n"] += 1
                    stack = self.nav["stack"]
                    if not (self.nav["open"] and stack and stack[-1][0] == key):
                        return
                    if self.big_icon(item_id) is not None:
                        _k, _t, reopen = stack.pop()
                        reopen()
                    elif waited["n"] < 20:
                        self.app.callbacks.after(500, check)
                self.app.callbacks.after(500, check)
            return
        frame = tk.Label(text, image=photo, bd=0, bg=theme.ICON_BG,
                         highlightthickness=2,
                         highlightbackground=self.item_colour(item_id))
        frame.image = photo
        text.configure(state="normal")
        text.window_create("1.0", window=frame, align="center", padx=0, pady=2)
        text.insert("1.0 + 1 chars", "  ")
        text.configure(state="disabled")

    def set_summary(self, who, item):
        found = [s for s in gearsets.catalogue() if any(p[0] == item for p in s[6])]
        if not found or who not in self.app.by_name:
            return []
        stock = gearsets.holdings(who, self.app.equipment, self.app.items)
        parts = [("\nGear sets · " + who + "\n", "sub")]
        for row in found:
            parts.append((gearsets.label(row), "link", ("call", partial(self.open_sets, who, gearsets.label(row)))))
            parts.append(("  ·  " + gearsets.progress(row, stock) + "\n", "dim"))
            for piece in row[6]:
                if stock.get(piece[0]):
                    parts.append((piece[2] + " · " + stock[piece[0]] + "\n", "gain"))
        return parts

    def set_boss(self, place, boss):
        raids = self.app.raid_list()
        matches = [e for e in self.app.dungeon_list() + raids if journal.same_place(e["name"], place)]
        if not matches:
            self.app.say("No journal entry for " + place)
            return
        entry = next((e for e in matches if any(b["name"] == boss for b in self.app.bosses_of(e))), matches[0])
        self.close_drawer()
        self.app.open_dungeon_named(entry["name"], bool(entry.get("raid")))
        self.app.reveal_boss(entry, boss)

    def set_vendor(self, who, name):
        db, zones = self.app.questie_db()
        if not db or questiedb.bundled(db):          # the bundled data doesn't list vendors
            self.app.say("Install Questie to locate " + name)
            return
        cache = self.app.planner.setdefault("nearby", {})
        if "set_npcs" not in cache:
            names = defaultdict(list)
            for key in db.npc_meta:
                if key.startswith("Npc-") and key.endswith("-S") and key[4:-2].isdigit():
                    npc = int(key[4:-2])
                    names[db.npc(npc).get(1)].append(npc)
            cache["set_npcs"] = names
        access = self.app.access_for(who)
        places = access.vendors(db, zones, cache["set_npcs"].get(name, ()))
        if not places:
            self.app.say("No reachable location recorded for " + name)
            return
        place = access.visit(places[0])
        stop = place["x"] * 100, place["y"] * 100, place["journey"], name, "Gear sets"
        self.app.open_outdoor(zone=place["zone"], who=who, stop=stop)

    def open_sets(self, who, selected=None, all_classes=False, replace=False):
        if who not in self.app.by_name:
            self.close_drawer()
            return
        cls = self.app.by_name[who]["class"]
        choices = gearsets.choices(None if all_classes else cls)
        if selected and not replace and not any(gearsets.label(s) == selected for s in choices):
            choices, all_classes = gearsets.choices(None), True
        stock = gearsets.holdings(who, self.app.equipment, self.app.items)
        choices.sort(key=lambda s: not any(stock.get(p[0]) for p in s[6]))
        row = next((s for s in choices if gearsets.label(s) == selected), choices[0] if choices else None)
        selected = gearsets.label(row) if row else ""
        key = ("sets", who, selected, all_classes)
        if replace and self.nav["stack"] and self.nav["stack"][-1][0][0] == "sets":
            self.nav["stack"].pop()
        text = self.detail_window(key, "Gear sets · " + who, partial(self.open_sets, *key[1:]))
        if text is None:
            return
        if not row:
            self.rich_text(text, [("Gear set catalogue unavailable.\n", "dim")])
            return
        parts = [(f"Gear sets  ·  {who}\n", "head"), ("\n", ""),
                 (selected + "\n", "sub"), (gearsets.progress(row, stock) + "  ·  ", "gain"),
                 (row[5] or "All classes", "dim"), ("\n", "")]
        db, _ = self.app.questie_db()
        for item, slot, name, quality, *codes in row[6]:
            slot = slot.removeprefix("INVTYPE_").replace("WEAPONMAINHAND", "Main hand").replace(
                "WEAPONOFFHAND", "Off hand").title()
            parts.extend([("\n" + slot + "  ·  ", "dim"), (name, "", ("item", item)),
                          ("  ·  " + stock.get(item, "missing") + "\n", "gain" if stock.get(item) else "warn")])
            count = 0
            for code in codes:
                source = gearsets.source(code, self.app.faction_of(who))
                if not source:
                    continue
                count += 1
                label, target = source
                if not target:
                    parts.append((label + "\n", "dim"))
                    continue
                if target[0] == "boss":
                    target = ("call", partial(self.set_boss, *target[1:]))
                elif target[0] == "npc":
                    target = ("call", partial(self.set_vendor, who, target[1]))
                elif target[0] == "quest" and db:
                    title = db._small(f"Quest-{target[1]}-S").get(1)
                    if title:
                        label += " · " + title
                parts.append((label, "link", target))
                parts.append(("\n", ""))
            if not count:
                parts.append(("No source recorded for this faction.\n", "dim"))
        parts.append(("\n" + voidquest.CREDIT + "  ·  ForeverGearSets\n", "dim"))
        self.rich_text(text, parts)
        controls = ttk.Frame(text)
        pick = ttk.Combobox(controls, width=28, values=list(map(gearsets.label, choices)), state="readonly")
        pick.set(selected)
        pick.pack(anchor="w")
        pick.bind("<<ComboboxSelected>>", lambda _: self.open_sets(who, pick.get(), all_classes, True))
        ttk.Button(controls, text="Only " + cls if all_classes else "All classes",
                   command=partial(self.open_sets, who, selected, not all_classes, True)).pack(anchor="w", pady=3)
        text.configure(state="normal")
        text.window_create("2.0", window=controls)
        text.configure(state="disabled")

    def open_item(self, item_id):
        """A window with an item's full details; Wowhead link at the foot."""
        text = self.detail_window(("item", item_id), self.item_name(item_id),
                             lambda: self.open_item(item_id))
        if text is None:
            return
        text.tag_configure("q", foreground=self.item_colour(item_id),
                           font=theme.font(3, True))
        lines = self.item_lines(item_id)
        parts = [(lines[0] + "\n", "q")]
        parts += [(line + "\n", "") for line in lines[1:]]
        parts += self.set_summary(self.detail_who(), item_id)
        parts += self.item_research(item_id)
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", altgui.WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        self.rich_text(text, parts)
        self.add_item_picture(text, item_id, ("item", item_id))

    def item_research(self, item_id):
        """Parts for the item panel: who holds it, how it's found, and goals."""
        parts = []
        held = defaultdict(lambda: defaultdict(int))
        for r in self.app.items:
            if r.get("id") == item_id:
                held[r["character"]][r["where"]] += r["count"]
        if held:
            parts.append(("\nHeld by\n", "sub"))
            for who in sorted(held):
                parts.append((who, "", ("char", who)))
                parts.append((": %s\n" % ", ".join(
                    "%d in %s" % (n, where) for where, n in held[who].items()), ""))
        try:
            _kind, where_lines = self.app.item_where(item_id)
        except Exception:
            errlog.note()
            where_lines = []
        if where_lines:
            parts.append((f"\nHow to get it ({questiedb.source(self.app.questie_db()[0])})\n", "sub"))
            parts += [(line + "\n", "") for line in where_lines[:6]]
        goals = [g for g in self.goal_list() if g["item"] == item_id]
        parts.append(("\nGoal\n", "sub"))
        for g in goals:
            parts.append(("A goal for %s since %s  " % (g["who"], g.get("added", "?")), "gain"))
            parts.append(("unpin", "", ("call", lambda g=g: self.set_goal(g["who"], item_id, False))))
            parts.append(("\n", ""))
        who = self.detail_who()
        if who and not any(g["who"] == who for g in goals):
            parts.append(("Pin as a goal for %s" % who, "", (
                "call", lambda: self.set_goal(who, item_id, True))))
            parts.append(("  (goals are listed under Search, Ctrl+K)\n", "dim"))
        return parts

    def goal_list(self):
        """Saved goals whose character is one of those read, with "who" set
        to the name shown now (goals are saved by character GUID)."""
        out = []
        for g in self.app.settings.get("goals", []):
            if not isinstance(g, dict) or not g.get("item"):
                continue
            who = self.app.owner_of(g.get("char") or g.get("who"))
            if who:
                out.append(dict(g, who=who))
        return out

    def goal_has(self, who, item_id):
        """'worn', 'held' or None: whether the character has the goal item."""
        worn = (self.app.equipment.get(who) or {}).get("slots", {})
        if any(i.get("item_id") == item_id for i in worn.values()):
            return "worn"
        if any(r.get("id") == item_id and r["character"] == who for r in self.app.items):
            return "held"
        return None

    def set_goal(self, who, item_id, on):
        key = self.app.char_key(who)
        goals = [g for g in self.app.settings.get("goals", []) if not (
            g.get("item") == item_id and
            (g.get("char") == key or self.app.owner_of(g.get("char") or g.get("who")) == who))]
        if on:
            goals.append({"char": key, "who": who, "item": item_id,
                          "added": dt.date.today().strftime("%d %b %Y")})
        self.app.settings["goals"] = goals
        self.app.persist_settings()
        if self.nav["stack"] and self.nav["stack"][-1][0] == ("item", item_id):
            self.nav["stack"].pop()
        self.open_item(item_id)

    def open_worn(self, who, slot_id):
        """A worn item in the details panel: its tooltip, the random bonus
        it rolled and its enchant, then the best upgrades found for that slot."""
        item = (self.app.equipment.get(who) or {}).get("slots", {}).get(slot_id)
        if not item:
            return
        item_id = item["item_id"]
        key = ("worn", who, slot_id)
        text = self.detail_window(key, item["name"], lambda: self.open_worn(who, slot_id))
        if text is None:
            return
        db = self.item_db()                    # None until Find upgrades has downloaded it
        colour = QUALITY.get(item["quality"], "#ffffff")
        text.tag_configure("q", foreground=colour, font=theme.font(3, True))
        text.tag_configure("ench", foreground=theme.GOOD)
        parts = [(item["name"] + "\n", "q")]
        cached = (self.app.art["cache"] or {}).get(str(item_id)) or {}
        lines = cached.get("lines") or []
        if len(lines) > 1:
            parts += [(line + "\n", "") for line in self.tidy_tooltip(lines[1:])
                      if "<Random enchantment>" not in line]
        else:
            parts += [(line + "\n", "") for line in self.item_lines(item_id, who)[1:]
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
                        extra.append("+%g %s" % (round(gained, 1), self.app.STAT_NAMES.get(stat, stat)))
                if extra:
                    parts.append(("Random bonus (%s): %s\n"
                                  % (with_bonus["suffix"], ", ".join(extra)), "ench"))
        if item["enchant"]:
            parts.append(("Enchanted: %s\n" % (item["enchant_name"]
                                               or "enchant %d" % item["enchant"]), "ench"))
        parts.append(("\nWorn by %s in the %s slot.\n" % (who, SLOT_NAMES[slot_id]), "dim"))

        parts += self.set_summary(who, item_id)

        # The best upgrades already found for this slot, if Find upgrades ran.
        row = self.app.by_name.get(who) or {}
        found_key = (who, self.app.role_for(who, row["class"]), self.app.levels_ahead()) if row else None
        results = self.app.planner["results"].get(found_key)
        if results is None:
            results = next((v for k, v in self.app.planner["results"].items() if k[0] == who), None)
        if results is not None:
            better = [r for r in results[0] if r.get("slot_id") == slot_id][:5]
            parts.append(("\nBetter for this slot\n", "sub"))
            if not better:
                parts.append(("Nothing better found with the current choices.\n", "dim"))
            for r in better:
                parts.append((self.item_name(r["item"]), "", ("item", r["item"])))
                parts.append(("  +%.1f\n" % r["gain"], "gain"))
                if r.get("sources"):
                    parts.append(("    " + self.app.source_text(r["sources"][0]) + "\n", "dim"))
        else:
            parts.append(("\nFind upgrades lists better choices for this slot.\n", "dim"))
        parts += [("\n", ""), ("Open on Wowhead", "", ("url", altgui.WOWHEAD_ITEM_PAGE % item_id)),
                  ("  (its View in 3D button shows what it looks like)", "dim")]
        self.rich_text(text, parts)
        self.add_item_picture(text, item_id, key)

    def retry_personal(self, book):
        try:
            return book.retry()
        except ValueError as error:
            self.app.say(str(error))
            return False
