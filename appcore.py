"""Explicit state shared by the builders of one main window."""
from functools import partial

import accounts


class App:
    def __init__(self, snapshot):
        self.snapshot = snapshot

    def read_data(self):
        """Bind the same snapshot fields on first load and after publication."""
        self.loaded = self.snapshot.data
        self.characters = self.loaded["characters"]
        self.equipment = self.loaded["equipment"]
        self.prof_names, self.prof_rows = self.loaded["prof_names"], self.loaded["prof_rows"]
        self.prof_from_skillet = self.loaded["prof_from_skillet"]
        self.recipes, self.item_names = self.loaded["recipes"], self.loaded["item_names"]
        self.vendor_ids, self.vendor_prices = self.loaded["vendor"]
        self.vendor_seen = self.loaded.get("vendor_seen") or {}
        self.market = self.loaded["market"]
        self.catalog = self.loaded["catalog"]
        self.items = self.loaded["items"]
        self.factions, self.reps, self.faction_groups = self.loaded["reputation"]
        self.skills = self.loaded["skills"]
        self.bags = self.loaded["bags"]
        self.quest_logs = self.loaded["quest_logs"]
        self.quest_progress = self.loaded.get("quest_progress") or {}
        self.quest_spots = self.loaded.get("quest_spots") or {}
        self.positions = self.loaded.get("positions") or {}
        self.taxi = self.loaded.get("taxi") or {}
        self.legacy_state = self.loaded.get("legacy") or {}
        self.journeys = self.loaded.get("journeys") or {}
        self.mail = self.loaded["mail"]
        self.by_name = {accounts.display(r): r for r in self.characters}

    def tab(self, notebook, page, name, refill):
        """Preserve Ctrl+1 through Ctrl+9 in the notebook's display order."""
        if refill is not None:
            self.snapshot.register_tab(name, refill)
        label = notebook.tab(page, "text")
        index = notebook.index(page)
        self.commands.add("tab:" + label, label, partial(notebook.select, page),
                          shortcut="Ctrl+%d" % (index + 1) if index < 9 else "",
                          keys=("<Control-Key-%d>" % (index + 1),) if index < 9 else ())
