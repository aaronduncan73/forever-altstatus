"""Work offline and the switch for each site, on the Data menu and in Settings."""
import tkinter as tk
from tkinter import ttk

import network


class AutoDownload(tk.BooleanVar):
    """The "download automatically" tick. Reads as off while Wowhead can't be used."""

    def get(self):
        return self.chosen() and network.allowed("wowhead")

    def chosen(self):
        return bool(super().get())


class Internet:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app):
        self.app = app
        network.configure(app.settings)
        self.auto_var = AutoDownload(value=bool(app.settings.get("auto_download", True)))
        self.offline = tk.BooleanVar(value=network.offline())
        self.waiting = []           # ticks that mean nothing while offline
        app.internet = self

    def menu(self):
        self.app.commands.menu(self.app.data_menu, "offline", kind="checkbutton", aliases=("internet", "network"),
                               label="Work offline", variable=self.offline, command=self.toggle)

    def toggle(self):
        self.app.settings["work_offline"] = bool(self.offline.get())
        self.changed()
        if network.offline():
            self.app.say("Working offline. Nothing is downloaded until you untick Data > Work offline.")
        else:
            self.app.say("Downloads are allowed again.")

    def changed(self):
        network.configure(self.app.settings)
        self.app.saving.persist_settings()
        self.waiting = [box for box in self.waiting if box.winfo_exists()]
        for box in self.waiting:
            box.state(["disabled" if network.offline() else "!disabled"])

    def switched_off(self):
        saved = self.app.settings.get("network_off")
        return [p for p in network.SWITCHES if isinstance(saved, list) and p in saved]

    def switch(self, purpose, variable):
        off = set(self.switched_off())
        (off.discard if variable.get() else off.add)(purpose)
        self.app.settings["network_off"] = sorted(off)
        self.changed()

    def section(self, body, tick, wowhead, armory):
        """The Internet part of Settings. `tick` adds one switch; the modules may be missing."""
        app = self.app
        updates = tk.BooleanVar(value=bool(app.settings.get("check_updates_on_start", True)))

        def toggle_updates():
            app.settings["check_updates_on_start"] = bool(updates.get())
            app.saving.persist_settings()

        tick("Work offline (nothing is downloaded)", self.offline, self.toggle)
        self.waiting = [tick("Check for a new version when it starts", updates, toggle_updates)]
        if wowhead:
            self.waiting.append(tick("Download icons, names and quest notes automatically",
                                     app.internet.auto_var, app.downloads.toggle_auto))
        if armory:
            self.waiting.append(tick("Show character pictures from the armory", app.gear_tab.portrait_var,
                                     app.gear_tab.toggle_portraits))
        row = ttk.Frame(body)
        row.pack(anchor="w", pady=2)
        ttk.Label(row, text="Allow:").pack(side="left", padx=(0, 8))
        for purpose in network.SWITCHES:
            variable = tk.BooleanVar(value=purpose not in self.switched_off())
            box = ttk.Checkbutton(row, text=network.PURPOSES[purpose][1], variable=variable,
                                  command=lambda p=purpose, v=variable: self.switch(p, v))
            box.pack(side="left", padx=(0, 12))
            self.app.tooltip.bind(box, ["Downloaded from " + network.PURPOSES[purpose][0]])
            self.waiting.append(box)
        self.changed()
