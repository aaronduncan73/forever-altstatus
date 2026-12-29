"""The Equipment tab: what a character wears, and the upgrades for it."""
import re
from forever_app.panel import panelpages
from forever_app.characters.alerts import STALE_SECONDS
from forever_app.program import background
from forever_app.saved import charread
from forever_app.equipment.dollfit import APART, ROW, DollFit
from forever_app.program import errlog, network
import os
from forever_app.window import theme
from forever_ui.jobs import Slot
from forever_ui.scrollarea import ScrollArea
import time
import tkinter as tk
from forever_app.window import widgets
from forever_altstatus.equipment import behind
from forever_altstatus.facts import BOTTOM_SLOTS, LEFT_SLOTS, RIGHT_SLOTS, SLOT_NAMES
from forever_app.window.theme import DOLL_BG, DOLL_DIM, QUALITY
from forever_app.quests.questiedb import game_dir
from tkinter import ttk
from forever_app.online import weblinks
from forever_app.program import ownfiles

from forever_app.equipment import gearplan
from forever_app.online import armory, wowhead
from forever_app.window.pictures import Image, ImageTk, item_icon
from forever_app.equipment.gearcompare import GearComparison
from forever_app.equipment.gearresults import GearResults
from forever_app.equipment.gearstate import GearState
from forever_app.equipment.upgradenote import ALL_SLOTS, AUCTIONS, UpgradeNote
from forever_app.equipment.upgradeoptions import UpgradeOptions

