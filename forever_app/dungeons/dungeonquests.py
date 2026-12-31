"""A dungeon's quests, and what to do before going in."""
from forever_app.program import errlog
from forever_app.quests import questiedb
from forever_app.saved.questheadway import Progress
from forever_app.saved import whereabouts
from forever_altstatus.maps import towns
from forever_altstatus.quests import eligibility
from collections import defaultdict
from functools import partial
from tkinter import ttk
from forever_app.window import theme

QUEST_NOTE = "Quest data unavailable · quest rewards and quest guidance are hidden."


class DungeonQuests:
    """The Preparation and Quests pages."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.dj_quest_rows = {}

    def build(self):
        self.prep_box, self.prep_text = self.tab.dj_text(self.tab.dj_pages)
        self.tab.dj_pages.add(self.prep_box, text="Preparation")
        self.prep_box.bind("<Map>", lambda _: self.show_preparation(self.tab.index.picked_entry()))
        self.dj_quest_page = ttk.Frame(self.tab.dj_pages)
        self.tab.dj_pages.add(self.dj_quest_page, text="Quests")
        dj_quest_split = ttk.PanedWindow(self.dj_quest_page, orient="vertical")
        dj_quest_split.pack(fill="both", expand=True)
        self.dj_quest_tab = self.app.layout.Table("Dungeon quests", ("Quest", "Level", "Side", "Status"),
                             (230, 55, 70, 220), {"Level"}, parent=dj_quest_split,
                             stretch=("Quest", "Status"))
        self.dj_quest_tab.full_names(self.app.tooltip)
        self.dj_quest_tab.footer.pack_forget()
        dj_quest_split.add(self.dj_quest_tab.frame, weight=2)
        dj_quest_box, self.dj_quest_text = self.tab.dj_text(dj_quest_split)
        dj_quest_split.add(dj_quest_box, weight=3)
        self.app.layout.remember_split("dungeon quests", dj_quest_split)
        self.dj_quest_tab.tree.tag_configure("gain", foreground=theme.GOOD)
        self.dj_quest_tab.tree.tag_configure("dim", foreground=theme.DIM)
        self.tab.dj_clicks.append((self.dj_quest_tab, self.dj_quest_picked))

    # ---- Quests -----------------------------------------------------------------
    def show_preparation(self, e):
        people = self.tab.index.dj_people()
        if not e or not people:
            self.app.panel.rich_text(self.prep_text, [("Choose an instance and a character.", "dim")])
            return
        who = self.app.who.current_character()
        self.render_preparation(self.prep_text, e, who if who in people else people[0])

    def open_prep(self, who, e):
        text = self.app.panel.detail_window(("prep", who, e["name"]), "Prepare for " + e["name"],
                             lambda: self.open_prep(who, e), who=who)
        if text is not None:
            self.render_preparation(text, e, who, build=True)

    def render_preparation(self, text, e, who, build=False):
        from forever_app.dungeons import preparation
        from forever_app.quests import routeui
        row = self.app.by_name.get(who)
        plan = self.app.reference.plan
        zx = self.app.reference.zones
        parts = [(f"{e['name']} · {who}\n", "head")]
        if not build:
            parts.append(("For someone else, pick them at the top of the window.\n", "dim"))
        if not row or zx is None or plan is None or not self.tab.index.can_enter(e, who):
            parts.append(("This faction cannot enter." if not self.tab.index.can_enter(e, who) else
                          "Preparation needs a character and quest data.", "bad"))
            self.app.panel.rich_text(text, parts)
            return
        done = plan.completed.get(who, set())
        log = self.app.quest_logs.get(who, set())
        finished = Progress(self.app, who).ready()
        view = zx.route_view(log, self.app.prof_rows.get(who), self.app.reps.get(who), row.get("known_spells"), self.app.factions)
        prep = preparation.guide(view, e, row, done, log, finished, self.app.bags.get(who), self.app.equipment.get(who))
        if build:
            journey = self.app.routes.quest_journey(view, row, who)
            tasks = preparation.tasks(view, prep, row["level"], log, self.app.zones_tab.zone_pace(), self.tab.index.faction_of(who))
            route = view.plan_route(row["class"], row["race"], row["level"], done, log,
                                    where=whereabouts.middle(self.app.routes.where_is(who)), journey=journey, tasks=tasks)
            if tasks:
                parts.append(("Open outdoor steps · XP is for completing the quest. "
                              "After logout or /reload, press F5 for the next steps.\n", "dim"))
                routeui.stops(parts, route, journey, Progress(self.app, who),
                              partial(self.app.zones_tab.open_outdoor, who=who))
            else:
                parts.append(("No open outdoor steps with known locations. Check the chains below.\n", "dim"))
        else:
            parts.append(("Build a prep route\n", "link", ("call", partial(self.open_prep, who, e))))
        parts.append(("\nKeys and items to bring\n", "sub"))
        if not prep["items"]:
            parts.append(("No key or quest item recorded for this run.\n", "dim"))
        for item, label, status in prep["items"]:
            parts.append((label, "", ("item", item)) if item else (label, ""))
            parts.append(("  " + status + "\n", "dim"))
        if e.get("raid") == "BARROW":
            parts.append(("Optional door · Check the shard and reputation requirements in game. "
                          "The second quest lists 2 Arcanite Bars, a Greater Eternal Essence "
                          "and an Intricate Filigree.\n", "dim"))
        if not prep["paths"]:
            parts.append(("\nNo applicable quest chains recorded.\n", "dim"))
        journal_quests = {q["id"]: q for q in (e.get("fdj") or {}).get("quests", ())}
        for _target, steps in prep["paths"]:
            parts.append(("\n" + steps[-1][1] + "\n", "sub"))
            for i, name, state, either in steps:
                prefix = ("One of · " if either else "") + ("✓ " if state == "done" else "")
                parts.append((f"{prefix}{name}  #{i}", "", ("quest", i)))
                parts.append(("  " + state + "\n", "gain" if state in ("done", "available now") else "dim"))
                if i not in prep["actions"]:
                    continue
                action, spot = prep["actions"][i]
                if spot:
                    zone, x, y = spot[:3]
                    person = spot[3] if len(spot) > 3 else ""
                    label = towns.named(view.zone_name(zone), x, y)
                    pin = (x, y, None, person or name, "Preparation")
                    parts.append(("    " + action + " · " + (person + ", " if person else "") +
                                  f"{label} {x:.0f},{y:.0f}  ", ""))
                    parts.append(("Map\n", "link", ("call", partial(self.app.zones_tab.open_outdoor, label, who=who, stop=pin))))
                elif action == "Inside instance":
                    parts.append(("    Continue inside the instance.\n", "dim"))
                else:
                    # Item drops such as The Unsent Letter have no outdoor giver.
                    hint = journal_quests.get(i, {}).get({"Pick up": "pickup", "Objective": "objective",
                                                          "Hand in": "turnin"}.get(action))
                    if hint:
                        parts.append(("    " + hint + "\n", "dim"))
                        continue
                    detail = view.db.quest_details(i, view.zones) or {}
                    places = detail.get("starts" if action == "Pick up" else "ends") or []
                    label = ", ".join(filter(None, places[0][2:4])) if places and action != "Objective" else ""
                    parts.append((f"    {action} · {label or 'location unconfirmed'} · no map pin\n", "dim"))
        self.app.panel.rich_text(text, parts)

    def character_quest(self, zx, qid, who, row):
        if not zx:
            return {}
        if not getattr(zx, "rules", None):
            return zx.info(qid) or {}
        return zx.character_record(qid, self.app.prof_rows.get(who), self.app.reps.get(who),
                                   row.get("known_spells"), self.app.factions) or {}

    def quest_state(self, q, who):
        """(status text, sort key, style) for one character."""
        plan = self.app.reference.plan
        row = self.app.by_name.get(who) or {}
        done = plan.completed.get(who, set()) if plan else set()
        if q["id"] in done:
            return "done", 5, "dim"
        if q["id"] in (self.app.quest_logs.get(who) or ()):
            return "in the log, " + self._headway(q["id"], who), 0, "gain"
        side = "H" if self.tab.index.faction_of(who) == "H" else "A"
        if q["faction"] in ("Alliance", "Horde") and q["faction"][0] != side:
            return None
        if q["classes"] and row.get("class") not in q["classes"]:
            return None
        if row.get("level", 0) < (q["requires"] or 0):
            return "needs level %d" % q["requires"], 3, "dim"
        zx = self.app.reference.zones
        info = self.character_quest(zx, q["id"], who, row)
        if q.get("unavailable"):
            return "unavailable", 4, "dim"
        if not plan or who not in plan.completed:
            return "history unknown", 2, "dim"
        j = self.tab.book.the_journal()
        lead = j.lead_in(q["id"]) if j else []
        if info:
            fits = zx.applies(row.get("class"), row.get("race"))(q["id"], info)
            state = eligibility.status(q["id"], info, row.get("level"), done,
                                       self.app.quest_logs.get(who) or (), fits=fits)
            if state != "open":
                return self.restriction(zx, state, info, done)
        pre, either = eligibility.requirements(info)
        pending = [step for step in lead if step["id"] not in done and not step.get("breadcrumb")]
        if pending and not (pre or either):
            step = pending[0]
            return "See lead-in: " + (step.get("name") or "#%s" % step["id"]), 2, "dim"
        if not info:
            return "eligibility unverified", 2, "dim"
        return "can take it", 1, "gain"

    def _headway(self, qid, who):
        found = Progress(self.app, who).quest(qid)
        return "hand it in" if found.ready else found.summary()

    @staticmethod
    def restriction(zx, state, info, done):
        if state == "level":
            return "needs level %d" % info["req"], 3, "dim"
        if state != "locked":
            return "unavailable", 4, "dim"
        pre, either = eligibility.requirements(info)
        missing = [qid for qid in pre if qid not in done]
        if missing or (either and not any(qid in done for qid in either)):
            ids = missing or either
            first = (zx.info(ids[0]) or {}).get("name") or "Quest #%s" % ids[0]
            prefix = "Needs " if missing else "Needs one of "
            return prefix + first + (" +%d" % (len(ids)-1) if len(ids)>1 else ""), 2, "dim"
        return info.get("gate") or "unavailable", 2, "dim"

    def quests_of(self, e, who=None):
        """[{id, name, level, requires, faction, ...}]: the journal's quests,
        or the quest data's dungeon quests without it."""
        if self.app.reference.plan is None:
            return []
        if e["fdj"]:
            return [q for q in e["fdj"]["quests"] if not q["hidden"]]
        zx = self.app.reference.zones
        if zx is None:
            return []
        out, seen = [], set()
        for w in ([who] if who else self.tab.index.dj_people()):
            row = self.app.by_name[w]
            plan = self.app.reference.plan
            try:
                found = zx.dungeon_quests(e["al"]["name"] if e["al"] else e["name"],
                                          row["class"], row["race"], row["level"],
                                          plan.completed.get(w, set()) if plan else set(),
                                          also=e["key"])
            except Exception:
                errlog.note()
                found = []
            for qid, _state in found:
                if qid in seen:
                    continue
                seen.add(qid)
                info = zx.info(qid) or {}
                out.append({"id": qid, "name": info.get("name") or "quest %d" % qid,
                            "level": info.get("level") or 0, "requires": info.get("req") or 0,
                            "faction": "Both", "classes": None, "pickup": "", "turnin": "",
                            "objective": "", "note": "", "warning": "", "rewards": "",
                            "reward_items": [{"id": i, "name": ""} for i in zx.db.rewards_of(qid)],
                            "choice": False, "inside": False, "hidden": False})
        return out

    def show_quests(self, e):
        self.dj_quest_tab.clear()
        self.dj_quest_rows.clear()
        if self.app.reference.plan is None:
            self.app.panel.rich_text(self.dj_quest_text, [(QUEST_NOTE, "dim")])
            return
        people = self.tab.index.dj_people()
        keep = None
        for q in self.quests_of(e):
            states = [(w, self.quest_state(q, w)) for w in people]
            states = [(w, s) for w, s in states if s]
            if not states:
                continue
            if len(people) == 1:
                status = states[0][1][0]
            else:
                by = defaultdict(list)
                for w, s in states:
                    by[s[0]].append(w)
                status = "; ".join("%s: %s" % (k, ", ".join(v))
                                   for k, v in sorted(by.items(),
                                                      key=lambda t: self._state_rank(t[0])))
            best = min(s[1] for _w, s in states)
            style = "gain" if best <= 1 else "dim"
            side = {"Alliance": "Alliance", "Horde": "Horde"}.get(q["faction"], "Both")
            iid = self.dj_quest_tab.add((q["name"], q["level"] or "", side, status),
                                   {"Quest": q["name"].lower(), "Level": q["level"] or 0,
                                    "Side": side, "Status": (best, status)},
                                   tags=(style,))
            self.dj_quest_rows[iid] = q
            if q["id"] == self.tab.dungeon_state["quest"]:
                keep = iid
        if not self.dj_quest_tab.last_sort:
            self.dj_quest_tab.sort("Level", toggle=False)
        else:
            self.dj_quest_tab.resort()
        if keep is None and self.dj_quest_rows:
            keep = self.dj_quest_tab.tree.get_children()[0]
        if keep:
            self.dj_quest_tab.tree.selection_set(keep)
            self.show_dj_quest(self.dj_quest_rows[keep])
        else:
            self.app.panel.rich_text(self.dj_quest_text, [("No quests here for %s." % (
                people[0] if len(people) == 1 else "the characters shown"), "dim")])

    def _state_rank(self, text):
        order = ("in the log", "can take it", "Needs ", "See lead-in", "needs level",
                 "done")
        return next((n for n, k in enumerate(order) if text.startswith(k)), 9)

    def show_dj_quest(self, q):
        self.tab.dungeon_state["quest"] = q["id"]
        e = self.tab.index.picked_entry()
        parts = [(q["name"], "head", ("quest", q["id"])), ("\n", "")]
        bits = []
        if q["level"]:
            bits.append("Level %d" % q["level"])
        if q["requires"]:
            bits.append("can start at %d" % q["requires"])
        if q["faction"] in ("Alliance", "Horde"):
            bits.append(q["faction"] + " only")
        if q["classes"]:
            bits.append(", ".join(q["classes"]) + " only")
        if bits:
            parts.append((", ".join(bits) + "\n", "dim"))
        zx = self.app.reference.zones
        info = (zx.info(q["id"]) or {}) if zx else {}
        j, origin = self.tab.book.the_journal(), questiedb.source(zx.db if zx else None)
        lead = j.lead_in(q["id"]) if j else []
        if lead or info.get("pre_all") or info.get("pre_any"):
            heading = ("Requires all · " + origin if info.get("pre_all") else
                       "Requires one of · " + origin if info.get("pre_any") else
                       "Lead-in · ForeverDungeonJournal")
            def jump_to_requirements():
                start = self.dj_quest_text.search(heading, "1.0", stopindex="end")
                if start:
                    self.dj_quest_text.yview(start)
            parts.append(("View prerequisites and lead-in\n", "", ("call", jump_to_requirements)))
        if q["objective"]:
            parts.append(("\n" + q["objective"] + "\n", ""))
        self._quest_places(q, parts, zx)
        self._quest_rewards(q, parts, e)

        people = self.tab.index.dj_people()
        for w in people:
            s = self.quest_state(q, w)
            if s:
                parts.append(("%s: " % w, "sub"))
                parts.append(("%s\n" % s[0], s[2]))
        for field, title in (("pre_all", "Requires all"), ("pre_any", "Requires one of")):
            ids = info.get(field) or ()
            if ids:
                parts.append(("\n%s · %s\n" % (title, origin), "sub"))
                for qid in ids:
                    name = (zx.info(qid) or {}).get("name") or "Quest"
                    parts.append(("%s (#%s)\n" % (name, qid), "", ("quest", qid)))
        self._quest_prerequisites(lead, parts, people)

        # The quests that lead to it, from Questie, for the first character
        # who hasn't done it.
        who = next((w for w in people if (self.quest_state(q, w) or ("done",))[0] != "done"),
                   people[0] if people else None)
        plan = self.app.reference.plan
        if who and plan and not lead:
            chain = self.app.panel.quest_chain(q["id"], who, plan.completed.get(who, set()),
                                self.app.quest_logs.get(who, set()))
            if chain:
                parts += chain
        self.app.panel.rich_text(self.dj_quest_text, parts)

    def _quest_places(self, q, parts, zx):
        """Where to pick it up and hand it in, then the journal's notes."""
        if q["pickup"]:
            parts.append(("\nPick it up: ", "sub"))
            parts.append((q["pickup"] + "\n", ""))
        if q["turnin"]:
            parts.append(("Hand it in: ", "sub"))
            parts.append((q["turnin"] + "\n", ""))
        parts += self._people_on_map(q["id"], zx)
        if q["note"]:
            parts.append(("\n" + q["note"] + "\n", "dim"))
        if q["warning"]:
            parts.append((q["warning"] + "\n", "bad"))

    def _people_on_map(self, qid, zx):
        """Who starts and ends the quest, each linked to where they stand."""
        details = ((zx.db.quest_details(qid) if zx else None) or {})
        parts = []
        for role, key, note in (("start", "starts", "start"), ("end", "ends", "hand in")):
            for person in details.get(key, ())[:2]:
                link = self.app.panel.person_link(zx, person, self.tab.index.dj_people()[0] if self.tab.index.dj_people() else None, role)
                if link:
                    parts += [(", " if parts else "On the map: ", "" if parts else "sub"),
                              (person[2], "", link), (" (%s)" % note, "dim")]
        return parts + [("\n", "")] if parts else []

    def dj_quest_picked(self, iid):
        if iid in self.dj_quest_rows:
            self.dj_quest_tab.tree.selection_set(iid)
            self.show_dj_quest(self.dj_quest_rows[iid])

    def _quest_rewards(self, q, parts, e):
        if q["reward_items"]:
            parts.append(("\n%s\n" % ("Choose one reward:" if q["choice"] else "Rewards:"),
                          "sub"))
            for r in q["reward_items"]:
                parts.append(("   ", ""))
                origin = "Quest: %s" % q["name"]
                parts.append((r["name"] or self.app.panel.item_name(r["id"]), "",
                              ("call", lambda i=r["id"], o=origin: self.tab.loot.open_dj_item(e, i, o))))
                gains = self.tab.loot.gains_for(e, r["id"]) if e else []
                if gains:
                    parts.append(("  upgrade for ", "gain"))
                    for n, (w, g) in enumerate(gains):
                        parts.append((", " if n else "", "gain"))
                        parts.append(("%s +%.1f" % (w, g), "",
                                      ("call", lambda i=r["id"], o=origin, w=w:
                                       self.tab.loot.open_dj_item(e, i, o, w))))
                parts.append(("\n", ""))
        elif q["rewards"]:
            parts.append(("\nRewards: %s\n" % q["rewards"].replace("\n", ", "), "dim"))

    def _quest_prerequisites(self, lead, parts, people):
        if lead:
            parts.append(("\nLead-in · ForeverDungeonJournal\n", "sub"))
            plan = self.app.reference.plan
            who = people[0] if len(people) == 1 else None
            for n, step in enumerate(lead, 1):
                qid = step["id"]
                parts.append(("%d. %s (#%d)" % (n, step.get("name") or "Quest", qid),
                              "", ("quest", qid)))
                states = []
                if step.get("breadcrumb"):
                    states.append("optional lead")
                if step.get("itemStep"):
                    states.append("item step")
                if who:
                    if qid in (self.app.quest_logs.get(who) or {}):
                        states.append("in the log")
                    elif plan and who in plan.completed:
                        states.append("done" if qid in plan.completed[who] else "not recorded complete")
                    else:
                        states.append("history unknown")
                parts.append(("  ·  " + ", ".join(states) + "\n" if states else "\n", "dim"))
                for key, label in (("pickup", "Pick up"), ("objective", "Objective"), ("turnin", "Turn in")):
                    if isinstance(step.get(key), str) and step[key]:
                        parts.append(("    %s: %s\n" % (label, step[key]), ""))
