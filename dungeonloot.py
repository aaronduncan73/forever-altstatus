"""Dungeon loot for the DungeonTab controller."""
from copy import deepcopy
import ownfiles
import errlog
import itemstats
from snapshot import worker_view
import instanceref
import re
import strategies
import threading
import tkinter as tk
from altdata import SLOT_NAMES
from collections import defaultdict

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


class DungeonLoot:
    """DungeonTab operations on the same window-owned state."""

    # ---- the bosses and what they drop ----------------------------------------
    def bosses_of(self, e):
        """[{name, level, rare, trash, description, loot: [{id, name, slot}]}]."""
        if e["fdj"]:
            return [b for b in e["fdj"]["bosses"] if not b["hidden"]]
        if e["al"]:
            return [{"name": b["name"], "level": None, "rare": False, "trash": False,
                     "description": "", "loot": [{"id": i, "name": "", "slot": ""}
                                                 for i in b["items"]]}
                    for b in e["al"]["bosses"]]
        return []

    def loot_quests(self, e, who=None):
        if self.app.gear_tab.planner.get("obj") is None:
            return ()
        if e["fdj"]:
            return [q for q in e["fdj"]["quests"] if not q.get("hidden")]
        return self.quests_of(e, who) if who else ()

    def dungeon_sources(self, e, who, completed):
        drops = defaultdict(list)
        for boss in self.bosses_of(e):
            for item in boss["loot"]:
                if boss["name"] not in drops[item["id"]]:
                    drops[item["id"]].append(boss["name"])
        side = "Horde" if self.faction_of(who) == "H" else "Alliance"
        for quest in self.loot_quests(e, who):
            if (quest.get("unavailable") or quest.get("hidden") or quest["id"] in completed
                    or quest["faction"] not in ("Both", side)
                    or quest["classes"] and self.app.by_name[who]["class"] not in quest["classes"]):
                continue
            for item in quest["reward_items"]:
                drops[item["id"]].append(quest["name"])
        return drops

    def sync_dungeon_scores(self):
        """Forget scores made with another look-ahead, role or roster:
        True when they were thrown away."""
        prefs = self.app.gear_tab.load_raw_roles().get("_prefs") or {}
        revision = gearplan.SCORING_REVISION if gearplan else None
        people = tuple((self.app.who.char_key(w), self.app.gear_tab.role_for(w, self.app.by_name[w]["class"]),
                        deepcopy(prefs.get(self.app.who.char_key(w)))) for w in self.app.who.visible())
        signature = (revision, self.app.gear_tab.levels_ahead(), people)
        if signature != self.dungeon_state.get("score_inputs"):
            self.dungeon_state["score_inputs"] = signature
            self.dungeon_state["epoch"] = self.dungeon_state.get("epoch", 0) + 1
            self.dj_fits.clear()
            self.dj_later.clear()
            self.dj_scored.clear()
            self.loot_gains.clear()
            return True
        return False

    def score_request(self, name):
        return self.dungeon_state.get("epoch", 0), name

    def checking(self, name):
        owner = self.loot_search.owner
        return owner is not None and owner.request == self.score_request(name)

    def check_loot(self, e):
        """Score every drop and quest reward of the dungeon for each shown
        character (as Find upgrades would), in the background."""
        return LootSearch(self).run(e)

    def show_fit_note(self, e):
        if self.checking(e["name"]):
            return
        fits = self.dj_fits.get(e["name"])
        if fits is None:
            self.dj_loot_note.configure(text="")
        elif not fits:
            self.dj_loot_note.configure(text="Nobody shown is near its level.")
        else:
            selected = [w for w in self.dj_people() if w in fits]
            self.dj_loot_note.configure(text=("Scored for " + selected[0] if len(selected) == 1
                                   else "Scored for %d characters" % len(selected)))

    def gains_for(self, e, item_id):
        """[(who, gain)] best first, for the people the pages are for."""
        fits = self.dj_fits.get(e["name"]) or {}
        people = set(self.dj_people())
        return sorted(((w, g[item_id]) for w, g in fits.items()
                       if w in people and item_id in g), key=lambda t: -t[1])

    def gains_text(self, gains):
        return ", ".join("%s +%.1f" % (w, g) for w, g in gains)

    def later_for(self, e, item_id):
        """[(who, gain, level)] for those who can only wear it later."""
        later = self.dj_later.get(e["name"]) or {}
        people = set(self.dj_people())
        return sorted(((w, g[item_id][0], g[item_id][1]) for w, g in later.items()
                       if w in people and item_id in g), key=lambda t: t[2])

    def later_text(self, rows):
        return ", ".join("%s at %d (+%.1f)" % (w, lvl, g) for w, g, lvl in rows)

    def encounter_names(self, e):
        name = e["name"]
        listed = [b["name"] for b in self.bosses_of(e)]
        entry = self.note_entry(name)
        for data in entry.get("strategies", {}).values():
            listed.extend(data.get("bosses", {}))
        listed.extend((instanceref.default_strategy(name) or {}).get("bosses", {}))
        return strategies.boss_order(self.the_journal(), name, listed, {})

    def encounters(self, e):
        rows = {b["name"]: b for b in self.bosses_of(e)}
        for name in self.encounter_names(e):
            rows.setdefault(name, dict(name=name, level=None, rare=False, trash=False,
                                       description="", loot=[]))
        return rows

    def refresh_strategy_list(self, e):
        name = e["name"]
        bosses = self.encounters(e)
        data = strategies.active(name, self.note_entry(name))
        routes = self.display_routes(e)
        order = strategies.boss_order(self.the_journal(), name, bosses, routes,
                                      self.default_source.get() == "Estimated")
        values = []
        for i, boss in enumerate(order, 1):
            note = data.get("bosses", {}).get(boss)
            summary = strategies.summary(note)
            values.append((boss, (i, boss, summary), ("noted",) if note else ()))
        if values != self.dungeon_state.get("strategy_rows"):
            self.dungeon_state["strategy_rows"] = values
            self.boss_list.delete(*self.boss_list.get_children())
            for i, (_, cells, tags) in enumerate(values):
                self.boss_list.insert("", "end", iid=str(i), values=cells, tags=tags)
        for i, (boss, _, _) in enumerate(values):
            if boss == self.dungeon_state["boss"] and self.boss_list.selection() != (str(i),):
                self.boss_list.selection_set(str(i))
                self.boss_list.focus(str(i))
                self.boss_list.see(str(i))
        return {boss: (i, bosses[boss]) for i, boss in enumerate(order, 1)}

    def strategy_picked(self, _event):
        selected = self.boss_list.selection()
        if selected:
            name = self.dungeon_state["strategy_rows"][int(selected[0])][0]
            if name != self.dungeon_state["boss"]:
                self.pick_boss_from_map(name, strategy=True)

    def show_bosses(self, e):
        self.dj_boss_tab.clear()
        self.dj_boss_rows.clear()
        bosses = list(self.encounters(e).values())
        keep = None
        for n, b in enumerate(bosses, 1):
            useful = any(self.gains_for(e, it["id"]) for it in b["loot"])
            label = b["name"] + (" (rare)" if b["rare"] else "")
            tags = ("gain",) if useful else ("dim",) if b["rare"] or b["trash"] else ()
            iid = self.dj_boss_tab.add(("" if b["trash"] else str(n), label,
                                   b.get("level") or ""),
                                  {"#": n, "Boss": label.lower(),
                                   "Level": int(re.sub(r"\D", "", str(b.get("level")))
                                                or 0) if b.get("level") else 0},
                                  tags=tags)
            self.dj_boss_rows[iid] = b
            if b["name"] == self.dungeon_state["boss"]:
                keep = iid
        if keep is None and self.dj_boss_rows:
            keep = next(iter(self.dj_boss_rows))
        if keep:
            self.dj_boss_tab.tree.selection_set(keep)
            self.dungeon_state["boss"] = self.dj_boss_rows[keep]["name"]
        self.show_boss()

    def picked_boss(self):
        e = self.picked_entry()
        if not e:
            return None, None
        b = self.encounters(e).get(self.dungeon_state["boss"])
        return e, b

    def show_portrait(self, boss):
        j = self.the_journal()
        path = j.portrait_path(boss) if j and boss and not boss["trash"] else None
        photo = None
        if path and Image and ImageTk:
            if getattr(self.dj_portrait, "path", None) == path:
                photo = self.dj_portrait.photo
            else:
                try:
                    with Image.open(path) as image:
                        face = image.convert("RGBA")
                        face.thumbnail((self.app.layout.px(96), self.app.layout.px(96)), Image.LANCZOS)
                        photo = ImageTk.PhotoImage(face)
                except (OSError, ValueError):
                    pass
        self.dj_portrait.photo = photo
        self.dj_portrait.path = path if photo else None
        label = boss["name"] if boss else ""
        if boss and not boss["trash"] and photo is None:
            label += "  ·  Portrait unavailable"
        self.dj_portrait.configure(image=photo or "", text=label)

    def show_boss(self):
        self.save_strategy()
        self.dj_loot_tab.clear()
        self.dj_loot_rows.clear()
        e, b = self.picked_boss()
        self.show_portrait(b)
        if not b:
            self.boss_card.clear()
            return
        for it in b["loot"]:
            gains = self.gains_for(e, it["id"])
            later = self.later_for(e, it["id"])
            if self.dj_useful_only.get() and not gains and not later:
                continue
            name = it.get("name") or self.app.panel.item_name(it["id"])
            text = self.gains_text(gains)
            if later:
                text += ("; " if text else "") + "later: " + self.later_text(later)
            iid = self.dj_loot_tab.add((name, it.get("slot") or "", text),
                                  {"Item": name.lower(), "Slot": (it.get("slot") or "").lower(),
                                   "Upgrade for": gains[0][1] if gains else 0},
                                  tags=("gain",) if gains else ())
            self.dj_loot_rows[iid] = it["id"]
        if self.dj_loot_tab.last_sort:
            self.dj_loot_tab.resort()
        self.name_unknown_loot(it["id"] for it in b["loot"])
        name, boss = e["name"], b["name"]
        entry = self.note_entry(name)
        data = strategies.active(name, entry)
        key = entry["active_strategy"]
        others = strategies.also_has(name, entry, boss)
        hint = "   ·   Also in " + ", ".join(others) if others else ""
        cls = self.app.by_name.get(self.dj_who.get(), {}).get("class")
        role = strategies.viewer_role(cls, self.app.gear_tab.role_for(self.dj_who.get(), cls)) if cls else None
        fallback = self.app.settings.get("strategy_role")
        self.boss_card.show((name, key, boss), entry, data,
                       key == strategies.DEFAULT or bool(self.dungeon_state.get("notes_blocked")),
                       role, fallback if fallback in strategies.ROLES else "",
                       (b.get("description"), hint))

    def save_strategy(self):
        self.boss_card.save()

    def boss_picked(self, iid):
        if iid in self.dj_boss_rows:
            self.dj_boss_tab.tree.selection_set(iid)
            self.dungeon_state["boss"] = self.dj_boss_rows[iid]["name"]
            self.show_boss()

    def open_dj_item(self, e, item_id, origin, who=None):
        """A dungeon item as the Upgrades page shows it: compared with what the
        character it suits best (or `who`) wears; plain details otherwise."""
        if e and who is None:
            gains = self.gains_for(e, item_id)
            later = self.later_for(e, item_id)
            who = gains[0][0] if gains else later[0][0] if later else None
        if e and who:
            self.open_dj_upgrade(item_id, who, e["name"], origin)
        else:
            self.app.panel.open_item(item_id)

    def name_unknown_loot(self, ids):
        """Raid loot from AtlasLoot comes without names: look up the ones no
        offline source knows (once each, when automatic downloads are on)."""
        asked = self.dungeon_state.setdefault("named", set())
        missing = [i for i in dict.fromkeys(ids)
                   if i not in asked and self.app.panel.item_name(i) == "item %d" % i]
        if missing and wowhead and self.app.internet.auto_var.get():
            asked.update(missing)
            self.app.downloads.run_fetch(missing, False, True)

    def rename_loot_rows(self):
        """After a Wowhead lookup: put the new names on the loot list."""
        for iid, item_id in self.dj_loot_rows.items():
            try:
                if self.dj_loot_tab.tree.set(iid, "Item").startswith("item "):
                    self.dj_loot_tab.tree.set(iid, "Item", self.app.panel.item_name(item_id))
            except tk.TclError:
                pass

    def loot_picked(self, iid):
        if iid in self.dj_loot_rows:
            e, b = self.picked_boss()
            self.open_dj_item(e, self.dj_loot_rows[iid], b["name"] if b else "")

    # ---- Overview ---------------------------------------------------------------
    def show_overview(self, e):
        enter, low, high = e["levels"]
        parts = []
        if e["fdj"] and e["fdj"]["description"]:
            parts.append((e["fdj"]["description"] + "\n\n", ""))
        door = self.entrance_text(e)
        if door or (e["fdj"] and e["fdj"]["location"]):
            parts.append(("Entrance: ", "sub"))
            parts.append(("%s\n" % "  ·  ".join(
                x for x in ((e["fdj"] or {}).get("location"), door) if x), ""))
        bosses = self.bosses_of(e)
        named = [b for b in bosses if not b["trash"] and not b["rare"]]
        parts.append(("%d bosses" % len(named), "dim"))
        rares = [b for b in bosses if b["rare"]]
        if rares:
            parts.append((", %d rare" % len(rares), "dim"))
        if self.app.gear_tab.planner.get("obj") is None:
            parts.append(("\n" + self.QUEST_NOTE, "dim"))
        elif e["fdj"]:
            parts.append((", %d quests" % len(self.loot_quests(e)), "dim"))
        parts.append(("\n", ""))

        who_list = self.dj_people()
        self._show_access(e, parts, who_list, bosses)

        self._show_gains(e, parts, who_list, bosses)

        own = strategies.active(e["name"], self.note_entry(e["name"]))
        parts.append(("\nStrategy · " + self.note_entry(e["name"])["active_strategy"] + "\n",
                      "link", ("call", lambda: self.dj_pages.select(self.strategy_page))))
        if own.get("general"):
            parts.append((own["general"].strip() + "\n", "note"))
        self.app.panel.rich_text(self.dj_over, parts)

    def open_dj_upgrade(self, item_id, who, dungeon, origin):
        """A dungeon upgrade beside what it would replace: both items' details,
        then the stat-by-stat comparison (as the Equipment tab's Compare). A
        weapon that suits either hand is compared with both, and the ways of
        wearing it (moving the worn weapon across too) are added up."""
        by_slot = (self.dj_scored.get(dungeon) or {}).get(who, {}).get(item_id)
        if not by_slot:
            self.app.panel.open_item(item_id)               # not scored for them: plain details
            return
        slots = sorted(by_slot, key=lambda sid: (sid not in (16, 17), sid))
        if not any(sid in (16, 17) for sid in slots):
            slots = sorted(by_slot, key=lambda sid: -by_slot[sid]["gain"])[:1]
        top = max((by_slot[sid] for sid in slots), key=lambda r: r["gain"])
        gear = (self.app.equipment.get(who) or {}).get("slots", {})
        cached = (self.app.gear_tab.art["cache"] or {}).get(str(item_id)) or {}
        columns = []
        for sid in slots:
            r = by_slot[sid]
            worn = gear.get(sid)
            columns.append(
                ("Worn: %s" % (worn["name"] if worn else "(empty)"), r.get("replaces_info"),
                 r.get("base", 0), None, "Worn now", sid,
                 worn["item_id"] if worn else None, worn["quality"] if worn else None))
            columns.append(
                (self.app.panel.item_name(item_id), r.get("info"), r.get("base", 0) + r.get("raw_gain", r["gain"]), r["gain"],
                 origin, sid, item_id, cached.get("quality")))
        where = " or ".join("%+.1f directly in the %s" % (by_slot[sid].get("direct_gain", by_slot[sid]["gain"]), SLOT_NAMES.get(sid, "?"))
                            for sid in slots)
        intro = [("%s for %s\n" % (self.app.panel.item_name(item_id), who), "head"),
                 ("%s points, from %s\n" % (where, dungeon), "dim"),
                 ("Not your preference · gain adjusted\n" if top.get("not_preferred") else "", "dim"),
                 ("\nThe upgrade: %s\n" % self.app.panel.item_name(item_id), "sub")]
        intro += [(line + "\n", "") for line in self.app.panel.item_lines(item_id, who)[1:]
                  if line and not line.startswith(("Upgrade for", "From:", "  "))]
        for sid in slots:
            worn = gear.get(sid)
            intro.append((("\nWorn now (%s): " % SLOT_NAMES.get(sid, "?")) if len(slots) > 1
                          else "\nWorn now: ", "sub"))
            if worn:
                intro.append((worn["name"], "", ("call", lambda sid=sid: self.app.panel.open_worn(who, sid))))
                intro.append(("\n", ""))
                intro += [(line + "\n", "") for line in self.app.panel.item_lines(worn["item_id"], who)[1:]
                          if line and "<Random enchantment>" not in line
                          and not line.startswith(("Upgrade for", "From:", "  "))]
                if " of " in worn["name"]:
                    intro.append(("Its random bonus is counted in the comparison below.\n", "dim"))
                if worn.get("enchant"):
                    intro.append(("Enchanted: %s\n" % (worn.get("enchant_name") or
                                  "enchant %d" % worn["enchant"]), "dim"))
            else:
                intro.append(("Nothing in this slot.\n", "dim"))
        hands = top.get("hands")
        if hands:
            mh, oh = gear.get(16), gear.get(17)
            intro.append(("\nWays to wear it\n", "sub"))
            now = hands[0]["total"] - hands[0].get("raw_gain", hands[0]["gain"])
            kept = {h["key"]: h for h in hands}
            now_off = kept["main"]["off"] if "main" in kept else now - kept["off"]["main"]
            intro.append(("Both hands' points added up, against %.1f now (%s %.1f + %s %.1f).\n" % (
                now, mh["name"] if mh else "empty main hand", now - now_off,
                oh["name"] if oh else "empty off hand", now_off), "dim"))
            for n, h in enumerate(hands):
                intro.append(("%s%s: %.1f + %.1f = %.1f (%+.1f)\n" % (
                    "Best: " if n == 0 else "", h["text"], h["main"], h["off"],
                    h["total"], h["gain"]),
                    "gain" if n == 0 and h["gain"] > 0 else "" if h["gain"] > 0 else "dim"))
        intro.append(("\nComparison\n", "sub"))
        row = self.app.by_name.get(who) or {}
        self.app.gear_tab.compare_view(who, columns, ("dj-compare", who, dungeon, item_id),
                     lambda: self.open_dj_upgrade(item_id, who, dungeon, origin),
                     self.app.gear_tab.role_for(who, row.get("class") or "Warrior"), intro,
                     panel_max=4)

    def _show_access(self, e, parts, who_list, bosses):
        if e.get("raid"):
            parts.append(("\nReadiness\n", "sub"))
            plan = self.app.gear_tab.planner.get("obj")
            for who in who_list:
                parts.append(("%s · level %s\n" % (who, self.app.by_name[who]["level"]), ""))
                if e["raid"] == "ONYXIA":
                    completed = plan.completed.get(who, ()) if plan else ()
                    status = instanceref.amulet_status(self.app.bags.get(who), self.app.equipment.get(who), completed)
                    parts.append(("Drakefire Amulet: " + status + "\n", "dim"))
            if not any(b["loot"] for b in bosses):
                parts.append(("Raid loot data unavailable.\n", "dim"))
        for title, guide, url in instanceref.ITINERARIES.get(e["name"], ()):
            parts.extend([("\n" + title + "\n", "sub"), (guide + "\n", ""),
                          ("Source · reviewed " + instanceref.REVIEWED + "\n", "", ("url", url))])
        here = {w: self.standing_for(e, w) for w in who_list}
        now = sorted((w for w in who_list if here[w] == "in range"),
                     key=lambda w: -self.app.by_name[w]["level"])
        parts.append(("\nWho can go\n", "sub"))
        if not now:
            parts.append(("Nobody shown is in range.\n", "dim"))
        groups = defaultdict(list)
        for w in now:
            row = self.app.by_name[w]
            role = self.app.gear_tab.role_for(w, row["class"])
            groups[gearplan.group_role(role)].append((w, row, role))
        for kind in ("Tank", "Healer", "Damage"):
            if groups.get(kind):
                parts.append(("%s: " % kind, "sub"))
                for n, (w, row, role) in enumerate(groups[kind]):
                    if n:
                        parts.append((", ", ""))
                    parts.append((w, "", ("char", w)))
                    parts.append((" (%d %s, %s)" % (row["level"], row["class"], role),
                                  "dim"))
                parts.append(("\n", ""))
        if len(now) > 1 and not groups.get("Tank"):
            parts.append(("No tank among them (set roles on the Equipment tab).\n", "dim"))
        if len(now) > 1 and not groups.get("Healer"):
            parts.append(("No healer among them.\n", "dim"))
        for label, kind in (("Can enter, below its levels", "can enter"),
                            ("Above its levels", "above")):
            names = [w for w in who_list if here[w] == kind]
            if names:
                parts.append(("%s: %s\n" % (label, ", ".join(
                    "%s (%d)" % (w, self.app.by_name[w]["level"]) for w in names)), "dim"))
        barred = [w for w in who_list if not self.can_enter(e, w)]
        if barred:
            parts.append(("Can't go in (inside the other side's city): %s\n" %
                          ", ".join(barred), "dim"))

        self.dj_up.clear()

    def wearable(self, dungeon, who, iid):
        """"Now", or the level they can wear it at, for an upgrade within the look-ahead."""
        slots = self.dj_scored.get(dungeon, {}).get(who, {}).get(iid, {})
        need = max([(row.get("info") or {}).get("req") or 0 for row in slots.values()], default=0)
        return "Level %d" % need if need > self.app.by_name[who]["level"] else "Now"

    def _show_gains(self, e, parts, who_list, bosses):
        self.dj_up_rows.clear()
        fits = self.dj_fits.get(e["name"])
        later = self.dj_later.get(e["name"], {})
        origins = defaultdict(list)
        local_names = {}
        for boss in bosses:
            for drop in boss["loot"]:
                if drop.get("name"):
                    local_names[drop["id"]] = drop["name"]
                if boss["name"] not in origins[drop["id"]]:
                    origins[drop["id"]].append(boss["name"])
        for quest in self.loot_quests(e):
            for reward in quest["reward_items"]:
                if reward.get("name"):
                    local_names[reward["id"]] = reward["name"]
                origins[reward["id"]].append(quest["name"])
        def origin_for(who, iid):
            slots = self.dj_scored.get(e["name"], {}).get(who, {}).get(iid, {})
            row = next(iter(slots.values()), {})
            return ", ".join(row.get("dungeon_origins", origins[iid]))

        ranked = []
        for who in who_list:
            for iid, gain in (fits or {}).get(who, {}).items():
                ranked.append((0, -gain, iid, who, self.wearable(e["name"], who, iid)))
            for iid, (gain, level) in later.get(who, {}).items():
                ranked.append((1, -gain, iid, who, "Level %d" % level))
        ranked.sort()
        for late, neg, iid, who, when in ranked:
            name = local_names.get(iid) or self.app.panel.item_name(iid)
            origin = origin_for(who, iid)
            row = self.dj_up.add((name, origin, who, "%.1f" % -neg, when),
                            {"Item": name.lower(), "Source": origin, "Character": who,
                             "Gain": -neg, "When": (late, when)})
            self.dj_up_rows[row] = (iid, who, e["name"], origin)
        if self.dj_up.last_sort:
            self.dj_up.resort()
        parts.append(("\nUpgrades\n", "sub"))
        if fits is None:
            summary = "Checking gear…" if self.checking(e["name"]) else "Gear not scored yet."
        elif not any(w in fits for w in who_list):
            summary = "No gear scores for this selection."
        elif not ranked:
            summary = "No scored upgrade for this selection."
        else:
            summary = "%d upgrade%s for %s." % (len(ranked), "" if len(ranked) == 1 else "s",
                      who_list[0] if len(who_list) == 1 else "the characters shown")
        self.dj_up.footer.configure(text=summary)
        parts.append((summary + "\n", ""))
        if ranked:
            for late, neg, iid, who, when in (ranked[:3] if len(who_list) == 1 else []):
                parts.append((local_names.get(iid) or self.app.panel.item_name(iid), "",
                              ("call", lambda iid=iid, who=who: self.open_dj_upgrade(
                                  iid, who, e["name"], origin_for(who, iid)))))
                parts.append(("  +%.1f  ·  %s%s\n" % (-neg, origin_for(who, iid),
                              "  ·  " + when if late else ""), "dim"))
            parts.append(("View all upgrades\n", "", ("call", lambda: self.dj_pages.select(self.dj_up.frame))))


