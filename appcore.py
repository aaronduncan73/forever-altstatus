"""Explicit state shared by the builders of one main window."""
from functools import partial

import altstatus


class App:
    def __init__(self, snapshot):
        self.snapshot = snapshot

    @staticmethod
    def prepare(data):
        """Resolve every binding before invalidating the visible generation."""
        rows = data["characters"]
        shared = altstatus.shared_first_names(row["name"] for row in rows)
        names = {row.get("display") or altstatus.label(row["name"], shared): row for row in rows}
        if not names or len(names) != len(rows):
            raise ValueError("Empty or ambiguous character roster")
        order = sorted(names, key=lambda who: (-names[who]["level"], who.lower()))
        required = ("characters", "equipment", "prof_names", "prof_rows", "prof_from_skillet",
                    "recipes", "market", "catalog", "items", "skills", "bags", "quest_logs", "mail")
        fields = {key: data[key] for key in required}
        for key in ("vendor_seen", "quest_progress", "quest_spots", "positions", "taxi", "journeys"):
            fields[key] = data.get(key) or {}
        fields["vendor_ids"], fields["vendor_prices"] = data["vendor"]
        fields["factions"], fields["reps"], fields["faction_groups"] = data["reputation"]
        fields.update(loaded=data, by_name=names, order=order, legacy_state=data.get("legacy") or {},
                      item_names=dict(data["item_names"]))
        return fields

    def read_data(self, prepared=None):
        """Install the validated bindings together, without yielding to Tk."""
        fields = prepared if prepared is not None else self.prepare(self.snapshot.data)
        altstatus.set_roster(row["name"] for row in fields["characters"])
        self.__dict__.update(fields)

    def publish(self, prepared):
        # Snapshot.publish advances the epoch before running invalidations.
        # Even if a reset raises, never leave bindings on the previous epoch.
        try:
            self.snapshot.publish(prepared["loaded"])
        finally:
            self.read_data(prepared)

    def tab(self, notebook, page, name, refill, *, aliases=(), select=None):
        """Preserve Ctrl+1 through Ctrl+9 in the notebook's display order."""
        if refill is not None:
            self.snapshot.register_tab(name, refill)
        label = notebook.tab(page, "text")
        index = notebook.index(page)
        self.commands.add("tab:" + label, label, select or partial(notebook.select, page), aliases=aliases,
                          shortcut="Ctrl+%d" % (index + 1) if index < 9 else "",
                          keys=("<Control-Key-%d>" % (index + 1),) if index < 9 else ())
