"""Gear results for the EquipmentTab controller."""
from __future__ import annotations
from typing import TYPE_CHECKING
from gearsearch import GearSearch
import panelpages
from copy import deepcopy
import datetime as dt
import itemstats
import network
import os
import threading
import theme
import tkinter as tk
from tkinter import font as tkfont
from collections import defaultdict
from functools import partial
import ownfiles

from forever_altstatus.equipment import forsale
import gearplan
import heldgear
import wowhead


ROOMY = 620                 # the width, in 96 dpi pixels, from which the list also shows Replaces
_database_update = threading.Lock()

if TYPE_CHECKING:
    from collections.abc import Callable
    from tkinter import ttk
    from appcore import App
    from forever_ui.jobs import Slot
    from typing import Any


class GearResults:
    """EquipmentTab operations on the same window-owned state."""

    # What the Equipment tab has, and this uses.
    app: App
    _upgrade_table: Any
    places_tab: Any
    upgrade_note: ttk.Label
    upgrade_button: ttk.Button
    place_text: tk.Text
    role_pick: ttk.Combobox
    role2_pick: ttk.Combobox
    role_var: tk.StringVar
    role2_var: tk.StringVar
    slot_var: tk.StringVar
    source_var: tk.StringVar
    ahead_var: tk.IntVar
    by_zone_var: tk.BooleanVar
    planner: dict
    upgrade_details: dict
    place_rows: dict
    upgrade_view: dict
    tried: set
    upgrades: Slot
    NO_ROLE: str
    DATA_NOTE: str
    SOURCE_KINDS: dict
    picked_character: Callable
    role_for: Callable
    role2_for: Callable
    save_role: Callable
    places_from: Callable
    source_text: Callable
    in_equipment: Callable
    preferences: Callable
    skill_note: Callable

    def rescore_all(self):
        """New weights: drop the old scores, re-score whoever is showing."""
        self.planner["results"].clear()
        self.planner["sale"].clear()
        self.app.dungeons_tab.loot.sync_dungeon_scores()
        who = self.picked_character()
        if who:
            self.show_upgrades(who)
            self.find_upgrades()

    def layout_upgrade_columns(self, one_slot):
        """With one slot picked, Slot and Replaces would say the same thing on
        every row, so hide them and share their room out. A narrow list leaves
        Replaces to the details, so that the names and places can be read."""
        tree = self._upgrade_table.tree
        two = self.upgrade_view["two"]
        total = max(tree.winfo_width(), 420) - 4
        roomy = total >= self.app.layout.px(ROOMY)
        shown = ["Upgrade", "Req", "Gain"] + (["2nd role"] if two else []) + ["Source"]
        if not one_slot:
            shown = ["Slot"] + shown + (["Replaces"] if roomy else [])
        tree.configure(displaycolumns=shown)
        fixed = {name: tree.column(name, "minwidth") for name in ("Req", "Gain")}
        if two:
            fixed["2nd role"] = 78
        if one_slot:
            share = {"Upgrade": 0.45, "Source": 0.55}
        else:
            fixed["Slot"] = tkfont.Font(font=theme.font(0)).measure("Main Hand") + 12
            share = {"Upgrade": 0.48, "Source": 0.52} if not roomy else {"Upgrade": 0.34, "Source": 0.36, "Replaces": 0.30}
        spare = total - sum(fixed.values())
        for column, width in fixed.items():
            tree.column(column, width=width)
        for column, part in share.items():
            tree.column(column, width=int(spare * part))

    def show_upgrades(self, who):
        self._upgrade_table.clear()
        self.upgrade_details.clear()
        self.places_tab.clear()
        self.place_rows.clear()
        self.app.panel.rich_text(self.place_text, [("Select a place under Where to go to see why it is worth "
                         "going: the upgrades there and, for quests, the quests that "
                         "give them and the XP on offer. Double-click a place for "
                         "all of it in the details panel. Click an item or a quest for its "
                         "details.\n\n", ""), (self.DATA_NOTE, "dim")])
        row = self.app.by_name.get(who)
        if not row:
            return
        cls = row["class"]
        self.role_pick.configure(values=gearplan.roles_for(cls))
        role = self.role_for(who, cls)
        self.role_var.set(role)
        role2 = self.role2_for(who, cls)
        self.role2_pick.configure(values=[self.NO_ROLE] + [r for r in gearplan.roles_for(cls)
                                                 if r != role])
        self.role2_var.set(role2 or self.NO_ROLE)
        self.upgrade_view["two"] = bool(role2)
        self.layout_upgrade_columns(self.slot_var.get() != "All slots")
        ahead = self.levels_ahead()
        done = self.planner["results"].get((who, role, ahead))
        if not done:
            self.upgrade_note.configure(text=self.not_checked(who, row["level"] + ahead))
            return
        all_rows, places, stamp = self.sold_or_found((who, role, ahead), done)
        # A second role: its gain for each item, and items only it wants.
        second, gain2, all_rows = self._second_role(who, role2, ahead, all_rows)

        target, slot, all_rows, rows, places = self.visible_upgrades(who, all_rows)
        self._show_gear_rows(rows, who, gain2, role2)

        self._show_source_rows(places)

        self._upgrade_table.descending["Gain"] = False
        self._upgrade_table.sort("Gain")
        if target is not None:
            self.reveal_item(target)
            self.target = None
        self.places_tab.descending["Total gain"] = False
        self.places_tab.sort("Total gain")
        self.layout_upgrade_columns(slot != "All slots")
        shown = ("the best 5 per slot" if slot == "All slots"
                 else "the top %d for %s" % (len(rows), slot))
        if slot != "All slots" and rows:
            shown += ", replacing %s" % (
                (self.app.equipment.get(who, {}).get("slots", {}).get(rows[0]["slot_id"]) or
                 {}).get("name", "nothing")
                if slot not in ("Finger", "Trinket") else "the weaker one")
        note = ("%d upgrades for %s as %s up to level %d (showing %s), checked %s. "
                % (len({r["item"] for r in all_rows}), who, role, row["level"] + ahead, shown, stamp))
        if self.planner.get("obj") is not None and who not in self.planner["obj"].completed:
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
            note = "Nothing up to level %d beats what %s wears%s as %s, checked %s. " % (
                row["level"] + ahead, who,
                "" if slot == "All slots" else " in %s" % slot, role, stamp)
        import gearprefs
        note = gearprefs.empty_hint(self.preferences(who), slot, rows, cls, row["level"]) + note
        self.upgrade_note.configure(text=note + self.last_words(who, (who, role, ahead)))

    def at_auction(self):
        return self.SOURCE_KINDS.get(self.source_var.get()) == "auction"

    def sold_or_found(self, key, done):
        """What is for sale is a list of its own: it would crowd out what can be earned."""
        return (self.planner["sale"].get(key, []), done[1], done[2]) if self.at_auction() else done

    def last_words(self, who, key):
        purse = theme.money(heldgear.purse(self.app, who))
        if self.at_auction():
            return ("These were listed in this week's Auctionator scans at a price within the %s that %s and the characters "
                    "who can send them gold hold. Random bonuses are not counted." % (purse, who))
        text = "Quests already done are left out; quest prerequisites are not checked."
        count = len({r["item"] for r in self.planner["sale"].get(key, ())})
        return text + (" %d for sale within %s: choose Auction house under Source." % (count, purse) if count else "")

    def show_upgrades_again(self, who):
        """New details came in: fill the list again and leave the reader where they were."""
        table = self._upgrade_table
        picked = {self.upgrade_details[iid][0]["item"] for iid in table.tree.selection() if iid in self.upgrade_details}
        top = table.tree.yview()[0]
        self.show_upgrades(who)
        table.tree.selection_set([iid for iid, found in self.upgrade_details.items() if found[0]["item"] in picked])
        table.tree.yview_moveto(top)

    def visible_upgrades(self, who, all_rows):
        target = self.target[1] if self.target and self.target[0] == who else None
        match = None if target is None else next((r for r in all_rows if r["item"] == target), None)
        if match:
            self.slot_var.set(match["slot"])
            self.source_var.set("All sources")
        kind = self.SOURCE_KINDS.get(self.source_var.get())

        all_rows = self._filter_sources(kind, all_rows)

        slot = self.slot_var.get()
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
            places = self.places_from(main_rows, self.by_zone_var.get())
        else:
            places = self.places_from([r for r in main_rows if r["slot"] == slot],
                                 self.by_zone_var.get(), both_hands=True)
        if match and match not in rows:
            rows = rows[:19] + [match]
        return target, slot, all_rows, rows, places

    def reveal_item(self, item):
        tree = self._upgrade_table.tree
        for iid, (row, *_) in self.upgrade_details.items():
            if row["item"] == item:
                tree.selection_set(iid)
                tree.focus(iid)
                tree.see(iid)
                return
        self.app.say("Item %s is not in the current upgrades." % item)

    def hit_where(self, s, with_zone=False):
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
        return self.source_text(s)

    def open_place(self, _event=None):
        """The place's details in the details panel, with
        every upgrade and quest listed."""
        p = self.place_rows.get(self.places_tab.tree.focus())
        who = self.picked_character()
        if not p or not who:
            return
        self.show_place_details(p, who)

    def show_place_details(self, p, who):
        text = self.app.panel.detail_window(("place", who, p["label"]), p["label"],
                             lambda: self.show_place_details(p, who),
                             after=panelpages.check_again("Find upgrades"))
        if text is not None:
            self.app.panel.rich_text(text, self.place_parts(p, who, 99, 999))

    def place_name(self, p, who, style=""):
        """The place's name, with each dungeon, zone and quest in it a link."""
        links, kind = self.app.links, p["kind"]
        if kind in ("dungeon", "raid"):
            return [links.instance(p["name"], p["name"], style, who=who, page="upgrades")]
        if kind == "route":
            parts = []
            for hub in p.get("zones") or ():
                parts += [links.place(hub, hub, style, who), (" + ", style)]
            name = p["detail"]["name"]
            parts.append(links.instance(name, name, style, who=who, page="upgrades"))
            return parts if parts[1:] else parts + [(" + its quests", style)]
        if kind == "zone":
            return [links.place(p["name"], p["name"], style, who, page="quests")]
        if kind == "quest":
            zone = p["detail"].get("zone")
            return [links.source(p["name"], p["detail"], who, style)] + ([
                (" - ", style), links.place(zone, zone, style, who, page="quests", quest=p["detail"].get("id"))]
                if zone else [])
        return [(p["label"], style)]

    def go_to_place(self, iid):
        """A double-click: the last link in the place's name, which is the dungeon of a route."""
        p, who = self.place_rows.get(iid), self.picked_character()
        links = [part[2] for part in self.place_name(p, who) if len(part) > 2] if p and who else []
        if links:
            self.app.panel.open_link(links[0] if p["kind"] == "quest" else links[-1])

    def place_menu(self, iid):
        p, who = self.place_rows.get(iid), self.picked_character()
        if not p or not who:
            return []
        return [("Details", self.open_place)] + [
            ("Open " + part[0], partial(self.app.panel.open_link, part[2])) for part in self.place_name(p, who) if len(part) > 2]

    def source_menu(self, iid):
        """The dungeons and quests an upgrade comes from."""
        links = [self.app.links.source(s["boss"] + " in " + s["name"] if s.get("boss") else s.get("name", ""), s,
                                       self.picked_character()) for s in self.upgrade_details[iid][2][:4]]
        return [("Open " + part[0], partial(self.app.panel.open_link, part[2])) for part in links if len(part) > 2]

    def place_parts(self, p, who, per_slot, max_quests):
        parts = [*self.place_name(p, who, "head"),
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
                row_iid = next((i for i, d in self.upgrade_details.items()
                                if d[0] is r or (d[0]["item"] == r["item"]
                                                 and d[0]["slot_id"] == r["slot_id"])), None)
                parts.append((self.app.panel.item_name(r["item"]), "",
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
                    parts += [self.app.links.source(self.hit_where(s, mixed), s, who, "dim"), ("\n", "")]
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
        xp = self.app.zones_tab.zone_xp(who, compute=bool(zones)) if zones else None
        for zone in zones:
            z = (xp or {}).get(zone)
            if not z:
                continue
            parts += [("\nQuest XP in ", "sub"), self.app.links.place(zone, zone, "sub", who), (": ", "sub")]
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

    def press_find(self):
        network.try_again()             # they may have a connection again
        self.find_upgrades()

    def find_upgrades(self, who=None, *, download=True):
        return UpgradeSearch(self, download).run(who)

    # ---- Checking without being asked ----------------------------------------------
    def checks_itself(self):
        """Upgrades are looked for without a press: item details may be downloaded, or are already saved."""
        return bool(self.app.internet.auto_var.get() or os.path.exists(itemstats.item_db_path(ownfiles.HERE))
            or bool(wowhead.load_cache()))

    def not_checked(self, who, level):
        """What to say in place of upgrades. Starts the check where it needs no press."""
        key = who, self.role_var.get(), self.levels_ahead()
        running = self.upgrades.owner
        if running and running.who == who:
            return running.note
        if self.in_equipment() and key not in self.tried and self.checks_itself():
            self.app.callbacks.after(10, self.app.snapshot.guard(self.check_by_itself), name="own-upgrades")
            return "Checking what would be an upgrade for %s..." % who
        return ("Press Find upgrades to check quest rewards, dungeon and raid drops up to level %d. The first time it "
                "downloads item stats from foreverbuilds.io, and from Wowhead for any item missing there (a minute or "
                "two). After that it is instant." % level)

    def check_by_itself(self):
        """Once for each character, role and look-ahead. A search already running goes first."""
        who = self.picked_character()
        key = who, self.role_var.get(), self.levels_ahead()
        if (self.upgrades.owner or not who or key in self.tried or key in self.planner["results"]
                or not self.in_equipment() or not self.checks_itself()):
            return
        self.tried.add(key)
        self.find_upgrades(who, download=self.app.internet.auto_var.get())

    def levels_ahead(self):
        try:
            return max(0, min(15, int(self.ahead_var.get())))
        except (tk.TclError, ValueError):
            return 5

    def rescore_if_checked(self, who):
        """Re-run straight away when this character was already checked:
        the items are cached, so it is only a re-score."""
        if (who, self.role_var.get(), self.levels_ahead()) not in self.planner["results"] and any(
                k[0] == who for k in self.planner["results"]):
            self.find_upgrades()

    def on_role(self, _event=None):
        who = self.picked_character()
        if who:
            self.save_role(who, self.role_var.get())
            self.show_upgrades(who)
            self.rescore_if_checked(who)

    def on_role2(self, _event=None):
        who = self.picked_character()
        if not who:
            return
        self.save_role(who, self.role2_var.get(), second=True)
        self.show_upgrades(who)
        role2 = self.role2_for(who, self.app.by_name[who]["class"])
        if role2 and (who, role2, self.levels_ahead()) not in self.planner["results"] and any(
                k[0] == who for k in self.planner["results"]):
            self.find_upgrades()

    def on_slot_or_levels(self, _event=None):
        who = self.picked_character()
        if who:
            self.show_upgrades(who)
            self.rescore_if_checked(who)

    def _show_gear_rows(self, rows, who, gain2, role2):
        for r in rows:
            # The table stays to name, level, gain and source; the rest of
            # what is known about a row goes in its hover tooltip.
            name = self.app.panel.item_name(r["item"])
            notes = []
            if r.get("not_preferred"):
                name += " (not your preference)"
                notes.append("Not your preference · gain adjusted")
            if r["info"]["random"]:
                notes.append("Rolls a random bonus, not counted in the gain")
            if not r.get("best", True) and not r.get("swap_from"):
                notes.append("Scores better in the other hand")
            skill = self.skill_note(who, r["info"]).strip(" ()")
            if skill:
                notes.append(skill)
                name += " (untrained)" if "not trained" in skill else " (low skill)"
            replaced = self.app.equipment.get(who, {}).get("slots", {}).get(r["slot_id"])
            rep_text = replaced["name"] if replaced else "(empty)"
            if r["replaces_random"]:
                rep_text += " *"
            pct = " (+%.0f%%)" % r["pct"] if r["pct"] is not None else ""
            sources = sorted(r["sources"], key=lambda s: (s["kind"] != "worn", s["kind"] != "held",
                                                          s["kind"] != "quest"))
            src = self.source_text(sources[0])
            if len(sources) > 1 and sources[0]["kind"] != "worn":
                src += "  (+%d more)" % (len(sources) - 1)
            req = r["info"]["req"] or ""
            g2 = gain2.get((r["item"], r["slot_id"]))
            if r.get("second_only"):
                notes.append("An upgrade for %s only" % role2)
            gain_text = "-" if r.get("second_only") else "%.1f" % r["gain"]
            iid = self._upgrade_table.add(
                (r["slot"], name, req, gain_text, "" if g2 is None else "%.1f" % g2,
                 src, rep_text),
                {"Slot": r["slot_id"], "Upgrade": name.lower(), "Req": req or 0,
                 "Gain": -1 if r.get("second_only") else r["gain"],
                 "2nd role": -1 if g2 is None else g2,
                 "Source": "auction %012d" % sources[0]["price"] if sources[0]["kind"] == "auction" else src.lower(),
                 "Replaces": rep_text.lower()})
            self.upgrade_details[iid] = (r, notes, sources, rep_text, pct)

    def _show_source_rows(self, places):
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
            iid = self.places_tab.add((name, kind, levels, p["count"], "%.1f" % p["total"]),
                                 {"Where to go": name.lower(), "Type": kind,
                                  "Levels": levels, "Upgrades": p["count"],
                                  "Total gain": p["total"]})
            self.place_rows[iid] = dict(p, label=name, type=kind, level_text=levels)

    def _filter_sources(self, kind, all_rows):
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
        return all_rows

    def _second_role(self, who, role2, ahead, all_rows):
        second = self.planner["results"].get((who, role2, ahead)) if role2 else None
        gain2 = {}
        if second:
            for r in second[0]:
                key = (r["item"], r["slot_id"])
                gain2[key] = max(gain2.get(key, r["gain"]), r["gain"])
            have = {(r["item"], r["slot_id"]) for r in all_rows}
            extra = [dict(r, second_only=True) for r in second[0]
                     if (r["item"], r["slot_id"]) not in have]
            all_rows = list(all_rows) + extra
        return second, gain2, all_rows


class UpgradeSearch(GearSearch):
    """Keep one background scoring request and its completion handler together."""

    def __init__(self, tab, download=True):
        self.tab, self.download = tab, bool(download)
        self.early = None                   # the answer from saved details, once there is one
        self.stamp = ""

    def run(self, who=None):
        self.who = who
        self.who = self.who or self.tab.picked_character()
        self.row = self.tab.app.by_name.get(self.who)
        if not self.who or not self.row:
            return
        self.role = self.tab.role_for(self.who, self.row["class"])
        self.role2 = self.tab.role2_for(self.who, self.row["class"])
        self.prefs = deepcopy(self.tab.preferences(self.who))
        self.owner = self.tab.app.who.char_key(self.who)
        self.ahead = self.tab.levels_ahead()
        gear = self.tab.app.equipment.get(self.who, {}).get("slots", {})
        self.worn = {sid: item["item_id"] for sid, item in gear.items()}
        self.worn_links = {sid: item.get("link") for sid, item in gear.items()}

        self.held = self.tab.app.held.reach(self.who)
        self.capture()
        self.tab.upgrade_button.state(["disabled"])
        self.note = "Checking what would be an upgrade for %s..." % self.who
        if self.tab.picked_character() == self.who:
            self.tab.upgrade_note.configure(text=self.note)
        self.launch(self.tab.upgrades)
        return True

    def add_held(self, found, plan):
        """Gear that is already in somebody's bags, bank or mail. -> {item: its link}, for its random bonus"""
        cache, links = wowhead.load_cache(), {}
        for copy in self.held:
            lines = (cache.get(str(copy.item)) or {}).get("lines")
            info = plan.db.item(copy.item) if plan.db else None
            if (itemstats.parse_tooltip(lines)["slot"] if lines else (info or {}).get("class") in (2, 4)):
                found[copy.item].append(copy.source(self.who))
                links.setdefault(copy.item, copy.link)
        return links

    def add_crafted(self, found, plan, itemdb, level, ahead):
        """Gear your characters can make: recipes they are known to have
        learn, plus (from Skillet's recipe list) recipes for professions they
        have but haven't learned yet, with the skill needed."""
        catalog = self.catalog

        def usable(item_id):
            info = plan.db.item(item_id) or {}
            if info and info.get("class") not in (2, 4):
                return False
            if not info and not (itemdb and item_id in itemdb):
                return False
            req = info.get("req_level") or 0
            return not (req > level + ahead or (req and req < level - 6))

        known = set()
        for maker, profs in self.recipes.items():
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
        for maker, entry in self.prof_rows.items():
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

    def capture(self):
        app, planner = self.tab.app, self.tab.planner
        self.epoch = app.snapshot.epoch
        self.freeze(app, planner["obj"] or planner.get("drops"))
        self.row = dict(self.row)
        self.journal = app.dungeons_tab.book.the_journal()
        self.recipes, self.prof_rows = app.recipes, app.prof_rows
        self.catalog = planner.get("catalog")
        self.offers = forsale.offers(app.market, heldgear.purse(app, self.who))
        self.itemdb_note = planner.get("itemdb_note", "")

    def current(self):
        return (self.tab.upgrades.owner is self
                and self.tab.app.snapshot.epoch == self.epoch)

    def same_policy(self):
        if self.revision != gearplan.SCORING_REVISION:
            return False
        row = self.tab.app.by_name.get(self.who)
        if not row or self.owner != self.tab.app.who.char_key(self.who):
            return False
        cls = row["class"]
        return (self.role == self.tab.role_for(self.who, cls)
                and self.role2 == self.tab.role2_for(self.who, cls)
                and self.ahead == self.tab.levels_ahead()
                and self.prefs == self.tab.preferences(self.who))

    def report(self, text):
        self.note = text
        if self.current() and self.same_policy() and self.tab.picked_character() == self.who:
            self.tab.upgrade_note.configure(text=text)

    def say(self, text):
        self.tab.app.callbacks.post(self.report, text)

    def prepare(self):
        if self.source is None:
            self.say("Reading AtlasLoot and quest data...")
            self.reader()
        if self.catalog is None:
            self.catalog = gearplan.crafted_catalog(self.folder)
        if self.itemdb is None:
            self.read_itemdb()

    def read_itemdb(self, status="fresh"):
        try:
            self.itemdb = itemstats.ItemDB(ownfiles.HERE)
            self.itemdb_note = "" if status in ("fresh", "updated") else " (couldn't check for newer item stats)"
        except (OSError, ValueError):
            self.itemdb = False
            self.itemdb_note = " (no item stats from foreverbuilds.io yet)"

    def fetch_news(self):
        """Download what isn't saved yet. -> whether that can change the answer."""
        updated = False
        if self.first_check:
            self.progress("Checking the foreverbuilds item database...")
            with _database_update:
                status = itemstats.update_item_db(ownfiles.HERE)
            updated = status == "updated"
            self.read_itemdb(status)
        return self.fetch(self.ids, lambda done, total, _item: self.progress(
            "Fetching item stats from Wowhead: %d of %d..." % (done, total))) or updated

    def progress(self, text):
        """In place of the list while there is none, and at the bottom of the window once there is."""
        if self.early is None:
            self.say(text)
        else:
            self.tab.app.callbacks.post(self.report_below, text)

    def report_below(self, text):
        if self.current():
            self.tab.app.say(text)

    def work(self):
        """What is saved is shown at once. The downloads, slow or impossible, only add to it."""
        self.first_check = self.itemdb is None      # nobody looked for a newer item database yet
        self.prepare()
        plan = self.scorer(self.source)
        result = self.answer(plan)
        if not self.download:
            return result
        if result[2] * 2 <= self.asked:
            self.early = result
            self.tab.app.callbacks.post(self.show_early, result)
        return self.answer(plan) if self.fetch_news() else result

    def answer(self, plan):
        row, itemdb = self.row, self.itemdb or None
        found = plan.candidates(self.who, row["class"], row["race"], row["level"], ahead=self.ahead)
        if plan.db is not None:
            self.add_crafted(found, plan, itemdb, row["level"], self.ahead)
        links = self.add_held(found, plan)
        self.ids = ids = list(found) + list(self.worn.values())
        self.asked = len(ids)
        tips = self.tips(ids)

        def score(role):
            plan.item_links = links
            return plan.upgrades(row["class"], row["level"], role, self.worn, tips, found, ahead=self.ahead,
                                 itemdb=itemdb, links=self.worn_links, prefs=self.prefs)
        rows, places, current = score(self.role)
        self.worn_points = sum(current.values())
        self.sale = self.for_sale(plan, itemdb)
        return rows, places, self.without_details(ids, tips, itemdb), score(self.role2)[:2] if self.role2 else None

    def for_sale(self, plan, itemdb):
        """Upgrades at the auction house, from saved details alone: thousands are listed, so none are downloaded."""
        cache = wowhead.load_cache()

        def needs(item):
            lines = (cache.get(str(item)) or {}).get("lines")
            known = plan.db.item(item) if plan.db else None
            return known and known.get("req_level") or lines and itemstats.parse_tooltip(lines)["req"]
        found = forsale.wearable_soon(self.offers, needs, self.row["level"] + self.ahead)
        plan.item_links = {}
        rows = plan.upgrades(self.row["class"], self.row["level"], self.role, self.worn,
                             self.tips([*found, *self.worn.values()]), found, ahead=self.ahead, itemdb=itemdb,
                             links=self.worn_links, prefs=self.prefs)[0]
        return [r for r in rows if r["item"] in found]

    def show_early(self, result):
        """The answer from saved details, while the rest is still being fetched."""
        if self.current() and self.same_policy():
            self.publish(result)

    def finish(self, result, err):
        if not self.tab.upgrades.finish(self):
            return
        self.settle(result, err)
        if self.tab.picked_character() != self.who:
            self.tab.check_by_itself()        # someone else was picked meanwhile

    def settle(self, result, err):
        self.tab.upgrade_button.state(["!disabled"])
        self.tab.app.zones_tab.release_zone_upgrade()
        if self.tab.app.snapshot.epoch != self.epoch:
            return
        if not self.same_policy():
            if self.who in self.tab.app.by_name:
                self.tab.find_upgrades(self.who, download=self.download)
            return
        if err is not None and self.tab.app.zones_tab.zone_picked() == self.who:
            self.tab.app.zones_tab.zone_error("Could not check upgrades: %s" % err)
        if err is not None:
            if self.tab.picked_character() == self.who and not self.early:
                self.tab.upgrade_note.configure(text="Could not check upgrades: %s" % err)
            self.tab.app.dungeons_tab.index.dungeon_hook(self.who)
            return
        if not self.download and result[2] * 2 > self.asked:
            self.too_little_saved()
            return
        self.publish(result, last=True)

    def publish(self, result, last=False):
        """Put the answer in the window. When the downloads changed nothing, only the time of the check changes."""
        before, self.stamp = self.stamp, self.stamped(result[2], last)
        self.keep_reader()
        self.tab.planner.update(catalog=self.catalog, itemdb=self.itemdb, itemdb_note=self.itemdb_note)
        if before and result is self.early:
            self.keep(result)
            if self.tab.picked_character() == self.who:
                note = self.tab.upgrade_note
                note.configure(text=str(note.cget("text")).replace(before, self.stamp))
        else:
            self.display(result, again=bool(before))
        if last and self.early is not None:
            self.tab.app.say(network.message("wowhead") if network.resting("wowhead") else "Item details are up to date.")

    def too_little_saved(self):
        """Most of what it would score has no details here, so an answer would mislead."""
        app = self.tab.app
        if self.tab.picked_character() == self.who:
            self.tab.show_upgrades(self.who)
        if app.zones_tab.zone_picked() == self.who:
            app.zones_tab.show_zones(self.who)

    def stamped(self, missing, last):
        """When and from what this was worked out, for the line above the list."""
        stamp = dt.datetime.now().strftime("%H:%M")
        if not last:
            stamp += " from saved details, still looking for more"
        elif missing:
            stamp += (" (%d without stats left out)" if self.download else
                      " (%d left out with no details saved: press Find upgrades to fetch them)") % missing
        stamp += self.itemdb_note
        if self.source.db is None:
            stamp += " (drops only · quest data unavailable)"
        elif "AtlasLoot" in self.source.missing:
            stamp += " (AtlasLoot not found: dungeon drops left out)"
        return stamp

    def keep(self, result):
        rows, places, _missing, second = result
        planner, key = self.tab.planner, (self.who, self.role, self.ahead)
        planner["results"][key] = (rows, places, self.stamp)
        planner["sale"][key] = self.sale
        planner.setdefault("worn", {})[key] = self.worn_points
        if second:
            planner["results"][(self.who, self.role2, self.ahead)] = (second[0], second[1], self.stamp)

    def display(self, result, again=False):
        rows = result[0]
        app, planner = self.tab.app, self.tab.planner
        self.tab.art["cache"] = wowhead.load_cache()
        for key, entry in self.tab.art["cache"].items():
            if isinstance(entry, dict) and entry.get("name") and not app.item_names.get(int(key)):
                app.item_names[int(key)] = entry["name"]
        if planner.get("itemdb"):
            for r in (*rows, *self.sale):
                if not app.item_names.get(r["item"]):
                    app.item_names[r["item"]] = planner["itemdb"].name(r["item"]) or ""
        self.keep(result)
        app.dungeons_tab.advice.scored(self.who)
        if self.tab.picked_character() == self.who:
            (self.tab.show_upgrades_again if again else self.tab.show_upgrades)(self.who)
        if app.zones_tab.zone_picked() == self.who:
            app.zones_tab.show_zones(self.who)
        app.dungeons_tab.index.dungeon_hook(self.who)
