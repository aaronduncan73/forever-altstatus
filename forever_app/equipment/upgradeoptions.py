"""Equipment, **More**: the second role, the levels ahead and what else changes the upgrade list, and how much of it is on."""
import tkinter as tk

from forever_altstatus.wording import plural
from forever_app.window import widgets

AHEAD, MOST_AHEAD = 5, 15           # levels: until you choose, and at most


class UpgradeOptions(widgets.MoreButton):
    """`tab` is the Equipment tab, which acts on the choices."""

    def __init__(self, parent, tab):
        super().__init__(parent, self.fill)
        self.tab = tab
        self.role2 = tk.StringVar(value=tab.NO_ROLE)
        self.ahead = tk.IntVar(value=AHEAD)
        self.by_zone = tk.BooleanVar(value=True)
        tab.app.layout.remember_choice("levels_ahead", self.ahead, range(MOST_AHEAD + 1))
        self.roles, self.levels = (tk.Menu(self.choices, tearoff=False) for _ in range(2))

    def fill(self, menu):
        tab, who = self.tab, self.tab.picked_character()
        someone = "normal" if who in tab.app.by_name else "disabled"
        menu.add_cascade(label="Second role: " + self.role2.get().strip("()"), menu=self.roles, state=someone)
        menu.add_cascade(label="Levels ahead: %d" % self.ahead.get(), menu=self.levels, state=someone)
        menu.add_checkbutton(label="Where to go, by zone", variable=self.by_zone, command=lambda: tab.show_upgrades(who), state=someone)
        menu.add_separator()
        picked = len(tab._upgrade_table.tree.selection())
        menu.add_command(label="Compare with what is worn" + ("" if picked else " (select upgrades first)"),
                         command=tab.compare_selected, state="normal" if picked else "disabled")
        menu.add_command(label="Gear sets", command=lambda: tab.app.panel.open_sets(who), state=someone)
        menu.add_command(label="Preferences..." + self.is_on("preferences"), command=lambda: tab.open_preferences(who), state=someone)
        menu.add_command(label="Stat weights..." + self.is_on("your own stat weights"), command=tab.open_weights)

    def is_on(self, choice):
        return " (on)" if choice in self.now else ""

    def show(self, who, roles):
        """For this character, whose class has these `roles` beside the first one."""
        self.roles.delete(0, "end")
        for role in (self.tab.NO_ROLE, *roles):
            self.roles.add_radiobutton(label=role, variable=self.role2, value=role, command=self.tab.on_role2)
        level = self.tab.app.by_name[who]["level"]
        self.levels.delete(0, "end")
        for ahead in range(MOST_AHEAD + 1):
            self.levels.add_radiobutton(label="%d   (up to level %d)" % (ahead, level + ahead), variable=self.ahead, value=ahead,
                                        command=self.tab.on_slot_or_levels)
        self.mark(list(self.on(who)))

    def on(self, who):
        """What isn't as it was at first."""
        tab, cls = self.tab, self.tab.app.by_name[who]["class"]
        if self.role2.get() != tab.NO_ROLE:
            yield "second role " + self.role2.get()
        if self.ahead.get() != AHEAD:
            yield plural(self.ahead.get(), "level") + " ahead"
        if not self.by_zone.get():
            yield "quests one by one"
        if tab.preferences(who):
            yield "preferences"
        if tab.role_var.get() in (tab.custom_weights["saved"].get(cls) or {}):
            yield "your own stat weights"
