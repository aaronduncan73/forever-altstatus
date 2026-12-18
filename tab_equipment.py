"""Equipment controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altstatus
    import datetime as dt
    import errlog
    import os
    import safefile
    import theme
    import threading
    import time
    import tkinter as tk
    import widgets
    from altdata import (
        BOTTOM_SLOTS, DOLL_BG, DOLL_DIM, DUNGEON_HUBS, LEFT_SLOTS, QUALITY, RIGHT_SLOTS,
        SKILL_NAMES, SLOT_NAMES, WEAPON_SKILL, _game_dir)
    from altgui import HERE, Image, ImageTk, ROLES_FILE, WOWHEAD_ITEM_PAGE, armory, gearplan, wowhead
    from collections import defaultdict
    from tkinter import ttk

    # ---- Equipment --------------------------------------------------------
    equip_frame = ttk.Frame(notebook)
    app.add_help(equip_frame, "Gear",
             "The character's worn gear, in quality colours; hover an item for its "
             "tooltip, click it for its details and better choices for that slot. "
             "The picture in the middle is the character as Blizzard's armory last "
             "drew them (it needs the internet, and updates after they log out); "
             "click it for their armory page. Find upgrades checks loot and quest rewards up to the levels "
             "ahead you choose, for the role picked for this character.")
    notebook.add(equip_frame, text="Equipment")

    gear_people = ttk.Frame(equip_frame)
    gear_people.pack(side="left", fill="y", padx=(0, 10), pady=4)
    ttk.Button(gear_people, text="Gear sets", command=lambda: app.open_sets(picked_character())).pack(
        fill="x", pady=(0, 4))
    chooser = tk.Listbox(gear_people, width=18, exportselection=False,
                         activestyle="none")
    chooser.pack(fill="y", expand=True)

    # The paper doll gets a dark backdrop, like the armory: Blizzard's quality
    # colours are chosen for a dark background, and common (white) items are
    # invisible on the default grey.
    # The doll and the upgrade lists share a split: drag the divider to give
    # the upgrade tables more room.
    equip_split = ttk.PanedWindow(equip_frame, orient="horizontal")
    equip_split.pack(side="left", fill="both", expand=True)
    doll = tk.Frame(equip_split, bg=DOLL_BG)
    equip_split.add(doll, weight=0)

    # ---- Upgrades: quest rewards and dungeon drops worth having -----------
    upgrade_box = ttk.Frame(equip_split, padding=(10, 0, 0, 0))
    equip_split.add(upgrade_box, weight=1)

    def place_divider(total):
        """Give larger text more space without overriding a saved sash."""
        room = max(600, min(800, theme.SIZE * 56))
        equip_split.sashpos(0, max(360, min(doll.winfo_reqwidth(), total - room)))
    app.remember_split("equipment", equip_split, place_divider)
    upgrade_bar = ttk.Frame(upgrade_box, name="upgrade_bar")
    upgrade_bar.pack(side="top", fill="x", pady=(4, 2))
    ttk.Label(upgrade_bar, text="Upgrades for role:").pack(side="left")
    role_var = tk.StringVar()
    role_pick = ttk.Combobox(upgrade_bar, textvariable=role_var, state="readonly", width=12)
    role_pick.pack(side="left", padx=(6, 4))
    ttk.Label(upgrade_bar, text="and").pack(side="left")
    NO_ROLE = "(none)"
    role2_var = tk.StringVar(value=NO_ROLE)
    role2_pick = ttk.Combobox(upgrade_bar, textvariable=role2_var, state="readonly", width=12)
    role2_pick.pack(side="left", padx=(4, 8))
    ttk.Button(upgrade_bar, text="Preferences", command=lambda: open_preferences(
        picked_character())).pack(side="left", padx=(0, 6))
    upgrade_button = ttk.Button(upgrade_bar, text="Find upgrades")
    upgrade_button.pack(side="left")
    compare_button = ttk.Button(upgrade_bar, text="Compare")
    compare_button.pack(side="left", padx=(6, 0))
    weights_button = ttk.Button(upgrade_bar, text="Weights...")
    weights_button.pack(side="left", padx=(6, 0))
    # A second row, so the Equipment tab fits a narrower window.
    upgrade_bar2 = ttk.Frame(upgrade_box, name="upgrade_bar2")
    upgrade_bar2.pack(side="top", fill="x", pady=(2, 2))
    ttk.Label(upgrade_bar2, text="Slot:").pack(side="left")
    UPGRADE_SLOTS = ["All slots", "Head", "Neck", "Shoulder", "Back", "Chest", "Wrist",
                     "Hands", "Waist", "Legs", "Feet", "Finger", "Trinket", "Main Hand",
                     "Off Hand", "Ranged"]
    slot_var = tk.StringVar(value="All slots")
    slot_pick = ttk.Combobox(upgrade_bar2, textvariable=slot_var, state="readonly",
                             width=11, values=UPGRADE_SLOTS)
    slot_pick.pack(side="left", padx=(6, 0))
    ttk.Label(upgrade_bar2, text="Levels ahead:").pack(side="left", padx=(14, 0))
    ahead_var = tk.IntVar(value=5)
    ahead_pick = ttk.Spinbox(upgrade_bar2, from_=0, to=15, width=4, textvariable=ahead_var)
    ahead_pick.pack(side="left", padx=(6, 0))
    ttk.Label(upgrade_bar2, text="Source:").pack(side="left", padx=(8, 0))
    SOURCE_KINDS = {"All sources": None, "Quests (outdoors)": "quest",
                    "Dungeon quests": "dquest", "Dungeons": "dungeon",
                    "Raids": "raid", "Crafted by my alts": "crafted",
                    "Crafted (recipes to learn)": "learn"}
    source_var = tk.StringVar(value="All sources")
    source_pick = ttk.Combobox(upgrade_bar2, textvariable=source_var, state="readonly",
                               width=17, values=list(SOURCE_KINDS))
    source_pick.pack(side="left", padx=(6, 0))
    by_zone_var = tk.BooleanVar(value=True)
    ttk.Checkbutton(upgrade_bar, text="By zone", variable=by_zone_var,
                    command=lambda: picked_character() and show_upgrades(picked_character())
                    ).pack(side="left", padx=(14, 0))
    wrap_roles = widgets.wrap_controls(upgrade_bar, 2, 2, 1, 1, 1, 1, 1)
    wrap_sources = widgets.wrap_controls(upgrade_bar2, 2, 2, 2)
    upgrade_note = ttk.Label(upgrade_box, anchor="w", padding=(2, 4), wraplength=480,
                             justify="left")
    upgrade_note.pack(side="top", fill="x")
    upgrade_split = ttk.PanedWindow(upgrade_box, orient="vertical")
    upgrade_split.pack(side="top", fill="both", expand=True)
    app.remember_split("upgrades", upgrade_split)
    heading = tk.Label(doll, anchor="w", bg=DOLL_BG, fg=theme.TEXT,
                       font=theme.font(5, True), padx=12, pady=(0))
    heading.pack(fill="x", pady=(10, 0))
    subheading = tk.Label(doll, anchor="w", justify="left", bg=DOLL_BG, fg=DOLL_DIM, padx=12,
                          font=theme.font(-1))
    subheading.pack(fill="x", pady=(2, 10))
    grid = tk.Frame(doll, bg=DOLL_BG)
    grid.pack(fill="both", expand=True, padx=12, pady=(0, 12))

    # ---- icons and tooltips, if the cache has been filled -----------------
    art = {"cache": wowhead.load_cache() if wowhead else {}}
    fetching = {"busy": False}       # one Wowhead fetch at a time
    photos = {}                      # item_id -> PhotoImage, kept from the GC

    def icon_for(item_id):
        if not (wowhead and ImageTk):
            return None
        if item_id in photos:
            return photos[item_id]
        path = wowhead.icon_file(item_id, art["cache"])
        photo = None
        if path:
            try:
                photo = ImageTk.PhotoImage(
                    Image.open(path).resize((30, 30), Image.LANCZOS))
            except Exception:
                errlog.note()
                photo = None
        photos[item_id] = photo
        return photo

    def slot_tile(parent, slot_id, item, anchor):
        """One equipment slot: the icon (or a bordered box) plus the slot's
        caption, the item name in its quality colour, and any enchant."""
        colour = QUALITY.get(item["quality"], "#ffffff") if item else "#4a4a4a"
        photo = icon_for(item["item_id"]) if item else None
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
                 fg=colour if item else "#555555", bg=DOLL_BG, anchor=anchor,
                 font=theme.font(1, True) if item else theme.font(0, False, True)
                 ).pack(fill="x")
        if item and item["enchant"]:
            tk.Label(text, anchor=anchor, bg=DOLL_BG, fg="#4ad24a",
                     font=theme.font(-1),
                     text="Enchanted: %s" % (item["enchant_name"]
                                             or "enchant %d" % item["enchant"])
                     ).pack(fill="x")

        if item:
            info = art["cache"].get(str(item["item_id"])) or {}
            lines = list(info.get("lines") or [])
            if not lines:
                lines = [item["name"], SLOT_NAMES[slot_id]]
            if item["enchant"]:
                lines.append("Enchanted: %s" % (item["enchant_name"]
                                                or "enchant %d" % item["enchant"]))
            if not info:
                lines.append("(no Wowhead data cached - use Data > Fetch)")
            app.bind_tip(box, lines, colour)
            app.bind_tip(text, lines, colour)
            # A click shows the worn item in the details panel.
            who = doll_shown["name"]
            for widget in [box, text] + text.winfo_children():
                widget.configure(cursor="hand2")
                widget.bind("<ButtonRelease-1>",
                            lambda e, w=who, s=slot_id: (app.hide_tip(), app.open_worn(w, s)))
        return box, text

    # ---- the character's picture, from Blizzard's armory ------------------
    portraits = {"photo": {}, "busy": set(), "tried": set(), "failed": {}}
    portrait_var = tk.BooleanVar(value=bool(app.settings.get("portraits", True)))
    region = armory.region_from_config(_game_dir(app.sv_dir)) if armory else "us"

    def logout_time(name):
        row = app.by_name.get(name) or {}
        if row.get("online"):
            return time.time()
        return time.time() - (row.get("offline_seconds") or 0)

    def full_name(name):
        return (app.equipment.get(name) or {}).get("full")

    PORTRAIT_FILL = 0.82
    ARMORY_MIN_LEVEL = 10                # Blizzard's armory skips lower levels

    def portrait_photo(name, height, width=300):
        """The character's armory picture, trimmed to the figure and scaled
        to `height`, on the doll's background. None if there isn't one."""
        full = (app.equipment.get(name) or {}).get("full")
        path = armory.cached(full) if (armory and full) else None
        if not path:
            return None
        key = (path, os.path.getmtime(path), height, width)
        if key in portraits["photo"]:
            return portraits["photo"][key]
        photo = None
        try:
            if Image and ImageTk:
                img = Image.open(path).convert("RGBA")
                # One scale for everyone, from the armory's canvas (the same
                # size for every character), so a gnome stands shorter than
                # a human and nobody grows or shrinks with their gear's names.
                # A human fills about 80% of the canvas's height.
                scale = height / (img.height * PORTRAIT_FILL)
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
        portraits["photo"][key] = photo
        return photo

    def fetch_portrait(name, force=False):
        """Download the picture on a worker thread if the character has
        logged out since the saved one (or there is none); redraw the doll
        when it arrives."""
        full = (app.equipment.get(name) or {}).get("full")
        if not (armory and full and portrait_var.get()) or name in portraits["busy"]:
            return
        if not force and (name in portraits["tried"]
                          or not armory.stale(full, logout_time(name))):
            return
        portraits["busy"].add(name)
        portraits["tried"].add(name)
        epoch = app.snapshot.epoch

        def work():
            try:
                armory.fetch(full, region)
                err = None
            except LookupError as problem:          # no page or picture
                err = problem
            except Exception as problem:            # offline, ...
                errlog.note()
                err = problem
            app.callbacks.after(0, lambda: done(err))

        def done(err):
            portraits["busy"].discard(name)
            if epoch != app.snapshot.epoch:
                return
            if err is None:
                portraits["failed"].pop(name, None)
                if doll_shown["name"] == name:
                    draw_doll(name)
            else:
                portraits["failed"][name] = str(err)
                if doll_shown["name"] == name:
                    draw_doll(name)
                if force:
                    app.say("No armory picture for %s." % name, [str(err)])
        threading.Thread(target=work, daemon=True).start()

    def portrait_tile(parent, name, width):
        height = len(LEFT_SLOTS) * 52 - 8
        photo = portrait_photo(name, height, width) if portrait_var.get() else None
        if photo is None:
            return None
        full = app.equipment[name]["full"]
        label = tk.Label(parent, image=photo, bg=DOLL_BG, bd=0, cursor="hand2")
        label.image = photo
        drawn = os.path.getmtime(armory.cached(full))
        app.bind_tip(label, [name, "As the armory drew them %s ago"
                         % altstatus.dur(max(0, time.time() - drawn)),
                         "Click to open their armory page",
                         "Right-click to download it again"], theme.class_colour(
                             app.by_name[name]["class"]))
        url = armory.page_url(full, region)
        label.bind("<ButtonRelease-1>", lambda e: (app.hide_tip(), app.open_link(("url", url))))

        def menu(event):
            m = tk.Menu(label, tearoff=False)
            m.add_command(label="Open armory page", command=lambda: app.open_link(("url", url)))
            m.add_command(label="Download the picture again",
                          command=lambda: fetch_portrait(name, force=True))
            m.add_separator()
            m.add_command(label="Hide character pictures",
                          command=lambda: (portrait_var.set(False), toggle_portraits()))
            m.tk_popup(event.x_root, event.y_root)
        label.bind("<Button-3>", menu)
        label.bind("<Button-2>", menu)
        return label

    def toggle_portraits():
        app.settings["portraits"] = bool(portrait_var.get())
        app.persist_settings()
        if doll_shown["name"]:
            show_character(doll_shown["name"])

    doll_shown = {"name": None, "fetched": set()}

    def show_character(name):
        app.focus["equip"] = name
        draw_doll(name)
        if app.by_name.get(name):
            show_upgrades(name)
        # Fetch this character's missing icons straight away, once per
        # character per session; they appear as they arrive.
        gear = app.equipment.get(name) or {"slots": {}}
        missing = [item["item_id"] for item in gear["slots"].values()
                   if item and icon_for(item["item_id"]) is None]
        if missing and wowhead and ImageTk and app.auto_var.get() \
                and name not in doll_shown["fetched"]:
            doll_shown["fetched"].add(name)
            app.run_fetch(missing, True, False)
        if app.auto_var.get() and (app.by_name.get(name) or {}).get("level", 0) >= ARMORY_MIN_LEVEL:
            fetch_portrait(name)

    def draw_doll(name):
        for child in grid.winfo_children():
            child.destroy()
        app.hide_tip()
        row = app.by_name.get(name)
        gear = app.equipment.get(name) or {"slots": {}, "ail": 0, "guild": None}
        doll_shown["name"] = name if row else None
        if not row:
            return
        heading.configure(text=name, fg=theme.class_colour(row["class"]))
        bits = ["%d %s %s" % (row["level"], row["race"], row["class"])]
        if gear.get("guild"):
            bits.append("<%s>" % gear["guild"])
        if gear.get("ail"):
            bits.append("item level %.1f" % gear["ail"])
        stale = not row.get("online") and row["offline_seconds"] > app.STALE_SECONDS
        when = ("online now" if row.get("online") else
                "as of their logout %s ago" % altstatus.dur(row["offline_seconds"]))
        summary = ""
        if gearplan:
            import gearprefs
            summary = gearprefs.summary(preferences(name), row["class"], row["level"])
        subheading.configure(text="   ".join(bits) + ("\n" + summary if summary else "") + "\n" + when,
                             fg=theme.WARN if stale else DOLL_DIM)

        # Only the two text columns stretch. Giving the right-hand box column
        # weight pushes the boxes out to the window edge, away from their items.
        # The picture, if there is one, stands between them as on the armory.
        grid.columnconfigure(0, weight=0)
        grid.columnconfigure(1, weight=1)
        grid.columnconfigure(2, weight=0)
        grid.columnconfigure(3, weight=1)
        grid.columnconfigure(4, weight=0)
        # The picture is fitted in last, to whatever room the gear leaves.
        picture = full_name(name) and portrait_var.get() and armory and \
            armory.cached(full_name(name))
        # A fixed row height keeps the two columns level even though only some
        # rows carry an enchant line.
        for line in range(len(LEFT_SLOTS)):
            grid.rowconfigure(line, minsize=52)

        for line, slot_id in enumerate(LEFT_SLOTS):
            box, text = slot_tile(grid, slot_id, gear["slots"].get(slot_id), "w")
            box.grid(row=line, column=0, padx=(0, 8), pady=2, sticky="nw")
            text.grid(row=line, column=1, sticky="nwe", pady=2)
        for line, slot_id in enumerate(RIGHT_SLOTS):
            box, text = slot_tile(grid, slot_id, gear["slots"].get(slot_id), "e")
            text.grid(row=line, column=3, sticky="nwe", pady=2,
                      padx=(8 if picture else 24, 8))
            box.grid(row=line, column=4, padx=(0, 0), pady=2, sticky="ne")

        weapons = tk.Frame(grid, bg=DOLL_BG)
        weapons.grid(row=len(LEFT_SLOTS), column=0, columnspan=5, pady=(18, 4))
        for slot_id in BOTTOM_SLOTS:
            cell = tk.Frame(weapons, bg=DOLL_BG)
            cell.pack(side="left", padx=18)
            box, text = slot_tile(cell, slot_id, gear["slots"].get(slot_id), "center")
            box.pack()
            text.pack()

        def make_room():
            # Move the divider so the gear names beside the middle column
            # aren't cut short.
            doll.update_idletasks()
            want = doll.winfo_reqwidth()
            total = equip_split.winfo_width()
            if total >= 100 and equip_split.sashpos(0) < want:
                equip_split.sashpos(0, max(360, min(want, total - 600)))

        if picture:
            # Widen the doll's side of the divider for it if the upgrade
            # lists can spare the room (they keep 600 pixels); otherwise
            # draw the picture narrower.
            doll.update_idletasks()
            base = doll.winfo_reqwidth()
            total = equip_split.winfo_width()
            room = 300 if total < 100 else min(300, total - 600 - base)
            # The same size on every character unless the window is too
            # narrow for it; the divider moves to make room.
            tile = portrait_tile(grid, name, max(220, room))
            if tile is not None:
                # A fixed column, so the right-hand gear doesn't move about
                # with each figure's width.
                grid.columnconfigure(2, minsize=max(220, room) // 2 + 8)
                tile.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=4, sticky="s")
                make_room()
        elif portrait_var.get() and armory and full_name(name):
            # Say why there's no picture rather than leave a silent gap.
            if row["level"] < ARMORY_MIN_LEVEL:
                why = "No armory picture yet:\nthe armory shows\ncharacters from\nlevel %d" \
                    % ARMORY_MIN_LEVEL
            elif name in portraits["busy"]:
                why = "Fetching the\narmory picture..."
            elif name in portraits["failed"]:
                why = "No armory picture.\nRight-click to\ntry again"
            else:
                why = None
            if why:
                note = tk.Label(grid, text=why, bg=DOLL_BG, fg=DOLL_DIM,
                                font=theme.font(-1, False, True), justify="center")
                note.grid(row=0, column=2, rowspan=len(LEFT_SLOTS), padx=12)
                make_room()
                if name in portraits["failed"]:
                    app.bind_tip(note, ["No armory picture for %s" % name,
                                    portraits["failed"][name],
                                    "Right-click to try again"])
                    note.bind("<Button-3>", lambda e: fetch_portrait(name, force=True))

    def on_pick(_event=None):
        picked = chooser.curselection()
        if picked:
            name = chooser.get(picked[0])
            app.choose_character(name)
            if app.focus["equip"] != name:
                show_character(name)
                if app.nav["open"] and app.nav["stack"] and app.nav["stack"][-1][0][0] == "sets":
                    app.open_sets(name, replace=True)

    chooser.bind("<<ListboxSelect>>", on_pick)

    def fill_equipment():
        picked = chooser.curselection()
        current = app.current_character() or (chooser.get(picked[0]) if picked else None)
        chooser.delete(0, "end")
        names = app.visible()
        for name in names:
            chooser.insert("end", name)
            chooser.itemconfig("end", foreground=theme.class_colour(app.by_name[name]["class"]))
        if names:
            at = names.index(current) if current in names else 0
            chooser.selection_set(at)
            chooser.see(at)
            show_character(names[at])
        else:
            for child in grid.winfo_children():
                child.destroy()
            heading.configure(text="")
            subheading.configure(text="No characters selected.")

    # Two tables under the role picker: each upgrade, and where to go for them.
    upgrade_tab = app.Table("Upgrades", ("Slot", "Upgrade", "Req", "Gain", "2nd role", "Source",
                                     "Replaces"),
                        (62, 120, 34, 46, 56, 130, 90), {"Req", "Gain", "2nd role"},
                        parent=upgrade_split,
                        stretch=("Upgrade", "Source", "Replaces"))
    places_tab = app.Table("Where to go", ("Where to go", "Type", "Levels", "Upgrades",
                                       "Total gain"),
                       (160, 60, 75, 62, 70), {"Upgrades", "Total gain"},
                       parent=upgrade_split)
    upgrade_split.add(upgrade_tab.frame, weight=3)
    upgrade_split.add(places_tab.frame, weight=2)
    # Pick a place and this says why it's worth going: each upgrade there,
    # what drops it or which quest gives it, and the quest XP on offer.
    place_box = ttk.Frame(upgrade_split)
    place_text = tk.Text(place_box, height=7, wrap="word", relief="flat",
                         padx=6, pady=4, font=theme.font(-1), cursor="arrow",
                         tabs=("12p", "70p"))
    place_bar = ttk.Scrollbar(place_box, orient="vertical", command=place_text.yview)
    place_text.configure(yscrollcommand=place_bar.set)
    place_text.pack(side="left", fill="both", expand=True)
    place_bar.pack(side="right", fill="y")
    # (no longer shown: a place's details open in the details panel instead)
    place_rows = {}                      # Where to go row -> place
    upgrade_tab.footer.pack_forget()
    app.add_help(equip_frame, "Upgrades",
             "Gain is in points from the role's stat weights, compared with what is worn now "
             "(the weaker ring or trinket). Click a row for its details in the panel on the "
             "right (hover for a quick look), double-click for its Wowhead page, Ctrl-click several and press Compare to compare them "
             "with what is worn. Click a heading to sort. Right-click a row for more. Pick a "
             "second role beside the first (Elemental and Restoration, say) and Find "
             "upgrades scores both: 2nd role shows each item's gain for it, and items only "
             "the second role wants are listed with Gain -. Where to go follows the first "
             "role.")
    app.add_help(equip_frame, "Where to go",
             "Places ranked by the total gain of the upgrades there. Click one to see "
             "every upgrade and quest there in the details panel on the right, with "
             "clickable links.")
    places_tab.footer.pack_forget()
    DATA_NOTE = ("Stats: foreverbuilds item database (Wowhead if missing). Loot and quests: "
                 "your AtlasLoot and Questie addons. Stat weights and class proficiencies "
                 "are vanilla rules of thumb (see gearplan.py), not data.")

    planner = {"obj": None, "results": {}}      # results[(who, role)] = (rows, places)

    def load_raw_roles():
        if "roles" in app.pending_writes:
            return app.pending_writes["roles"][0]
        return safefile.load(ROLES_FILE)

    def write_roles(data):
        return app.persist("roles", data, lambda raw: safefile.write_json(ROLES_FILE, raw))

    def load_roles():
        """{name shown: role, "_second": {name shown: role}} from the file,
        which keeps them by character GUID."""
        raw = load_raw_roles()
        mine, _rest = app.by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        second, _rest2 = app.by_label(raw.get("_second") or {})
        mine["_second"] = {who: role for who, role in second.items() if role is not None}
        return mine

    def save_role(who, role, second=False):
        """The role picked for a character; second=True for the second role
        (kept under "_second", so older files still read)."""
        raw = load_raw_roles()
        firsts, rest = app.by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        seconds, rest2 = app.by_label(raw.get("_second") or {})
        if second:
            if role and role != NO_ROLE:
                seconds[who] = role
            else:
                seconds[who] = None  # An explicit clear outranks a retained legacy alias.
        else:
            firsts[who] = role
        roles = {k: v for k, v in raw.items() if k.startswith("_")}
        roles.update(app.by_key(firsts, rest))
        roles["_second"] = app.by_key(seconds, rest2)
        return write_roles(roles)

    def preferences(who):
        rules = (load_raw_roles().get("_prefs") or {}).get(app.char_key(who))
        return rules if isinstance(rules, dict) else {}

    def save_preferences(who, rules):
        raw = load_raw_roles()
        raw.setdefault("_prefs", {})[app.char_key(who)] = rules
        return write_roles(raw)

    def open_preferences(who):
        if not gearplan or who not in app.by_name:
            return
        import gearprefs
        owner = app.char_key(who)
        text = app.detail_window(("preferences", owner), "Preferences", lambda: open_preferences(who))
        if text is None:
            return

        def apply_rules(rules):
            if who not in app.by_name or app.char_key(who) != owner:
                app.close_drawer()
                return
            save_preferences(who, rules)
            checked = [key for key in planner["results"] if key[0] == who]
            for key in checked:
                del planner["results"][key]
            app.sync_dungeon_scores()
            app.close_drawer()
            if picked_character() == who:
                show_character(who)
            if checked and not fetching["busy"]:
                find_upgrades(who)

        row = app.by_name[who]
        app.rich_text(text, [("Preferences for %s\n" % who, "head"),
                         ("Prefer keeps %.0f%% of the gain for other items. Strict hides them. "
                          "Leave types unticked for any type. Off hand applies with a one-hander.\n"
                          % (100 * gearplan.PREFERENCE_FACTOR), "dim")])
        app.atlas_widgets.extend(gearprefs.panel(text, preferences(who), row["class"], row["level"],
                                            apply_rules))

    def picked_character():
        picked = chooser.curselection()
        return chooser.get(picked[0]) if picked else None

    def skill_note(who, info):
        """' (Maces not trained)' / ' (Axes 1/65)' for a weapon upgrade."""
        mine = app.skills.get(who)
        key = (info.get("type"), info.get("slot") == "twohand")
        skill = WEAPON_SKILL.get(key)
        if not mine or skill is None:
            return ""
        if skill not in mine:
            return " (%s not trained)" % SKILL_NAMES[skill]
        rank, top = mine[skill]
        if top and rank < top - 25:
            return " (%s %d/%d)" % (SKILL_NAMES[skill], rank, top)
        return ""

    def places_from(rows, by_zone=False, both_hands=False):
        """Where to go: each quest, dungeon, raid or craft (or, by_zone, each
        zone's quests together), with the best gain per slot it offers."""
        found = {}
        for r in rows:
            if not r.get("best", True) and not both_hands:
                continue                      # one item can't fill both hands
            for s in r["sources"]:
                if s["kind"] == "worn":
                    continue                  # already owned: nowhere to go
                if by_zone and s["kind"] == "quest" and s.get("zone"):
                    key = ("zone", s["zone"])
                    p = found.setdefault(key, {"kind": "zone", "name": s["zone"],
                                               "detail": {"levels": set(), "quests": set()},
                                               "slots": {}})
                    p["detail"]["levels"].add(s["level"])
                    p["detail"]["quests"].add(s["name"])
                else:
                    key = (s["kind"], s["name"])
                    p = found.setdefault(key, {"kind": s["kind"], "name": s["name"],
                                               "detail": s, "slots": {}})
                    if s.get("skill"):
                        p.setdefault("skills", set()).add(s["skill"])
                p["slots"][r["slot_id"]] = max(p["slots"].get(r["slot_id"], 0), r["gain"])
                p.setdefault("hits", []).append((r, s))      # for the details pane
        if by_zone:
            # Routes: a dungeon, the quests for it (Questie files them under
            # the dungeon itself) and the questing zone where they start, as
            # one trip - one item per slot across all three.
            for (kind, name), p in list(found.items()):
                if kind not in ("dungeon", "raid"):
                    continue
                parts = [p]
                if ("zone", name) in found:
                    parts.append(found[("zone", name)])
                hubs = [h for h in DUNGEON_HUBS.get(name, ()) if ("zone", h) in found]
                parts += [found[("zone", h)] for h in hubs]
                if len(parts) == 1:
                    continue
                slots = {}
                for part in parts:
                    for sid, gain in part["slots"].items():
                        slots[sid] = max(slots.get(sid, 0), gain)
                label = " + ".join(hubs + [name]) if hubs else name + " + its quests"
                found[("route", name)] = {"kind": "route", "name": label,
                                          "detail": p["detail"], "slots": slots,
                                          "hits": [h for part in parts
                                                   for h in part.get("hits", [])],
                                          "zones": hubs}
        for p in found.values():
            p["total"], p["count"] = sum(p["slots"].values()), len(p["slots"])
        return sorted(found.values(), key=lambda p: -p["total"])

    def source_text(s):
        if s["kind"] == "worn":
            return "Worn now"
        if s["kind"] == "crafted":
            if s.get("known", True):
                return "Crafted: %s (%s)" % (s["prof"], s["who"])
            return "Learn: %s %d (%s has %d)" % (s["prof"], s["skill"], s["who"], s["have"])
        if s["kind"] in ("dungeon", "raid"):
            text = "%s - %s" % (s["name"], s["boss"])
            if s.get("chance"):
                text += " (%.0f%%)" % s["chance"]
            return text
        where = " - %s" % s["zone"] if s.get("zone") else ""
        return "%s: %s [%d]%s" % ("Dungeon quest" if s.get("dungeon") else "Quest",
                                  s["name"], s["level"], where)

    def role_for(who, cls):
        """The role picked for this character, else the class default."""
        roles = gearplan.roles_for(cls)
        role = load_roles().get(who)
        return role if role in roles else gearplan.DEFAULT_ROLE.get(cls, roles[0])

    def role2_for(who, cls):
        """The second role picked for this character (e.g. Restoration next to
        Elemental), or None."""
        role = (load_roles().get("_second") or {}).get(who)
        return role if role in gearplan.roles_for(cls) and role != role_for(who, cls) \
            else None

    # ---- item details for an upgrade row: hover for a tooltip, double-click
    # (or Enter) for the item's Wowhead page ---------------------------------
    upgrade_details = {}                 # tree row -> (row, name, sources, replaces, pct)
    hover = {"row": None}
    STAT_NAMES = {"str": "Strength", "agi": "Agility", "sta": "Stamina",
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
    STAT_ORDER = ["armor", "str", "agi", "sta", "int", "spi", "ap", "rap", "feral",
                  "sp", "heal", "sd_fire", "sd_frost", "sd_arcane", "sd_shadow", "sd_nature",
                  "sd_holy", "hit", "crit", "shit", "scrit", "mp5",
                  "def", "dodge", "parry", "block", "blockval"]

    def upgrade_lines(iid):
        r, notes, sources, rep_text, pct = upgrade_details[iid]
        info = r["info"]
        cached = (art["cache"] or {}).get(str(r["item"])) or {}
        lines = [app.item_name(r["item"])]
        if len(cached.get("lines") or []) > 1:
            lines += app.tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        else:
            kind = " ".join(x for x in (info.get("type"), r["slot"]) if x)
            if kind:
                lines.append(kind)
            if info.get("dps"):
                lines.append("%.1f damage per second%s" % (
                    info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
            for stat, value in sorted((info.get("stats") or {}).items()):
                if value and stat != "school":      # shown per school instead
                    lines.append("+%g %s" % (value, STAT_NAMES.get(stat, stat)))
            if info.get("req"):
                lines.append("Requires level %d" % info["req"])
        lines.append("")
        lines.append("Upgrade: +%.1f points%s over %s" % (r["gain"], pct, rep_text))
        lines += notes
        who = picked_character()
        skill = WEAPON_SKILL.get((info.get("type"), info.get("slot") == "twohand"))
        if who and skill and skill not in (app.skills.get(who) or {}) and app.skills.get(who):
            hint = app.weapon_hint(who, skill)
            if hint:
                lines.append(hint)
        lines.append("From:")
        lines += ["  " + source_text(s) for s in sources]
        lines.append("Double-click for the item's Wowhead page")
        return lines

    def upgrade_hover(event):
        iid = upgrade_tab.tree.identify_row(event.y)
        if iid == hover["row"]:
            return
        hover["row"] = iid
        app.hide_tip()
        if iid in upgrade_details:
            r = upgrade_details[iid][0]
            app.show_tip(event, upgrade_lines(iid),
                     QUALITY.get((art["cache"].get(str(r["item"])) or {}).get("quality"),
                                 "#ffffff"))

    def upgrade_leave(_event=None):
        hover["row"] = None
        app.hide_tip()

    def upgrade_open(_event=None):
        picked = upgrade_tab.tree.focus()
        if picked in upgrade_details:
            import webbrowser
            webbrowser.open(WOWHEAD_ITEM_PAGE % upgrade_details[picked][0]["item"])

    upgrade_tab.tree.configure(selectmode="extended")   # Ctrl/Shift-click several
    compare_windows = []

    def compare_selected(_event=None, picked=None):
        """Compare the selected upgrades with what each would replace: one
        column per item, equipped first, stat by stat. One or two upgrades
        for one slot fit in the details panel; more get a window."""
        if picked is None:              # from the button: a fresh start in the panel
            picked = [i for i in upgrade_tab.tree.selection() if i in upgrade_details]
            app.nav["stack"].clear()
        picked = [i for i in picked if i in upgrade_details]
        if not picked:
            upgrade_note.configure(text="Select one or more upgrades first (Ctrl-click or "
                                        "Shift-click for several), then Compare.")
            return
        who = picked_character()
        gear = (app.equipment.get(who) or {}).get("slots", {})
        columns = []                     # (heading, info, points, gain or None, source, sid)
        seen_slots = []
        for iid in picked:
            r = upgrade_details[iid][0]
            if r["slot_id"] not in seen_slots:
                seen_slots.append(r["slot_id"])
        for sid in seen_slots:
            worn = gear.get(sid)
            sample = next(upgrade_details[i][0] for i in picked
                          if upgrade_details[i][0]["slot_id"] == sid)
            columns.append(("Worn: %s" % (worn["name"] if worn else "(empty)"),
                            sample.get("replaces_info"), sample.get("base", 0), None,
                            "Worn now", sid, worn["item_id"] if worn else None,
                            worn["quality"] if worn else None))
            for iid in picked:
                r, name, sources, rep_text, pct = upgrade_details[iid]
                if r["slot_id"] != sid:
                    continue
                label = app.item_name(r["item"]) + (" (not your preference)" if r.get("not_preferred") else "")
                cached = (art["cache"] or {}).get(str(r["item"])) or {}
                columns.append((label, r["info"],
                                r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"],
                                source_text(sources[0]) if sources else "", sid,
                                r["item"], cached.get("quality")))

        compare_view(who, columns, ("compare", who, tuple(picked)),
                     lambda: compare_selected(picked=list(picked)), role_var.get())

    def compare_view(who, columns, key, reopen, role, intro=None, panel_max=3):
        """The stat-by-stat grid for `columns` (worn item first in each slot):
        in the details panel for up to three, else in a window. `intro` is
        rich text shown above the grid in the panel."""
        in_panel = len(columns) <= panel_max
        LEGEND = ("Green is more than the worn item it would replace, red is less, "
                  "yellow is the same. Role weights give the "
                  "raw item score. Ranked gain includes hand moves and preferences. "
                  "Stats: foreverbuilds item database, or Wowhead's "
                  "tooltip.")
        if in_panel:
            text = app.detail_window(key, "Compare", reopen)
            if text is None:
                return
            app.rich_text(text, intro or [("Compare for %s\n" % who, "head")])
        else:
            win = app.child_window("Compare - %s" % who)
            win.configure(bg=DOLL_BG)
            compare_windows.append(win)
        UP, DOWN, SAME = theme.GOOD, theme.BAD, theme.GOLD     # increase / decrease / same
        TEXT, DIM = theme.TEXT, DOLL_DIM

        def info_of(c):
            return c[1] or {}

        def stat(info, key):
            if key == "dps":
                return info.get("dps") or 0
            if key == "speed":
                return info.get("speed") or 0
            return (info.get("stats") or {}).get(key) or 0

        def fmt(v):
            return ("%.2f" % v).rstrip("0").rstrip(".") if v else "0"

        keys = [k for k in ["dps", "speed"] + STAT_ORDER
                if any(stat(info_of(c), k) for c in columns)]
        keys += sorted({k for c in columns for k in (info_of(c).get("stats") or {})
                        if k not in keys and k != "school" and stat(info_of(c), k)})

        # A grid of labels rather than a table, so every cell can have its own
        # colour: each upgrade's figure is green above, red below and yellow
        # level with the worn item it would replace.
        if in_panel:
            canvas = None
            grid = tk.Frame(text, bg=DOLL_BG, pady=4)
            text.configure(state="normal")
            text.window_create("end", window=grid)
            text.insert("end", "\n\n" + LEGEND + "\n", ("dim",))
            text.configure(state="disabled")
        else:
            outer = tk.Frame(win, bg=DOLL_BG)
            outer.pack(fill="both", expand=True)
            canvas = tk.Canvas(outer, bg=DOLL_BG, highlightthickness=0)
            xbar = ttk.Scrollbar(outer, orient="horizontal", command=canvas.xview)
            canvas.configure(xscrollcommand=xbar.set)
            canvas.pack(side="top", fill="both", expand=True)
            xbar.pack(side="bottom", fill="x")
            grid = tk.Frame(canvas, bg=DOLL_BG, padx=10, pady=10)
            canvas.create_window(0, 0, window=grid, anchor="nw")

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            line = 0

            def cell(row, col, text, fg=TEXT, bold=False, anchor="e", **grid_opts):
                label = tk.Label(grid, text=text, bg=DOLL_BG, fg=fg, anchor=anchor,
                                 justify="center" if anchor == "center" else "left",
                                 font=theme.font(0, bold),
                                 wraplength=(105 if len(columns) <= 3 else 76) if in_panel else
                                 (190 if anchor == "center" else 0))
                label.grid(row=row, column=col, sticky="ew",
                           padx=(4 if len(columns) <= 3 else 2) if in_panel else 8,
                           pady=1, **grid_opts)
                return label

            # Headings: icon, name in its quality colour, worn or not.
            for n, c in enumerate(columns, 1):
                colour = QUALITY.get(c[7], "#ffffff")
                photo = icon_for(c[6]) if c[6] else None
                if photo is not None:
                    box = tk.Label(grid, image=photo, bg=theme.ICON_BG, bd=0,
                                   highlightbackground=colour, highlightthickness=2)
                    box.image = photo
                else:
                    box = tk.Frame(grid, bg=theme.ICON_BG, highlightbackground=colour,
                                   highlightthickness=2, width=30, height=30)
                box.grid(row=0, column=n, pady=(0, 4))
                name = c[0][len("Worn: "):] if c[3] is None else c[0]
                cell(1, n, name, fg=colour, bold=True, anchor="center")
                cell(2, n, "worn now" if c[3] is None else "upgrade", fg=DIM,
                     anchor="center")
            line = 3

            def section(title):
                nonlocal line
                tk.Frame(grid, bg=theme.BORDER, height=1).grid(
                    row=line, column=0, columnspan=len(columns) + 1, sticky="ew",
                    pady=(8, 2))
                line += 1
                cell(line, 0, title, fg=DIM, bold=True, anchor="w")
                line += 1

            def plain(label, values):
                nonlocal line
                cell(line, 0, label, anchor="w")
                for n, v in enumerate(values, 1):
                    cell(line, n, v, fg=DIM)
                line += 1

            def compared(label, value_of, as_text=fmt, coloured=True, places=2):
                """One row: worn columns plain, upgrade columns coloured
                against the worn item in the same slot. A slot where nothing
                has the stat stays blank rather than showing rows of zeros."""
                nonlocal line
                cell(line, 0, label, anchor="w")
                for n, c in enumerate(columns, 1):
                    v = value_of(c)
                    if not any(value_of(e) for e in columns if e[5] == c[5]):
                        cell(line, n, "")
                        continue
                    if c[3] is None:
                        cell(line, n, as_text(v))
                        continue
                    base = next(value_of(e) for e in columns
                                if e[3] is None and e[5] == c[5])
                    diff = round(v - base, places)
                    text = as_text(v) if not diff else "%s (%+g)" % (as_text(v), diff)
                    fg = TEXT if not coloured else UP if diff > 0 else \
                        DOWN if diff < 0 else SAME
                    cell(line, n, text, fg=fg)
                line += 1

            section("Item")
            plain("Slot", [gearplan.SLOT_LABEL.get(c[5], "") for c in columns])
            plain("Type", [info_of(c).get("type") or "" for c in columns])
            plain("Requires level", [str(info_of(c).get("req") or "") for c in columns])
            plain("Source", [c[4] for c in columns])
            if any(info_of(c).get("random") for c in columns):
                plain("Random bonus", ["yes, not counted" if info_of(c).get("random")
                                       else "" for c in columns])
            section("Stats")
            for key in keys:
                label = {"dps": "Damage per second", "speed": "Speed"}.get(
                    key, STAT_NAMES.get(key, key))
                # Speed is neither better nor worse in itself, so it isn't coloured.
                compared(label, lambda c, k=key: stat(info_of(c), k),
                         coloured=key != "speed")
            section("Score for %s" % role)
            plain("Item points", ["%.1f" % c[2] for c in columns])
            plain("Ranked gain", ["" if c[3] is None else "%+.1f" % c[3] for c in columns])
            grid.update_idletasks()
            if canvas is not None:
                canvas.configure(scrollregion=(0, 0, grid.winfo_reqwidth(),
                                               grid.winfo_reqheight()),
                                 height=grid.winfo_reqheight())

        draw()
        if in_panel:
            return
        win.draw = draw
        tk.Label(win, bg=DOLL_BG, fg=DIM, padx=10, pady=6, justify="left",
                 wraplength=640, anchor="w", text=LEGEND).pack(fill="x")
        win.update_idletasks()
        win.geometry("%dx%d" % (min(grid.winfo_reqwidth() + 24,
                                    app.root.winfo_screenwidth() - 80),
                                min(grid.winfo_reqheight() + 90,
                                    app.root.winfo_screenheight() - 120)))
        # Fetch any missing icons; the window fills them in as they arrive.
        missing = [c[6] for c in columns if c[6] and icon_for(c[6]) is None]
        if missing and wowhead and ImageTk and app.auto_var.get():
            app.run_fetch(missing, True, False)

    upgrade_tab.tree.bind("<Motion>", upgrade_hover)
    upgrade_tab.tree.bind("<Leave>", upgrade_leave)
    upgrade_tab.tree.bind("<Double-1>", upgrade_open)
    upgrade_tab.tree.bind("<Return>", upgrade_open)
    compare_button.configure(command=compare_selected)

    # ---- stat weights: change how upgrades are scored, per class and role ---
    WEIGHT_EXTRA = {"dps_main": "Main-hand DPS", "dps_off": "Off-hand DPS",
                    "dps_two": "Two-hand DPS", "dps_ranged": "Ranged DPS",
                    "school": "School Spell Power"}
    custom_weights = {"saved": gearplan.load_custom_weights(HERE) if gearplan else {}}

    def write_weights(saved):
        result = gearplan.save_custom_weights(HERE, saved)
        if result is False:
            return False
        custom_weights["saved"] = result
        return True

    def open_weights(_event=None):
        if not gearplan:
            return
        who = picked_character()
        cls = (app.by_name.get(who) or {}).get("class") or "Warrior"
        win = app.child_window("Stat weights", "weights")
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        ttk.Label(top, text="Class:").pack(side="left")
        cls_var = tk.StringVar(value=cls)
        ttk.Combobox(top, textvariable=cls_var, state="readonly", width=10,
                     values=sorted(gearplan.DEFAULT_WEIGHTS)).pack(side="left", padx=6)
        ttk.Label(top, text="Role:").pack(side="left", padx=(10, 0))
        role_box_var = tk.StringVar(value=role_for(who, cls) if who else
                                    gearplan.roles_for(cls)[0])
        role_box = ttk.Combobox(top, textvariable=role_box_var, state="readonly", width=12)
        role_box.pack(side="left", padx=6)
        ttk.Label(body, style="Small.TLabel", wraplength=460, justify="left",
                  text="How much one point of each stat is worth when scoring upgrades "
                       "(Strength is usually 1). Crit, hit, dodge and the like are per 1%%. "
                       "0 ignores a stat. Changed values are gold; the default is shown "
                       "beside each. Saved in %s beside the scripts."
                       % gearplan.WEIGHTS_FILE).pack(fill="x", pady=(8, 6))
        grid = ttk.Frame(body)
        grid.pack(fill="both", expand=True)
        entries = {}

        def stats_for(c, r):
            base = gearplan.DEFAULT_WEIGHTS[c][r]
            order = STAT_ORDER + list(WEIGHT_EXTRA)
            known = [k for k in order if k in base or k in ("str", "agi", "sta", "int", "spi")]
            rest = [k for k in order if k not in known]
            return known + rest

        def draw():
            for child in grid.winfo_children():
                child.destroy()
            entries.clear()
            c = cls_var.get()
            roles = list(gearplan.DEFAULT_WEIGHTS.get(c) or {})
            role_box.configure(values=roles)
            if role_box_var.get() not in roles:
                role_box_var.set(gearplan.DEFAULT_ROLE.get(c, roles[0]))
            r = role_box_var.get()
            base = gearplan.DEFAULT_WEIGHTS[c][r]
            now = gearplan.ROLE_WEIGHTS[c][r]
            keys = stats_for(c, r)
            half = (len(keys) + 1) // 2
            for n, key in enumerate(keys):
                col, row = (n // half) * 3, n % half
                ttk.Label(grid, text=STAT_NAMES.get(key) or WEIGHT_EXTRA.get(key, key)
                          ).grid(row=row, column=col, sticky="w", padx=(0 if col == 0 else 18, 6),
                                 pady=1)
                var = tk.StringVar(value="%g" % now.get(key, 0))
                entry = tk.Entry(grid, textvariable=var, width=6, bg=theme.PANEL,
                                 relief="flat", insertbackground=theme.TEXT, justify="right")
                entry.grid(row=row, column=col + 1, pady=1)
                ttk.Label(grid, text="(%g)" % base.get(key, 0), style="Small.TLabel"
                          ).grid(row=row, column=col + 2, sticky="w", padx=(4, 0))

                def recolour(*_a, v=var, e=entry, d=base.get(key, 0)):
                    try:
                        changed = float(v.get() or 0) != d
                        e.configure(fg=theme.GOLD if changed else theme.TEXT)
                    except ValueError:
                        e.configure(fg=theme.BAD)
                var.trace_add("write", recolour)
                recolour()
                entries[key] = var

        def save():
            c, r = cls_var.get(), role_box_var.get()
            values = {}
            for key, var in entries.items():
                try:
                    values[key] = float(var.get() or 0)
                except ValueError:
                    app.say("'%s' isn't a number: not saved." % var.get())
                    return
            saved = custom_weights["saved"]
            saved.setdefault(c, {})[r] = values
            if app.persist("weights", saved, write_weights):
                app.say("Saved the %s %s weights." % (r, c))
            rescore_all()
            draw()

        def reset():
            c, r = cls_var.get(), role_box_var.get()
            saved = custom_weights["saved"]
            (saved.get(c) or {}).pop(r, None)
            if app.persist("weights", saved, write_weights):
                app.say("%s %s weights back to the defaults." % (r, c))
            rescore_all()
            draw()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=save).pack(side="left")
        ttk.Button(buttons, text="Back to defaults", command=reset).pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
        cls_var.trace_add("write", lambda *_: draw())
        role_box.bind("<<ComboboxSelected>>", lambda e: draw())
        draw()

    def rescore_all():
        """New weights: drop the old scores, re-score whoever is showing."""
        planner["results"].clear()
        who = picked_character()
        if who:
            show_upgrades(who)
            find_upgrades()

    weights_button.configure(command=open_weights)

    upgrade_view = {"two": False}

    def layout_upgrade_columns(one_slot):
        """With one slot picked, Slot and Replaces would say the same thing on
        every row, so hide them and share their room out."""
        tree = upgrade_tab.tree
        two = upgrade_view["two"]
        shown = ["Upgrade", "Req", "Gain"] + (["2nd role"] if two else []) + ["Source"]
        if not one_slot:
            shown = ["Slot"] + shown + ["Replaces"]
        tree.configure(displaycolumns=shown)
        total = max(tree.winfo_width(), 420) - 4
        fixed = {"Req": app.px(52), "Gain": app.px(62)}
        if two:
            fixed["2nd role"] = 78
        if one_slot:
            share = {"Upgrade": 0.45, "Source": 0.55}
        else:
            fixed["Slot"] = 66
            share = {"Upgrade": 0.34, "Source": 0.36, "Replaces": 0.30}
        spare = total - sum(fixed.values())
        for column, width in fixed.items():
            tree.column(column, width=width)
        for column, part in share.items():
            tree.column(column, width=int(spare * part))

    def show_upgrades(who):
        upgrade_tab.clear()
        upgrade_details.clear()
        places_tab.clear()
        place_rows.clear()
        app.set_place_text([("Select a place under Where to go to see why it is worth "
                         "going: the upgrades there and, for quests, the quests that "
                         "give them and the XP on offer. Double-click a place for "
                         "all of it in the details panel. Click an item or a quest for its "
                         "details.\n\n", ""), (DATA_NOTE, "dim")])
        row = app.by_name.get(who)
        if not gearplan or not wowhead:
            upgrade_note.configure(text="Needs gearplan.py and wowhead.py next to this script.")
            upgrade_button.state(["disabled"])
            return
        if not row:
            return
        cls = row["class"]
        role_pick.configure(values=gearplan.roles_for(cls))
        role = role_for(who, cls)
        role_var.set(role)
        role2 = role2_for(who, cls)
        role2_pick.configure(values=[NO_ROLE] + [r for r in gearplan.roles_for(cls)
                                                 if r != role])
        role2_var.set(role2 or NO_ROLE)
        upgrade_view["two"] = bool(role2)
        layout_upgrade_columns(slot_var.get() != "All slots")
        ahead = levels_ahead()
        done = planner["results"].get((who, role, ahead))
        if not done:
            upgrade_note.configure(
                text="Press Find upgrades to check quest rewards, dungeon and raid drops up "
                     "to level %d. The first time it fetches item stats from Wowhead (a "
                     "minute or two); after that it is instant." % (row["level"] + ahead))
            return
        all_rows, places, stamp = done
        # A second role: its gain for each item, and items only it wants.
        second = planner["results"].get((who, role2, ahead)) if role2 else None
        gain2 = {}
        if second:
            for r in second[0]:
                key = (r["item"], r["slot_id"])
                gain2[key] = max(gain2.get(key, r["gain"]), r["gain"])
            have = {(r["item"], r["slot_id"]) for r in all_rows}
            extra = [dict(r, second_only=True) for r in second[0]
                     if (r["item"], r["slot_id"]) not in have]
            all_rows = list(all_rows) + extra
        kind = SOURCE_KINDS.get(source_var.get())

        def wanted(s):
            if s["kind"] == "worn":
                return True                   # swaps show under every source
            if kind == "crafted":
                return s["kind"] == "crafted" and s.get("known", True)
            if kind == "learn":
                return s["kind"] == "crafted" and not s.get("known", True)
            # Quests done inside an instance are their own source, so the
            # outdoor list is what can be had without entering one.
            if kind == "quest":
                return s["kind"] == "quest" and not s.get("dungeon")
            if kind == "dquest":
                return s["kind"] == "quest" and s.get("dungeon")
            return s["kind"] == kind
        if kind:
            all_rows = [dict(r, sources=[s for s in r["sources"] if wanted(s)])
                        for r in all_rows]
            all_rows = [r for r in all_rows if r["sources"]]
        slot = slot_var.get()
        if slot == "All slots":
            rows, per = [], defaultdict(int)
            for r in all_rows:                # best five per slot (and role)
                per[(r["slot"], r.get("second_only"))] += 1
                if per[(r["slot"], r.get("second_only"))] <= 5:
                    rows.append(r)
        else:
            rows = [r for r in all_rows if r["slot"] == slot][:20]
        main_rows = [r for r in all_rows if not r.get("second_only")]
        if slot == "All slots":
            places = places_from(main_rows, by_zone_var.get())
        else:
            places = places_from([r for r in main_rows if r["slot"] == slot],
                                 by_zone_var.get(), both_hands=True)
        for r in rows:
            # The table stays to name, level, gain and source; the rest of
            # what is known about a row goes in its hover tooltip.
            name = app.item_name(r["item"])
            notes = []
            if r.get("not_preferred"):
                name += " (not your preference)"
                notes.append("Not your preference · gain adjusted")
            if r["info"]["random"]:
                notes.append("Rolls a random bonus, not counted in the gain")
            if not r.get("best", True) and not r.get("swap_from"):
                notes.append("Scores better in the other hand")
            skill = skill_note(who, r["info"]).strip(" ()")
            if skill:
                notes.append(skill)
                name += " (untrained)" if "not trained" in skill else " (low skill)"
            replaced = app.equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            rep_text = replaced["name"] if replaced else "(empty)"
            if r["replaces_random"]:
                rep_text += " *"
            pct = " (+%.0f%%)" % r["pct"] if r["pct"] is not None else ""
            sources = sorted(r["sources"], key=lambda s: (s["kind"] != "worn",
                                                          s["kind"] != "quest"))
            src = source_text(sources[0])
            if len(sources) > 1 and sources[0]["kind"] != "worn":
                src += "  (+%d more)" % (len(sources) - 1)
            req = r["info"]["req"] or ""
            g2 = gain2.get((r["item"], r["slot_id"]))
            if r.get("second_only"):
                notes.append("An upgrade for %s only" % role2)
            gain_text = "-" if r.get("second_only") else "%.1f" % r["gain"]
            iid = upgrade_tab.add(
                (r["slot"], name, req, gain_text, "" if g2 is None else "%.1f" % g2,
                 src, rep_text),
                {"Slot": r["slot_id"], "Upgrade": name.lower(), "Req": req or 0,
                 "Gain": -1 if r.get("second_only") else r["gain"],
                 "2nd role": -1 if g2 is None else g2, "Source": src.lower(),
                 "Replaces": rep_text.lower()})
            upgrade_details[iid] = (r, notes, sources, rep_text, pct)
        for p in places[:40]:
            d = p["detail"]
            if p["kind"] in ("dungeon", "raid"):
                levels = "%d-%d" % (d["levels"][1], d["levels"][2])
                kind = p["kind"].title()
            elif p["kind"] == "crafted":
                sk = sorted(p.get("skills") or [])
                levels = ("skill %d" % sk[0] if len(sk) == 1 else
                          "skill %d-%d" % (sk[0], sk[-1]) if sk else "-")
                kind = "Crafted" if d.get("known", True) else "Recipe to learn"
            elif p["kind"] == "route":
                levels = "%d-%d" % (d["levels"][1], d["levels"][2])
                kind = "Route"
            elif p["kind"] == "zone":
                lv = sorted(d["levels"])
                levels = "quests %d-%d" % (lv[0], lv[-1]) if lv[0] != lv[-1] \
                    else "quests %d" % lv[0]
                kind = "Zone (%d quest%s)" % (len(d["quests"]),
                                              "" if len(d["quests"]) == 1 else "s")
            else:
                levels = "quest %d" % d["level"]
                kind = "Quest"
            name = p["name"] + (" - %s" % d["zone"] if p["kind"] == "quest" and d.get("zone") else "")
            iid = places_tab.add((name, kind, levels, p["count"], "%.1f" % p["total"]),
                                 {"Where to go": name.lower(), "Type": kind,
                                  "Levels": levels, "Upgrades": p["count"],
                                  "Total gain": p["total"]})
            place_rows[iid] = dict(p, label=name, type=kind, level_text=levels)
        upgrade_tab.descending["Gain"] = False
        upgrade_tab.sort("Gain")
        places_tab.descending["Total gain"] = False
        places_tab.sort("Total gain")
        layout_upgrade_columns(slot != "All slots")
        shown = ("the best 5 per slot" if slot == "All slots"
                 else "the top %d for %s" % (len(rows), slot))
        if slot != "All slots" and rows:
            shown += ", replacing %s" % (
                (app.equipment.get(who, {}).get("slots", {}).get(rows[0]["slot_id"]) or
                 {}).get("name", "nothing")
                if slot not in ("Finger", "Trinket") else "the weaker one")
        note = ("%d upgrades for %s as %s up to level %d (showing %s), checked %s. "
                % (len({r["item"] for r in all_rows}), who, role, row["level"] + ahead, shown, stamp))
        if planner.get("obj") is not None and who not in planner["obj"].completed:
            note += ("No quest history recorded for %s, so quests already done may "
                     "be listed. " % who)
        if role2:
            note += ("2nd role is the gain as %s; rows with Gain - are upgrades for %s "
                     "only. " % (role2, role2)) if second else \
                ("Press Find upgrades again to score them as %s too. " % role2)
        if any(r["replaces_random"] for r in rows):
            note += "* the worn item has a random bonus that isn't counted, so it may " \
                    "be better than it scores. "
        if not rows:
            note = "Nothing up to level %d beats what %s wears%s as %s. " % (
                row["level"] + ahead, who,
                "" if slot == "All slots" else " in %s" % slot, role)
        import gearprefs
        note = gearprefs.empty_hint(preferences(who), slot, rows, cls, row["level"]) + note
        upgrade_note.configure(text=note + "Quests already done are left out; quest "
                               "prerequisites are not checked.")

    def hit_where(s, with_zone=False):
        """Where one upgrade comes from, for the details pane."""
        if s["kind"] in ("dungeon", "raid"):
            text = "drops from %s" % s["boss"]
            if s.get("chance"):
                text += " (%.0f%%)" % s["chance"]
            return text + (" in %s" % s["name"] if with_zone else "")
        if s["kind"] == "quest":
            text = "%squest %s [%d]" % ("dungeon " if s.get("dungeon") else "",
                                         s["name"], s["level"])
            return text + (" in %s" % s["zone"] if with_zone and s.get("zone") else "")
        return source_text(s)

    def open_place(_event=None):
        """The place's details in the details panel, with
        every upgrade and quest listed."""
        p = place_rows.get(places_tab.tree.focus())
        who = picked_character()
        if not p or not who:
            return
        show_place_details(p, who)

    def show_place_details(p, who):
        text = app.detail_window(("place", who, p["label"]), p["label"],
                             lambda: show_place_details(p, who))
        if text is not None:
            app.rich_text(text, place_parts(p, who, 99, 999))

    def place_parts(p, who, per_slot, max_quests):
        parts = [(p["label"], "head"),
                 ("   %s, %s\n" % (p["type"], p["level_text"]), "dim")]
        mixed = p["kind"] == "route"
        # Each slot's upgrades here, best first; the best one per slot is
        # what Total gain adds up.
        by_slot = defaultdict(dict)
        for r, s in p.get("hits", []):
            seen = by_slot[r["slot_id"]].get(r["item"])
            if seen is None or (s.get("chance") or 0) > (seen[1].get("chance") or 0):
                by_slot[r["slot_id"]][r["item"]] = (r, s)
        parts.append(("\nUpgrades here (%d slot%s, %.1f points in total)\n"
                      % (len(by_slot), "" if len(by_slot) == 1 else "s", p["total"]),
                      "sub"))
        for sid in sorted(by_slot, key=lambda k: -max(r["gain"] for r, _ in
                                                       by_slot[k].values())):
            hits = sorted(by_slot[sid].values(), key=lambda h: -h[0]["gain"])
            for n, (r, s) in enumerate(hits[:per_slot]):
                slot = gearplan.SLOT_LABEL.get(sid, r["slot"]) if n == 0 else ""
                parts.append(("\t%s\t" % slot, ""))
                # Like the Upgrades list: the upgrade beside what's worn, stat by stat.
                row_iid = next((i for i, d in upgrade_details.items()
                                if d[0] is r or (d[0]["item"] == r["item"]
                                                 and d[0]["slot_id"] == r["slot_id"])), None)
                parts.append((app.item_name(r["item"]), "",
                              ("compare", row_iid) if row_iid else ("item", r["item"])))
                parts.append(("  +%.1f  " % r["gain"], "gain"))
                if s["kind"] == "quest" and s.get("id"):
                    parts.append(("%squest " % ("dungeon " if s.get("dungeon") else ""),
                                  "dim"))
                    parts.append((s["name"], "dim", ("quest", s["id"])))
                    parts.append((" [%d]%s\n" % (s["level"], " in %s" % s["zone"]
                                                 if mixed and s.get("zone") else ""),
                                  "dim"))
                else:
                    parts.append(("%s\n" % hit_where(s, mixed), "dim"))
            if len(hits) > per_slot:
                parts.append(("\t\tand %d more (click the place for all)\n"
                              % (len(hits) - per_slot), "dim"))
        # Quest XP still on offer in a questing zone.
        zones = []
        if p["kind"] == "zone":
            zones = [p["name"]]
        elif p["kind"] == "route":
            zones = p.get("zones") or []
        elif p["kind"] == "quest" and p["detail"].get("zone") \
                and not p["detail"].get("dungeon"):
            zones = [p["detail"]["zone"]]
        xp = app.zone_xp(who, compute=bool(zones)) if zones else None
        for zone in zones:
            z = (xp or {}).get(zone)
            if not z:
                continue
            parts.append(("\nQuest XP in %s: " % zone, "sub"))
            parts.append(("%s XP from %d quests, about %.1f levels\n"
                          % (format(z["xp"], ","), len(z["quests"]), z["levels"]), ""))
            rewards = {s.get("id") for r, s in p.get("hits", []) if s["kind"] == "quest"}
            top = sorted(z["quests"], key=lambda q: (-(q[0] in rewards),
                                                     -q[3]))[:max_quests]
            for qid, qname, qlevel, qxp in top:
                parts.append(("\t[%d]\t" % qlevel, ""))
                parts.append((qname, "", ("quest", qid)))
                parts.append(("  %s XP%s\n" % (format(qxp, ","),
                                               "  - gives an upgrade" if qid in rewards
                                               else ""), "dim"))
            if len(z["quests"]) > len(top):
                parts.append(("\t\t...and %d more (click the place for all)\n"
                              % (len(z["quests"]) - len(top)), "dim"))
        return parts

    places_tab.tree.bind("<Double-1>", open_place)
    places_tab.tree.bind("<Return>", open_place)

    def add_crafted(found, plan, itemdb, level, ahead):
        """Gear your characters can make: recipes they are known to have
        learn, plus (from Skillet's recipe list) recipes for professions they
        have but haven't learned yet, with the skill needed."""
        if planner.get("catalog") is None:
            planner["catalog"] = gearplan.crafted_catalog(app.sv_dir)
        catalog = planner["catalog"]

        def usable(item_id):
            info = plan.db.item(item_id) or {}
            if info and info.get("class") not in (2, 4):
                return False
            if not info and not (itemdb and item_id in itemdb):
                return False
            req = info.get("req_level") or 0
            return not (req > level + ahead or (req and req < level - 6))

        known = set()
        for maker, profs in app.recipes.items():
            for prof, entry in profs.items():
                for recipe in entry.get("recipes") or []:
                    item_id = recipe.get("item")
                    if not item_id or not usable(item_id):
                        continue
                    known.add((item_id, prof))
                    skill = min([k for p, k in catalog.get(item_id, []) if p == prof] or [0])
                    found[item_id].append({"kind": "crafted", "prof": prof, "who": maker,
                                           "known": True, "skill": skill,
                                           "name": "%s (%s)" % (prof, maker)})
        # Who has each profession, best skill first.
        holders = defaultdict(list)
        for maker, entry in app.prof_rows.items():
            for prof, value in entry.items():
                rank = value[0] if isinstance(value, (tuple, list)) else value
                holders[prof].append((rank or 0, maker))
        for item_id, options in catalog.items():
            for prof, skill in options:
                if (item_id, prof) in known or not holders.get(prof):
                    continue
                if not usable(item_id):
                    continue
                have, maker = max(holders[prof])
                if skill > have + 75:
                    continue                  # too far off to be worth planning for
                found[item_id].append({"kind": "crafted", "prof": prof, "who": maker,
                                       "known": False, "skill": skill, "have": have,
                                       "name": "%s (%s) - to learn" % (prof, maker)})

    def find_upgrades(who=None):
        who = who or picked_character()
        row = app.by_name.get(who)
        if not who or not row or not gearplan or not wowhead:
            return
        if fetching["busy"]:
            upgrade_note.configure(text="A Wowhead fetch is already running - try again "
                                        "when it finishes.")
            return
        role = role_for(who, row["class"])
        role2 = role2_for(who, row["class"])
        prefs = preferences(who)
        owner = app.char_key(who)
        ahead = levels_ahead()
        fetching["busy"] = True
        upgrade_button.state(["disabled"])
        gear = app.equipment.get(who, {}).get("slots", {})
        worn = {sid: item["item_id"] for sid, item in gear.items()}
        worn_links = {sid: item.get("link") for sid, item in gear.items()}

        epoch = app.snapshot.epoch
        report = app.snapshot.guard(lambda text: upgrade_note.configure(text=text))

        def say(text):
            app.callbacks.after(0, report, text)

        def work():
            try:
                if planner["obj"] is None:
                    say("Reading AtlasLoot and Questie data...")
                    plan = app.new_quest_planner()
                else:
                    plan = planner["obj"]
                if planner.get("itemdb") is None:
                    say("Checking the foreverbuilds item database...")
                    status = gearplan.update_item_db(HERE)
                    try:
                        planner["itemdb"] = gearplan.ItemDB(HERE)
                        planner["itemdb_note"] = "" if status in ("fresh", "updated") \
                            else " (item database not refreshed: %s)" % status
                    except (OSError, ValueError):
                        planner["itemdb"] = False      # not downloaded: Wowhead only
                        planner["itemdb_note"] = " (no item database: %s)" % status
                itemdb = planner["itemdb"] or None
                found = plan.candidates(who, row["class"], row["race"], row["level"],
                                        ahead=ahead)
                add_crafted(found, plan, itemdb, row["level"], ahead)
                ids = list(found) + list(worn.values())

                def progress(done, total, item_id):
                    say("Fetching item stats from Wowhead: %d of %d..." % (done, total))
                wowhead.prime(ids, progress=progress, with_icons=False)
                cache = wowhead.load_cache()
                tips = {i: (cache.get(str(i)) or {}).get("lines") for i in ids}
                rows, places, _ = plan.upgrades(row["class"], row["level"], role,
                                                worn, tips, found, ahead=ahead,
                                                itemdb=itemdb, links=worn_links, prefs=prefs)
                second = None
                if role2:
                    second = plan.upgrades(row["class"], row["level"], role2,
                                           worn, tips, found, ahead=ahead,
                                           itemdb=itemdb, links=worn_links, prefs=prefs)[:2]
                missing = sum(1 for i in ids if not tips.get(i) and
                              not (itemdb and i in itemdb))
            except Exception as err:          # missing addon, bad file, no network
                errlog.note()
                app.callbacks.after(0, lambda e=err: finish(None, e))
                return
            app.callbacks.after(0, lambda: finish((rows, places, missing, second), None, plan))

        def finish(result, err, plan_result=None):
            fetching["busy"] = False
            app.callbacks.after(0, app.drain_fetch_queue)
            upgrade_button.state(["!disabled"])
            app.zone_button.state(["!disabled"])
            if epoch != app.snapshot.epoch:
                return
            if err is not None and app.zone_picked() == who:
                app.zone_note.configure(text="Could not check upgrades: %s" % err)
            if err is not None:
                upgrade_note.configure(text="Could not check upgrades: %s" % err)
                for hook in list(app.upgrade_hooks):
                    hook(who)
                return
            if who not in app.by_name or owner != app.char_key(who) or prefs != preferences(who):
                if who in app.by_name:
                    find_upgrades(who)
                return
            if planner["obj"] is None:
                planner["obj"] = plan_result
            rows, places, missing, second = result
            art["cache"] = wowhead.load_cache()
            for key, entry in art["cache"].items():
                if isinstance(entry, dict) and entry.get("name") and not app.item_names.get(int(key)):
                    app.item_names[int(key)] = entry["name"]
            if planner.get("itemdb"):
                for r in rows:
                    if not app.item_names.get(r["item"]):
                        app.item_names[r["item"]] = planner["itemdb"].name(r["item"]) or ""
            stamp = dt.datetime.now().strftime("%H:%M")
            if missing:
                stamp += " (%d items had no stats and were skipped)" % missing
            stamp += planner.get("itemdb_note", "")
            if planner.get("obj") and "AtlasLoot" in planner["obj"].missing:
                stamp += " (AtlasLoot not found: dungeon drops left out)"
            planner["results"][(who, role, ahead)] = (rows, places, stamp)
            if second:
                planner["results"][(who, role2, ahead)] = (second[0], second[1], stamp)
            if picked_character() == who:
                show_upgrades(who)
            if app.zone_picked() == who:
                app.show_zones(who)
            for hook in list(app.upgrade_hooks):
                hook(who)

        threading.Thread(target=work, daemon=True).start()

    def levels_ahead():
        try:
            return max(0, min(15, int(ahead_var.get())))
        except (tk.TclError, ValueError):
            return 5

    def rescore_if_checked(who):
        """Re-run straight away when this character was already checked:
        the items are cached, so it is only a re-score."""
        if (who, role_var.get(), levels_ahead()) not in planner["results"] and any(
                k[0] == who for k in planner["results"]):
            find_upgrades()

    def on_role(_event=None):
        who = picked_character()
        if who:
            save_role(who, role_var.get())
            show_upgrades(who)
            rescore_if_checked(who)

    def on_role2(_event=None):
        who = picked_character()
        if not who:
            return
        save_role(who, role2_var.get(), second=True)
        show_upgrades(who)
        role2 = role2_for(who, app.by_name[who]["class"])
        if role2 and (who, role2, levels_ahead()) not in planner["results"] and any(
                k[0] == who for k in planner["results"]):
            find_upgrades()

    def on_slot_or_levels(_event=None):
        who = picked_character()
        if who:
            show_upgrades(who)
            rescore_if_checked(who)

    role_pick.bind("<<ComboboxSelected>>", on_role)
    role2_pick.bind("<<ComboboxSelected>>", on_role2)
    slot_pick.bind("<<ComboboxSelected>>", on_slot_or_levels)
    source_pick.bind("<<ComboboxSelected>>",
                     lambda _e=None: picked_character() and show_upgrades(picked_character()))
    ahead_pick.configure(command=on_slot_or_levels)
    ahead_pick.bind("<Return>", on_slot_or_levels)
    upgrade_button.configure(command=lambda: find_upgrades())

    def reset_planner():
        planner.update(obj=None, catalog=None)
        planner.pop("nearby", None)
        planner.pop("rank_hints", None)

    app.snapshot.on_reset(reset_planner)
    app.snapshot.register_cache(planner["results"])

    app.tab(notebook, equip_frame, "equipment", fill_equipment)

    # Interfaces used by the other pages.
    app.STAT_NAMES = STAT_NAMES
    app.art = art
    app.chooser = chooser
    app.compare_selected = compare_selected
    app.compare_view = compare_view
    app.compare_windows = compare_windows
    app.doll_shown = doll_shown
    app.draw_doll = draw_doll
    app.equip_frame = equip_frame
    app.fetching = fetching
    app.fill_equipment = fill_equipment
    app.find_upgrades = find_upgrades
    app.levels_ahead = levels_ahead
    app.load_raw_roles = load_raw_roles
    app.logout_time = logout_time
    app.open_place = open_place
    app.photos = photos
    app.picked_character = picked_character
    app.place_rows = place_rows
    app.place_text = place_text
    app.places_tab = places_tab
    app.planner = planner
    app.portrait_var = portrait_var
    app.role_for = role_for
    app.show_character = show_character
    app.show_place_details = show_place_details
    app.source_text = source_text
    app.toggle_portraits = toggle_portraits
    app.upgrade_details = upgrade_details
    app.upgrade_lines = upgrade_lines
    app.upgrade_tab = upgrade_tab
    app.wrap_roles = wrap_roles
    app.wrap_sources = wrap_sources
    app.write_roles = write_roles
    return load_roles, open_preferences, preferences, save_preferences, save_role
