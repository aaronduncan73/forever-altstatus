"""Which characters are shown, and the one every tab is on."""
import tkinter as tk

import identity


class CharacterChoice:
    """Own the Characters menu and the shared character. `refresh` repaints every tab."""

    def __init__(self, app, refresh):
        self.app, self.refresh = app, refresh
        self.shown = {name: tk.BooleanVar(value=True) for name in app.order}
        # Only user choices publish a key. Rebuilding a hidden tab must not
        # turn its temporary first-row fallback into a new shared selection.
        self.focus = {"key": app.settings.get("current_character"), "equip": None, "zones": None}
        self.picker = tk.Menu(app.menubar, tearoff=False)
        app.menubar.add_cascade(label="Characters", menu=self.picker)

    def char_key(self, who):
        return identity.key(self.app.by_name, who)

    def owner_of(self, saved):
        return identity.owner(self.app.by_name, saved)

    def by_label(self, mapping):
        return identity.by_label(self.app.by_name, mapping)

    def by_key(self, mine, rest):
        return identity.by_key(self.app.by_name, mine, rest)

    def visible(self):
        return [n for n in self.app.order if self.shown[n].get()]

    def reveal_owner(self, owner):
        who = owner if owner in self.shown else self.owner_of(owner)
        if who in self.shown and not self.shown[who].get():
            self.shown[who].set(True)
            self.refresh()
        return who

    def current_character(self, current=None, everyone=None):
        return identity.shared_pick(self.app.by_name, self.focus["key"], self.visible(), current, everyone)

    def choose_character(self, who, *, follow=True):
        if who in self.visible():
            self.app.gear_tab.upgrade_selection(who)
            self.focus["key"] = self.char_key(who)
            if follow:
                self.follow_quest(who)
                self.app.panel.follow_drawer(who)

    def follow_quest(self, who):
        nav = self.app.panel.nav
        if not nav["open"] or not nav["stack"]:
            return
        key = nav["stack"][-1][0]
        if key[0] == "fast" and key[1] != who:
            nav["stack"].pop()
            self.app.routes.open_levelling(who, key[2])
            return
        if key[0] not in ("quest", "quest_trip") or key[-1] == who:
            return
        if self.app.panel.editing_form():
            return
        if key[0] == "quest_trip":
            nav["stack"].pop()
        nav["stack"].pop()
        self.app.panel.open_quest(key[1], who=who)

    def set_all(self, value):
        for variable in self.shown.values():
            variable.set(value)
        self.refresh()

    def build_picker(self):
        """(Re)build the Characters menu. A new character starts ticked; the
        ones already there keep whatever you chose."""
        for name in self.app.order:
            if name not in self.shown:
                self.shown[name] = tk.BooleanVar(value=True)
        self.app.commands.clear(self.picker)
        for name in self.app.order:
            self.app.commands.menu(self.picker, "show:" + self.char_key(name), kind="checkbutton",
                          label="%s (%d)" % (name, self.app.by_name[name]["level"]),
                                   variable=self.shown[name], command=self.refresh)
        self.picker.add_separator()
        self.app.commands.menu(self.picker, "all", label="Show all", command=lambda: self.set_all(True))
        self.app.commands.menu(self.picker, "none", label="Show none", command=lambda: self.set_all(False))
