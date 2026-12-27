"""The other half of the recipe list on Professions: what a character could learn now, where and for how much."""
from forever_altstatus.facts import DIFFICULTY
from forever_altstatus.market.prices import price_basis, usual_price
from forever_altstatus.professions import learnable
from forever_altstatus.wording import plural
from forever_app.professions import skillup
from forever_app.window import theme
from forever_app.saved.altdata import coin
import re
import tkinter as tk
from tkinter import ttk

KNOWN, LEARN = "Known", "Can learn now"
COLUMNS = ("Recipe", "Skill needed", "Skill-up", "How to learn", "Where", "Cost")
WAYS = {"vendor": "Vendor", "drop": "Drop", "object": "World drop", "quest": "Quest"}
PRICES = {"Vendor": "?", "Trainer": "?"}              # where a price exists but hasn't been seen
OLD_WAYS = {"found in the world": "World drop", "drops": "Drop", "quest reward": "Quest"}


class LearnList:
    """Own the list. `tab` is the Professions tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.rows = {}                              # list row -> (Lesson, who, profession)

    def build(self, parent):
        self.table = self.app.layout.Table("Recipes to learn", COLUMNS, (210, 90, 80, 110, 330, 110), {"Skill needed", "Cost"},
                                           parent=parent, stretch=("Recipe", "Where"))
        self.table.full_names(self.app.tooltip)
        for value, colour in theme.DIFFICULTY.items():
            self.table.tree.tag_configure("d%d" % value, foreground=colour)
        self.table.footer.pack_forget()

    def build_switch(self, parent):
        self.view = tk.StringVar(value=KNOWN)
        self.buttons = {}
        self.switch = ttk.Frame(parent)
        self.switch.pack(side="right")
        for value in (LEARN, KNOWN):                    # packed from the right
            self.buttons[value] = ttk.Radiobutton(self.switch, text=value, value=value, variable=self.view, command=self.tab.show_recipes)
            self.buttons[value].pack(side="right", padx=(10, 6))

    def learning(self):
        return self.view.get() == LEARN

    def arrange(self):
        """Show the list that was asked for in place of the other."""
        self.table.clear()
        lists = self.tab.recipe_tab.frame, self.table.frame
        on, off = reversed(lists) if self.learning() else lists
        off.pack_forget()
        if not on.winfo_manager():
            on.pack(side="top", fill="both", expand=True)

    def show(self, who, prof, rank):
        """-> the words above the list."""
        count, missing = self.fill(who, prof)
        bits = ["%s - %s %d/%d" % (who, prof, *rank), "%s to learn at this skill" % plural(count, "recipe")]
        if missing:
            bits.append("%d left out: no source is known" % missing)
        return "   ·   ".join(bits)

    def lessons(self, who, prof, skill=None):
        """`skill`: as if they were that far already."""
        known = ((self.app.recipes.get(who) or {}).get(prof) or {"recipes": ()})["recipes"]
        taught = skillup.load(self.app.game_addons).get("recipes", {}).get(prof, {})
        person = skill or self.app.prof_rows[who][prof][0], self.app.by_name[who].get("level") or 0
        return learnable.lessons(prof, person, known, self.app.catalog, taught, self.app.panel.item_name)

    def fill(self, who, prof):
        """-> (how many are listed, how many were left out because nobody knows where they come from)."""
        self.table.clear((who, prof))
        self.rows.clear()
        ways = [(lesson, self.way(who, prof, lesson)) for lesson in self.lessons(who, prof)]
        known = [(lesson, way) for lesson, way in ways if way]
        for lesson, (how, where, cost) in known:
            if not self.tab.find.matches(lesson.name):
                continue
            colour = lesson.colour
            iid = self.table.add(
                (lesson.name, lesson.skill, DIFFICULTY.get(colour, "?"), how, where, PRICES.get(how, "") if cost is None else coin(cost) if cost else "Free"),
                {"Recipe": lesson.name.lower(), "Skill needed": lesson.skill, "Skill-up": (9 if colour is None else colour, cost is None, cost or 0),
                 "How to learn": how, "Where": where.lower(), "Cost": cost},
                tags=("d%d" % colour,) if colour is not None else ())
            self.rows[iid] = lesson, who, prof
        if self.table.last_sort:
            self.table.resort()
        else:
            self.table.sort("Skill-up", toggle=False)
        self.tab.find.box.found(len(self.rows), len(known))
        return len(self.rows), len(ways) - len(known)

    def way(self, who, prof, lesson):
        """(how, where, cost in copper or None) for the easiest way to learn it, or None when none is known."""
        panel = self.app.panel
        if lesson.source == learnable.UNKNOWN or re.fullmatch(r"item \d+", lesson.name):
            return None
        if lesson.source == learnable.TRAINER:
            data = skillup.load(self.app.game_addons)
            teachers = skillup.teachers(data, data.get("recipes", {}).get(prof, {}).get(lesson.craft.lower(), {}))
            places = panel.profession_trainers(who, prof, None, teachers, lesson.skill)
            return "Trainer", "%(name)s, %(zone)s" % places[0] if places else "No trainer found", lesson.fee
        if not lesson.scroll:
            return None
        holders = sorted({r["character"] for r in self.app.items if r.get("id") == lesson.scroll})
        if holders:
            return "Already yours", "Held by " + " and ".join(holders), 0
        sellers = panel.vendor_places(who, lesson.scroll)
        if sellers:
            return "Vendor", "%(name)s, %(zone)s" % sellers[0], self.vendor_price(lesson.scroll)
        listed = self.app.auctions.table(who).get(lesson.scroll)
        kind, lines = self.app.market_tab.item_where(lesson.scroll)
        if listed:
            basis = price_basis(listed)
            return "Auction house", basis["seen"].strftime("Last seen %d %b") if basis["stale"] else "At its usual price", basis["price"]
        if kind and kind != "vendor":                      # the vendors left are the other side's
            return WAYS[kind], lines[0], None
        return (OLD_WAYS[lesson.source], "Not recorded", None) if lesson.source in OLD_WAYS else None

    def price(self, craft, held):
        """For a craft on the Market tab nobody knows yet: (whether there is a known way to learn it, its cost in copper
        or None). `held` is every item your characters have."""
        source, scroll = craft.get("source"), craft.get("recipe_item")
        if source == learnable.TRAINER:
            return True, craft.get("fee")
        if source == learnable.UNKNOWN or not scroll:
            return False, None
        if scroll in held:
            return True, 0
        kind = self.app.market_tab.item_where(scroll)[0]
        listed = self.app.auctions.table().get(scroll)
        prices = [self.vendor_price(scroll) if kind == "vendor" else None, usual_price(listed) if listed else None]
        asked = [p for p in prices if p is not None]
        return bool(asked or kind or source in OLD_WAYS), min(asked, default=None)

    def vendor_price(self, item):
        base = next((fee for i, fee in skillup.load(self.app.game_addons).get("vendors", {}).values() if i == item), None)
        return self.app.vendor_prices.get(item, base)

    def open(self, iid):
        """The trainer or the recipe's sources, in the details panel."""
        if iid not in self.rows:
            return
        lesson, who, prof = self.rows[iid]
        if lesson.source == learnable.TRAINER:
            self.app.panel.open_trainer(who, prof, craft=lesson.craft or None)
        else:
            self.app.panel.open_recipe_source(who, lesson.name, lesson.scroll)
