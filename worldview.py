"""The world map's page. Each visit keeps its own callbacks."""
import panelpages
import errlog
import gamemaps
import gathering
import maplayers
import outdoor
import tkinter as tk
from tkinter import ttk
import ownfiles
from snapshot import worker_view


class WorldView:
    """One visit to the world map, including its worker and navigation callbacks."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, continent=None, who=None):
        self.continent = continent
        self.who = who
        import worldmap
        self.atlas = worldmap
        self.players = [self.tab.app.dungeons_tab.index.EVERYONE] + self.tab.app.who.visible()
        self.who = self.who if self.who in self.players else self.tab.app.dungeons_tab.index.EVERYONE
        title = self.atlas.NAMES.get(self.continent, "World map")
        self.stack = self.tab.app.panel.nav["stack"]
        if self.stack and self.stack[-1][0][:2] == ("world", self.continent):
            self.stack.pop()  # changing player or rechecking the level cap replaces this page
        self.text = self.tab.app.panel.detail_window(("world", self.continent, self.who), title, lambda: self.tab.open_world(self.continent, self.who),
                                                         after=panelpages.in_place)
        if self.text is None:
            return
        self.visit = self.tab.app.panel.nav["visit"]
        self.style = self.tab.map_style()
        self.above = self.tab.zone_above()
        self.row = dict(self.tab.app.by_name.get(self.who) or {})
        self.saved_nodes = self.tab.app.loaded.get("gathering", {})
        self.kinds = gathering.selection(self.tab.app.settings, "world", self.tab.app.prof_rows.get(self.who), gathering.available(self.saved_nodes))
        self.enabled = maplayers.layers(self.tab.app.settings, "world", self.kinds)
        self.pins = self.tab.chart_characters(self.enabled)
        self.cache = self.tab.zone_state.setdefault("atlas", {})  # replaced on account refresh
        self.heading = [(title, "head")]
        if self.continent is not None:
            self.heading.append(("   ↑ World map", "link", ("call", lambda: self.tab.up_to(None, self.who))))
        self.heading.append(("\n", None))
        self.tab.app.panel.rich_text(self.text, self.heading + [("Drawing map…", "dim")])
        self.text.update_idletasks()
        self.width = min(600, max(260, self.text.winfo_width() - 35))

        self.door_lines = {}

        self.player = self.mode = None
        reference = self.tab.app.reference
        self.quests = reference.plan, worker_view(reference.zones) if reference.zones else None
        self.tab.map_task(self.work, self.show, self.visit)

    def active(self):
        return self.visit.active()

    def work(self):
        if "reader" not in self.cache:
            self.cache["reader"] = self.atlas.Atlas(self.tab.game_addons, *self.quests)
        atlas = self.cache["reader"]
        zones = atlas.zones(self.who, self.row, self.above)
        if "gathering" in self.enabled:
            from dataclasses import replace
            zones = {mid: replace(z, skills=gathering.ranges(mid, self.saved_nodes, short=True, kinds=self.kinds))
                     for mid, z in zones.items()}
        art = None
        if self.style == "game" and self.tab.game_addons:
            try:
                art = gamemaps.local(self.tab.game_addons, ownfiles.HERE).continent
            except Exception:
                errlog.note()
        recorded = atlas.plan and self.who in atlas.plan.completed
        return self.atlas.render(atlas, self.continent, zones, self.width, self.style, art, self.pins, self.enabled), zones, recorded

    def choose(self, target):
        if not self.active() or not target:
            return
        kind, value = target
        if kind == "character":
            self.tab.app.who.choose_character(value.name, follow=False)
            self.tab.app.characters_tab.select_character_row(value.name)
            self.tab.open_world(self.continent, value.name)
        elif kind == "continent":
            self.tab.open_world(value, self.who)
        elif kind == "zone":
            self.tab.open_outdoor(zone=outdoor.ZONES[value][0], who=self.who)
        elif len(value) == 1:
            self.tab.app.links.open_dungeon(*value[0], who=self.who)
        else:
            # Shared entrances (including wings) have individual links below.
            start = self.door_lines[tuple(value)]
            self.text.tag_remove("door_choice", "1.0", "end")
            self.text.tag_add("door_choice", start, f"{start} + {len(value)} lines")
            self.text.yview(start)

    def change(self, _event):
        if self.active():
            chosen = self.player.get()
            if self.mode.get().lower() != self.style:
                self.tab.set_map_style(self.mode.get().lower())
            if self.continent is not None and len(self.stack) > 1 and self.stack[-2][0][:2] == ("world", None):
                self.stack[-2] = (("world", None, chosen), "World map", lambda: self.tab.open_world(None, chosen))
            self.tab.open_world(self.continent, chosen)

    def show(self, result):
        if not self.active():
            return
        if not result:
            self.tab.app.panel.rich_text(self.text, self.heading + [("Could not draw this map. Try Clean in Settings.", "dim")])
            return
        from PIL import ImageTk

        page, zones, recorded = result
        personal = self.row and any(z.count is not None for z in zones.values())
        parts = self.heading + [("\n", None)]  # character and style
        if page.style != self.style:
            note = "partly available" if page.style == "mixed" else "unavailable"
            parts.append((f"{self.style.title()} {note} · using Clean where needed\n", "dim"))
        if personal:
            for status, colour in self.atlas.COLOURS.items():
                if status != "All":
                    self.text.tag_configure(status, foreground=colour)
                    parts.append((status + "   ", status))
            parts.append(("\n", None))
        elif self.row:
            parts.append(("Quest data unavailable · estimated ranges only\n", "dim"))
        if personal and not recorded:
            parts.append(("No completion history · counts assume none done\n", "dim"))
        parts.append(("Estimated levels · recommended quest range\n", "sub"))
        if "gathering" in self.enabled:
            parts.append(("VoidGather · H Herbalism · M Mining · required skills\n", "dim"))
        image_line = 1 + sum(p[0].count("\n") for p in parts)
        parts.append(("\n", None))
        self.places(zones, image_line, parts, personal, page)

        self.tab.app.panel.rich_text(self.text, parts)
        self.text.configure(state="normal")
        self.text.tag_remove("hang", "1.0", "end")
        bar = ttk.Frame(self.text)
        self.player = ttk.Combobox(bar, width=18, values=self.players, state="readonly")
        self.player.set(self.who)
        self.player.pack(side="left", padx=(0, 6))
        self.mode = ttk.Combobox(bar, width=9, values=("Clean", "Terrain", "Game"), state="readonly")
        self.mode.set(self.style.title())
        self.mode.pack(side="left")
        if self.row:
            ttk.Label(bar, text=f"  Level {self.row['level']}").pack(side="left")
        for picker in (self.player, self.mode):
            picker.bind("<<ComboboxSelected>>", self.change)
        self.text.window_create("2.0", window=bar, pady=3)
        panel = tk.Frame(self.text, bg=self.text.cget("bg"))
        self.tab.app.panel.keep_widgets((bar, panel))
        photo = ImageTk.PhotoImage(page.image, master=self.text)
        picture = tk.Label(panel, image=photo, bd=0, highlightthickness=0)
        picture.photo = photo
        hint = "Choose a continent" if self.continent is None else "Choose a zone or ◆ entrance"
        info = tk.Label(panel, text=hint, anchor="w", bg=self.text.cget("bg"), fg=self.text.cget("fg"))
        info.place(x=0, y=0, relwidth=1)
        picture.pack(pady=(info.winfo_reqheight(), 0))

        def hover(event):
            target = page.hit(event.x, event.y)
            message = hint
            if target:
                kind, value = target
                if kind == "character":
                    message = value.hint()
                elif kind == "continent":
                    message = self.atlas.NAMES[value]
                elif kind == "zone":
                    message = zones[value].details()
                else:
                    message = " / ".join(n for n, raid in value)
            picture.configure(cursor="hand2" if target else "arrow")
            info.configure(text=message)

        picture.bind("<Motion>", hover)
        picture.bind("<Leave>", lambda e: info.configure(text=hint))
        picture.bind("<Button-1>", lambda e: self.choose(page.hit(e.x, e.y)))
        picture.bind("<MouseWheel>", lambda e: self.text.yview_scroll(-3 if e.delta > 0 else 3, "units"))
        self.tab.map_controls(panel, "world", lambda: self.tab.open_world(self.continent, self.who), self.kinds)
        self.text.window_create(f"{image_line}.0", window=panel)
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def places(self, zones, image_line, parts, personal, page):
        if self.continent is None:
            island = zones[2521]
            self.tab.app.panel.bind_atlas_link(image_line + 1, lambda: self.choose(("zone", island.mid)))
            parts.extend([(island.details(), "atlas"), ("\n", None)])
            parts.append(("Choose a continent or open the island directly.\n", None))
            if personal:
                parts.append(("\nIn range", "In range"))
                parts.append((" covers your level. ", None))
                parts.extend([("Can do", "Can do"), (" means you can earn quest XP outside "
                              "the estimated range.\n", None), ("Too high", "Too high"),
                              (" starts above your quest limit. ", None), ("No XP", "No XP"),
                              (" means no eligible XP within that limit.\n", None)])
        else:
            parts.extend([("◆ Dungeon   ", "dungeon_door"), ("◆ Raid   ", "raid_door"),
                          ("Numbered doors offer a choice.\n", "dim")])
            self.text.tag_configure("dungeon_door", foreground="#cf99ff")
            self.text.tag_configure("raid_door", foreground="#ffbd4a")
            parts.append(("Full estimates appear below. City and Sparse have no recommendation.\n", "dim"))
            if personal:
                parts.append((f"Remaining quests up to level {self.row['level'] + self.above} "
                              f"({self.who} + {self.above}). Grey means no XP in this window.\n", "dim"))
            line = 1 + sum(p[0].count("\n") for p in parts)
            for z in sorted(zones.values(), key=lambda z: z.name):
                if outdoor.ZONES[z.mid][1][0] == self.continent:
                    self.tab.app.panel.bind_atlas_link(line, lambda mid=z.mid: self.choose(("zone", mid)))
                    parts.extend([(z.details(), "atlas"),
                                  ("  " + z.status if personal else "", z.status), ("\n", None)])
                    line += 1
                    for area, parent in outdoor.PARENT_MAPS.items():
                        if z.mid == parent:
                            self.tab.app.panel.bind_atlas_link(line, lambda name=area: self.tab.open_outdoor(zone=name, who=self.who))
                            parts.append((f"   ↳ {area} · parent map\n", "atlas"))
                            line += 1
            if page.markers:
                parts.append(("\nEntrances\n", "sub"))
                line += 2
            for _, _, doors in page.markers:
                self.door_lines[tuple(doors)] = f"{line}.0"
                for name, raid in doors:
                    self.tab.app.panel.bind_atlas_link(line, lambda n=name, r=raid: self.tab.app.links.open_dungeon(n, r, who=self.who))
                    parts.extend([("◆ ", "raid_door" if raid else "dungeon_door"),
                                  (name + "\n", "atlas")])
                    line += 1
                parts.append(("\n", None))
                line += 1
