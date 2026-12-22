"""Inline, non-mutating review of an incoming strategy against one saved set."""
from copy import deepcopy
import tkinter as tk
from tkinter import ttk

import dungeonshare
import strategies
import theme


def describe(value):
    card = strategies.as_card(value)
    source = card.get("source", {})
    lines = ["By " + card["author"]] if card.get("author") else []
    lines.extend(f"{title}\n{card[k]}" for k, title in strategies.SECTIONS.items() if card.get(k))
    lines.extend(f"{k} · {v}" for k, v in card.get("slots", {}).items())
    lines.extend(source[k] for k in ("label", "url") if source.get(k))
    return "\n\n".join(lines) or "No notes"


def reader(parent, title):
    frame = ttk.LabelFrame(parent, text=title)
    frame.pack(side="left", expand=True, fill="both", padx=3)
    text = tk.Text(frame, height=7, width=1, wrap="word", bg=theme.PANEL, fg=theme.TEXT,
                   font=theme.font(), padx=6, pady=4)
    scroll = ttk.Scrollbar(frame, command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    text.pack(fill="both", expand=True)
    return text


class Review:
    def __init__(self, bar, target, doc, floors, routes):
        self.bar, self.target = bar, target
        self.doc, self.floors, self.routes = doc, floors, routes
        self.original = deepcopy(bar.entry["strategies"][target])
        self.rows = dungeonshare.comparisons(self.original, doc)
        self.take = set()
        bar.begin()
        tools = bar.row()
        ttk.Label(tools, text="Compare with " + target, foreground=theme.GOLD).pack(side="left")
        self.pick = ttk.Combobox(tools, state="readonly")
        self.pick.pack(side="left", fill="x", expand=True, padx=5)
        self.pick.bind("<<ComboboxSelected>>", self.display)
        self.choice = tk.BooleanVar(master=tools)
        for title, value in (("Keep mine", False), ("Take theirs", True)):
            ttk.Radiobutton(tools, text=title, variable=self.choice, value=value,
                            command=self.change).pack(side="left")
        pair = bar.row()
        self.panes = reader(pair, "Mine"), reader(pair, "Theirs")
        bottom = bar.row()
        self.apply = bar.buttons(bottom, "Apply", lambda: bar.run(self.submit))
        ttk.Label(bottom, text="Taking a changed boss clears its local assignments.",
                  foreground=theme.DIM).pack(side="left")
        self.refresh(0)

    def refresh(self, index):
        labels = []
        for key, (mine, theirs) in self.rows.items():
            state = "Same" if mine == theirs else "Different"
            action = "Take theirs" if key in self.take else "Keep mine"
            labels.append(f"{key[1]}  ·  {state}  ·  {action}")
        self.pick.configure(values=labels)
        self.pick.current(index)
        self.apply.configure(text=f"Apply ({len(self.take)})" + (" + route" if self.routes else ""))
        self.display()

    def display(self, _event=None):
        self.key = list(self.rows)[self.pick.current()]
        self.choice.set(self.key in self.take)
        for pane, value in zip(self.panes, self.rows[self.key]):
            pane.configure(state="normal")
            pane.delete("1.0", "end")
            pane.insert("1.0", describe(value))
            pane.configure(state="disabled")
            pane.yview_moveto(0)

    def change(self):
        if self.choice.get():
            self.take.add(self.key)
        else:
            self.take.discard(self.key)
        self.refresh(self.pick.current())

    def submit(self, entry):
        if entry.get("strategies", {}).get(self.target) != self.original:
            raise ValueError("Your notes changed. Open the comparison again.")
        return dungeonshare.import_selected(self.bar.instance, entry, self.doc, self.floors,
                                            self.target, self.take, self.routes)


def source_form(self):
    self.save()
    self.reset_view()
    credit = self.card.get("source", {})
    fields = {}
    for key, label in (("author", "Author"), ("label", "Source label"), ("url", "Web link")):
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=14).pack(side="left")
        field = fields[key] = ttk.Entry(row)
        field.insert(0, (self.card if key == "author" else credit).get(key, ""))
        field.pack(fill="x", expand=True)
    error = ttk.Label(self.body, foreground=theme.BAD)
    error.pack(anchor="w")

    def apply():
        try:
            author = strategies.author(fields["author"].get())
            self.card["source"] = strategies.source_credit(fields["label"].get(), fields["url"].get())
        except ValueError as exc:
            error.configure(text=str(exc))
            return
        self.card["author"] = author
        self.commit()
        self.render()

    ttk.Label(self.tools, text="Blank source fields inherit the set credit.").pack(side="left")
    ttk.Button(self.tools, text="Apply", command=apply).pack(side="right")
    ttk.Button(self.tools, text="Cancel", command=self.edit).pack(side="right")
