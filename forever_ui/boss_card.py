"""The boss card editor: Learn, Lead and Brief views of one boss in one strategy set."""
from datetime import date
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
import webbrowser

from forever_app.dungeons import briefui, notemarkup, strategies
from forever_app.window import theme
from forever_ui.notetext import formatting_hint, note_writer, toolbar


class BossCard(ttk.Frame):
    """One editor shared by both instance tabs. Edits stay with the set they were opened from."""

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

    def show(self, owner, entry, data, readonly, role, fallback, about):
        """`about` is the Journal's description and what to add to the title."""
        if self.owner == owner and self.data is data and self.inferred == role:
            return  # a loot score refresh must not interrupt typing
        self.clear()
        self.entry = entry
        self.all_bosses.set(False)
        self.owner, self.data, self.readonly = owner, data, readonly
        self.inferred = role
        self.role.set(role or fallback)
        self.description, hint = about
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
            parts.append((self.card["summary"] + "\n", "note_head"))
        for key in (self.role.get(), "abilities", "phases", "positioning", "notes"):
            if self.card.get(key):
                parts.extend([("\n" + strategies.SECTIONS[key] + "\n", "sub"),
                              (self.card[key] + "\n", "note")])
        if not parts:
            parts.append(("No tactics recorded for this role yet.\n", "dim"))
        if self.description:
            parts.extend([("\nJournal description\n", "sub"), (self.description + "\n", "dim")])
        self.rich_text(text, parts + self.credit())

    def credit(self):
        by = [("\nBy " + self.card["author"], "dim")] if self.card.get("author") else []
        return by + self._source()

    def _source(self):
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

    def role_text(self, form, value):
        """Keep the original label for plain roles. Rich roles grow inside the scrolled form."""
        chunks = notemarkup.parse(value)
        if not any(tags or url for _, tags, url in chunks):
            label = tk.Label(form, text=value, bg=theme.PANEL, fg=theme.TEXT, anchor="nw",
                             justify="left", padx=6, pady=5, width=1, font=theme.font(0))
            label.bind("<Configure>", lambda e: label.configure(wraplength=max(64, e.width - theme.dense(14))))
            return label
        text = tk.Text(form, width=1, height=1, wrap="word", relief="flat", padx=6,
                       pady=5, bg=theme.PANEL, fg=theme.TEXT, font=theme.font(),
                       cursor="arrow", selectbackground=theme.SELECT)
        note_writer(text, size=0).runs(chunks)
        text.configure(state="disabled")

        def fit(_event):
            pixels = int(text.tk.call(text, "count", "-update", "-ypixels", "1.0", "end"))
            line = int(text.tk.call("font", "metrics", theme.font(), "-linespace"))
            rows = max(1, (pixels + line - 1) // line)
            if rows != int(text.cget("height")):
                text.configure(height=rows)
        text.bind("<Configure>", fit)
        text.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        return text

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
            label = self.role_text(form, self.card.get(role) or "—")
            label.grid(row=1, column=i, sticky="nsew", padx=2)
        table = ttk.Frame(form)
        table.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        table.columnconfigure(1, weight=1)
        for i, heading in enumerate(("Assignment", "Task", "Tonight’s name")):
            ttk.Label(table, text=heading, foreground=theme.GOLD).grid(
                row=0, column=i, sticky="w", padx=5)
        for row, (slot, task) in enumerate(slots.items(), 1):
            ttk.Label(table, text=slot, wraplength=theme.dense(135)).grid(row=row, column=0, sticky="w", padx=5)
            label = ttk.Label(table, text=notemarkup.strip(task), width=1)
            label.grid(row=row, column=1, sticky="ew", padx=5)
            label.bind("<Configure>", lambda e: e.widget.configure(wraplength=max(60, e.width - theme.dense(4))))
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
        for pos, credit in enumerate(self.credit()):
            label = ttk.Label(form, text=credit[0].strip(), foreground=theme.DIM)
            label.grid(row=3 + pos, column=0, columnspan=4, sticky="w", pady=5)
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
        briefui.show(self, value)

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
        canvas = tk.Canvas(self.body, bg=theme.BG, highlightthickness=0, height=theme.dense(100))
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
        row = int(widget.grid_info()["row"])
        top = widget.master.grid_bbox(0, row - 1)[1]
        height = self.canvas.winfo_height()
        start = self.canvas.canvasy(0)
        if top < start or widget.winfo_y() + widget.winfo_height() > start + height:
            self.canvas.yview_moveto(top / max(1, widget.master.winfo_height()))

    def edit(self):
        if self.readonly:
            return
        self.reset_view()
        ttk.Button(self.tools, text="Done", command=self.finish).pack(side="right")
        ttk.Button(self.tools, text="Author & source…", command=self.source_form).pack(side="right", padx=6)
        ttk.Label(self.tools, text="Changes save as you type", foreground=theme.DIM).pack(side="left")
        form = self.form()
        form.columnconfigure(1, weight=1)
        for i, (key, title) in enumerate(strategies.SECTIONS.items()):
            ttk.Label(form, text=title, foreground=theme.GOLD).grid(
                row=2*i, column=0, sticky="nw", padx=6, pady=5)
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
            toolbar(form, field, self.save).grid(row=2*i, column=1, sticky="w", pady=(3, 0), padx=4)
            field.grid(row=2*i+1, column=0, columnspan=2, sticky="ew", pady=2, padx=4)
            field.bind("<FocusIn>", self.reveal)
            field.bind("<KeyRelease>", self.save)
            field.bind("<FocusOut>", self.save)
            for action in ("<<Paste>>", "<<Cut>>", "<<Undo>>", "<<Redo>>"):
                field.bind(action, lambda _: self.after_idle(self.save))
        formatting_hint(form).grid(row=2*len(self.fields), column=0, columnspan=2, sticky="ew")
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
