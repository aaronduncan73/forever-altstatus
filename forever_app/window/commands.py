"""One window's menus, keyboard bindings and searchable actions."""
from dataclasses import dataclass
from typing import Callable

from forever_app.program import macos
from forever_app.window import search


@dataclass
class Command:
    id: str
    label: str
    handler: Callable
    aliases: tuple = ()
    shortcut: str = ""
    enabled: Callable = lambda: True


TYPED_IN = "Text", "Entry", "TEntry", "TCombobox", "TSpinbox"


class Registry:
    def __init__(self, root):
        self.root = root
        self.actions = {}
        self.menus = {}

    def add(self, id, label, handler, *, aliases=(), shortcut="", keys=(), enabled=lambda: True):
        if id in self.actions:
            raise ValueError("Duplicate command " + id)
        action = Command(id, label, handler, aliases, shortcut, enabled)
        self.actions[id] = action
        for key in macos.keys(keys):
            self.root.bind(key, lambda event, name=id: self.run(name))
            for box in TYPED_IN if key.startswith("<Control-") else ():
                # Tk lets a box act on a key first, and its own Ctrl+K deletes the rest of the line. Alt+Left stays the box's:
                # on a Mac it goes back a word.
                self.root.bind_class(box, key, lambda _event: None)
        return action

    def run(self, id, *args):
        action = self.actions.get(id)
        if action and action.enabled():
            return action.handler(*args)

    def clear(self, menu):
        for id in self.menus.pop(menu, []):
            self.actions.pop(id, None)
        menu.delete(0, "end")

    def menu(self, menu, id, *, label, command=None, kind="command", index="end",
             aliases=(), accelerator="", keys=(), enabled=None, **options):
        """Tk sets check/radio variables before calling the handler. Mirror that
        behaviour when the same command is invoked from search or a shortcut."""
        if enabled is None:
            def enabled():
                return options.get("state") != "disabled" and command is not None

        def invoke():
            if kind == "checkbutton":
                var = options["variable"]
                var.set(not var.get())
            elif kind == "radiobutton":
                options["variable"].set(options["value"])
            return command()

        action = self.add(id, label, invoke, aliases=aliases, shortcut=accelerator,
                          keys=keys, enabled=enabled)
        self.menus.setdefault(menu, []).append(id)
        if accelerator:
            options["accelerator"] = macos.shortcut(accelerator)
        if command:
            options["command"] = lambda: command() if action.enabled() else None
        if index == "end":
            menu.add(kind, label=label, **options)
        else:
            menu.insert(index, kind, label=label, **options)

    def matches(self, query):
        # Prefer a command's own label to another command's alias (e.g. Raids).
        # Keep combined text for multi-term matches and shortcuts. rank deduplicates ids.
        actions = [a for a in self.actions.values() if a.enabled()]
        entries = [(a.id, a.label) for a in actions]
        for a in actions:
            entries.extend((a.id, alias) for alias in a.aliases)
            entries.append((a.id, " ".join((a.label, *a.aliases, a.shortcut)).strip()))
        return [(id, self.actions[id].label) for id, _ in search.rank(query, entries, 15)]
