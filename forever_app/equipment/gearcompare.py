"""Gear comparison for the EquipmentTab controller."""
from __future__ import annotations
from forever_app.panel import panelpages
from forever_app.program import safefile
from forever_app.window import theme
import tkinter as tk
from typing import TYPE_CHECKING, NamedTuple
from forever_altstatus import talents
from forever_altstatus.equipment import behind, droprates, scoring
from forever_altstatus.facts import DUNGEON_HUBS, SKILL_NAMES, WEAPON_SKILL
from forever_app.window.theme import DOLL_BG, DOLL_DIM, QUALITY
from tkinter import ttk
from forever_app.online import weblinks
from forever_app.program import ownfiles

from forever_app.characters import talentpoints
from forever_app.equipment import gearplan, itemstats
from forever_app.window.pictures import ImageTk

if TYPE_CHECKING:
    from collections.abc import Callable
    from forever_app.start.appcore import App
    from forever_ui.jobs import Slot
    from forever_app.equipment.gearstate import GearState
    from typing import Any


class GearComparison:
    """EquipmentTab operations on the same window-owned state."""

    # What the Equipment tab has, and this uses.
    app: App
    _upgrade_table: Any
    role_var: tk.StringVar
    planner: GearState
    upgrade_details: dict
    art: dict
    hover: dict
    custom_weights: dict
    upgrades: Slot
    person: str | None
    NO_ROLE: str
    STAT_NAMES: dict
    STAT_ORDER: list
    WEIGHT_EXTRA: dict
    rescore_all: Callable
    show_character: Callable
    find_upgrades: Callable

    def load_raw_roles(self):
        if "roles" in self.app.saving.pending_writes:
            return self.app.saving.pending_writes["roles"][0]
        return safefile.load(ownfiles.ROLES_FILE)

    def write_roles(self, data):
        return self.app.saving.persist("roles", data, lambda raw: safefile.write_json(ownfiles.ROLES_FILE, raw))

    def load_roles(self):
        """{name shown: role, "_second": {name shown: role}} from the file,
        which keeps them by character GUID."""
        raw = self.load_raw_roles()
        mine, _rest = self.app.who.by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        second, _rest2 = self.app.who.by_label(raw.get("_second") or {})
        mine["_second"] = {who: role for who, role in second.items() if role is not None}
        return mine

    def save_role(self, who, role, second=False):
        """The role picked for a character; second=True for the second role
        (kept under "_second", so older files still read)."""
        raw = self.load_raw_roles()
        firsts, rest = self.app.who.by_label({k: v for k, v in raw.items() if not k.startswith("_")})
        seconds, rest2 = self.app.who.by_label(raw.get("_second") or {})
        if second:
            if role and role != self.NO_ROLE:
                seconds[who] = role
            else:
                seconds[who] = None  # An explicit clear outranks a retained legacy alias.
        else:
            firsts[who] = role
        roles = {k: v for k, v in raw.items() if k.startswith("_")}
        roles.update(self.app.who.by_key(firsts, rest))
        roles["_second"] = self.app.who.by_key(seconds, rest2)
        return self.write_roles(roles)

    def preferences(self, who):
        rules = (self.load_raw_roles().get("_prefs") or {}).get(self.app.who.char_key(who))
        return rules if isinstance(rules, dict) else {}

    def save_preferences(self, who, rules):
        raw = self.load_raw_roles()
        raw.setdefault("_prefs", {})[self.app.who.char_key(who)] = rules
        return self.write_roles(raw)

    def open_preferences(self, who):
        if who not in self.app.by_name:
            return
        from forever_app.equipment import gearprefs
        owner = self.app.who.char_key(who)
        text = self.app.panel.detail_window(("preferences", owner), "Preferences", lambda: self.open_preferences(who),
                                               after=panelpages.keep)
        if text is None:
            return

        def apply_rules(rules):
            if who not in self.app.by_name or self.app.who.char_key(who) != owner:
                self.app.panel.close_drawer()
                return
            self.save_preferences(who, rules)
            checked = [key for key in self.planner.results if key[0] == who]
            for key in checked:
                del self.planner.results[key]
            self.app.dungeons_tab.loot.sync_dungeon_scores()
            self.app.panel.close_drawer()
            if self.picked_character() == who:
                self.show_character(who)
            if checked and self.upgrades.owner is None:
                self.find_upgrades(who)

        row = self.app.by_name[who]
        self.app.panel.rich_text(text, [("Preferences for %s\n" % who, "head"),
                         ("Prefer keeps %.0f%% of the gain for other items. Strict hides them. "
                          "Leave types unticked for any type. Off hand applies with a one-hander.\n"
                          % (100 * gearplan.PREFERENCE_FACTOR), "dim")])
        self.app.panel.keep_widgets(gearprefs.panel(text, self.preferences(who), row["class"], row["level"],
                                            apply_rules))

    def picked_character(self):
        """Who the tab is showing. The picker at the top may have moved on while another tab is open."""
        return self.person

    @staticmethod
    def weapon_skill(info):
        """The skill line a weapon needs, or None for anything else."""
        return WEAPON_SKILL.get((info.get("type"), info.get("slot") == "twohand"))

    def worn_skill(self, who, item):
        """(words, whether it holds them back) for a worn weapon: ("Maces 46/180", True). None when it isn't known."""
        info = itemstats.described(item["item_id"], self.art["cache"], self.planner.itemdb)
        skill = self.weapon_skill(info)
        rank, top = (self.app.skills.get(who) or {}).get(skill, (None, None))
        if skill is None or not rank or not top:
            return None
        return "%s %d/%d" % (SKILL_NAMES[skill], rank, top), behind.unpractised(rank, top) and self.fights_with(who, info)

    def fights_with(self, who, info):
        """Whether either of their roles hits with this weapon. Others wear it for its stats, and skill with it is nothing to them."""
        cls = self.app.by_name[who]["class"]
        roles = {self.role_for(who, cls), self.role2_for(who, cls)} - {None}
        return any(scoring.fights_with(info, gearplan.ROLE_WEIGHTS.get(cls, {}).get(role) or scoring.CASTER) for role in roles)

    def weapon_doubt(self, who, info):
        """Why they can't make the most of a weapon yet: in a word or two, and in full. ("low skill", "Axes 1/65") or None."""
        mine, skill = self.app.skills.get(who), self.weapon_skill(info)
        if not mine or skill is None:
            return None
        if skill not in mine:
            return "untrained", "%s not trained" % SKILL_NAMES[skill]
        rank, top = mine[skill]
        if top and behind.unpractised(rank, top) and self.fights_with(who, info):
            return "low skill", "%s %d/%d" % (SKILL_NAMES[skill], rank, top)
        return None

    def places_from(self, rows, by_zone=False, both_hands=False):
        """Where to go: each quest, dungeon, raid or craft (or, by_zone, each
        zone's quests together), with the best gain per slot it offers."""
        found = {}
        for r in rows:
            if not r.get("best", True) and not both_hands:
                continue                      # one item can't fill both hands
            for s in r["sources"]:
                if s["kind"] in ("worn", "held", "auction"):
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

    def source_text(self, s):
        if s["kind"] == "worn":
            return "Worn now"
        if s["kind"] == "held":
            return "Yours: in " + self.app.held.place(s)
        if s["kind"] == "auction":
            return "Auction house: %s" % theme.money(s["price"])
        if s["kind"] == "crafted":
            if s.get("known", True):
                return "Crafted: %s (%s)" % (s["prof"], s["who"])
            return "Learn: %s %d (%s has %d)" % (s["prof"], s["skill"], s["who"], s["have"])
        if s["kind"] in ("dungeon", "raid"):
            return "%s - %s%s" % (s["name"], s["boss"], droprates.words(s))
        where = " - %s" % s["zone"] if s.get("zone") else ""
        return "%s: %s [%d]%s" % ("Dungeon quest" if s.get("dungeon") else "Quest",
                                  s["name"], s["level"], where)

    def role_for(self, who, cls):
        """The role picked for this character, else the one their talents are for, else the class default."""
        roles = gearplan.roles_for(cls)
        role = self.load_roles().get(who)
        return role if role in roles else talents.role(cls, talentpoints.of(self.app, who).trees) or gearplan.DEFAULT_ROLE.get(cls, roles[0])

    def role_reason(self, who, cls):
        """Where that role comes from, in words that follow its name."""
        trees, roles = talentpoints.of(self.app, who).trees, gearplan.roles_for(cls)
        if len(roles) < 2:
            return "the only one for a %s." % cls
        if self.load_roles().get(who) in roles:
            return "picked by you."
        found = "from their talents: " + talents.spread(cls, trees) if talents.role(cls, trees) else "the usual one for a %s" % cls
        return found + ". Pick another in the Role box and it stays."

    def role2_for(self, who, cls):
        """The second role picked for this character (e.g. Restoration next to
        Elemental), or None."""
        role = (self.load_roles().get("_second") or {}).get(who)
        return role if role in gearplan.roles_for(cls) and role != self.role_for(who, cls) \
            else None

    def stat_lines(self, info, slot):
        """What an item is and gives, from the figures we know, when Wowhead's own words aren't saved."""
        lines = [" ".join(x for x in (info.get("type"), slot) if x)]
        if info.get("dps"):
            lines.append("%.1f damage per second%s" % (
                info["dps"], ", speed %.2f" % info["speed"] if info.get("speed") else ""))
        lines += ["+%g %s" % (value, self.STAT_NAMES.get(stat, stat))
                  for stat, value in sorted((info.get("stats") or {}).items())
                  if value and stat != "school"]      # shown per school instead
        if info.get("req"):
            lines.append("Requires level %d" % info["req"])
        return [line for line in lines if line]

    def upgrade_lines(self, iid):
        r, notes, sources, rep_text, pct = self.upgrade_details[iid]
        info = r["info"]
        cached = (self.art["cache"] or {}).get(str(r["item"])) or {}
        lines = [self.app.panel.item_name(r["item"])]
        if len(cached.get("lines") or []) > 1:
            lines += self.app.panel.tidy_tooltip(cached["lines"][1:])   # Wowhead's own tooltip text
        else:
            lines += self.stat_lines(info, r["slot"])
        lines.append("")
        lines.append("Upgrade: +%.1f points%s over %s" % (r["gain"], pct, rep_text))
        lines += notes
        who = self.picked_character()
        skill = WEAPON_SKILL.get((info.get("type"), info.get("slot") == "twohand"))
        if who and skill and skill not in (self.app.skills.get(who) or {}) and self.app.skills.get(who):
            hint = self.app.routes.weapon_hint(who, skill)
            if hint:
                lines.append(hint)
        lines.append("From:")
        lines += ["  " + self.source_text(s) for s in sources]
        lines.append("Double-click for the item's Wowhead page")
        return lines

    def upgrade_hover(self, event):
        iid = self._upgrade_table.tree.identify_row(event.y)
        if iid == self.hover["row"]:
            return
        self.hover["row"] = iid
        self.app.tooltip.hide()
        if iid in self.upgrade_details:
            r = self.upgrade_details[iid][0]
            self.app.tooltip.show(event, self.upgrade_lines(iid),
                     QUALITY.get((self.art["cache"].get(str(r["item"])) or {}).get("quality"),
                                 theme.WHITE))

    def upgrade_leave(self, _event=None):
        self.hover["row"] = None
        self.app.tooltip.hide()

    def upgrade_open(self, _event=None):
        picked = self._upgrade_table.tree.focus()
        if picked in self.upgrade_details:
            import webbrowser
            webbrowser.open(weblinks.WOWHEAD_ITEM_PAGE % self.upgrade_details[picked][0]["item"])

    def compare_selected(self, _event=None, picked=None):
        """Compare the selected upgrades with what each would replace: one
        column per item, equipped first, stat by stat. One or two upgrades
        for one slot fit in the details panel; more get a window."""
        if picked is None:              # from a menu: a fresh start in the panel
            picked = [i for i in self._upgrade_table.tree.selection() if i in self.upgrade_details]
            self.app.panel.nav["stack"].clear()
        picked = [i for i in picked if i in self.upgrade_details]
        if not picked:
            return
        who = self.picked_character()
        gear = (self.app.equipment.get(who) or {}).get("slots", {})
        columns = []
        seen_slots = []
        for iid in picked:
            r = self.upgrade_details[iid][0]
            if r["slot_id"] not in seen_slots:
                seen_slots.append(r["slot_id"])
        for sid in seen_slots:
            worn = gear.get(sid)
            sample = next(self.upgrade_details[i][0] for i in picked
                          if self.upgrade_details[i][0]["slot_id"] == sid)
            columns.append(Column.worn(worn, sample))
            for iid in picked:
                r, name, sources, rep_text, pct = self.upgrade_details[iid]
                if r["slot_id"] != sid:
                    continue
                label = self.app.panel.item_name(r["item"]) + (" (not your preference)" if r.get("not_preferred") else "")
                cached = (self.art["cache"] or {}).get(str(r["item"])) or {}
                columns.append(Column.upgrade(label, r, self.source_text(sources[0]) if sources else "",
                                              cached.get("quality")))

        self.compare_view(who, columns, ("compare", who, tuple(picked)),
                     lambda: self.compare_selected(picked=list(picked)), self.role_var.get())

    def compare_view(self, who, columns, key, reopen, role, intro=None, panel_max=3):
        """The stat-by-stat grid for `columns` (worn item first in each slot):
        in the details panel for up to three, else in a window. `intro` is
        rich text shown above the grid in the panel."""
        return ComparisonGrid(self).run(who, columns, key, reopen, role, intro, panel_max)

    def write_weights(self, saved):
        result = gearplan.save_custom_weights(ownfiles.HERE, saved)
        if result is False:
            return False
        self.custom_weights["saved"] = result
        return True

    def open_weights(self, _event=None):
        who = self.picked_character()
        cls = (self.app.by_name.get(who) or {}).get("class") or "Warrior"
        win = self.app.layout.child_window("Stat weights", "weights")
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        ttk.Label(top, text="Class:").pack(side="left")
        cls_var = tk.StringVar(value=cls)
        ttk.Combobox(top, textvariable=cls_var, state="readonly", width=10,
                     values=sorted(gearplan.DEFAULT_WEIGHTS)).pack(side="left", padx=6)
        ttk.Label(top, text="Role:").pack(side="left", padx=(10, 0))
        role_box_var = tk.StringVar(value=self.role_for(who, cls) if who else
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
            order = self.STAT_ORDER + list(self.WEIGHT_EXTRA)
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
                ttk.Label(grid, text=self.STAT_NAMES.get(key) or self.WEIGHT_EXTRA.get(key, key)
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
            self._save_weights(cls_var, role_box_var, entries, draw)

        def reset():
            c, r = cls_var.get(), role_box_var.get()
            saved = self.custom_weights["saved"]
            (saved.get(c) or {}).pop(r, None)
            if self.app.saving.persist("weights", saved, self.write_weights):
                self.app.say("%s %s weights back to the defaults." % (r, c))
            self.rescore_all()
            draw()

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=save).pack(side="left")
        ttk.Button(buttons, text="Back to defaults", command=reset).pack(side="left", padx=6)
        ttk.Button(buttons, text="Close", command=win.destroy).pack(side="right")
        cls_var.trace_add("write", lambda *_: draw())
        role_box.bind("<<ComboboxSelected>>", lambda e: draw())
        draw()

    def _save_weights(self, cls_var, role_box_var, entries, draw):
        c, r = cls_var.get(), role_box_var.get()
        values = {}
        for key, var in entries.items():
            try:
                values[key] = float(var.get() or 0)
            except ValueError:
                self.app.say("'%s' isn't a number: not saved." % var.get())
                return
        saved = self.custom_weights["saved"]
        saved.setdefault(c, {})[r] = values
        if self.app.saving.persist("weights", saved, self.write_weights):
            self.app.say("Saved the %s %s weights." % (r, c))
        self.rescore_all()
        draw()


class Column(NamedTuple):
    """One item in the comparison. The item worn now has no gain."""
    name: str
    info: dict
    points: float
    gain: float | None
    source: str
    slot: int
    item: int | None
    quality: int | None

    @classmethod
    def worn(cls, worn, r):
        """What the upgrade `r` would replace: `worn` is None for an empty slot."""
        worn = worn or {"name": "(empty)", "item_id": None, "quality": None}
        return cls(worn["name"], r.get("replaces_info") or {}, r.get("base", 0), None, "Worn now", r["slot_id"],
                   worn["item_id"], worn["quality"])

    @classmethod
    def upgrade(cls, name, r, source, quality):
        return cls(name, r.get("info") or {}, r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"], source,
                   r["slot_id"], r["item"], quality)


class ComparisonGrid:
    """Render and resize a single equipment comparison."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, who, columns, key, reopen, role, intro=None, panel_max=3):
        self.columns = columns
        self.role = role
        self.in_panel = len(self.columns) <= panel_max
        LEGEND = ("Green is more than the worn item it would replace, red is less, "
                  "yellow is the same. Role weights give the "
                  "raw item score. Ranked gain includes hand moves and preferences. "
                  "Stats: foreverbuilds item database, or Wowhead's "
                  "tooltip.")
        if self.in_panel:
            text = self.tab.app.panel.detail_window(key, "Compare", reopen, after=panelpages.check_again("Find upgrades"))
            if text is None:
                return
            self.tab.app.panel.rich_text(text, intro or [("Compare for %s\n" % who, "head")])
        else:
            win = self.tab.app.layout.child_window("Compare - %s" % who)
            win.configure(bg=DOLL_BG)
            self.tab.compare_windows.append(win)
        self.UP, self.DOWN, self.SAME = theme.GOOD, theme.BAD, theme.GOLD     # increase / decrease / same
        self.TEXT, self.DIM = theme.TEXT, DOLL_DIM

        self.keys = [k for k in ["dps", "speed"] + self.tab.STAT_ORDER
                if any(self.stat(c.info, k) for c in self.columns)]
        self.keys += sorted({k for c in self.columns for k in (c.info.get("stats") or {})
                        if k not in self.keys and k != "school" and self.stat(c.info, k)})

        # A grid of labels rather than a table, so every cell can have its own
        # colour: each upgrade's figure is green above, red below and yellow
        # level with the worn item it would replace.
        if self.in_panel:
            self.canvas = None
            self.grid = tk.Frame(text, bg=DOLL_BG, pady=4)
            text.configure(state="normal")
            text.window_create("end", window=self.grid)
            text.insert("end", "\n\n" + LEGEND + "\n", ("dim",))
            text.configure(state="disabled")
        else:
            outer = tk.Frame(win, bg=DOLL_BG)
            outer.pack(fill="both", expand=True)
            self.canvas = tk.Canvas(outer, bg=DOLL_BG, highlightthickness=0)
            xbar = ttk.Scrollbar(outer, orient="horizontal", command=self.canvas.xview)
            self.canvas.configure(xscrollcommand=xbar.set)
            self.canvas.pack(side="top", fill="both", expand=True)
            xbar.pack(side="bottom", fill="x")
            self.grid = tk.Frame(self.canvas, bg=DOLL_BG, padx=10, pady=10)
            self.canvas.create_window(0, 0, window=self.grid, anchor="nw")

        self.draw()
        if self.in_panel:
            return
        win.draw = self.draw
        tk.Label(win, bg=DOLL_BG, fg=self.DIM, padx=10, pady=6, justify="left",
                 wraplength=640, anchor="w", text=LEGEND).pack(fill="x")
        win.update_idletasks()
        win.geometry("%dx%d" % (min(self.grid.winfo_reqwidth() + 24,
                                    self.tab.app.root.winfo_screenwidth() - 80),
                                min(self.grid.winfo_reqheight() + 90,
                                    self.tab.app.root.winfo_screenheight() - 120)))
        # Fetch any missing icons; the window fills them in as they arrive.
        missing = [c.item for c in self.columns if c.item and self.tab.icon_for(c.item) is None]
        if missing and ImageTk and self.tab.app.internet.auto_var.get():
            self.tab.app.downloads.run_fetch(missing, True, False)

    def stat(self, info, key):
        if key == "dps":
            return info.get("dps") or 0
        if key == "speed":
            return info.get("speed") or 0
        return (info.get("stats") or {}).get(key) or 0

    def fmt(self, v):
        return ("%.2f" % v).rstrip("0").rstrip(".") if v else "0"

    def draw(self):
        for child in self.grid.winfo_children():
            child.destroy()
        line = 0

        def cell(row, col, text, fg=self.TEXT, bold=False, anchor="e", **grid_opts):
            label = tk.Label(self.grid, text=text, bg=DOLL_BG, fg=fg, anchor=anchor,
                             justify="center" if anchor == "center" else "left",
                             font=theme.font(0, bold),
                             wraplength=(105 if len(self.columns) <= 3 else 76) if self.in_panel else
                             (190 if anchor == "center" else 0))
            label.grid(row=row, column=col, sticky="ew",
                       padx=(4 if len(self.columns) <= 3 else 2) if self.in_panel else 8,
                       pady=1, **grid_opts)
            return label

        # Headings: icon, name in its quality colour, worn or not.
        for n, c in enumerate(self.columns, 1):
            colour = QUALITY.get(c.quality, theme.WHITE)
            photo = self.tab.icon_for(c.item) if c.item else None
            if photo is not None:
                box = tk.Label(self.grid, image=photo, bg=theme.ICON_BG, bd=0,
                               highlightbackground=colour, highlightthickness=2)
                box.image = photo
            else:
                box = tk.Frame(self.grid, bg=theme.ICON_BG, highlightbackground=colour,
                               highlightthickness=2, width=30, height=30)
            box.grid(row=0, column=n, pady=(0, 4))
            cell(1, n, c.name, fg=colour, bold=True, anchor="center")
            cell(2, n, "worn now" if c.gain is None else "upgrade", fg=self.DIM,
                 anchor="center")
        line = 3

        def section(title):
            nonlocal line
            tk.Frame(self.grid, bg=theme.BORDER, height=1).grid(
                row=line, column=0, columnspan=len(self.columns) + 1, sticky="ew",
                pady=(8, 2))
            line += 1
            cell(line, 0, title, fg=self.DIM, bold=True, anchor="w")
            line += 1

        def plain(label, values):
            nonlocal line
            cell(line, 0, label, anchor="w")
            for n, v in enumerate(values, 1):
                cell(line, n, v, fg=self.DIM)
            line += 1

        def compared(label, value_of, as_text=self.fmt, coloured=True, places=2):
            """One row: worn columns plain, upgrade columns coloured
            against the worn item in the same slot. A slot where nothing
            has the stat stays blank rather than showing rows of zeros."""
            nonlocal line
            cell(line, 0, label, anchor="w")
            for n, c in enumerate(self.columns, 1):
                v = value_of(c)
                if not any(value_of(e) for e in self.columns if e.slot == c.slot):
                    cell(line, n, "")
                    continue
                if c.gain is None:
                    cell(line, n, as_text(v))
                    continue
                base = next(value_of(e) for e in self.columns
                            if e.gain is None and e.slot == c.slot)
                diff = round(v - base, places)
                text = as_text(v) if not diff else "%s (%+g)" % (as_text(v), diff)
                fg = self.TEXT if not coloured else self.UP if diff > 0 else \
                    self.DOWN if diff < 0 else self.SAME
                cell(line, n, text, fg=fg)
            line += 1

        section("Item")
        plain("Slot", [gearplan.SLOT_LABEL.get(c.slot, "") for c in self.columns])
        plain("Type", [c.info.get("type") or "" for c in self.columns])
        plain("Requires level", [str(c.info.get("req") or "") for c in self.columns])
        plain("Source", [c.source for c in self.columns])
        if any(c.info.get("random") for c in self.columns):
            plain("Random bonus", ["yes, not counted" if c.info.get("random")
                                   else "" for c in self.columns])
        section("Stats")
        for key in self.keys:
            label = {"dps": "Damage per second", "speed": "Speed"}.get(
                key, self.tab.STAT_NAMES.get(key, key))
            # Speed is neither better nor worse in itself, so it isn't coloured.
            compared(label, lambda c, k=key: self.stat(c.info, k),
                     coloured=key != "speed")
        section("Score for %s" % self.role)
        plain("Item points", ["%.1f" % c.points for c in self.columns])
        plain("Ranked gain", ["" if c.gain is None else "%+.1f" % c.gain for c in self.columns])
        self.grid.update_idletasks()
        if self.canvas is not None:
            self.canvas.configure(scrollregion=(0, 0, self.grid.winfo_reqwidth(),
                                           self.grid.winfo_reqheight()),
                             height=self.grid.winfo_reqheight())
