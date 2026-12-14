"""Inline strategy controls shared by Dungeons and Raids."""
from datetime import date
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
            self.action.configure(text="Copy to a new set", command=lambda: self.prompt("Copy"))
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

    def file_row(self, initial, submit, export=False):
        """Use an inline path and confirm an overwrite against the exact path."""
        from pathlib import Path
        self.begin()
        row = self.row()
        pending = None

        def accept():
            nonlocal pending
            try:
                value = field.get().strip().strip('"')
                if not value:
                    raise ValueError("Enter the full path to a strategy file.")
                path = Path(value).expanduser()
                if not path.is_absolute():
                    raise ValueError("Enter an absolute path.")
                if export:
                    if not path.name.lower().endswith(".json"):
                        path = path.with_name(path.name + ".strategy.json")
                    if path.exists() and pending != path:
                        pending = path
                        button.configure(text="Confirm overwrite")
                        self.warn("Replace " + str(path) + "?")
                        return
                submit(path)
            except (OSError, ValueError, RuntimeError) as exc:
                self.warn(str(exc))

        button = self.buttons(row, "Export" if export else "Preview", accept)
        field = self.field(row, "File path", initial)
        field.focus_set()
        field.xview_moveto(1)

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
            (strategies.preview(s) for s in notes.get("bosses", {}).values() if s), "")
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
            ttk.Label(replace, text="Replaces notes, credit and local assignments.", foreground=theme.DIM,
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


class BossCard(ttk.Frame):
    """One editor shared by both instance tabs. Bind edits to their original set."""

    def __init__(self, parent, changed, remember_role, rich_text, people, order):
        super().__init__(parent)
        self.changed = changed
        self.remember_role = remember_role
        self.rich_text = rich_text
        self.owner = None
        self.fields = {}
        self.role = tk.StringVar()
        self.people, self.order = people, order
        self.view = tk.StringVar(value="Learn")
        self.all_bosses = tk.BooleanVar(value=False)
        header = ttk.Frame(self)
        header.pack(fill="x", pady=(4, 2))
        self.switch = ttk.Frame(header)
        self.switch.pack(side="right")
        for mode in ("Learn", "Lead", "Brief"):
            ttk.Radiobutton(self.switch, text=mode, value=mode, variable=self.view,
                            command=self.finish).pack(side="left", padx=4)
        self.title = ttk.Label(header, font=theme.font(1, True), foreground=theme.GOLD)
        self.title.pack(side="left", fill="x", expand=True)
        self.tools = ttk.Frame(self)
        self.tools.pack(fill="x")
        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True, pady=3)

    def clear(self):
        self.owner = None
        self.fields.clear()
        self.title.configure(text="No boss selected")
        for parent in (self.tools, self.body):
            for child in parent.winfo_children():
                child.destroy()

    def show(self, owner, entry, data, readonly, role, fallback, description, hint):
        if self.owner == owner and self.data is data and self.inferred == role:
            return  # a loot score refresh must not interrupt typing
        self.clear()
        self.entry = entry
        self.all_bosses.set(False)
        self.owner, self.data, self.readonly = owner, data, readonly
        self.inferred = role
        self.role.set(role or fallback)
        self.description = description
        self.card = strategies.as_card(data.get("bosses", {}).get(owner[2]))
        self.title.configure(text=owner[2] + hint)
        self.render()

    def reset_view(self):
        self.fields.clear()
        for parent in (self.tools, self.body):
            for child in parent.winfo_children():
                child.destroy()

    def render(self):
        self.reset_view()
        if self.owner:
            {"Learn": self.learn, "Lead": self.lead, "Brief": self.briefing}[self.view.get()]()

    def choose_role(self):
        if not self.inferred:
            self.remember_role(self.role.get())
        self.render()

    def learn(self):
        if not self.readonly:
            ttk.Button(self.tools, text="Edit card", command=self.edit).pack(side="right")
        if not self.role.get():
            ttk.Label(self.tools, text="Choose your role", foreground=theme.GOLD).pack(side="left")
        for key in strategies.ROLES:
            ttk.Radiobutton(self.tools, text=strategies.SECTIONS[key], variable=self.role,
                            value=key, command=self.choose_role).pack(side="left", padx=4)
        text = self.reader()
        parts = []
        if self.card.get("summary"):
            parts.append((self.card["summary"] + "\n", "head"))
        for key in (self.role.get(), "abilities", "phases", "positioning", "notes"):
            if self.card.get(key):
                parts.extend([("\n" + strategies.SECTIONS[key] + "\n", "sub"),
                              (self.card[key] + "\n", "")])
        if not parts:
            parts.append(("No tactics recorded for this role yet.\n", "dim"))
        if self.description:
            parts.extend([("\nJournal description\n", "sub"), (self.description + "\n", "dim")])
        self.rich_text(text, parts + self.credit())

    def credit(self):
        source = self.card.get("source") or self.data.get("source") or {}
        try:
            clean = strategies.source_credit(source.get("label", ""), source.get("url", ""))
        except ValueError:
            return [("\nInvalid source link", "bad")]
        link = clean.get("url")
        label = clean.get("label")
        if link:
            host = urlsplit(link).hostname
            return [("\nSource · " + (label + " · " if label else "") + host, "link", ("url", link))]
        return [("\nSource · " + label, "dim")] if label else []

    def lead(self):
        day = date.today().isoformat()
        _, key, boss = self.owner
        names = strategies.names_for(self.entry, day, key, boss)
        slots = self.card.get("slots", {})
        ttk.Label(self.tools, text=f"Tonight · {day}    Names stay on this computer",
                  foreground=theme.DIM).pack(side="left")
        if not self.readonly:
            ttk.Button(self.tools, text="Add slot", command=self.slot_form).pack(side="right")
            ttk.Button(self.tools, text="Edit card", command=self.edit).pack(side="right", padx=4)
        form = self.form()
        for i, role in enumerate(strategies.ROLES):
            form.columnconfigure(i, weight=1, uniform="role")
            ttk.Label(form, text=strategies.SECTIONS[role], foreground=theme.GOLD,
                      font=theme.font(0, True)).grid(row=0, column=i, sticky="w", padx=6)
            label = tk.Label(form, text=self.card.get(role) or "—", bg=theme.PANEL,
                             fg=theme.TEXT, anchor="nw", justify="left", padx=6, pady=5,
                             width=1, font=theme.font(0))
            label.grid(row=1, column=i, sticky="nsew", padx=2)
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(64, e.width - 14)))
        table = ttk.Frame(form)
        table.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        table.columnconfigure(1, weight=1)
        for i, heading in enumerate(("Assignment", "Task", "Tonight’s name")):
            ttk.Label(table, text=heading, foreground=theme.GOLD).grid(
                row=0, column=i, sticky="w", padx=5)
        for row, (slot, task) in enumerate(slots.items(), 1):
            ttk.Label(table, text=slot, wraplength=135).grid(row=row, column=0, sticky="w", padx=5)
            label = ttk.Label(table, text=task, width=1)
            label.grid(row=row, column=1, sticky="ew", padx=5)
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(60, e.width-4)))
            var = tk.StringVar(value=names.get(slot, ""))
            combo = ttk.Combobox(table, textvariable=var, values=self.people(), width=16)
            combo.name_var = var
            combo.grid(row=row, column=2, sticky="w", padx=5, pady=2)
            if self.readonly:
                combo.state(["disabled"])
            else:
                var.trace_add("write", lambda *_, s=slot, v=var: self.assign(day, s, v.get()))
                ttk.Button(table, text="Edit", width=6, command=lambda s=slot: self.slot_form(s)).grid(
                    row=row, column=3, padx=5)
        if not slots:
            ttk.Label(table, text="No assignments yet.", foreground=theme.DIM).grid(
                row=1, column=0, columnspan=3, sticky="w", padx=5)
        for credit in self.credit():
            label = ttk.Label(form, text=credit[0].strip(), foreground=theme.DIM)
            label.grid(row=3, column=0, columnspan=4, sticky="w", pady=5)
            if len(credit) == 3:
                label.configure(cursor="hand2", foreground=theme.LINK)
                label.bind("<Button-1>", lambda _, url=credit[2][1]: webbrowser.open(url))

    def assign(self, day, slot, value):
        if self.owner and not self.readonly:
            _, key, boss = self.owner
            strategies.assign(self.entry, day, key, boss, slot, value)
            self.changed(self.owner)

    def slot_form(self, slot=None):
        self.reset_view()
        slots = self.card.get("slots", {})
        controls = []
        for label, value in (("Slot", slot or ""), ("Task", slots.get(slot, ""))):
            row = ttk.Frame(self.body)
            row.pack(fill="x", pady=4)
            ttk.Label(row, text=label, width=8).pack(side="left")
            field = ttk.Entry(row)
            controls.append(field)
            field.insert(0, value)
            field.pack(fill="x", expand=True)
        title, task = controls
        if slot:
            title.state(["readonly"])
        error = ttk.Label(self.body, foreground=theme.BAD)
        error.pack(anchor="w")

        def submit(remove=False):
            updated = dict(slots)
            key = title.get().strip()
            if remove:
                self.assign(date.today().isoformat(), slot, "")
                updated.pop(slot)
            else:
                if not slot and key in updated:
                    error.configure(text="This assignment already exists.")
                    return
                updated[key] = task.get().strip()
            try:
                strategies.validate_slots(updated)
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            self.card["slots"] = updated
            self.commit()
            self.render()

        ttk.Button(self.tools, text="Save slot", command=submit).pack(side="right")
        ttk.Button(self.tools, text="Cancel", command=self.render).pack(side="right", padx=5)
        if slot:
            remove = ttk.Button(self.tools, text="Remove")
            remove.configure(command=lambda: remove.configure(
                text="Confirm removal", command=lambda: submit(True)))
            remove.pack(side="left")
        (task if slot else title).focus_set()
        task.bind("<Return>", lambda _: submit())

    def briefing(self):
        day = date.today().isoformat()
        _, key, boss = self.owner
        scope = self.order() if self.all_bosses.get() else [boss]
        value = strategies.brief(self.entry, day, key, scope, self.data.get("bosses", {}))
        ttk.Checkbutton(self.tools, text="Whole instance", variable=self.all_bosses,
                        command=self.render).pack(side="left")
        status = ttk.Label(self.tools, text=f"{len(value.splitlines())} lines · includes assigned names",
                           foreground=theme.DIM)
        status.pack(side="left", padx=10)
        text = self.reader()
        text.configure(exportselection=False, selectforeground=theme.TEXT,
                       inactiveselectbackground=theme.SELECT)
        text.insert("1.0", value or "Add a summary, abilities or assignments to brief the group.")
        text.configure(state="disabled")

        def select():
            text.tag_add("sel", "1.0", "end-1c")
            text.focus_set()

        def copy():
            self.clipboard_clear()
            self.clipboard_append(value)
            select()
            status.configure(text="Copied with assigned names")

        button = ttk.Button(self.tools, text="Copy", command=copy)
        button.pack(side="right")
        pick = ttk.Button(self.tools, text="Select All", command=select)
        pick.pack(side="right", padx=(0, 6))
        if not value:
            button.state(["disabled"])
            pick.state(["disabled"])

    def reader(self):
        text = tk.Text(self.body, width=1, height=5, wrap="word", font=theme.font(1),
                       bg=theme.PANEL, fg=theme.TEXT, selectbackground=theme.SELECT,
                       relief="flat", padx=10, pady=6)
        text.tag_configure("head", font=theme.font(2, True))
        text.tag_configure("sub", foreground=theme.GOLD, font=theme.font(1, True))
        text.tag_configure("dim", foreground=theme.DIM)
        text.tag_configure("bad", foreground=theme.BAD)
        text.tag_configure("link", foreground=theme.LINK, underline=True)
        bar = ttk.Scrollbar(self.body, command=text.yview)
        bar.pack(side="right", fill="y")
        text.configure(yscrollcommand=bar.set)
        text.pack(fill="both", expand=True)
        return text

    def form(self):
        canvas = tk.Canvas(self.body, bg=theme.BG, highlightthickness=0, height=100)
        bar = ttk.Scrollbar(self.body, command=canvas.yview)
        bar.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=bar.set, yscrollincrement=16)
        canvas.pack(fill="both", expand=True)
        form = ttk.Frame(canvas)
        ident = canvas.create_window(0, 0, anchor="nw", window=form)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(ident, width=e.width))
        form.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        self.canvas = canvas
        return form

    def reveal(self, event):
        widget = event.widget
        top, height = widget.winfo_y(), self.canvas.winfo_height()
        start = self.canvas.canvasy(0)
        if top < start or top + widget.winfo_height() > start + height:
            self.canvas.yview_moveto(top / max(1, widget.master.winfo_height()))

    def edit(self):
        if self.readonly:
            return
        self.reset_view()
        ttk.Button(self.tools, text="Done", command=self.finish).pack(side="right")
        ttk.Button(self.tools, text="Card source…", command=self.source_form).pack(side="right", padx=6)
        ttk.Label(self.tools, text="Changes save as you type", foreground=theme.DIM).pack(side="left")
        form = self.form()
        form.columnconfigure(1, weight=1)
        for i, (key, title) in enumerate(strategies.SECTIONS.items()):
            ttk.Label(form, text=title, foreground=theme.GOLD).grid(row=i, column=0, sticky="nw", padx=6, pady=5)
            if key == "summary":
                field = ttk.Entry(form)
                field.insert(0, self.card.get(key, ""))
            else:
                field = tk.Text(form, height=3, width=1, wrap="word", undo=True,
                                font=theme.font(1), relief="flat", bg=theme.PANEL,
                                fg=theme.TEXT, insertbackground=theme.TEXT, padx=6, pady=4)
                field.insert("1.0", self.card.get(key, ""))
                field.edit_reset()
                field.bind("<Control-Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
            self.fields[key] = field
            field.grid(row=i, column=1, sticky="ew", pady=2, padx=4)
            field.bind("<FocusIn>", self.reveal)
            field.bind("<KeyRelease>", self.save)
            field.bind("<FocusOut>", self.save)
            for action in ("<<Paste>>", "<<Cut>>", "<<Undo>>", "<<Redo>>"):
                field.bind(action, lambda _: self.after_idle(self.save))
        self.fields["summary"].focus_set()

    def save(self, _event=None):
        if not self.fields or not self.owner:
            return
        for key, field in self.fields.items():
            self.card[key] = (" ".join(field.get().expandtabs().splitlines()) if key == "summary"
                              else field.get("1.0", "end-1c"))
        self.commit()

    def commit(self):
        if self.readonly:
            return
        value = strategies.compact_card(self.card)
        boss = self.owner[2]
        if self.data.get("bosses", {}).get(boss, "") != value:
            if value:
                self.data.setdefault("bosses", {})[boss] = value
            else:
                self.data.get("bosses", {}).pop(boss, None)
            self.changed(self.owner)

    def finish(self):
        self.save()
        self.render()

    def source_form(self):
        self.save()
        self.reset_view()
        credit = self.card.get("source", {})
        fields = {}
        for key, label in (("label", "Source label"), ("url", "Web link")):
            row = ttk.Frame(self.body)
            row.pack(fill="x", pady=3)
            ttk.Label(row, text=label, width=14).pack(side="left")
            field = fields[key] = ttk.Entry(row)
            field.insert(0, credit.get(key, ""))
            field.pack(fill="x", expand=True)
        error = ttk.Label(self.body, foreground=theme.BAD)
        error.pack(anchor="w")

        def apply():
            try:
                self.card["source"] = strategies.source_credit(fields["label"].get(), fields["url"].get())
            except ValueError as exc:
                error.configure(text=str(exc))
                return
            self.commit()
            self.render()

        ttk.Label(self.tools, text="Leave both blank to inherit the set source.").pack(side="left")
        ttk.Button(self.tools, text="Apply", command=apply).pack(side="right")
        ttk.Button(self.tools, text="Cancel", command=self.edit).pack(side="right")
