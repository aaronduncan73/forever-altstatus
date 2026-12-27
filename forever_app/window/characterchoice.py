"""Which characters are shown, and the one every tab is on."""
import tkinter as tk
from functools import partial
from tkinter import ttk

from forever_app.panel import panelpages
from forever_app.saved import accounts, identity
from forever_app.window import theme


class CharacterChoice:
    """Own the Characters menu, and the picker at the top of the window that every tab follows.
    `refresh` repaints every tab."""

    def __init__(self, app, refresh):
        self.app, self.refresh = app, refresh
        self.listed, self.ticked = None, []     # everyone there was when `ticked` was made, and the ones shown
        self.shown = {name: self.tick() for name in app.order}
        # Only user choices publish a key. Rebuilding a hidden tab must not
        # turn its temporary first-row fallback into a new shared selection.
        self.focus = {"key": app.settings.get("current_character"), "equip": None, "zones": None}
        self.picker = tk.Menu(app.menubar, tearoff=False)
        self.leaving = tk.Menu(self.picker, tearoff=False)
        app.menubar.add_cascade(label="Characters", menu=self.picker)
        self.button = self.choices = None
        self.singles = {}                       # tab -> what turns off its view of everyone
        self.followers = []                     # called when another character may have been picked

    def char_key(self, who):
        return identity.key(self.app.by_name, who)

    def owner_of(self, saved):
        return identity.owner(self.app.by_name, saved)

    def by_label(self, mapping):
        return identity.by_label(self.app.by_name, mapping)

    def by_key(self, mine, rest):
        return identity.by_key(self.app.by_name, mine, rest)

    def tick(self):
        """A new character's place in the menu."""
        tick = tk.BooleanVar(value=True)
        tick.trace_add("write", self.unlist)
        return tick

    def unlist(self, *_changed):
        self.listed = None

    def visible(self):
        """Who is ticked. Kept, because asking Tk is slow and some pages ask hundreds of times."""
        if self.listed is not self.app.order:
            self.listed = self.app.order
            self.ticked = [n for n in self.app.order if self.shown[n].get()]
        return self.ticked[:]

    def reveal_owner(self, owner):
        who = owner if owner in self.shown else self.owner_of(owner)
        if who in self.shown and not self.shown[who].get():
            self.shown[who].set(True)
            self.refresh()
        return who

    def current_character(self, current=None, everyone=None):
        return identity.shared_pick(self.app.by_name, self.focus["key"], self.visible(), current, everyone)

    def picked(self):
        """Who the tabs are on: the one chosen, or the first one shown."""
        shown = self.visible()
        return self.current_character() or (shown[0] if shown else None)

    def choose_character(self, who, *, follow=True):
        if who in self.visible():
            self.app.gear_tab.upgrade_selection(who)
            self.focus["key"] = self.char_key(who)
            self.show_picked()
            if follow:
                panelpages.follow_character(self.app.panel, who)

    # ---- The picker at the top -------------------------------------------------------
    def build_bar(self, toolbar):
        self.button = ttk.Menubutton(toolbar, style="Who.TMenubutton")
        self.choices = tk.Menu(self.button, tearoff=False, postcommand=self.list_choices)
        self.button.configure(menu=self.choices)
        self.button.pack(side="left", padx=(18, 0))
        self.app.commands.add("next-character", "Next character", partial(self.step, 1), shortcut="Alt+Page Down",
                              keys=("<Alt-Next>",))
        self.app.commands.add("previous-character", "Previous character", partial(self.step, -1), shortcut="Alt+Page Up",
                              keys=("<Alt-Prior>",))
        self.show_picked()

    def compares(self, frame, single):
        """The tab `frame` can show everyone. Picking a character there calls single(who) to show just them."""
        self.singles[str(frame)] = single

    def describe(self, who):
        row = self.app.by_name[who]
        return "%s  ·  %d %s" % (who, row["level"], row["class"])

    def show_picked(self):
        if self.button is None:
            return
        who = self.picked()
        self.button.configure(text=self.describe(who) if who else "No character shown")
        self.button.state(["!disabled" if who else "disabled"])
        ttk.Style(self.button).configure(
            "Who.TMenubutton", foreground=theme.class_colour(self.app.by_name[who]["class"]) if who else theme.FAINT)
        for follow in self.followers:
            follow()

    def list_choices(self):
        self.choices.delete(0, "end")
        now = self.picked()
        for who in self.visible():
            self.choices.add_command(label=("✓  " if who == now else "     ") + self.describe(who),
                                     foreground=theme.class_colour(self.app.by_name[who]["class"]),
                                     command=partial(self.pick, who))

    def step(self, by):
        shown = self.visible()
        if shown:
            self.pick(shown[(shown.index(self.picked()) + by) % len(shown)])

    def pick(self, who):
        """A choice made at the top: the tab in view shows them at once, the others when next opened."""
        self.choose_character(who)
        single = self.singles.get(self.app.layout.notebook.select())
        if single:
            single(who)
        self.app.navigation.on_tab_changed()

    def set_all(self, value):
        for variable in self.shown.values():
            variable.set(value)
        self.refresh()

    def build_picker(self):
        """(Re)build the Characters menu. A new character starts ticked; the
        ones already there keep whatever you chose."""
        for name in self.app.order:
            if name not in self.shown:
                self.shown[name] = self.tick()
        self.app.commands.clear(self.picker)
        self.show_picked()
        for name in self.app.order:
            self.app.commands.menu(self.picker, "show:" + self.char_key(name), kind="checkbutton",
                          label="%s (%d)" % (name, self.app.by_name[name]["level"]),
                                   variable=self.shown[name], command=self.refresh)
        self.picker.add_separator()
        self.app.commands.menu(self.picker, "all", label="Show all", command=lambda: self.set_all(True))
        self.app.commands.menu(self.picker, "none", label="Show none", command=lambda: self.set_all(False))
        self.picker.add_separator()
        self.leaving.delete(0, "end")
        for name in self.app.order:
            self.leaving.add_command(label=name, command=partial(self.remove, name))
        self.picker.add_cascade(label="Remove a character", menu=self.leaving, state="normal" if self.app.order[1:] else "disabled")
        for key, gone in (self.app.settings.get("removed") or {}).items():
            if not self.owner_of(key):
                self.picker.add_command(label="Bring back " + gone["name"], command=partial(self.bring_back, key))

    # ---- Somebody who isn't in the game any more ----------------------------------------
    def remove(self, who):
        row = self.app.by_name[who]
        self.app.settings["removed"] = {**(self.app.settings.get("removed") or {}),
                                        self.char_key(who): {"name": row["name"], "at": row["logout"]}}
        self.app.saving.persist_settings()
        self.app.apply(accounts.without(self.app.loaded, self.app.settings["removed"]))
        self.app.say("%s was removed. They come back once you play them again, or with Characters > Bring back %s." % (who, row["name"]))

    def bring_back(self, key):
        self.app.settings["removed"] = {k: gone for k, gone in self.app.settings["removed"].items() if k != key}
        self.app.saving.persist_settings()
        self.app.reload()