class LootSearch:
    """Score one instance selection and publish only to its originating window."""

    def __init__(self, tab):
        self.tab = tab

    def run(self, e):
        self.e = e
        self.name = self.e["name"]
        self.tab.sync_dungeon_scores()
        if not self.tab.checking(self.name):
            self.tab.loot_search.clear()
        if self.name in self.tab.dj_fits or not gearplan or self.tab.checking(self.name):
            self.tab.show_fit_note(self.e)
            return
        self.people = [w for w in self.tab.app.who.visible() if self.tab.can_enter(self.e, w) and
                  self.tab.app.by_name[w]["level"] >= self.e["levels"][1] - 6]
        if not self.people:
            self.tab.dj_fits[self.name] = {}
            self.tab.show_fit_note(self.e)
            return
        self.request = self.tab.score_request(self.name)
        self.tab.dj_loot_note.configure(text="Checking the drops for %s..." % ", ".join(self.people))
        app = self.tab.app
        self.download = bool(wowhead and app.internet.auto_var.get())
        self.folder = app.sv_dir
        self.source = self.tab.loot_plan()
        self.itemdb = app.gear_tab.planner.get("itemdb")
        self.completed, self.lockouts = app.loaded["completed"], app.loaded.get("lockouts")
        self.sources = {w: self.tab.dungeon_sources(self.e, w, self.completed.get(w, ())) for w in self.people}
        self.ids = sorted({item for drops in self.sources.values() for item in drops})
        self.rows = {w: dict(app.by_name[w]) for w in self.people}
        self.revision, self.weights = gearplan.scoring_snapshot()
        self.soon = self.tab.app.gear_tab.levels_ahead()
        saved_prefs = self.tab.app.gear_tab.load_raw_roles().get("_prefs") or {}
        self.prefs = {w: deepcopy(saved_prefs.get(self.tab.app.who.char_key(w))) for w in self.people}
        self.roles = {w: self.tab.app.gear_tab.role_for(w, self.tab.app.by_name[w]["class"]) for w in self.people}
        self.gear_of = {w: self.tab.app.equipment.get(w, {}).get("slots", {}) for w in self.people}
        self.worn_ids = sorted({it["item_id"] for g in self.gear_of.values() for it in g.values()})

        self.tab.loot_search.start(self)
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        fits, later, rows_of = {}, {}, {}
        try:
            if self.source is None:
                self.source = gearplan.loot_planner(self.folder, self.completed, self.lockouts)
            plan = worker_view(self.source)
            plan.role_weights = self.weights
            sources = self.sources
            if self.itemdb is None:
                try:
                    self.itemdb = itemstats.ItemDB(ownfiles.HERE)
                except (OSError, ValueError):
                    self.itemdb = False
            if self.download:
                wowhead.prime(self.ids + self.worn_ids, with_icons=False)
            cache = wowhead.load_cache() if wowhead else {}
            # What they wear too: a worn item without stats isn't scored
            # as an empty slot.
            tips = {i: (cache.get(str(i)) or {}).get("lines") for i in self.ids + self.worn_ids}
            itemdb = self.itemdb or None
            source = [{"kind": "dungeon", "name": self.name, "boss": ""}]
            for who in self.people:
                row = self.rows[who]
                found = {i: source for i in sources[who]}
                gear = self.gear_of[who]
                worn = {sid: it["item_id"] for sid, it in gear.items()}
                links = {sid: it.get("link") for sid, it in gear.items()}
                # Upgrades within the usual look-ahead; and, apart, the
                # ones they can only wear later (by the dungeon's top level).
                far = max(self.soon, self.e["levels"][2] - row["level"])
                rows, _places, _cur = plan.upgrades(
                    row["class"], row["level"], self.roles[who], worn,
                    tips, found, ahead=far, itemdb=itemdb, links=links, prefs=self.prefs[who])
                best, late = {}, {}
                kept = rows_of.setdefault(who, {})
                for r in rows:
                    if r["item"] not in found:
                        continue
                    r["dungeon_origins"] = sources[who][r["item"]]
                    kept.setdefault(r["item"], {})[r["slot_id"]] = r
                    # Moving the worn weapon to the other hand can beat
                    # either plain swap: count the best way to wear it.
                    gain = r["gain"]
                    req = (r.get("info") or {}).get("req") or 0
                    if req > row["level"] + self.soon:
                        if gain > late.get(r["item"], (0, 0))[0]:
                            late[r["item"]] = (gain, req)
                    else:
                        best[r["item"]] = max(best.get(r["item"], 0), gain)
                fits[who], later[who] = best, late
        except Exception as err:
            errlog.note()
            self.tab.app.callbacks.post(lambda err=err: self.done(None, err))
            return
        self.tab.app.callbacks.post(lambda: self.done((fits, later, rows_of), None))

    def done(self, fits, err):
        if not self.tab.loot_search.finish(self):
            return
        self.tab.sync_dungeon_scores()
        if self.request != self.tab.score_request(self.name) or self.revision != gearplan.SCORING_REVISION:
            current = self.tab.picked_entry()
            if current and current["name"] == self.name:
                self.tab.check_loot(current)
            return
        if err is not None:
            if self.tab.picked_entry() and self.tab.picked_entry()["name"] == self.name:
                self.tab.dj_loot_note.configure(text="Could not check the drops: %s" % err)
            return
        planner = self.tab.app.gear_tab.planner
        if planner.get("obj") is None:
            planner["obj" if self.source.db is not None else "drops"] = self.source
        if self.itemdb and planner.get("itemdb") is None:
            planner["itemdb"] = self.itemdb
        fits, later, rows_of = fits
        self.tab.dj_fits[self.name] = fits
        self.tab.dj_later[self.name] = later
        self.tab.dj_scored[self.name] = rows_of
        for who, best in fits.items():
            for item_id, gain in best.items():
                self.tab.loot_gains.setdefault(item_id, {})[who] = gain
        if wowhead:
            self.tab.app.gear_tab.art["cache"] = wowhead.load_cache()
        if self.tab.dungeon_state["picked"] == self.name:
            current = self.tab.picked_entry()
            if current:
                self.tab.show_overview(current)
                self.tab.show_bosses(current)
                self.tab.show_quests(current)
                self.tab.show_fit_note(current)
