"""The Professions tab: ranks, recipes and the levelling plan."""
from forever_app.saved import altdata
from forever_app.saved.altdata import coin, money
from forever_altstatus.facts import DIFFICULTY
from forever_app.items import disenchant
from forever_app.professions import profplan, skillup
from forever_app.saved import identity
from forever_app.window import theme
import tkinter as tk
from forever_app.window.theme import DIFFICULTY as DIFFICULTY_FG
from forever_altstatus.professions.training import next_rank
from collections import defaultdict
from functools import partial
from tkinter import ttk
from forever_app.online import weblinks
from forever_app.program import ownfiles
from forever_app.window import widgets
from forever_app.window.emptypages import no_profession
from forever_ui.preferred_crafts import PreferredCrafts
from forever_app.professions.sharedstock import SharedStock
from forever_app.professions.learnlist import LearnList
from forever_app.professions.practiceplan import PracticePlan
from forever_app.professions.recipefind import RecipeFind
from forever_altstatus.professions import practice
from forever_altstatus.wording import plural


class ProfessionsTab:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook
        self.preferred = PreferredCrafts(self, coin)
        self.learn, self.practice, self.find = LearnList(self), PracticePlan(self), RecipeFind(self)
        self.shared = SharedStock(app)

    def bind_navigation(self, nav):
        self.SKILL_UP = {0: "always gives a skill point", 1: "usually gives a skill point",
                    2: "sometimes gives a skill point", 3: "no longer gives skill points"}

        nav.on_click(self.recipe_tab, self.open_recipe)
        nav.on_click(self.learn.table, self.learn.open)
        self.learn.table.context_menu()
        self.prof_tab.context_menu()
        self.prof_tab.keyboard.open = self.pick_cell
        self.find.box.leads_to(self.recipe_tab.keyboard, self.learn.table.keyboard)
        self.recipe_tab.context_menu(lambda iid: self.preferred.menu(*self.recipe_rows[iid]))
        nav.visit(self.prof_frame, lambda who: who and self.follow_profession(who))
        nav.empty(lambda show: show(self.prof_tab.body, no_profession(self.app.prof_rows)))
        nav.empty(lambda show: show(self.recipe_tab.body, None if any(self.app.recipes.values()) or no_profession(self.app.prof_rows) else "recipes"))

    def go_professions(self, who):
        self.app.navigation.go_to(self.prof_frame, who)

    def in_professions(self):
        return self.notebook.select() == str(self.prof_frame)

    def renew_recipes(self):
        """What the list says changed. Draw it now, or later where nobody is looking at it."""
        if self.in_professions():
            self.show_recipes()
        else:
            self.app.fills.again(self.prof_frame)

    def refresh_columns(self, old_profs):
        self.plan_data["data"] = self.load_plan_data()
        if self.app.prof_names != old_profs:
            self.prof_tab.set_columns(("Character",) + tuple(self.app.prof_names),
                                      (150,) + (105,) * len(self.app.prof_names), set(self.app.prof_names))

    def open_recipe(self, iid):
        if iid not in self.recipe_rows:
            return
        self.show_recipe(*self.recipe_rows[iid])

    def pick(self, who, prof):
        """Show one character's recipes for one profession."""
        if who:
            self.picked_prof.update(who=who, prof=prof)
            self.show_recipes()
            self.plan_sync()

    def select_recipe(self, item_id):
        iid = next((i for i, (r, *_) in self.recipe_rows.items() if item_id and r["item"] == item_id), None)
        if iid:
            self.recipe_tab.tree.selection_set(iid)
            self.recipe_tab.tree.focus(iid)
            self.recipe_tab.see(iid)

    def current(self, r, who, prof):
        """The same recipe in the data shown now, or `r` when the character no longer has it."""
        known = (self.app.recipes.get(who) or {}).get(prof) or {"recipes": ()}
        return next((x for x in known["recipes"] if (x["name"], x["item"]) == (r["name"], r["item"])), r)

    def show_recipe(self, r, who, prof):
        text = self.app.panel.detail_window(("recipe", who, prof, r["name"]), r["name"],
                             lambda: self.show_recipe(self.current(r, who, prof), who, prof), who=who)
        if text is None:
            return
        colour = r["colour"]
        text.tag_configure("q", foreground=DIFFICULTY_FG.get(colour, theme.TEXT),
                           font=theme.font(3, True))
        parts = [(r["name"] + "\n", "q")]
        sub = [x for x in (prof, r["category"]) if x]
        parts.append(("  \u00b7  ".join(sub) + "\n", "dim"))
        if colour is not None:
            parts.append(("%s for %s%s\n" % (
                self.SKILL_UP[colour][0].upper() + self.SKILL_UP[colour][1:], who,
                " (grey at %d)" % r["grey"] if r.get("grey") else ""), ""))
        if r["item"]:
            parts.append(("Makes: ", "sub"))
            parts.append((("%d x " % r["made"]) if r["made"] > 1 else "", ""))
            parts.append((self.app.panel.item_name(r["item"]), "", ("item", r["item"])))
            parts.append(("\n", ""))
        if r["can_make"] is not None:
            parts.append(("%s can make %d now (bags and bank)\n" % (who, r["can_make"]),
                          "gain" if r["can_make"] else "dim"))
        self.shared.reagents(parts, r)
        self.shared.words(parts, who, r)
        if r["reagents"]:
            parts += [self.app.shopping.for_recipe(who, r), ("\n", "")]
        parts += self.app.item_links.recipe_value(who, prof, r)
        if r["item"]:
            parts += [("\n", ""), ("Open what it makes on Wowhead", "",
                                   ("url", weblinks.WOWHEAD_ITEM_PAGE % r["item"]))]
        self.app.panel.rich_text(text, parts)
        if r["item"]:
            self.app.panel.add_item_picture(text, r["item"], ("recipe", who, prof, r["name"]))

    def build(self):
        self._build_recipes()
        self._build_planner()
        self._build_events()

    def _build_recipes(self):
        # ---- Professions ------------------------------------------------------
        # The rank grid on top; click a profession cell and that character's
        # recipes for it are listed underneath.
        self.prof_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.prof_frame, text="Professions")
        prof_split = ttk.PanedWindow(self.prof_frame, orient="vertical")
        self.app.layout.remember_split("professions", prof_split)
        prof_split.pack(fill="both", expand=True)

        self.prof_tab = self.app.layout.Table("Professions", ("Character",) + tuple(self.app.prof_names),
                         (150,) + (105,) * len(self.app.prof_names), set(self.app.prof_names),
                         parent=prof_split)
        prof_split.add(self.prof_tab.frame, weight=1)

        self.recipe_box = ttk.Frame(prof_split)
        prof_split.add(self.recipe_box, weight=2)
        self.recipe_head = ttk.Frame(self.recipe_box)
        self.recipe_head.pack(side="top", fill="x")
        self.learn.build_switch(self.recipe_head)
        self.find.build(self.recipe_head)
        self.recipe_heading = ttk.Label(self.recipe_head, anchor="w", padding=(4, 8, 4, 2), font=theme.font(1, True))
        self.recipe_heading.pack(side="left", fill="x", expand=True)
        widgets.on_width(self.recipe_heading, lambda width: self.recipe_heading.configure(wraplength=max(200, width - theme.dense(12))))
        self.learn.build(self.recipe_box)
        self.recipe_tab = self.app.layout.Table(
            "Recipes", ("Recipe", "Category", "Skill-up", "Can make", "From everyone", "Gathered / crafted (have)",
                        "Vendor (have, each)", "Vendor cost"),
            (210, 140, 70, 70, 95, 330, 300, 85), {"Can make", "From everyone", "Vendor cost"}, parent=self.recipe_box)
        self.recipe_tab.full_names(self.app.tooltip)
        self.recipe_tab.frame.pack(side="top", fill="both", expand=True)
        for value, colour in DIFFICULTY_FG.items():
            self.recipe_tab.tree.tag_configure("d%d" % value, foreground=colour)
        self.recipe_tab.footer.pack_forget()
        # The reagents are in the details panel now (click a recipe), so the list
        # keeps to the columns worth scanning and sorting.
        self.recipe_tab.tree.configure(displaycolumns=("Recipe", "Category", "Skill-up", "Can make", "From everyone", "Vendor cost"))
        self.app.help.add(self.prof_frame, "Ranks",
                 "▲ means you can train now. Journeyman, Expert and Artisan can be learned "
                 "at 50, 125 and 200 (levels 10, 20 and 35). You need them to go past "
                 "75, 150 and 225 respectively. Secondary skills may need a book or quest.")
        self.app.help.add(self.prof_frame, "Recipes",
                 "Click a profession, then a recipe for reagents. Can make counts bags and "
                 "bank. — means reagents are unknown, 0 means materials are short. "
                 "From everyone adds what the others could send. + ? means some vendor prices are missing. Orange always gives a skill "
                 "point, yellow usually, green sometimes and grey never.")
        self.app.help.add(self.prof_frame, "Levelling plan",
                 "Choose a character and profession, then Show plan. It also counts that "
                 "character's mailbox. Follow the Forever guide to your cap or change the "
                 "target. The account estimate lists what others can send, excluding "
                 "soulbound items and materials kept for someone else. Mark future "
                 "professions proposed or confirmed. Learning one supersedes the plan.")

    def _build_planner(self):
        self.picked_prof, self.plan_picked = {"who": None, "prof": None}, False

        self.recipe_rows = {}                     # recipe list row -> (recipe, who, profession)

        # -- Levelling plan: a profession's route for one character, with what
        # the rest of the account can send them (profplan.py).
        plan_bar = ttk.Frame(self.recipe_box)
        plan_bar.pack(side="top", fill="x", before=self.recipe_head)
        ttk.Label(plan_bar, text="Levelling plan for", padding=(4, 6)).pack(side="left")
        self.plan_who = tk.StringVar()
        ttk.Label(plan_bar, textvariable=self.plan_who, font=theme.font(0, True), foreground=theme.GOLD).pack(side="left")
        ttk.Label(plan_bar, text="in", padding=(4, 6)).pack(side="left")
        self.plan_prof = tk.StringVar()
        self.plan_prof_box = ttk.Combobox(
            plan_bar, textvariable=self.plan_prof, state="readonly", width=16,
            values=[*(profplan.R.ROUTES[k]["name"] for k in sorted(profplan.R.ROUTES)), *practice.PROFESSIONS])
        self.plan_prof_box.pack(side="left", padx=4)
        self.show_plan = ttk.Button(plan_bar, text="Show plan", style="Accent.TButton", command=lambda: self.open_plan())
        self.show_plan.pack(side="left", padx=8)
        self.plan_notice = ttk.Label(plan_bar, anchor="w", justify="left")
        self.plan_notice.pack(side="left", fill="x", expand=True)
        self.plan_notice.bind("<Configure>", lambda e: self.plan_notice.configure(wraplength=max(100, e.width - theme.dense(8))))

        self.plan_prof_box.bind("<<ComboboxSelected>>", lambda e: self.pick_plan())

        self.migrate_saved()
        self.plan_data = {"data": self.load_plan_data()}

    def _build_events(self):
        self.plan_holdings_ids = {}
        self.plan_recipe_ids = {}

        self.prof_tab.tree.bind("<ButtonRelease-1>", self.on_prof_click)

        self.app.tab(self.notebook, self.prof_frame, self.fill_professions)

    def pick_plan(self):
        """Chosen from the list, so it stays when the character changes, learned or not."""
        self.plan_picked = True
        self.select_route(self.plan_prof.get())

    def select_route(self, prof):
        selected, notice = profplan.plan_sync(prof, self.plan_prof.get())
        self.plan_prof.set(selected)
        self.plan_notice.configure(text=notice)
        self.show_plan.state(["disabled"] if notice or not self.plan_who.get() else ["!disabled"])

    def raw_plans(self):
        if "profession plan" in self.app.saving.pending_writes:
            return self.app.saving.pending_writes["profession plan"][0]
        return profplan.load_plans(ownfiles.HERE)

    def write_plans(self, data):
        return self.app.saving.persist("profession plan", data, lambda raw: profplan.save_plans(ownfiles.HERE, raw))

    def load_plan_data(self):
        """profession-plan.json, with its characters (saved by GUID) turned
        into the names shown; the rest is kept to be saved back untouched."""
        raw = self.raw_plans()
        shown = {part: self.app.who.by_label(raw.get(part)) for part in ("plans", "reserves", "preferred")}
        return dict({part: mine for part, (mine, _rest) in shown.items()},
                    _rest={part: rest for part, (_mine, rest) in shown.items()})

    def migrate_saved(self):
        """Move roles, goals and plans saved under a name (older files) or a
        provisional full-name key to the character's GUID key while the name
        still belongs to one character, so they aren't stranded when a second
        character with that name turns up. Files are only written if
        something moved."""
        raw = self.app.gear_tab.load_raw_roles()
        if raw:
            top = {k: v for k, v in raw.items() if not k.startswith("_")}
            top, moved = identity.migrate(self.app.by_name, top)
            second, moved2 = identity.migrate(self.app.by_name, raw.get("_second") or {})
            prefs, moved3 = identity.migrate(self.app.by_name, raw.get("_prefs") or {})
            paths, moved4 = identity.migrate(self.app.by_name, raw.get("_route_roles") or {})
            if moved or moved2 or moved3 or moved4:
                out = {k: v for k, v in raw.items() if k.startswith("_")}
                out.update(top)
                if second:
                    out["_second"] = second
                if prefs:
                    out["_prefs"] = prefs
                if paths:
                    out["_route_roles"] = paths
                self.app.gear_tab.write_roles(out)
        previous = self.app.settings.get("goals", [])
        goals, conflicts = identity.migrate_goals(self.app.by_name, previous)
        if goals != previous:
            self.app.settings["goals"] = goals
            if conflicts:
                self.app.settings.setdefault("goal_conflicts", []).extend(conflicts)
            self.app.saving.persist_settings()
        plans = self.raw_plans()
        new_plans, m1 = identity.migrate(self.app.by_name, plans.get("plans"))
        new_res, m2 = identity.migrate(self.app.by_name, plans.get("reserves"))
        new_picks, m3 = identity.migrate(self.app.by_name, plans.get("preferred"))
        if m1 or m2 or m3:
            self.write_plans({"plans": new_plans, "reserves": new_res, "preferred": new_picks})

    def follow_profession(self, who):
        # Keep the chosen profession where they have it, and the levelling plan's either way.
        if who != self.picked_prof["who"]:
            self.picked_prof.update(who=who, prof=self.find.theirs(who, self.picked_prof["prof"]))
            self.show_recipes()
        if who != self.plan_who.get():
            self.plan_who.set(who)
            if not self.plan_picked:
                self.select_route(self.picked_prof["prof"])
        self.app.layout.select_row(self.prof_tab, who)

    def plan_sync(self):
        """Follow the character and profession picked in the grid."""
        names = list(self.app.who.visible())
        who, prof = self.picked_prof["who"], self.picked_prof["prof"]
        if who in names:
            self.plan_who.set(who)
        elif self.plan_who.get() not in names:
            self.plan_who.set(names[0] if names else "")
        self.select_route(prof)

    def save_plan_data(self):
        data = self.plan_data["data"]
        rest = data.get("_rest") or {}
        return self.write_plans({part: self.app.who.by_key(data[part], rest.get(part) or {})
                                 for part in ("plans", "reserves", "preferred")})

    def plan_target(self, who, prof):
        """Where the plan stops: what was set, else the current cap, else 75."""
        entry = (self.plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        if entry.get("target"):
            return entry["target"]
        rank, top = self.app.prof_rows.get(who, {}).get(prof, (0, 0))
        return top if top and top > rank else (300 if rank else 75)

    def plan_route(self, who, prof, target=None, *, usual=False):
        """The route with the character's preferred crafts in it, or the guide's own when `usual`."""
        key = profplan.route_key(prof)
        if not key:
            return None
        cls = (self.app.by_name.get(who) or {}).get("class")
        route = profplan.Route(key, to=target or self.plan_target(who, prof), cls=cls)
        if not usual:
            self.preferred.apply(route, who, prof)
        return route

    def plan_holdings(self):
        return profplan.Holdings(self.app.items)

    def item_link(self, route, key, count=None, *, label=None):
        """(text, style, link) for an item named in a route."""
        item_id = self.plan_holdings_ids.get(key) or self.plan_recipe_ids.get(key)
        label = (label or route.show(key)) + ("" if count is None else " x%d" % count)
        return (label, "", ("item", item_id)) if item_id else (label, "")

    def vendor_each(self, route, key, data):
        each = skillup.vendor(data, key, self.plan_holdings_ids, self.app.vendor_prices)
        return each if each is not None else profplan.R.VENDOR_PRICES.get(route.show(key))

    def change_plan(self, who, prof, status=None, target=None):
        if status:
            profplan.set_status(self.plan_data["data"], who, prof, status, target=target)
        else:
            profplan.set_target(self.plan_data["data"], who, prof, target)
        self.save_plan_data()
        self.open_plan(who, prof, again=True)

    def change_reserve(self, who, key, count, prof):
        kept = self.plan_data["data"]["reserves"].setdefault(who, {})
        if count:
            kept[key] = count
        else:
            kept.pop(key, None)
        self.save_plan_data()
        self.open_plan(who, prof, again=True)

    def drop_hint(self, data, item):
        def npc_name(npc):
            db, _ = self.app.reference.quest_db()
            return db.npc(npc).get(1) if db else None
        return skillup.drop_source(data.get("sources", {}).get(str(item), {}), npc_name)

    def plan_steps(self, parts, result, top, level, data):
        """One block per remaining craft. Only scheduled batches spend stock."""
        return PlanSteps(self).run(parts, result, top, level, data)

    def _plan_prices(self, holdings, prof):
        self.plan_holdings_ids.clear()
        self.plan_holdings_ids.update(holdings.ids)
        plan_prices = skillup.load(self.app.game_addons)
        for key, (item, _price) in plan_prices.get("vendors", {}).items():
            self.plan_holdings_ids.setdefault(key, item)
        for item_id, name in self.app.item_names.items():
            self.plan_holdings_ids.setdefault(str(name).lower(), item_id)
        # Output IDs can be known from a recipe even if no one holds the
        # item. Keep link lookups independent of the existing price lookup.
        self.plan_recipe_ids.clear()
        for book in self.app.recipes.values():
            for recipe in (book.get(prof) or {}).get("recipes", ()):
                if recipe.get("item") and recipe.get("name"):
                    self.plan_recipe_ids.setdefault(recipe["name"].lower(), recipe["item"])
        return plan_prices

    def _work_out(self, who, holdings, start, reserves, route):
        route.vendors(self.plan_holdings_ids, self.app.vendor_ids,
                      lambda item: self.app.panel.item_sources(item).get("vendors"))
        return profplan.plan(route, who, holdings, start, reserves)

    def open_plan(self, who=None, prof=None, again=False):
        who, prof = who or self.plan_who.get(), prof or self.plan_prof.get()
        if not who or not prof:
            return
        route = self.plan_route(who, prof)
        if prof in practice.PROFESSIONS:
            self.practice.open(who, prof)
            return
        if route is None:
            self.app.say("There's no levelling route for %s yet." % prof)
            return
        key = ("plan", who, prof)
        if again and self.app.panel.nav["stack"] and self.app.panel.nav["stack"][-1][0] == key:
            self.app.panel.nav["stack"].pop()
        text = self.app.panel.detail_window(key, "%s plan: %s" % (prof, who),
                             lambda: self.open_plan(who, prof), who=who)
        if text is None:
            return
        holdings = self.plan_holdings()
        plan_prices = self._plan_prices(holdings, prof)
        reserves = self.plan_data["data"]["reserves"]
        rank, top = self.app.prof_rows.get(who, {}).get(prof, (0, 0))
        level = (self.app.by_name.get(who) or {}).get("level")
        start = max(rank, 1)
        work_out = partial(self._work_out, who, holdings, start, reserves)
        result = work_out(route)
        parts = [("%s - %s\n" % (who, prof), "sub")]

        self._plan_trainer(parts, who, prof)

        # Plan status next to what the game shows.
        self._plan_status(parts, who, prof, rank, top, start, route)
        self.preferred.section(parts, who, prof, result, lambda other: PlanSteps(self).totals(
            work_out(other), who, top, level, plan_prices))
        if prof == "Enchanting":
            parts += disenchant.section(self.app, who, reserves, result["steps"], partial(self.open_plan, who, prof, again=True))

        def jump(heading):
            index = text.search("\n" + heading + "\n", "1.0", stopindex="end")
            if index:
                text.yview(index + " +1line")

        parts += [("\nSteps\n", "head"),
                  ("Jump to materials", "", ("call", lambda: jump("How far the materials go"))),
                  ("  ·  Estimated crafts in route order\n", "dim")]
        if result["steps"] and not result["steps"][0]["current"] and start < route.target:
            parts.append(("Jump to current step", "", ("call", lambda: text.yview(
                text.search("CURRENT  ", "1.0", stopindex="end") or "1.0"))))
            parts.append(("\n", ""))
        self.plan_steps(parts, result, top, level, plan_prices)

        self._plan_coverage(parts, jump, who, result, route)

        self._plan_transfers(parts, who, result, route)

        self._plan_purchases(parts, result, route, plan_prices)

        self._plan_reservations(parts, result, reserves, who, route, prof, holdings)

        if route.notes:
            parts.append(("\nNotes\n", "sub"))
            parts += [("%s\n" % note, "dim") for note in route.notes]
        if route.source:
            parts += [("\n", ""), ("Route from wow-professions.com", "",
                                   ("url", route.source)), ("\n", "")]
        self.app.panel.rich_text(text, parts)
        # The normal two-column hanging indent wastes space on long recipes.
        text.tag_remove("hang", "1.0", "end")
        text.tag_configure("plan_wrap", lmargin2="10p")
        text.tag_add("plan_wrap", "1.0", "end")

    def _instead_of_recipes(self, who, prof, rank, entry):
        """The heading where there are no known recipes to list, or the ones to learn are listed instead."""
        if not rank:
            return "%s doesn't know %s." % (who, prof)
        if entry is None:
            return ("%s - %s %d/%d. No recipes recorded yet: open the %s window on %s once in game with the Forever Alt Status "
                    "addon on." % (who, prof, rank[0], rank[1], prof, who))
        return self.learn.show(who, prof, rank) if self.learn.learning() else ""

    def _list_recipe(self, who, prof, r, unnamed, unpriced):
        """One row. A reagent without a name, or without a vendor's price, is added to those lists."""
        gathered, bought = [], []
        cost, cost_known = 0, True
        for item_id, qty, have in r["reagents"]:
            name = self.app.item_names.get(item_id)
            if not name:
                unnamed.append(item_id)
                name = "item %d" % item_id
            if item_id in self.app.vendor_ids:
                each = self.app.vendor_prices.get(item_id)
                if each is None:
                    cost_known = False
                    unpriced.add(item_id)
                    bought.append("%s x%d (%d)" % (name, qty, have))
                else:
                    cost += each * qty
                    bought.append("%s x%d (%d, %s)" % (name, qty, have, coin(each)))
            else:
                gathered.append("%s x%d (%d)" % (name, qty, have))
        if not bought:
            cost_text, cost_sort = "", -1
        else:
            cost_text = altdata.recipe_vendor_cost(cost, cost_known)
            cost_sort = cost if cost_known else cost + 0.5
        capacity, capacity_sort = altdata.recipe_capacity(r["can_make"])
        colour = r["colour"]
        made = " (makes %d)" % r["made"] if r["made"] and r["made"] > 1 else ""
        gathered_text = ", ".join(gathered) or \
            ("-" if bought else "(reagents not recorded)")
        bought_text = ", ".join(bought) or "-"
        self.recipe_rows[self.recipe_tab.add(
            (self.preferred.star(who, prof, r) + r["name"] + made, r["category"] or "-",
             DIFFICULTY.get(colour, "?"),
             capacity, self.shared.shown(who, r)[0],
             gathered_text, bought_text, cost_text),
            {"Recipe": r["name"].lower(),
             "Category": (r["category_order"], r["category"].lower(), r["name"].lower()),
             "Skill-up": (9 if colour is None else colour, r["name"].lower()),
             "Can make": capacity_sort, "From everyone": self.shared.shown(who, r)[1],
             "Gathered / crafted (have)": gathered_text.lower(),
             "Vendor (have, each)": bought_text.lower(),
             "Vendor cost": cost_sort},
            tags=("d%d" % colour,) if colour is not None else ())] = (r, who, prof)

    def show_recipes(self):
        self.learn.arrange()
        self.recipe_tab.clear(tuple(self.picked_prof.values()))
        self.recipe_rows.clear()
        self.find.box.found(0, 0)
        who, prof = self.picked_prof["who"], self.picked_prof["prof"]
        if not who or who not in self.app.who.visible():
            # Nobody picked yet: the first character shown with recipes saved.
            who = next((w for w in self.app.who.visible() if self.app.recipes.get(w)), None)
            prof = next((p for p in self.app.prof_names if p in self.app.recipes.get(who, {})), None) \
                if who else None
            self.picked_prof.update(who=who, prof=prof)
        if not who or not prof:
            self.recipe_heading.configure(
                text="Click a character's profession above to list their recipes here.")
            return
        rank = self.app.prof_rows.get(who, {}).get(prof)
        entry = self.app.recipes.get(who, {}).get(prof)
        other = self._instead_of_recipes(who, prof, rank, entry)
        if other:
            self.recipe_heading.configure(text=other)
            return

        unnamed, unpriced = [], set()
        for r in self.find.shown(entry["recipes"]):
            self._list_recipe(who, prof, r, unnamed, unpriced)

        bits = ["%s - %s %d/%d" % (who, prof, entry["skill"], entry["max"]),
                self.find.count(self.recipe_rows, entry["recipes"])]
        if entry["read_at"] is not None and entry["read_at"] != entry["skill"]:
            bits.append("colours as of skill %d - open the window in game to update"
                        % entry["read_at"])
        if unpriced:
            bits.append("%s without a price: visit a vendor that sells "
                        "%s with the Forever Alt Status addon on" % (
                            plural(len(unpriced), "vendor reagent"),
                            "it" if len(unpriced) == 1 else "them"))
        if unnamed:
            bits.append("%s: %s" % (
                plural(len(unnamed), "unnamed reagent"),
                "looking them up on Wowhead..." if self.app.downloads.fetch_busy()
                else "Data > Fetch icons and tooltips from Wowhead names them"))
        self.recipe_heading.configure(text="   ·   ".join(bits))
        # Default order is the game's: category, then name.
        if self.recipe_tab.last_sort:
            self.recipe_tab.resort()
        else:
            self.recipe_tab.sort("Category")

    def on_prof_click(self, event):
        tree = self.prof_tab.tree
        if tree.identify_region(event.x, event.y) != "cell":
            return
        iid = tree.identify_row(event.y)
        index = int(tree.identify_column(event.x).lstrip("#") or 0) - 1
        if iid and index >= 0:
            self.pick_cell(iid, index)

    def pick_cell(self, iid, index=0):
        who = self.prof_tab.tree.item(iid, "values")[0]
        if index == 0:
            # The name itself: their first profession with recipes recorded.
            known = self.app.recipes.get(who, {})
            prof = next((p for p in self.app.prof_names if p in known), None) \
                or next(iter(self.app.prof_rows.get(who, {})), None)
        else:
            prof = self.prof_tab.columns[index]
        self.app.who.choose_character(who)
        self.picked_prof.update(who=who, prof=prof)
        self.show_recipes()
        self.plan_sync()

    def fill_professions(self):
        self.prof_tab.clear()
        for who in self.app.who.visible():
            entry = self.app.prof_rows.get(who, {})
            values, sort_values = [who], {"Character": who.lower()}
            for profession in self.app.prof_names:
                rank, maximum = entry.get(profession, (0, 0))
                if profession not in entry:
                    text = ""                     # blank, so the ranks stand out
                elif maximum:
                    text = "%d/%d" % (rank, maximum)
                    step = next_rank(profession, rank, maximum,
                                     (self.app.by_name.get(who) or {}).get("level") or 0)
                    if step and step[0] == "ready":
                        text += "  \u25b2"       # the next rank can be learned
                else:
                    text = str(rank)
                values.append(text)
                sort_values[profession] = rank if profession in entry else -1
            self.prof_tab.add(tuple(values), sort_values)
        if self.app.prof_from_skillet:
            self.prof_tab.footer.configure(
                text="From Skillet (may include unlearned professions): %s."
                     % ", ".join(self.app.prof_from_skillet))
            self.prof_tab.footer.pack(side="bottom", fill="x", before=self.prof_tab.body)
        else:
            self.prof_tab.footer.pack_forget()
        self.prof_tab.resort()
        who = self.app.who.current_character()
        if who:
            self.picked_prof.update(who=who, prof=self.find.theirs(who, self.picked_prof["prof"]) if who != self.picked_prof["who"]
                                    else self.picked_prof["prof"])
            self.app.layout.select_row(self.prof_tab, who)
        self.show_recipes()
        self.plan_sync()

    def _plan_trainer(self, parts, who, prof):
        places, origin = self.app.routes.nearby(who)
        if prof in places:
            ready = self.app.panel.rank_ready(who, prof)
            parts.append(("Nearest trainer for %s from %s\n" % (" ".join(filter(None, (ready, prof))), origin), "sub"))
            if not self.app.panel.trainer_line(parts, who, prof):
                self.app.panel.service_line(parts, who, places[prof])
            parts.append(("%s\n\n" % ("You can learn it now." if ready else
                                      "Check rank requirements below before travelling."), "gain" if ready else "dim"))
        else:
            parts.append(("Nearest services\n", "link", ("call", lambda: self.app.panel.open_services(who))))

    def _plan_status(self, parts, who, prof, rank, top, start, route):
        entry = (self.plan_data["data"]["plans"].get(who) or {}).get(prof) or {}
        status = entry.get("status")
        if rank:
            parts.append(("Learned: %d/%d" % (rank, top), "gain"))
            if status == "proposed":
                parts.append(("  (your plan still says proposed: ", "dim"))
                parts.append(("mark it confirmed", "", (
                    "call", lambda: self.change_plan(who, prof, "confirmed"))))
                parts.append((")", "dim"))
            elif status:
                parts.append(("  (plan: %s)" % status, "dim"))
            parts.append(("\n", ""))
        else:
            parts.append(("Not learned. Plan: %s   " % (status or "none"), ""))
            for choice, label in (("proposed", "propose"), ("confirmed", "confirm"),
                                  ("superseded", "drop")):
                if choice != status:
                    parts.append((label, "", ("call", lambda c=choice: self.change_plan(
                        who, prof, c))))
                    parts.append(("   ", ""))
            parts.append(("\n", ""))
        if entry.get("history"):
            parts.append(("History: %s\n" % ", ".join(
                "%s %s" % (status_word, when) for when, status_word in entry["history"]),
                "dim"))

        target_text = ("Plan from %d to %d" % (start, route.target) if start < route.target
                       else "Target %d reached" % route.target)
        parts.append((target_text + "   ", ""))
        for cap in sorted({c for c in (top, 75, 150, 225, 300)
                           if c and c > start and c != route.target}):
            parts.append(("to %d" % cap, "", ("call", lambda c=cap: self.change_plan(
                who, prof, target=c))))
            parts.append(("  ", ""))
        parts.append(("\n", ""))

    def _plan_coverage(self, parts, jump, who, result, route):
        def reach(label, sim):
            stop = sim["stopped"]
            why = ("all the way" if not stop else "runs out in %s (%d-%d)"
                   % (stop["craft"], stop["from"], stop["to"]))
            parts.append(("%s: ~%d, %s\n" % (label, sim["skill"], why),
                          "gain" if not stop else ""))
        parts.append(("\nHow far the materials go\n", "head"))
        parts.append(("Back to steps\n", "", ("call", lambda: jump("Steps"))))
        reach("With %s's own" % who, result["own"])
        if result["reserved"]:
            reach("With what's kept for %s too" % who, result["reserved"])
        reach("With what everyone can send", result["account"])
        if self.app.combined:
            parts.append(("Between accounts, send tradeable items by mail. Account bank tools "
                          "only work within one account.\n", "dim"))
        for line in result["account"]["assumed"]:
            parts.append(("(assumes %s first)\n" % line, "dim"))
        if result["held_back"]:
            kept = "; ".join("%s for %s" % (", ".join(
                "%s %d" % (route.show(k), n) for k, n in c.items()), target)
                for target, c in sorted(result["held_back"].items()))
            parts.append(("Kept for others: %s. Without that: ~%d\n"
                          % (kept, result["free_reach"]), "dim"))

    def _plan_transfers(self, parts, who, result, route):
        def transfer_label(name):
            account = self.app.by_name.get(name, {}).get("account")
            if self.app.combined and account and not name.endswith(f" ({account})"):
                return f"{name} ({account})"
            return name

        parts.append(("\nTo send %s\n" % transfer_label(who), "sub"))
        if not result["transfers"]:
            parts.append(("Nothing: %s\n" % (
                "their own stock is enough" if result["own"]["skill"] >= route.target
                else "no transfers for the reachable steps"), "dim"))
        groups = defaultdict(list)
        for t in result["transfers"]:
            groups[(t["from"], t["where"])].append(t)
        for (sender, where), rows in sorted(
                groups.items(), key=lambda g: (g[0][0] != who, g[0][1] == "mail", g[0])):
            if sender == who:
                head = "Waiting in %s's mailbox (collect it first): " % who
            elif where == "mail":
                head = "%s, still in their mailbox: " % transfer_label(sender)
            else:
                head = "From %s's %s: " % (transfer_label(sender), where)
            parts.append((head, ""))
            for n, t in enumerate(rows):
                if n:
                    parts.append((", ", ""))
                parts.append(self.item_link(route, t["key"], t["count"]))
                if t["unknown"]:
                    parts.append(("*", "dim"))
            parts.append(("\n", ""))
        if any(t["unknown"] for t in result["transfers"]):
            parts.append(("* may be soulbound: that wasn't recorded\n", "dim"))

    def _plan_purchases(self, parts, result, route, plan_prices):
        if result["vendor"]:
            parts.append(("\nFrom a vendor\n", "sub"))
            total, unknown = 0, False
            for k in route.order(list(result["vendor"])):
                n = result["vendor"][k]
                each = self.vendor_each(route, k, plan_prices)
                parts.append(self.item_link(route, k, n))
                if each is None:
                    unknown = True
                    parts.append(("  ?\n", "dim"))
                else:
                    total += each * n
                    parts.append(("  %s\n" % money(each * n), "dim"))
            parts.append(("Total %s%s\n" % (money(total), " + ?" if unknown else ""), ""))

    def _plan_reservations(self, parts, result, reserves, who, route, prof, holdings):
        short = +result["rest"].short
        parts.append(("\nStill missing for the rest of the route\n", "sub"))
        if not short:
            parts.append(("Nothing: the account has it all\n", "gain"))
        mine = reserves.get(who) or {}
        for k in route.order(list(short)):
            parts.append(self.item_link(route, k, short[k]))
            parts.append(("   ", ""))
        if short:
            parts += [("\n", ""), self.app.shopping.link([(self.plan_holdings_ids.get(k), n) for k, n in short.items()]), ("\n", "")]
        parts.append((route.scarce(short), "dim"))

        parts.append(("\nKept for %s\n" % who, "sub"))
        parts.append(("Kept materials stay out of everyone else's plans.\n", "dim"))
        for k, n in sorted(mine.items()):
            parts.append(("%s %d  " % (route.show(k), n), ""))
            parts.append(("release", "", ("call", lambda k=k: self.change_reserve(who, k, 0, prof))))
            parts.append(("\n", ""))
        drawn = result["account"]["ledger"].drawn
        offer = [(k, drawn[k]) for k in route.order(drawn)
                 if k not in mine and k not in route.bought]
        if offer:
            parts.append(("Keep what this plan uses: ", "dim"))
            for n, (k, count) in enumerate(offer):
                if n:
                    parts.append(("  ", ""))
                parts.append(("%s %d" % (route.show(k), count), "", (
                    "call", lambda k=k, c=count: self.change_reserve(who, k, c, prof))))
            parts.append(("\n", ""))
        effects = profplan.reserve_effect(
            lambda w, p: self.plan_route(w, p), holdings, reserves,
            {w: r for w, r in self.app.prof_rows.items() if w != who}) if reserves else []
        for other, other_prof, with_r, without in effects:
            parts.append(("%s's %s: ~%d with these kept, ~%d without\n" % (
                other, other_prof, with_r, without), "dim"))


class PlanSteps:
    """Render one plan using the same price and supply estimates throughout."""

    def __init__(self, tab):
        self.tab = tab

    def price_up(self, result, who, top, level, data):
        self.level = level
        self.data = data
        self.route, self.who = result["route"], who
        gates = profplan.training(result["start"], self.route.target, top, self.level)
        known = [r.get("name") for r in (self.tab.app.recipes.get(self.who, {}).get(self.route.name) or {}).get("recipes", ())]
        self.estimate = skillup.estimate(result, gates, self.data, self.tab.plan_holdings_ids, self.tab.app.vendor_prices, self.tab.app.auctions.table(who), known)
        return gates

    def totals(self, result, *facts):
        """(crafts, cost or None when a price is missing) for a whole plan."""
        self.price_up(result, *facts)
        return (sum(row["count"] for row in result["steps"] if row["entry"]["kind"] == "step"),
                None if self.estimate["partial"] else self.estimate["total"])

    def run(self, parts, result, top, level, data):
        self.parts = parts
        start = result["start"]
        gates = self.price_up(result, result["who"], top, level, data)

        if self.estimate["points"]:
            incomplete = self.estimate["partial"]
            heading = "Known subtotal" if incomplete else "Estimated total"
            average = "per skill-up unavailable" if incomplete else self.price(self.estimate["average"]) + " per skill-up"
            self.parts.append((f"{heading}  {self.price(self.estimate['total'])}  ·  {average}\n", "sub"))
            ranks = self.price(self.estimate["training"])
            if None in self.estimate["ranks"].values():
                ranks += " + unknown"
            self.parts.append((f"Rank training {ranks}  ·  Possible lessons {self.price(self.estimate['lessons'])}\n", ""))
            origin = "installed" if self.data.get("installed") else "bundled" if self.data else "unavailable"
            self.parts.append((f"SkillUp Forever ({origin}). Includes held materials and listed extras. "
                          "Base fees assume unrecorded lessons are needed. Books, tools and "
                          "unlisted fees excluded.\n", "dim"))

        if start >= self.route.target:
            self.parts.append(("Target reached. Choose a higher target to continue.\n"
                          if start < self.route.end else "Route complete.\n", "gain"))
        for row, costs in zip(result["steps"], self.estimate["rows"]):
            e, count = row["entry"], row["count"]
            extra = e["kind"] == "extra"
            self.parts.append(("\n", ""))
            if not extra:
                while gates and gates[0][1] <= max(start, e["from"]):
                    self.train(gates.pop(0))
            if row["current"]:
                self.parts.append(("CURRENT  ", "gain"))
            if extra:
                self.parts.append(("Optional at %d  " % e["skill"], "dim"))
            else:
                self.parts.append(("%d–%d  " % (max(start, e["from"]), e["to"]), "sub"))
            if e["kind"] == "manual":
                self.parts.append((e["craft"] + "  ·  manual\n", "sub"))
            else:
                # A forecast includes any missing ingredients. These preparation
                # quantities are for the whole remaining step, even if blocked.
                batch = (row["actual"]["batch"] if row["actual"] and not row["short"]
                         else row["forecast"])
                if batch.made:
                    self.parts.append(("Prepare for the full step\n", "dim"))
                    for key, qty in batch.made.items():
                        rec = self.route.make[key]
                        if rec["split"]:
                            self.parts.append(("Split ", ""))
                            self.ingredients(rec["reagents"], qty // rec["yields"])
                            self.parts.append((" into ", "dim"))
                            self.parts.append(self.tab.item_link(self.route, key, qty))
                            self.parts.append(("\n", ""))
                            continue
                        self.parts.append(("Make ", ""))
                        self.parts.append(self.tab.item_link(self.route, key, qty))
                        self.parts.append(("  (", "dim"))
                        self.ingredients(rec["reagents"], qty // rec["yields"])
                        self.parts.append((")\n", "dim"))
                self.parts.append(self.tab.item_link(self.route, e["craft"].lower(), label=e["craft"]))
                self.parts.append((" × %d" % count, "sub"))
                if e["yields"] > 1:
                    self.parts.append(("  ·  makes %d" % (count * e["yields"]), "dim"))
                self.parts.append(("\n", ""))
                self.cost_lines(*costs)
            # Some guide ranges cross a cap, e.g. Alchemy 70–90.
            if not extra:
                while gates and gates[0][1] < e["to"]:
                    self.train(gates.pop(0))
            if e["kind"] != "manual":
                self.supplies(row)
                if e.get("source"):
                    self.parts.append((e["source"] + "\n", "dim"))

    def price(self, value):
        return "no price" if value is None else altdata.coin(value) if value else "0c"

    def cost_lines(self, costs, missing, sources):
        breakdown = [f"{kind} {self.price(value)}" for kind, value in costs.items()]
        if missing:
            breakdown.append("no price for " + ", ".join(missing))
        self.parts.append(("Batch  " + (" · ".join(breakdown) or "inputs counted earlier") + "\n", "dim"))
        for craft, lesson in sources:
            if "fee" in lesson:
                self.parts.append((f"Learn {craft}", "link", ("call", partial(
                    self.tab.app.panel.open_trainer, self.who, self.route.name, craft))))
                self.parts.append((f"  ·  {self.price(lesson['fee'])}\n", "dim"))
            item = lesson.get("item")
            if item:
                label = self.tab.app.panel.item_name(item)
                if label == f"item {item}":
                    label = f"Recipe for {craft} (#{item})"
                hint = self.tab.drop_hint(self.data, item)
                prompt = "Or use " if "fee" in lesson else "Learn from "
                self.parts.append((prompt + label, "link", ("call", partial(
                    self.tab.app.panel.open_recipe_source, self.who, craft, item))))
                self.parts.append(((" · " + hint if hint else "") + "\n", "dim"))

    def ingredients(self, counts, factor=1):
        for i, (key, n) in enumerate(counts.items()):
            if i:
                self.parts.append((", ", "dim"))
            self.parts.append(("%d " % (n * factor), ""))
            self.parts.append(self.tab.item_link(self.route, key))

    def train(self, gate):
        rank, cap, need, ready = gate
        self.parts.append(("Train %s before %d (level %d)%s · %s\n" % (
            rank, cap, need, "" if ready else ", %s is %s" % (self.who, self.level),
            self.price(self.estimate["ranks"][cap])),
            "sub" if ready else "bad"))
        self.tab.app.panel.trainer_line(self.parts, self.who, self.route.name, rank)

    def supplies(self, row):
        actual = row["actual"]
        batch = actual["batch"] if actual else None
        state = row["state"]
        if state == "short":
            self.parts.append(("Short  ·  %d of %d crafts possible" % (
                actual["crafts"], row["count"]), "bad"))
        elif state == "later":
            self.parts.append(("Later  ·  earlier materials needed" if row["short"] else
                          "Later  ·  no further shortage forecast", "dim"))
        elif state == "mail":
            self.parts.append(("Ready after mail" + (" and purchase" if batch.buy else ""), ""))
        elif state == "buy":
            self.parts.append(("Ready after buying", ""))
        else:
            self.parts.append(("Ready", "gain"))
        if row["short"]:
            self.parts.append(("\nMissing  ", "bad" if actual else "dim"))
            self.ingredients(row["short"])
        self.parts.append(("\n", ""))
        totals = row["totals"]
        self.parts.append(("Ingredients  ·  full step\n", "sub"))
        if not actual:
            self.parts.append(("Forecast only · stock not allocated\n", "dim"))
        elif actual["crafts"] < row["count"]:
            self.parts.append((f"Sources below cover {actual['crafts']} crafts now.\n", "dim"))

        def allocation(key, total):
            self.parts.append(self.tab.item_link(self.route, key))
            self.parts.append((f"  {total}", "sub"))
            use = row["allocations"].get(key)
            if use:
                sources = [f"{n} in " + ("mailbox" if loc == "mail" else loc)
                           for loc, n in use["used"].items()]
                here = sum(use["before"].values())
                if here > sum(use["used"].values()):
                    sources.append(f"{here} held before this step")
                if use["crafted"]:
                    sources.append(f"{use['crafted']} from crafting")
                for transfer in use["send"]:
                    loc = transfer["where"] if transfer["where"] != "mail" else "mailbox"
                    sources.append(f"send {transfer['count']} from {transfer['from']}'s {loc}"
                                   + ("*" if transfer["unknown"] else ""))
                if sources:
                    self.parts.append(("  ·  " + ", ".join(sources), ""))
            if key in row["short"]:
                self.parts.append((f"  ·  short {row['short'][key]}", "bad"))
            self.parts.append(("\n", ""))
            if not use or not use["buy"]:
                return
            n = use["buy"]
            note = profplan.R.NOT_VENDOR.get(self.route.show(key))
            if note:
                self.parts.append((f"Get {n} · {note}\n", "dim"))
                return
            each = self.tab.vendor_each(self.route, key, self.data)
            cost = self.price(n * each if each is not None else None)
            self.parts.append((f"Buy {n} {self.route.show(key)}  ·  {cost}\n", "gain"))
            places = self.tab.app.panel.vendor_places(self.who, self.tab.plan_holdings_ids.get(key))
            if places:
                self.tab.app.panel.service_line(self.parts, self.who, self.tab.app.routes.access_for(self.who).visit(places[0]))
            else:
                self.parts.append(("No suitable vendor located.\n", "dim"))

        for key, total in totals.items():
            allocation(key, total)
        planned = row["forecast"].needed
        indirect = {k: n for k, n in planned.items() if k not in totals}
        for key in row["allocations"]:
            if key not in totals:
                indirect.setdefault(key, batch.needed[key])
        if indirect:
            self.parts.append(("For preparation\n", "dim"))
            for key, total in indirect.items():
                allocation(key, total)