BESIDE = 12                 # the space around the gear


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

        self.app.layout.remember_split("equipment", self.equip_split, self.place_divider, then=self.make_room)
        self.squeezed = None                    # where the divider was before the details panel took its room
        widgets.on_width(self.equip_split, lambda _w: self.app.callbacks.after_idle(self.share_room))

    def _build_filters(self):
        """One row, or two in a narrow window. What is seldom changed is under More."""
        bar = ttk.Frame(self.upgrade_box, name="upgrade_bar")
        bar.pack(side="top", fill="x", pady=(4, 2))
        self.role_var, self.slot_var = tk.StringVar(), tk.StringVar(value=ALL_SLOTS)
        self.source_var = tk.StringVar(value="All sources")
        self.NO_ROLE = "(none)"
        self.SOURCE_KINDS = {"All sources": None, "Already yours": "held",
                        AUCTIONS: "auction",
                        "Quests (outdoors)": "quest",
                        "Dungeon quests": "dquest", "Dungeons": "dungeon",
                        "Raids": "raid", "Crafted by my alts": "crafted",
                        "Crafted (recipes to learn)": "learn"}

        def pick(label, variable, width, values=()):
            ttk.Label(bar, text=label).pack(side="left")
            box = ttk.Combobox(bar, textvariable=variable, state="readonly", width=width, values=values)
            box.pack(side="left", padx=(6, 10))
            return box
        self.role_pick = pick("Role:", self.role_var, 12)
        self.slot_pick = pick("Slot:", self.slot_var, 9, (ALL_SLOTS, "Head", "Neck", "Shoulder", "Back", "Chest", "Wrist", "Hands",
                                                           "Waist", "Legs", "Feet", "Finger", "Trinket", "Main Hand", "Off Hand", "Ranged"))
        self.source_pick = pick("Source:", self.source_var, 17, list(self.SOURCE_KINDS))
        self.upgrade_button = ttk.Button(bar, text="Find upgrades", style="Accent.TButton")
        self.upgrade_button.pack(side="left", padx=(0, 6))
        self.options = UpgradeOptions(bar, self)
        self.options.pack(side="left")
        self.app.layout.reflows.append(widgets.wrap_controls(bar, 2, 2, 2, 2))
        self.upgrade_note = UpgradeNote(self.upgrade_box, self)
        self.upgrade_note.pack(side="top", fill="x")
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
        widgets.on_width(self.subheading, lambda width: self.subheading.configure(wraplength=width - 2 * theme.dense(BESIDE)))
        self.weakest = tk.Frame(self.doll, bg=DOLL_BG)
        self.weakest.pack(fill="x", padx=12, pady=(0, 8))
        self.gear_area = ScrollArea(self.doll, self.fit_gear, DOLL_BG)
        self.gear_area.pack(fill="both", expand=True)
        self.grid = tk.Frame(self.gear_area.content, bg=DOLL_BG)
        self.grid.pack(fill="x", padx=BESIDE, pady=(0, BESIDE))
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
            self.slot_var.get() != ALL_SLOTS))
        self._upgrade_table.minimums(Req="60", Gain="+123.4")
        self._upgrade_table.minimums(Slot="Main Hand")
        self._upgrade_table.identity = "Slot", "Upgrade"
        self.places_tab = self.app.layout.Table("Where to go", ("Where to go", "Type", "Levels", "Upgrades", "Now",
                                           "Total gain"),
                           (200, 60, 75, 62, 50, 70), {"Upgrades", "Now", "Total gain"},
                           parent=self.upgrade_split)
        self.places_tab.minimums(Type="Zone (25 quests)", Levels="quests 33-39")
        self.places_tab.full_names(self.app.tooltip)
        widgets.on_width(self.places_tab.tree, self.fit_places)
        self.upgrade_split.add(self._upgrade_table.frame, weight=3)
        self.upgrade_split.add(self.places_tab.frame, weight=2)
        self.place_rows = {}                      # Where to go row -> place
        self._upgrade_table.footer.pack_forget()
        self.app.help.add(self.equip_frame, "Upgrades",
                 "Gain is in points from the role's stat weights, compared with what is worn now "
                 "(the weaker ring or trinket). Click a row for its details in the panel on the "
                 "right (hover for a quick look), double-click for its Wowhead page, Ctrl-click several and right-click them to compare "
                 "them with what is worn. Rewards at the end of a long quest chain come last. Click a heading to sort. Pick a second role under More "
                 "(Restoration beside Elemental, say) and Find "
                 "upgrades scores both: 2nd role shows each item's gain for it, and items only "
                 "the second role wants are listed with Gain -. Where to go follows the first "
                 "role. About this list says what it leaves out and where the numbers come from.")
        self.app.help.add(self.equip_frame, "Where to go",
                 "Places ranked by what they can give today: upgrades the character can wear now, from a dungeon "
                 "whose level they have reached or a quest that is open to them. Total gain adds what comes "
                 "within the levels ahead. A quest lets you choose one reward, so only its best counts. Click one to see "
                 "every upgrade and quest there in the details panel on the right. "
                 "Click the name there, or double-click the row, to open the dungeon, zone or quest. "
                 "Back returns you here.")
        self.places_tab.footer.pack_forget()
        self.planner = GearState()

    def _build_comparison(self):
        # ---- item details for an upgrade row: hover for a tooltip, double-click
        # for the item's Wowhead page ---------------------------------------------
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

        # ---- stat weights: change how upgrades are scored, per class and role ---
        self.WEIGHT_EXTRA = {"dps_main": "Main-hand DPS", "dps_off": "Off-hand DPS",
                        "dps_two": "Two-hand DPS", "dps_ranged": "Ranged DPS",
                        "school": "School Spell Power"}
        self.custom_weights = {"saved": gearplan.load_custom_weights(ownfiles.HERE)}
        self.upgrade_view = {"two": False}

        # The release, so the single click's panel doesn't open again over the place.
        self.places_tab.tree.bind("<Double-ButtonRelease-1>", lambda _: self.go_to_place(self.places_tab.tree.focus()))

    def _build_selection(self):
        self.role_pick.bind("<<ComboboxSelected>>", self.on_role)
        self.slot_pick.bind("<<ComboboxSelected>>", self.on_slot_or_levels)
        self.source_pick.bind("<<ComboboxSelected>>",
                         lambda _e=None: self.picked_character() and self.show_upgrades(self.picked_character()))
        self.upgrade_button.configure(command=self.press_find)

        self.app.snapshot.on_reset(self.reset_planner)
        self.app.snapshot.register_cache(self.tried)

    def _build_publish(self):
        self.app.tab(self.notebook, self.equip_frame, self.fill_equipment, select=self.open_equipment)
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
        self.app.who.choose_character(who)
        self.target = (who, item_id) if item_id is not None else None
        self.app.fills.again(self.equip_frame)          # drawn once, because that uses the target up
        self.notebook.select(self.equip_frame)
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
        room = max(theme.dense(600), min(theme.dense(800), self.app.layout.px(504)))
        self.equip_split.sashpos(0, max(theme.dense(360), min(self.gear_width(), total - room)))

    def icon_for(self, item_id):
        if item_id not in self.photos:
            self.photos[item_id] = item_icon(item_id, self.art["cache"], theme.dense(30))
        return self.photos[item_id]

    def slot_tile(self, parent, slot_id, item, anchor):
        """One equipment slot: the icon (or a bordered box) plus the slot's
        caption, the item name in its quality colour, and any enchant."""
        colour = QUALITY.get(item["quality"], theme.WHITE) if item else theme.EMPTY_SLOT
        photo = self.icon_for(item["item_id"]) if item else None
        if photo is not None:
            box = tk.Label(parent, image=photo, bg=theme.ICON_BG, bd=0,
                           highlightbackground=colour, highlightthickness=theme.dense(2))
            box.image = photo
        else:
            box = tk.Frame(parent, bg=theme.ICON_BG, highlightbackground=colour,
                           highlightthickness=theme.dense(2), width=theme.dense(30), height=theme.dense(30))
            box.pack_propagate(False)

        text = tk.Frame(parent, bg=DOLL_BG)
        # Caption first, so filled and empty slots read the same way down the
        # column and the two sides stay aligned.
        def line(words, colour, font):
            tk.Label(text, text=words, anchor=anchor, bg=DOLL_BG, fg=colour, font=font, bd=0, pady=0).pack(fill="x")
        line(SLOT_NAMES[slot_id], DOLL_DIM, theme.font(-1))
        line(item["name"] if item else "empty", colour if item else theme.EMPTY_TEXT,
             theme.font(1, True) if item else theme.font(0, False, True))
        if item:
            for words, colour_of in self.tile_notes(slot_id, item):
                line(words, colour_of, theme.font(-1))
            info = self.art["cache"].get(str(item["item_id"])) or {}
            lines = self.app.panel.tidy_tooltip(info.get("lines") or [])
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

    def tile_notes(self, slot_id, item):
        """Below the name: its enchant, and how practised they are with a weapon."""
        if item["enchant"]:
            yield "Enchanted: %s" % (item["enchant_name"] or "enchant %d" % item["enchant"]), theme.ENCHANTED
        skill = self.worn_skill(self.doll_shown["name"], item) if slot_id in BOTTOM_SLOTS else None
        if skill:
            yield skill[0], theme.WARN if skill[1] else DOLL_DIM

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
        key = os.path.getmtime(path), height, width
        made_for, photo = self.portraits["photo"].get(path, (None, None))       # the last one for each character
        if made_for == key:
            return photo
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
        self.portraits["photo"][path] = key, photo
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
                if self.doll_shown["name"] == name and not armory.cached(full):
                    self.draw_doll(name)                # to say why there is none
                if force and self.picked_character() == name:
                    self.app.say("No armory picture for %s." % name, [str(err)])
        background.start(self.app.callbacks, work, done, done)

    def portrait_tile(self, parent, name, width):
        height = theme.dense(len(LEFT_SLOTS) * ROW - 8)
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
            m = widgets.fresh_menu(label)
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
            widgets.mark_reached(link).pack(side="left", padx=(6, 0))
            for event in ("<Button-1>", "<Return>", "<space>"):
                link.bind(event, lambda _e, label=label: self.pick_slot(label))

    def pick_slot(self, label):
        self.slot_var.set(label)
        self.on_slot_or_levels()

    def pick_source(self, name):
        self.source_var.set(name)
        self.show_upgrades(self.picked_character())

    def draw_doll(self, name):
        self.fitted.clear()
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
        from forever_app.equipment import gearprefs
        summary = gearprefs.summary(self.preferences(name), row["class"], row["level"])
        self.subheading.configure(text="   ".join(bits) + "   \u00b7   " + when + ("\n" + summary if summary else ""),
                             fg=theme.WARN if stale else DOLL_DIM)
        self.show_weakest(row["level"], gear["slots"])
        self.app.navigation.show_empty(self.gear_area, None if gear["slots"] else "gear")
        if not gear["slots"]:
            return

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
        for line, slot_id in enumerate(LEFT_SLOTS):
            box, text = self.slot_tile(self.grid, slot_id, gear["slots"].get(slot_id), "w")
            box.grid(row=line, column=0, padx=(0, 8), pady=APART, sticky="nw")
            text.grid(row=line, column=1, pady=APART, sticky="nwe")
            self.fitted.add(line, box, text)
        for line, slot_id in enumerate(RIGHT_SLOTS):
            box, text = self.slot_tile(self.grid, slot_id, gear["slots"].get(slot_id), "e")
            text.grid(row=line, column=3, sticky="nwe", padx=(8 if picture else 24, 8), pady=APART)
            box.grid(row=line, column=4, pady=APART, sticky="ne")
            self.fitted.add(line, box, text)

        weapons = tk.Frame(self.grid, bg=DOLL_BG)
        weapons.grid(row=len(LEFT_SLOTS), column=0, columnspan=5)
        self.fitted.strip = weapons
        for slot_id in BOTTOM_SLOTS:
            cell = tk.Frame(weapons, bg=DOLL_BG)
            cell.pack(side="left", padx=11, anchor="n")          # the icons in one line
            box, text = self.slot_tile(cell, slot_id, gear["slots"].get(slot_id), "center")
            box.pack()
            text.pack()
            self.fitted.add_weapon(box, text)

        self._draw_portrait(picture, name, row)
        self.gear_area.settle()

    def fit_gear(self, width, height):
        beside = theme.dense(BESIDE)
        return self.fitted.fit(width - 2 * beside, height - beside) + beside

    def gear_width(self):
        """What the gear and the lines above it would like."""
        return max(self.doll.winfo_reqwidth(), self.fitted.natural() + 2 * theme.dense(BESIDE))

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
        most = max(theme.dense(360), total - theme.dense(600))
        if at > most:
            self.squeezed = self.squeezed or at
            self.equip_split.sashpos(0, most)
        elif self.squeezed and at < most:
            self.equip_split.sashpos(0, min(self.squeezed, most))
            if self.squeezed <= most:
                self.squeezed = None

    def make_room(self):
        """Move the divider so the picture has room beside the gear names, if the lists can spare it."""
        want, (total, places) = self.gear_width(), self.app.layout.where("equipment")
        if total >= 100 and places[0] < want:
            self.app.layout.move_split("equipment", max(theme.dense(360), min(want, total - theme.dense(600))))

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
            self.app.navigation.show_empty(self.gear_area, None)
            self.show_weakest(0, {})
            self.person = self.app.who.focus["equip"] = self.target = None
            self._upgrade_table.clear()
            self.upgrade_details.clear()
            self.places_tab.clear()
            self.place_rows.clear()
            self.upgrade_note.say("")

    def reset_planner(self):
        self.upgrade_selection(None)
        self.target = None
        self.portraits["tried"].clear()
        self.portraits["failed"].clear()
        self.planner.forget()

    def _draw_portrait(self, picture, name, row):
        if picture:
            # Widen the doll's side of the divider for it if the upgrade
            # lists can spare the room (they keep 600 pixels); otherwise
            # draw the picture narrower.
            base = self.gear_width()
            total = self.equip_split.winfo_width()
            most, least = theme.dense(300), theme.dense(220)
            room = max(least, most if total < 100 else min(most, total - theme.dense(600) - base))
            # The same size on every character unless the window is too
            # narrow for it; the divider moves to make room.
            tile = self.portrait_tile(self.grid, name, room)
            if tile is not None:
                # A fixed column, so the right-hand gear doesn't move about
                # with each figure's width.
                self.grid.columnconfigure(2, minsize=room // 2 + theme.dense(8))
                tile.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=4, sticky="s")
                self.fitted.show(tile, max(tile.winfo_reqwidth(), room // 2) + theme.dense(8))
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
                self.fitted.show(note, note.winfo_reqwidth() + theme.dense(24))
                self.make_room()
                if name in self.portraits["failed"]:
                    self.app.tooltip.bind(note, ["No armory picture for %s" % name,
                                    self.portraits["failed"][name],
                                    "Right-click to try again"])
                    note.bind("<Button-3>", lambda e: self.fetch_portrait(name, force=True))
