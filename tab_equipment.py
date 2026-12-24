"""The Equipment tab: what a character wears, and the upgrades for it."""
import re
import panelpages
from alerts import STALE_SECONDS
import background
import charread
from dollfit import DollFit
import errlog
import network
import os
import theme
from forever_ui.jobs import Slot
import time
import tkinter as tk
import widgets
from forever_altstatus.equipment import behind
from forever_altstatus.facts import BOTTOM_SLOTS, LEFT_SLOTS, RIGHT_SLOTS, SLOT_NAMES
from theme import DOLL_BG, DOLL_DIM, QUALITY
from questiedb import game_dir
from tkinter import ttk
import ownfiles
import weblinks

import gearplan
import armory
import wowhead
try:
    from PIL import ImageTk
except ImportError:
    ImageTk = None

try:
    from PIL import Image
except ImportError:
    Image = None
from gearcompare import GearComparison
from gearresults import GearResults


class EquipmentTab(GearComparison, GearResults):
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.person = None
        self.tried = set()          # what was looked for without a press

    def build(self):
        self.target = None
        self._build_character()
        self._build_filters()
        self._build_portrait()
        self._build_results()
        self._build_comparison()
        self._build_weights()
        self._build_selection()
        self._build_publish()

    def _build_character(self):
        # ---- Equipment --------------------------------------------------------
        self.equip_frame = ttk.Frame(self.notebook)
        self.app.help.add(self.equip_frame, "Gear",
                 "The character's worn gear, in quality colours; hover an item for its "
                 "tooltip, click it for its details and better choices for that slot. "
                 "The picture in the middle is the character as Blizzard's armory last "
                 "drew them (it needs the internet, and updates after they log out); "
                 "click it for their armory page. Find upgrades checks loot and quest rewards up to the levels "
                 "ahead you choose, for the role picked for this character.")
        self.notebook.add(self.equip_frame, text="Equipment")

        # The paper doll gets a dark backdrop, like the armory: Blizzard's quality
        # colours are chosen for a dark background, and common (white) items are
        # invisible on the default grey.
        # The doll and the upgrade lists share a split: drag the divider to give
        # the upgrade tables more room.
        self.equip_split = ttk.PanedWindow(self.equip_frame, orient="horizontal")
        self.equip_split.pack(side="left", fill="both", expand=True)
        self.doll = tk.Frame(self.equip_split, bg=DOLL_BG)
        self.equip_split.add(self.doll, weight=0)

        # ---- Upgrades: quest rewards and dungeon drops worth having -----------
        self.upgrade_box = ttk.Frame(self.equip_split, padding=(10, 0, 0, 0))
        self.equip_split.add(self.upgrade_box, weight=1)

        self.app.layout.remember_split("equipment", self.equip_split, self.place_divider)
        self.squeezed = None                    # where the divider was before the details panel took its room
        widgets.on_width(self.equip_split, lambda _w: self.app.callbacks.after_idle(self.share_room))
        # Once the saved divider is back in its place.
        self.equip_split.bind("<Map>", lambda _e: self.app.callbacks.after(150, self.make_room), add="+")

    def _build_filters(self):
        upgrade_bar = ttk.Frame(self.upgrade_box, name="upgrade_bar")
        upgrade_bar.pack(side="top", fill="x", pady=(4, 2))
        ttk.Label(upgrade_bar, text="Upgrades for role:").pack(side="left")
        self.role_var = tk.StringVar()
        self.role_pick = ttk.Combobox(upgrade_bar, textvariable=self.role_var, state="readonly", width=12)
        self.role_pick.pack(side="left", padx=(6, 4))
        ttk.Label(upgrade_bar, text="and").pack(side="left")
        self.NO_ROLE = "(none)"
        self.role2_var = tk.StringVar(value=self.NO_ROLE)
        self.role2_pick = ttk.Combobox(upgrade_bar, textvariable=self.role2_var, state="readonly", width=12)
        self.role2_pick.pack(side="left", padx=(4, 8))
        ttk.Button(upgrade_bar, text="Preferences", command=lambda: self.open_preferences(
            self.picked_character())).pack(side="left", padx=(0, 6))
        self.upgrade_button = ttk.Button(upgrade_bar, text="Find upgrades", style="Accent.TButton")
        self.upgrade_button.pack(side="left")
        self.compare_button = ttk.Button(upgrade_bar, text="Compare")
        self.compare_button.pack(side="left", padx=(6, 0))
        ttk.Button(upgrade_bar, text="Gear sets", command=lambda: self.app.panel.open_sets(self.picked_character())).pack(
            side="left", padx=(6, 0))
        self.weights_button = ttk.Button(upgrade_bar, text="Weights...")
        self.weights_button.pack(side="left", padx=(6, 0))
        # A second row, so the Equipment tab fits a narrower window.
        upgrade_bar2 = ttk.Frame(self.upgrade_box, name="upgrade_bar2")
        upgrade_bar2.pack(side="top", fill="x", pady=(2, 2))
        ttk.Label(upgrade_bar2, text="Slot:").pack(side="left")
        UPGRADE_SLOTS = ["All slots", "Head", "Neck", "Shoulder", "Back", "Chest", "Wrist",
                         "Hands", "Waist", "Legs", "Feet", "Finger", "Trinket", "Main Hand",
                         "Off Hand", "Ranged"]
        self.slot_var = tk.StringVar(value="All slots")
        self.slot_pick = ttk.Combobox(upgrade_bar2, textvariable=self.slot_var, state="readonly",
                                 width=11, values=UPGRADE_SLOTS)
        self.slot_pick.pack(side="left", padx=(6, 0))
        ttk.Label(upgrade_bar2, text="Levels ahead:").pack(side="left", padx=(14, 0))
        self.ahead_var = tk.IntVar(value=5)
        self.ahead_pick = ttk.Spinbox(upgrade_bar2, from_=0, to=15, width=4, textvariable=self.ahead_var)
        self.ahead_pick.pack(side="left", padx=(6, 0))
        ttk.Label(upgrade_bar2, text="Source:").pack(side="left", padx=(8, 0))
        self.SOURCE_KINDS = {"All sources": None, "Already yours": "held",
                        "Auction house": "auction",
                        "Quests (outdoors)": "quest",
                        "Dungeon quests": "dquest", "Dungeons": "dungeon",
                        "Raids": "raid", "Crafted by my alts": "crafted",
                        "Crafted (recipes to learn)": "learn"}
        self.source_var = tk.StringVar(value="All sources")
        self.source_pick = ttk.Combobox(upgrade_bar2, textvariable=self.source_var, state="readonly",
                                   width=17, values=list(self.SOURCE_KINDS))
        self.source_pick.pack(side="left", padx=(6, 0))
        self.by_zone_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(upgrade_bar2, text="By zone", variable=self.by_zone_var,
                        command=lambda: self.picked_character() and self.show_upgrades(self.picked_character())
                        ).pack(side="left", padx=(14, 0))
        self.wrap_roles = widgets.wrap_controls(upgrade_bar, 2, 2, 1, 1, 1, 1, 1)
        self.wrap_sources = widgets.wrap_controls(upgrade_bar2, 2, 2, 2, 1)
        self.upgrade_note = ttk.Label(self.upgrade_box, anchor="w", padding=(2, 4), wraplength=480,
                                 justify="left")
        self.upgrade_note.pack(side="top", fill="x")
        self.upgrade_note.bind("<Configure>", lambda e: self.upgrade_note.configure(wraplength=max(200, e.width - 12)))
        self.upgrade_split = ttk.PanedWindow(self.upgrade_box, orient="vertical")
        self.upgrade_split.pack(side="top", fill="both", expand=True)
        self.app.layout.remember_split("upgrades", self.upgrade_split)

    def _build_portrait(self):
        self.heading = tk.Label(self.doll, anchor="w", bg=DOLL_BG, fg=theme.TEXT,
                           font=theme.font(5, True), padx=12, pady=(0))
        self.heading.pack(fill="x", pady=(10, 0))
        self.subheading = tk.Label(self.doll, anchor="w", justify="left", bg=DOLL_BG, fg=DOLL_DIM, padx=12,
                              font=theme.font(-1))
        self.subheading.pack(fill="x", pady=(2, 2))
        self.weakest = tk.Frame(self.doll, bg=DOLL_BG)
        self.weakest.pack(fill="x", padx=12, pady=(0, 8))
        self.grid = tk.Frame(self.doll, bg=DOLL_BG)
        self.grid.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self.fitted = DollFit(self.grid, self.app.layout.px)

        # ---- icons and tooltips, if the cache has been filled -----------------
        self.art = {"cache": wowhead.load_cache()}
        self.upgrades = Slot()
        self.app.callbacks.on_close(self.upgrades.clear)
        self.photos = {}                      # item_id -> PhotoImage, kept from the GC

        # ---- the character's picture, from Blizzard's armory ------------------
        self.portraits = {"photo": {}, "busy": set(), "tried": set(), "failed": {}}
        self.portrait_var = tk.BooleanVar(value=bool(self.app.settings.get("portraits", True)))
        self.region = armory.region_from_config(game_dir(self.app.sv_dir))

        self.PORTRAIT_FILL = 0.82
        self.ARMORY_MIN_LEVEL = 10                # Blizzard's armory skips lower levels

        self.doll_shown = {"name": None, "fetched": set()}


    def _build_results(self):
        # Two tables under the role picker: each upgrade, and where to go for them.
        self._upgrade_table = self.app.layout.Table("Upgrades", ("Slot", "Upgrade", "Req", "Gain", "2nd role", "Source",
                                         "Replaces"),
                            (62, 120, 34, 46, 56, 130, 90), {"Req", "Gain", "2nd role"},
                            parent=self.upgrade_split,
                            stretch=("Upgrade", "Source", "Replaces"))
        widgets.on_width(self._upgrade_table.tree, lambda _w: self.layout_upgrade_columns(
            self.slot_var.get() != "All slots"))
        self._upgrade_table.minimums(Req="60", Gain="+123.4")
        self.places_tab = self.app.layout.Table("Where to go", ("Where to go", "Type", "Levels", "Upgrades",
                                           "Total gain"),
                           (160, 60, 75, 62, 70), {"Upgrades", "Total gain"},
                           parent=self.upgrade_split)
        self.places_tab.full_names(self.app.tooltip)
        widgets.on_width(self.places_tab.tree, self.fit_places)
        self.upgrade_split.add(self._upgrade_table.frame, weight=3)
        self.upgrade_split.add(self.places_tab.frame, weight=2)
        # Pick a place and this says why it's worth going: each upgrade there,
        # what drops it or which quest gives it, and the quest XP on offer.
        place_box = ttk.Frame(self.upgrade_split)
        self.place_text = tk.Text(place_box, height=7, wrap="word", relief="flat",
                             padx=6, pady=4, font=theme.font(-1), cursor="arrow",
                             tabs=("12p", "70p"))
        place_bar = ttk.Scrollbar(place_box, orient="vertical", command=self.place_text.yview)
        self.place_text.configure(yscrollcommand=place_bar.set)
        self.place_text.pack(side="left", fill="both", expand=True)
        place_bar.pack(side="right", fill="y")
        # (no longer shown: a place's details open in the details panel instead)
        self.place_rows = {}                      # Where to go row -> place
        self._upgrade_table.footer.pack_forget()
        self.app.help.add(self.equip_frame, "Upgrades",
                 "Gain is in points from the role's stat weights, compared with what is worn now "
                 "(the weaker ring or trinket). Click a row for its details in the panel on the "
                 "right (hover for a quick look), double-click for its Wowhead page, Ctrl-click several and press Compare to compare them "
                 "with what is worn. Click a heading to sort. Right-click a row for more. Pick a "
                 "second role beside the first (Elemental and Restoration, say) and Find "
                 "upgrades scores both: 2nd role shows each item's gain for it, and items only "
                 "the second role wants are listed with Gain -. Where to go follows the first "
                 "role.")
        self.app.help.add(self.equip_frame, "Where to go",
                 "Places ranked by the total gain of the upgrades there. Click one to see "
                 "every upgrade and quest there in the details panel on the right. "
                 "Click the name there, or double-click the row, to open the dungeon, zone or quest. "
                 "Back returns you here.")
        self.places_tab.footer.pack_forget()
        self.DATA_NOTE = ("Stats: foreverbuilds item database (Wowhead if missing). Loot and quests: "
                     "your AtlasLoot addon and the quest data. Stat weights and class proficiencies "
                     "are vanilla rules of thumb (see gearplan.py), not data.")

        self.planner = {"obj": None, "results": {}, "sale": {}}      # results[(who, role)] = (rows, places)

    def _build_comparison(self):
        # ---- item details for an upgrade row: hover for a tooltip, double-click
        # (or Enter) for the item's Wowhead page ---------------------------------
        self.upgrade_details = {}                 # tree row -> (row, name, sources, replaces, pct)
        self.hover = {"row": None}
        self.STAT_NAMES = {"str": "Strength", "agi": "Agility", "sta": "Stamina",
                      "int": "Intellect", "spi": "Spirit", "armor": "Armor",
                      "ap": "Attack Power", "rap": "Ranged Attack Power",
                      "feral": "Feral Attack Power", "sp": "Spell Power",
                      "heal": "Healing", "school": "School Spell Power",
                      "sd_arcane": "Arcane Damage", "sd_fire": "Fire Damage",
                      "sd_frost": "Frost Damage", "sd_holy": "Holy Damage",
                      "sd_nature": "Nature Damage", "sd_shadow": "Shadow Damage",
                      "hit": "Hit %", "crit": "Crit %", "shit": "Spell Hit %",
                      "scrit": "Spell Crit %", "mp5": "Mana per 5 sec",
                      "def": "Defense", "dodge": "Dodge %", "parry": "Parry %",
                      "block": "Block %", "blockval": "Block Value"}
        self.STAT_ORDER = ["armor", "str", "agi", "sta", "int", "spi", "ap", "rap", "feral",
                      "sp", "heal", "sd_fire", "sd_frost", "sd_arcane", "sd_shadow", "sd_nature",
                      "sd_holy", "hit", "crit", "shit", "scrit", "mp5",
                      "def", "dodge", "parry", "block", "blockval"]

        self._upgrade_table.tree.configure(selectmode="extended")   # Ctrl/Shift-click several
        self.compare_windows = []

        self._upgrade_table.tree.bind("<Motion>", self.upgrade_hover)
        self._upgrade_table.tree.bind("<Leave>", self.upgrade_leave)

    def _build_weights(self):
        self._upgrade_table.tree.bind("<Double-1>", self.upgrade_open)
        self._upgrade_table.tree.bind("<Return>", self.upgrade_open)
        self.compare_button.configure(command=self.compare_selected)

        # ---- stat weights: change how upgrades are scored, per class and role ---
        self.WEIGHT_EXTRA = {"dps_main": "Main-hand DPS", "dps_off": "Off-hand DPS",
                        "dps_two": "Two-hand DPS", "dps_ranged": "Ranged DPS",
                        "school": "School Spell Power"}
        self.custom_weights = {"saved": gearplan.load_custom_weights(ownfiles.HERE)}

        self.weights_button.configure(command=self.open_weights)

        self.upgrade_view = {"two": False}

        # The release, so the single click's panel doesn't open again over the place.
        self.places_tab.tree.bind("<Double-ButtonRelease-1>", lambda _: self.go_to_place(self.places_tab.tree.focus()))

    def _build_selection(self):
        self.places_tab.tree.bind("<Return>", self.open_place)

        self.role_pick.bind("<<ComboboxSelected>>", self.on_role)
        self.role2_pick.bind("<<ComboboxSelected>>", self.on_role2)
        self.slot_pick.bind("<<ComboboxSelected>>", self.on_slot_or_levels)
        self.source_pick.bind("<<ComboboxSelected>>",
                         lambda _e=None: self.picked_character() and self.show_upgrades(self.picked_character()))
        self.ahead_pick.configure(command=self.on_slot_or_levels)
        self.ahead_pick.bind("<Return>", self.on_slot_or_levels)
        self.upgrade_button.configure(command=self.press_find)

        self.app.snapshot.on_reset(self.reset_planner)
        self.app.snapshot.register_cache(self.planner["results"])
        self.app.snapshot.register_cache(self.planner["sale"])
        self.app.snapshot.register_cache(self.tried)

    def _build_publish(self):
        self.app.tab(self.notebook, self.equip_frame, "equipment", self.fill_equipment, select=self.open_equipment)
        self.app.commands.add("gear-sets", "Gear sets", lambda: self.app.panel.open_sets(self.app.panel.detail_who()),
                              aliases=("sets",), enabled=lambda: bool(self.app.panel.detail_who()))
        self.app.commands.add("gear-preferences", "Preferences", lambda: self.open_preferences(self.app.panel.detail_who()),
                              aliases=("gear preferences",), enabled=lambda: bool(self.app.panel.detail_who()))

    def clear_icons(self):
        self.photos.clear()

    def in_equipment(self):
        return self.notebook.select() == str(self.equip_frame)

    def refresh_icons(self, arrivals):
        doll_stale = False
        for item in arrivals:
            if item in self.photos and self.photos[item] is None:
                self.photos.pop(item)
                doll_stale = True
        for win in list(self.compare_windows):
            if win.winfo_exists():
                win.draw()
            else:
                self.compare_windows.remove(win)
        # The paper doll too, if it is showing an item that just arrived.
        if doll_stale and self.doll_shown["name"]:
            self.draw_doll(self.doll_shown["name"])

    def bind_navigation(self, nav):
        self.app.panel.style_text(self.place_text)
        nav.visit(self.equip_frame, self.visit)
        self.wowhead_link = nav.wowhead_link
        on_click = nav.on_click
        on_click(self._upgrade_table, self.open_upgrade)
        on_click(self.places_tab, self.open_place_row)
        self._upgrade_table.context_menu(self.upgrade_menu)
        self.places_tab.context_menu(self.place_menu)

    def visit(self, who):
        if who and who != self.app.who.focus["equip"]:
            self.show_character(who)
        else:
            self.check_by_itself()

    def open_equipment(self, owner=None, item_id=None):
        if owner is None:
            return self.notebook.select(self.equip_frame)
        who = self.app.who.reveal_owner(owner)
        if who is None:
            return
        self.target = (who, item_id) if item_id is not None else None
        self.app.who.choose_character(who)
        self.notebook.select(self.equip_frame)
        self.show_character(who)
        if self.target and self.upgrades.owner is None and self.app.internet.auto_var.get():
            self.find_upgrades(who)

    def open_upgrade(self, iid):
        if iid not in self.upgrade_details:
            return
        r, _notes, sources, _rep, _pct = self.upgrade_details[iid]
        who = self.picked_character()
        item = r["item"]
        text = self.app.panel.detail_window(("upgrade", who, iid), self.app.panel.item_name(item),
                             lambda: self.open_upgrade(iid), after=panelpages.check_again("Find upgrades"))
        if text is None:
            return
        text.tag_configure("q", foreground=self.app.panel.item_colour(item), font=theme.font(3, True))
        lines = self.upgrade_lines(iid)[:-1]          # all but the double-click hint
        parts = [(lines[0] + "\n", "q")]
        parts += self.app.links.sources(lines[1:], sources, who)
        quests = [s for s in sources if s.get("kind") == "quest" and s.get("id")]
        if quests:
            parts.append(("\nQuest details: ", "dim"))
            for n, s in enumerate(quests):
                parts.append((", " if n else "", ""))
                parts.append((s.get("name") or "quest %d" % s["id"], "", ("quest", s["id"])))
            parts.append(("\n", ""))
        parts += [("\n", ""), ("Compare with what is worn", "", ("compare", iid)),
                  ("     ", ""), ("Open on Wowhead", "", ("url", weblinks.WOWHEAD_ITEM_PAGE % item)),
                  ("\n(Wowhead's View in 3D button shows what it looks like)", "dim")]
        self.app.panel.rich_text(text, parts)
        self.app.panel.add_item_picture(text, item, ("upgrade", who, iid))

    def open_place_row(self, iid):
        p, who = self.place_rows.get(iid), self.picked_character()
        if p and who:
            self.show_place_details(p, who)

    def upgrade_menu(self, iid):
        if iid not in self.upgrade_details:
            return []
        item = self.upgrade_details[iid][0]["item"]
        return [("Item details", lambda: self.app.panel.open_item(item)),
                ("Compare with what is worn", self.compare_selected),
                *self.source_menu(iid),
                ("Open on Wowhead", self.wowhead_link(weblinks.WOWHEAD_ITEM_PAGE, item))]

    def place_divider(self, total):
        """Give larger text more space without overriding a saved sash."""
        room = max(600, min(800, theme.SIZE * 56))
        self.equip_split.sashpos(0, max(360, min(self.fitted.natural or self.doll.winfo_reqwidth(), total - room)))

    def icon_for(self, item_id):
        if ImageTk is None:
            return None
        if item_id in self.photos:
            return self.photos[item_id]
        path = wowhead.icon_file(item_id, self.art["cache"])
        photo = None
        if path:
            try:
                photo = ImageTk.PhotoImage(
                    Image.open(path).resize((30, 30), Image.LANCZOS))
            except Exception:
                errlog.note()
                photo = None
        self.photos[item_id] = photo
        return photo

    def slot_tile(self, parent, slot_id, item, anchor):
        """One equipment slot: the icon (or a bordered box) plus the slot's
        caption, the item name in its quality colour, and any enchant."""
        colour = QUALITY.get(item["quality"], theme.WHITE) if item else theme.EMPTY_SLOT
        photo = self.icon_for(item["item_id"]) if item else None
        if photo is not None:
            box = tk.Label(parent, image=photo, bg=theme.ICON_BG, bd=0,
                           highlightbackground=colour, highlightthickness=2)
            box.image = photo
        else:
            box = tk.Frame(parent, bg=theme.ICON_BG, highlightbackground=colour,
                           highlightthickness=2, width=30, height=30)
            box.pack_propagate(False)

        text = tk.Frame(parent, bg=DOLL_BG)
        # Caption first, so filled and empty slots read the same way down the
        # column and the two sides stay aligned.
        tk.Label(text, text=SLOT_NAMES[slot_id], anchor=anchor, bg=DOLL_BG,
                 fg=DOLL_DIM, font=theme.font(-1)).pack(fill="x")
        tk.Label(text, text=item["name"] if item else "empty",
                 fg=colour if item else theme.EMPTY_TEXT, bg=DOLL_BG, anchor=anchor,
                 font=theme.font(1, True) if item else theme.font(0, False, True)
                 ).pack(fill="x")
        if item:
            self.tile_notes(text, slot_id, item, anchor)

        if item:
            info = self.art["cache"].get(str(item["item_id"])) or {}
            lines = list(info.get("lines") or [])
            if not lines:
                lines = [item["name"], SLOT_NAMES[slot_id]]
            if item["enchant"]:
                lines.append("Enchanted: %s" % (item["enchant_name"]
                                                or "enchant %d" % item["enchant"]))
            if not info:
                lines.append("(no Wowhead data cached - use Data > Fetch)")
            self.app.tooltip.bind(box, lines, colour)
            self.app.tooltip.bind(text, lines, colour)
            # A click shows the worn item in the details panel.
            who = self.doll_shown["name"]
            for widget in [box, text] + text.winfo_children():
                widget.configure(cursor="hand2")
                widget.bind("<ButtonRelease-1>",
                            lambda e, w=who, s=slot_id: (self.app.tooltip.hide(), self.app.panel.open_worn(w, s)))
        return box, text

    def tile_notes(self, text, slot_id, item, anchor):
        """Below the name: its enchant, and how practised they are with a weapon."""
        notes = []
        if item["enchant"]:
            notes.append(("Enchanted: %s" % (item["enchant_name"] or "enchant %d" % item["enchant"]), theme.ENCHANTED))
        skill = self.worn_skill(self.doll_shown["name"], item) if slot_id in BOTTOM_SLOTS else None
        if skill:
            notes.append((skill[0], theme.WARN if skill[1] else DOLL_DIM))
        for words, colour in notes:
            tk.Label(text, text=words, anchor=anchor, bg=DOLL_BG, fg=colour, font=theme.font(-1)).pack(fill="x")

    def logout_time(self, name):
        row = self.app.by_name.get(name) or {}
        if row.get("online"):
            return time.time()
        return time.time() - (row.get("offline_seconds") or 0)

    def full_name(self, name):
        return (self.app.equipment.get(name) or {}).get("full")

    def portrait_photo(self, name, height, width=300):
        """The character's armory picture, trimmed to the figure and scaled
        to `height`, on the doll's background. None if there isn't one."""
        full = (self.app.equipment.get(name) or {}).get("full")
        path = armory.cached(full) if full else None
        if not path:
            return None
        key = (path, os.path.getmtime(path), height, width)
        if key in self.portraits["photo"]:
            return self.portraits["photo"][key]
        photo = None
        try:
            if Image and ImageTk:
                img = Image.open(path).convert("RGBA")
                # One scale for everyone, from the armory's canvas (the same
                # size for every character), so a gnome stands shorter than
                # a human and nobody grows or shrinks with their gear's names.
                # A human fills about 80% of the canvas's height.
                scale = height / (img.height * self.PORTRAIT_FILL)
                box = img.getchannel("A").point(lambda a: 255 if a > 24 else 0).getbbox()
                if box:
                    img = img.crop(box)
                # Only an unusually tall or wide figure is shrunk to fit.
                scale = min(scale, height / img.height, width / img.width)
                img = img.resize((max(1, int(img.width * scale)),
                                  max(1, int(img.height * scale))), Image.LANCZOS)
                back = Image.new("RGBA", img.size, DOLL_BG)
                photo = ImageTk.PhotoImage(Image.alpha_composite(back, img).convert("RGB"))
            else:
                photo = tk.PhotoImage(file=path)
                step = max(1, -(-photo.height() // height), -(-photo.width() // width))
                if step > 1:
                    photo = photo.subsample(step, step)
        except Exception:
            errlog.note()
            photo = None
        self.portraits["photo"][key] = photo
        return photo

    def fetch_portrait(self, name, force=False):
        """Download the picture on a worker thread if the character has
        logged out since the saved one (or there is none); redraw the doll
        when it arrives."""
        full = (self.app.equipment.get(name) or {}).get("full")
        if not (full and self.portrait_var.get()) or name in self.portraits["busy"]:
            return
        if not network.allowed("pictures"):
            if force:
                self.app.say(network.message("pictures"))
            return
        if not force and (name in self.portraits["tried"]
                          or not armory.stale(full, self.logout_time(name))):
            return
        self.portraits["busy"].add(name)
        self.portraits["tried"].add(name)
        epoch = self.app.snapshot.epoch

        def work():
            try:
                armory.fetch(full, self.region)
            except LookupError as problem:          # no page or picture: nothing to log
                return problem
            return None

        def done(err):
            self.portraits["busy"].discard(name)
            if epoch != self.app.snapshot.epoch:
                if self.picked_character() == name:
                    self.show_character(name)
                return
            if err is None:
                self.portraits["failed"].pop(name, None)
                if self.doll_shown["name"] == name:
                    self.draw_doll(name)
            else:
                self.portraits["failed"][name] = str(err)
                if self.doll_shown["name"] == name:
                    self.draw_doll(name)
                if force and self.picked_character() == name:
                    self.app.say("No armory picture for %s." % name, [str(err)])
        background.start(self.app.callbacks, work, done, done)

    def portrait_tile(self, parent, name, width):
        height = len(LEFT_SLOTS) * 52 - 8
        photo = self.portrait_photo(name, height, width) if self.portrait_var.get() else None
        if photo is None:
            return None
        full = self.app.equipment[name]["full"]
        label = tk.Label(parent, image=photo, bg=DOLL_BG, bd=0, cursor="hand2")
        label.image = photo
        drawn = os.path.getmtime(armory.cached(full))
        self.app.tooltip.bind(label, [name, "As the armory drew them %s ago"
                         % charread.dur(max(0, time.time() - drawn)),
                         "Click to open their armory page",
                         "Right-click to download it again"], theme.class_colour(
                             self.app.by_name[name]["class"]))
        url = armory.page_url(full, self.region)
        label.bind("<ButtonRelease-1>", lambda e: (self.app.tooltip.hide(), self.app.panel.open_link(("url", url))))

        def menu(event):
            m = tk.Menu(label, tearoff=False)
            m.add_command(label="Open armory page", command=lambda: self.app.panel.open_link(("url", url)))
            m.add_command(label="Download the picture again",
                          command=lambda: self.fetch_portrait(name, force=True))
            m.add_separator()
            m.add_command(label="Hide character pictures",
                          command=lambda: (self.portrait_var.set(False), self.toggle_portraits()))
            widgets.show_menu(m, event.x_root, event.y_root)
        label.bind("<Button-3>", menu)
        label.bind("<Button-2>", menu)
        return label

    def toggle_portraits(self):
        self.app.settings["portraits"] = bool(self.portrait_var.get())
        self.app.saving.persist_settings()
        if self.doll_shown["name"]:
            self.show_character(self.doll_shown["name"])

    def upgrade_selection(self, who):
        request = self.upgrades.owner
        if request and request.who != who:
            self.tried.discard((request.who, request.role, request.ahead))     # it never got its answer
            self.upgrades.clear()
            self.app.callbacks.cancel("zone-upgrades")
            self.upgrade_button.state(["!disabled"])
            self.app.zones_tab.release_zone_upgrade()

    def show_character(self, name):
        if self.target and self.target[0] != name:
            self.target = None
        self.person = self.app.who.focus["equip"] = name
        self.draw_doll(name)
        if self.app.by_name.get(name):
            self.show_upgrades(name)
        # Fetch this character's missing icons straight away, once per
        # character per session; they appear as they arrive.
        gear = self.app.equipment.get(name) or {"slots": {}}
        missing = [item["item_id"] for item in gear["slots"].values()
                   if item and self.icon_for(item["item_id"]) is None]
        if missing and ImageTk and self.app.internet.auto_var.get() \
                and name not in self.doll_shown["fetched"]:
            self.doll_shown["fetched"].add(name)
            self.app.downloads.run_fetch(missing, True, False)
        if self.app.internet.auto_var.get() and (self.app.by_name.get(name) or {}).get("level", 0) >= self.ARMORY_MIN_LEVEL:
            self.fetch_portrait(name)

    def show_weakest(self, level, worn):
        """The pieces furthest behind, each a link to the upgrades for its slot."""
        for child in self.weakest.winfo_children():
            child.destroy()
        cache = self.art["cache"] or {}

        def item_level(item):
            lines = (cache.get(str(item["item_id"])) or {}).get("lines") or ()
            return next((int(m[1]) for line in lines if (m := re.match(r"Item Level (\d+)", line))), None)
        found = behind.furthest(level, {s: (item_level(i), i.get("quality")) for s, i in worn.items() if i}) if worn else ()
        if found:
            tk.Label(self.weakest, text="Furthest behind:", bg=DOLL_BG, fg=DOLL_DIM, font=theme.font(-1)).pack(side="left")
        for slot, at in found:
            label = gearplan.SLOT_LABEL[slot]
            link = tk.Label(self.weakest, text="%s %s" % (label, at or "empty"), bg=DOLL_BG, fg=theme.LINK, cursor="hand2",
                            font=theme.font(-1), takefocus=True)
            link.pack(side="left", padx=(6, 0))
            for event in ("<Button-1>", "<Return>", "<space>"):
                link.bind(event, lambda _e, label=label: self.pick_slot(label))

    def pick_slot(self, label):
        self.slot_var.set(label)
        self.on_slot_or_levels()

    def draw_doll(self, name):
        self.fitted.clear()
        self.fitted.natural = 0
        for child in self.grid.winfo_children():
            child.destroy()
        self.app.tooltip.hide()
        row = self.app.by_name.get(name)
        gear = self.app.equipment.get(name) or {"slots": {}, "ail": 0, "guild": None}
        self.doll_shown["name"] = name if row else None
        if not row:
            return
        self.heading.configure(text=name, fg=theme.class_colour(row["class"]))
        bits = ["%d %s %s" % (row["level"], row["race"], row["class"])]
        if gear.get("guild"):
            bits.append("<%s>" % gear["guild"])
        if gear.get("ail"):
            bits.append("item level %.1f" % gear["ail"])
        stale = not row.get("online") and row["offline_seconds"] > STALE_SECONDS
        when = ("online now" if row.get("online") else
                "as of their logout %s ago" % charread.dur(row["offline_seconds"]))
        import gearprefs
        summary = gearprefs.summary(self.preferences(name), row["class"], row["level"])
        self.subheading.configure(text="   ".join(bits) + ("\n" + summary if summary else "") + "\n" + when,
                             fg=theme.WARN if stale else DOLL_DIM)
        self.show_weakest(row["level"], gear["slots"])

        # Only the two text columns stretch. Giving the right-hand box column
        # weight pushes the boxes out to the window edge, away from their items.
        # The picture, if there is one, stands between them as on the armory.
        self.grid.columnconfigure(0, weight=0)
        self.grid.columnconfigure(1, weight=1)
        self.grid.columnconfigure(2, weight=0)
        self.grid.columnconfigure(3, weight=1)
        self.grid.columnconfigure(4, weight=0)
        # The picture is fitted in last, to whatever room the gear leaves.
        picture = self.full_name(name) and self.portrait_var.get() and \
            armory.cached(self.full_name(name))
        # A fixed row height keeps the two columns level even though only some
        # rows carry an enchant line.
        for line in range(len(LEFT_SLOTS)):
            self.grid.rowconfigure(line, minsize=52)

        for line, slot_id in enumerate(LEFT_SLOTS):
            box, text = self.slot_tile(self.grid, slot_id, gear["slots"].get(slot_id), "w")
            box.grid(row=line, column=0, padx=(0, 8), pady=2, sticky="nw")
            text.grid(row=line, column=1, sticky="nwe", pady=2)
            self.fitted.add(box, text)
        for line, slot_id in enumerate(RIGHT_SLOTS):
            box, text = self.slot_tile(self.grid, slot_id, gear["slots"].get(slot_id), "e")
            text.grid(row=line, column=3, sticky="nwe", pady=2,
                      padx=(8 if picture else 24, 8))
            box.grid(row=line, column=4, padx=(0, 0), pady=2, sticky="ne")
            self.fitted.add(box, text)

        weapons = tk.Frame(self.grid, bg=DOLL_BG)
        weapons.grid(row=len(LEFT_SLOTS), column=0, columnspan=5, pady=(18, 4))
        for slot_id in BOTTOM_SLOTS:
            cell = tk.Frame(weapons, bg=DOLL_BG)
            cell.pack(side="left", padx=11)
            box, text = self.slot_tile(cell, slot_id, gear["slots"].get(slot_id), "center")
            box.pack()
            text.pack()
            self.fitted.add(box, text, weapon=True)

        self._draw_portrait(picture, name, row)
        self.doll.update_idletasks()
        self.fitted.natural = self.doll.winfo_reqwidth()        # with every name on one line
        self.fitted.fit(self.grid.winfo_width())

    def fit_places(self, width):
        """A narrow list drops the kind of place, so that the names and the gain can be read."""
        shown = [c for c in self.places_tab.columns if c != "Type" or width >= self.app.layout.px(520)]
        if list(self.places_tab.tree.cget("displaycolumns")) != shown:
            self.places_tab.tree.configure(displaycolumns=shown)

    def share_room(self):
        """When the tab narrows, the gear gives way before the lists do. It gets its room back afterwards."""
        total, at = self.equip_split.winfo_width(), self.equip_split.sashpos(0)
        if total < 100:
            return
        most = max(360, total - 600)
        if at > most:
            self.squeezed = self.squeezed or at
            self.equip_split.sashpos(0, most)
        elif self.squeezed and at < most:
            self.equip_split.sashpos(0, min(self.squeezed, most))
            if self.squeezed <= most:
                self.squeezed = None

    def make_room(self):
        """Move the divider so the picture has room beside the gear names, if the lists can spare it."""
        self.doll.update_idletasks()
        want = max(self.fitted.natural, self.doll.winfo_reqwidth())
        total = self.equip_split.winfo_width()
        if total >= 100 and self.equip_split.sashpos(0) < want:
            self.equip_split.sashpos(0, max(360, min(want, total - 600)))

    def fill_equipment(self):
        who = self.app.who.picked()
        self.upgrade_selection(who)
        if who:
            self.show_character(who)
        else:
            for child in self.grid.winfo_children():
                child.destroy()
            self.heading.configure(text="")
            self.subheading.configure(text="No characters selected.")
            self.show_weakest(0, {})
            self.person = self.app.who.focus["equip"] = self.target = None
            self._upgrade_table.clear()
            self.upgrade_details.clear()
            self.places_tab.clear()
            self.place_rows.clear()
            self.app.panel.rich_text(self.place_text, [])
            self.upgrade_note.configure(text="")

    def reset_planner(self):
        self.upgrade_selection(None)
        self.target = None
        self.portraits["tried"].clear()
        self.portraits["failed"].clear()
        self.portraits["photo"].clear()
        self.planner.update(obj=None, catalog=None)
        self.planner.pop("drops", None)
        self.planner.pop("nearby", None)
        self.planner.pop("rank_hints", None)

    def _draw_portrait(self, picture, name, row):
        if picture:
            # Widen the doll's side of the divider for it if the upgrade
            # lists can spare the room (they keep 600 pixels); otherwise
            # draw the picture narrower.
            self.doll.update_idletasks()
            base = self.doll.winfo_reqwidth()
            total = self.equip_split.winfo_width()
            room = 300 if total < 100 else min(300, total - 600 - base)
            # The same size on every character unless the window is too
            # narrow for it; the divider moves to make room.
            tile = self.portrait_tile(self.grid, name, max(220, room))
            if tile is not None:
                # A fixed column, so the right-hand gear doesn't move about
                # with each figure's width.
                self.grid.columnconfigure(2, minsize=max(220, room) // 2 + 8)
                tile.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=4, sticky="s")
                self.fitted.show(tile, max(tile.winfo_reqwidth(), max(220, room) // 2) + 8)
                self.make_room()
        elif self.portrait_var.get() and self.full_name(name):
            # Say why there's no picture rather than leave a silent gap.
            if row["level"] < self.ARMORY_MIN_LEVEL:
                why = "No armory picture yet:\nthe armory shows\ncharacters from\nlevel %d" \
                    % self.ARMORY_MIN_LEVEL
            elif name in self.portraits["busy"]:
                why = "Fetching the\narmory picture..."
            elif name in self.portraits["failed"]:
                why = "No armory picture.\nRight-click to\ntry again"
            else:
                why = None
            if why:
                note = tk.Label(self.grid, text=why, bg=DOLL_BG, fg=DOLL_DIM,
                                font=theme.font(-1, False, True), justify="center")
                note.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=12)
                self.fitted.show(note, note.winfo_reqwidth() + 24)
                self.make_room()
                if name in self.portraits["failed"]:
                    self.app.tooltip.bind(note, ["No armory picture for %s" % name,
                                    self.portraits["failed"][name],
                                    "Right-click to try again"])
                    note.bind("<Button-3>", lambda e: self.fetch_portrait(name, force=True))
