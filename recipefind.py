"""The Find box above the recipes on Professions, and which profession to open there."""
import tkinter as tk
from tkinter import ttk

from findbox import FindBox


class RecipeFind:
    """`tab` is the Professions tab."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app

    def build(self, parent):
        self.typed = tk.StringVar()
        self.box = FindBox(parent, self.typed, 16)
        self.box.pack(side="right", padx=(4, 6))
        ttk.Label(parent, text="Find:", padding=(8, 0, 0, 0)).pack(side="right")
        self.typed.trace_add("write", lambda *_: self.app.callbacks.after(150, self.tab.show_recipes, name="find-recipe"))

    def matches(self, *texts):
        """Whether every word typed is in one of these."""
        words = " ".join(t for t in texts if t).lower()
        return all(word in words for word in self.typed.get().lower().split())

    def shown(self, recipes):
        """The recipes with it in their name, their category or a material."""
        names = self.app.item_names
        return [r for r in recipes if self.matches(r["name"], r["category"], *(names.get(item) for item, *_rest in r["reagents"]))]

    def count(self, shown, recipes):
        self.box.found(len(shown), len(recipes))
        return "%d recipes" % len(shown) if len(shown) == len(recipes) else "%d of %d recipes" % (len(shown), len(recipes))

    def theirs(self, who, prof):
        """The profession to show: this one if they have it, else their first with recipes, else their first."""
        ranks, books = self.app.prof_rows.get(who) or {}, self.app.recipes.get(who) or {}
        if prof in ranks or not ranks:
            return prof
        mine = [p for p in self.app.prof_names if p in ranks]
        return next((p for p in mine if (books.get(p) or {}).get("recipes")), mine[0] if mine else prof)
