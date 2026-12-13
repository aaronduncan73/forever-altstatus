"""Inline strategy controls shared by Dungeons and Raids."""
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
import webbrowser

import dungeonshare
import instanceref
import strategies
import theme


class StrategyBar(ttk.Frame):
    def __init__(self, parent, apply):
        super().__init__(parent)
        self.apply_change = apply
        self.instance = None
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Strategy", font=theme.font(0, True)).pack(side="left")
        self.pick = ttk.Combobox(bar, state="readonly", width=27, height=12)
        self.pick.pack(side="left", padx=8)
        self.pick.bind("<<ComboboxSelected>>", self.choose)
        self.action = ttk.Button(bar)
        self.action.pack(side="right")
        self.credit = ttk.Label(bar, anchor="w")
        self.credit.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.credit.bind("<Button-1>", self.open_credit)
        self.credit.bind("<Return>", self.open_credit)
        self.panel = ttk.Frame(self)
        self.error = ttk.Label(self, foreground=theme.BAD, wraplength=600)

    def open_credit(self, _event):
        if self.url:
            webbrowser.open(self.url)

    def cancel(self):
        for item in self.panel.winfo_children():
            item.destroy()
        self.panel.pack_forget()
        self.error.pack_forget()

    def begin(self):
        self.cancel()
        self.panel.pack(fill="x", pady=(5, 1))

    def warn(self, message):
        self.error.configure(text=message)
        self.error.pack(anchor="w", pady=3)

    def display(self, instance, entry):
        if instance != self.instance:
            self.cancel()
        self.instance, self.entry = instance, entry
        default = instanceref.default_strategy(instance)
        self.key = entry["active_strategy"]
        self.keys = sorted(entry["strategies"], key=str.casefold)
        labels = self.keys.copy()
        if default:
            self.keys.insert(0, strategies.DEFAULT)
            labels.insert(0, "Default (" + default["source"]["label"] + ")")
        self.pick.configure(values=labels + list(strategies.ACTIONS))
        self.pick.current(self.keys.index(self.key))
        source = strategies.active(instance, entry).get("source", {})
        try:
            credit = strategies.source_credit(source.get("label", ""), source.get("url", ""))
        except ValueError:
            credit = {}
            self.warn("Invalid source. Edit the source to correct it.")
        self.url = credit.get("url")
        host = urlsplit(self.url).hostname if self.url else ""
        label = credit.get("label", host)
        title = "Strategy from " + label if label else ""
        if host and host != label:
            title += "  ·  " + host
        self.credit.configure(text=title, foreground=theme.LINK if self.url else theme.DIM,
                              cursor="hand2" if self.url else "", takefocus=bool(self.url))
        if self.key == strategies.DEFAULT:
            self.action.configure(text="Copy to my sets", command=lambda: self.prompt("Copy"))
        else:
            self.action.configure(text="Edit source…" if credit else "Add source…",
                                  command=self.edit_source)

    def run(self, change):
        try:
            self.apply_change(self.instance, self.key, change)
        except (ValueError, OSError) as err:
            self.warn(str(err))
            return
        self.cancel()

    def choose(self, _event=None):
        index = self.pick.current()
        self.pick.current(self.keys.index(self.key))
        self.cancel()
        if index < 0:
            return
        if index < len(self.keys):
            target = self.keys[index]
            if target != self.key:
                self.run(lambda entry: strategies.select(self.instance, entry, target))
        else:
            action = strategies.ACTIONS[index - len(self.keys)]
            if self.key == strategies.DEFAULT and action != "New set…":
                self.warn("Default is read-only. Copy it to your sets first.")
            else:
                self.prompt(action[:-1])

    def row(self):
        frame = ttk.Frame(self.panel)
        frame.pack(fill="x", pady=2)
        return frame

    def buttons(self, frame, text, command):
        ttk.Button(frame, text="Cancel", command=self.cancel).pack(side="right")
        accept = ttk.Button(frame, text=text, command=command)
        accept.pack(side="right", padx=6)
        return accept

    def field(self, frame, label, initial):
        ttk.Label(frame, text=label, width=13).pack(side="left")
        value = ttk.Entry(frame, width=18)
        value.insert(0, initial)
        value.pack(side="left", fill="x", expand=True)
        value.bind("<Escape>", lambda _: self.cancel())
        return value

    def prompt(self, action):
        self.begin()
        frame = self.row()
        if action == "Delete":
            self.buttons(frame, "Delete set", lambda: self.run(strategies.delete))
            ttk.Label(frame, text=f'Delete “{self.key}” and all its notes? Routes stay.',
                      wraplength=420).pack(side="left")
            return
        initial = self.key if action == "Rename" else ""
        if action == "Copy":
            initial = strategies.available(self.entry, "My copy")

        def submit(entry):
            if action == "Rename":
                strategies.rename(entry, name.get())
            else:
                data = strategies.active(self.instance, entry) if action == "Copy" else None
                strategies.create(entry, name.get(), data)

        self.buttons(frame, "Create set" if action == "New set" else action, lambda: self.run(submit))
        name = self.field(frame, "Set name", initial)
        name.bind("<Return>", lambda _: self.run(submit))
        name.selection_range(0, "end")
        name.focus_set()

    def edit_source(self):
        self.begin()
        source = strategies.editable(self.entry).get("source", {})
        label = self.field(self.row(), "Source label", source.get("label", ""))
        row = self.row()

        def submit(entry):
            credit = strategies.source_credit(label.get(), link.get())
            strategies.editable(entry)["source"] = credit

        self.buttons(row, "Save source", lambda: self.run(submit))
        link = self.field(row, "Web link", source.get("url", ""))
        label.focus_set()

    def preview(self, doc, floors):
        self.begin()
        notes = doc["notes"]
        count = sum(bool(v) for v in notes.get("bosses", {}).values())
        source = doc.get("source", {})
        has_notes = bool(notes.get("general") or notes.get("trash") or count or source)
        details = [doc.get("set", "Legacy file"), "1 boss note" if count == 1 else f"{count} boss notes"]
        if source:
            details.append(source.get("label") or source.get("url", ""))
        ttk.Label(self.row(), text="Import   ·   " + "   ·   ".join(details),
                  foreground=theme.GOLD, wraplength=640).pack(anchor="w")
        sample = notes.get("general") or notes.get("trash") or next(
            (s for s in notes.get("bosses", {}).values() if s), "")
        if sample:
            ttk.Label(self.row(), text=" ".join(sample.split())[:120], wraplength=640).pack(anchor="w")
        mode = tk.StringVar(value="add")

        def select_mode(value):
            mode.set(value)
            accept.configure(text="Replace all notes" if value == "replace" else "Import")

        if has_notes:
            add, replace = self.row(), self.row()
            ttk.Radiobutton(add, text="Add as new set", variable=mode, value="add",
                            command=lambda: select_mode("add"), width=19).pack(side="left")
            name = ttk.Entry(add, width=28)
            name.insert(0, dungeonshare.suggested_set(self.entry, doc))
            name.pack(side="left")
            name.bind("<FocusIn>", lambda _: select_mode("add"))
            ttk.Radiobutton(replace, text="Replace set", variable=mode, value="replace",
                            command=lambda: select_mode("replace"), width=19).pack(side="left")
            targets = sorted(self.entry["strategies"], key=str.casefold)
            pick = ttk.Combobox(replace, state="readonly", values=targets, width=26)
            pick.current(targets.index(self.key) if self.key in targets else 0)
            pick.pack(side="left")
            pick.bind("<<ComboboxSelected>>", lambda _: select_mode("replace"))
            ttk.Label(replace, text="Replaces all notes and credit.", foreground=theme.DIM,
                      padding=(8, 0)).pack(side="left")
        matches = dungeonshare.matching_routes(doc, floors)
        route = tk.BooleanVar(value=bool(matches))
        row = self.row()

        def submit(entry):
            overwrite = mode.get() == "replace"
            target = (pick.get() if overwrite else name.get()) if has_notes else ""
            return dungeonshare.import_set(self.instance, entry, doc, floors, target,
                                            replace=overwrite, include_routes=route.get())

        accept = self.buttons(row, "Import", lambda: self.run(submit))
        if doc["routes"]:
            text = f'Add separate route ({len(matches)} of {len(doc["routes"])} floors match)'
            check = ttk.Checkbutton(row, text=text, variable=route)
            check.pack(side="left")
            if not matches:
                check.state(["disabled"])
        else:
            ttk.Label(row, text="No routes in this file.", foreground=theme.DIM).pack(side="left")
