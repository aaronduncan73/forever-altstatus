"""Inline strategy controls shared by Dungeons and Raids."""
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
import webbrowser

import dungeonshare
import bossreview
import instanceref
import journal
import notemarkup
import strategies
import theme
from forever_ui.boss_card import BossCard
from forever_ui.notetext import formatting_hint, note_writer, toolbar

# The public entry for the Strategy page. Callers need not know where a panel lives.
__all__ = ["BossCard", "RunNotes", "StrategyBar", "StrategyPage", "note_writer"]


class StrategyPage(ttk.Frame):
    """Allow short windows to reach both editors and the lower map pane."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, width=1, height=1, bg=theme.BG, highlightthickness=0)
        self.scroll = ttk.Scrollbar(self, command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scroll.set)
        self.canvas.pack(fill="both", expand=True)
        self.content = ttk.Frame(self.canvas)
        self.window = self.canvas.create_window(0, 0, anchor="nw", window=self.content)

    def track(self, notes):
        self.notes = notes
        self.mode = None
        self.canvas.bind("<Configure>", self.fit)
        # A canvas that comes back behind another window doesn't put its contents back by itself.
        self.canvas.bind("<Map>", self.fit)
        notes.bar.bind("<Configure>", self.fit, add="+")
        notes.bind("<<StrategyViewChanged>>", self.fit)

    def fit(self, _event=None):
        # The reader must keep its real height for Jump to Trash. The map
        # needs space for two panes, and the editor for two sets of tools.
        mode = self.notes.mode
        rows = {"map": 20, "edit": 14}.get(mode, 0)
        line = int(self.tk.call("font", "metrics", theme.font(1), "-linespace"))
        width, available = self.canvas.winfo_width(), self.canvas.winfo_height()
        height = max(available, rows * line)
        if height > available:
            self.scroll.pack(before=self.canvas, side="right", fill="y")
        else:
            self.scroll.pack_forget()
        self.canvas.itemconfigure(self.window, width=width, height=height)
        self.canvas.configure(scrollregion=(0, 0, width, height))
        if self.mode != mode:
            self.mode = mode
            self.canvas.yview_moveto(0)


class RunNotes(ttk.Frame):
    """In-page reader and editor. The sibling split owns the one map and BossCard."""

    def __init__(self, parent, split, order, pick, save_card, changed):
        super().__init__(parent)
        self.split, self.order, self.pick = split, order, pick
        self.save_card, self.changed = save_card, changed
        self.owner = self.reader = self.editor = self.pending = None
        self.readonly = True
        self.refresh_order = False
        self.fields = {}
        self.mode = "map"
        self.choice = tk.StringVar(value="map")
        self.bar = ttk.Frame(self)
        self.bar.pack(fill="x", pady=(4, 3))
        for key, label in (("read", "Run notes"), ("map", "Map & bosses")):
            button = tk.Radiobutton(
                self.bar, text=label, indicatoron=False, variable=self.choice, value=key,
                command=lambda k=key: self.switch(k), font=theme.font(0, True),
                bg=theme.HEAD, fg=theme.TEXT, selectcolor=theme.SELECT,
                activebackground=theme.HOVER, activeforeground=theme.GOLD,
                relief="flat", offrelief="flat", overrelief="flat", borderwidth=0,
                highlightbackground=theme.BG, highlightcolor=theme.LINK, padx=10, pady=4)
            button.pack(side="left", padx=(0, 2))
            if key == "read":
                self.notes_button = button
        self.edit = ttk.Button(self.bar, command=self.toggle_edit)
        self.jump = ttk.Label(self.bar, text="Jump to Trash", foreground=theme.LINK,
                              cursor="hand2", takefocus=True)
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.jump.bind(event, self.jump_to_trash)
        self.bind("<Map>", self.schedule)

    def load(self, owner, data, readonly, credit):
        # A score or font refresh must not throw away an edit or reset the view.
        if owner == self.owner and readonly == self.readonly and data is self.data:
            self.schedule()
            return
        same = self.owner is not None and owner[0] == self.owner[0]
        self.save()
        self.owner, self.data, self.readonly, self.credit = owner, data, readonly, credit
        self.snapshot = None
        # Another set keeps the view, another instance starts on its map.
        self.show("read" if same and self.mode != "map" and self.has_notes() else "map")

    def has_notes(self):
        return any(self.data.get(k, "").strip() for k in ("general", "trash"))

    def save(self, _event=None):
        if self.mode != "edit" or self.readonly:
            return
        dirty = False
        for key, widget in self.fields.items():
            value = widget.get("1.0", "end-1c")
            if value != self.data.get(key, ""):
                self.data[key] = value
                dirty = True
            if widget.edit_modified():
                widget.edit_modified(False)
        if dirty:
            self.changed()

    def toggle_edit(self):
        self.switch("read" if self.mode == "edit" else "edit")

    def switch(self, mode):
        self.save()
        self.save_card()
        if mode == "read" and self.mode == "map" and not self.readonly and not self.has_notes():
            mode = "edit"
        self.show(mode)

    def show(self, mode):
        if mode == "edit" and self.readonly:
            mode = "read"
        self.mode = mode
        self.event_generate("<<StrategyViewChanged>>", when="tail")
        self.choice.set("map" if mode == "map" else "read")
        empty = mode == "map" and not self.readonly and not self.has_notes()
        self.notes_button.configure(text="Add run notes" if empty else "Run notes")
        self.jump.pack_forget()
        self.edit.pack_forget()
        if self.reader:
            self.reader.master.pack_forget()
        if self.editor:
            self.editor.pack_forget()
        self.pack_configure(expand=mode != "map")
        if mode == "map":
            self.split.pack(fill="both", expand=True, padx=6, pady=3)
            return
        self.split.pack_forget()
        if not self.readonly:
            self.edit.configure(text="Done" if mode == "edit" else "Edit notes")
            self.edit.pack(side="right")
        if mode == "edit":
            self.start_editor()
        else:
            if not self.reader:
                self.make_reader()
            self.reader.master.pack(fill="both", expand=True)
            self.schedule()

    def schedule(self, _event=None):
        # The new instance's floor and route are established after load().
        if _event is None or _event.type == tk.EventType.Map:
            self.refresh_order = True
        if self.mode == "read" and self.pending is None and self.winfo_ismapped():
            self.pending = self.after_idle(self.render)

    def make_reader(self):
        box = ttk.Frame(self)
        text = self.reader = tk.Text(box, width=1, height=1, wrap="word", takefocus=True,
                                    bg=theme.PANEL, fg=theme.TEXT, relief="flat",
                                    padx=14, pady=8, spacing1=1, spacing3=2,
                                    font=theme.font(1), selectbackground=theme.SELECT)
        scroll = ttk.Scrollbar(box, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.tag_configure("heading", foreground=theme.GOLD, font=theme.font(1, True), spacing3=3)
        text.tag_configure("dim", foreground=theme.DIM, font=theme.font(-1))
        text.tag_configure("link", foreground=theme.LINK, underline=True)
        text.tag_configure("picked", background=theme.SELECT)
        text.tag_bind("link", "<Enter>", lambda _: text.configure(cursor="hand2"))
        text.tag_bind("link", "<Leave>", lambda _: text.configure(cursor="arrow"))
        text.tag_bind("link", "<Button-1>", self.follow)
        text.bind("<Return>", self.follow)
        text.bind("<Tab>", lambda e: self.cycle(1))
        text.bind("<Shift-Tab>", lambda e: self.cycle(-1))
        text.bind("<Configure>", self.schedule)

    def render(self):
        self.pending = None
        if self.mode != "read" or not self.winfo_ismapped():
            return
        general, trash = (self.data.get(k, "") for k in ("general", "trash"))
        # Width changes only need a new overflow check, not a route traversal.
        if self.refresh_order or self.snapshot is None:
            self.ordered = tuple(self.order())
            self.refresh_order = False
        order = self.ordered
        snapshot = general, trash, order
        text = self.reader
        if snapshot != self.snapshot:
            self.snapshot = snapshot
            text.configure(state="normal")
            text.delete("1.0", "end")
            writer = note_writer(text)
            for title, value in (("The way through", general), ("Trash", trash)):
                if title == "Trash":
                    text.insert("end", "\n")
                    text.mark_set("trash", "end-1c")
                    text.mark_gravity("trash", "left")
                text.insert("end", title + "\n", "heading")
                if value.strip():
                    writer.insert(value.strip() + "\n")
                else:
                    text.insert("end", "No notes yet.\n", "dim")
            text.mark_set("notes_end", "end-1c")
            text.mark_gravity("notes_end", "left")
            self.links = {}
            if order:
                text.insert("end", "\nBosses in route order\n", "heading")
                for index, boss in enumerate(order, 1):
                    tag = f"boss{index}"
                    self.links[tag] = boss
                    # Wrap between links, keeping the number with its boss.
                    text.insert("end", f"{index}  {boss}".replace(" ", "\u00a0"), ("link", tag))
                    text.insert("end", "     ")
                text.insert("end", "\n")
            if self.credit:
                text.insert("end", "\nSource · " + self.credit, "dim")
            text.configure(state="disabled")
            text.yview_moveto(0)
        # Count only the two note sections. A long boss list alone needs no shortcut.
        height = int(text.tk.call(text, "count", "-update", "-ypixels", "1.0", "notes_end"))
        if trash.strip() and height + 2 * int(text.cget("pady")) > text.winfo_height():
            self.jump.pack(side="right", padx=8)
        else:
            self.jump.pack_forget()

    def jump_to_trash(self, _event):
        self.reader.yview("trash")
        self.reader.focus_set()
        return "break"

    def cycle(self, step):
        text = self.reader
        selected = text.tag_ranges("picked")
        # Keep the numbered boss shortcuts first, then visit web links.
        if self.snapshot is None:
            return "break"
        targets = [*self.links, *text.notes.urls]
        current = text.tag_names(selected[0]) if selected else ()
        index = next((i for i, tag in enumerate(targets) if tag in current),
                     -1 if step > 0 else len(targets)) + step
        text.tag_remove("picked", "1.0", "end")
        if 0 <= index < len(targets):
            start, end = text.tag_ranges(targets[index])
            text.tag_add("picked", start, end)
            text.see(start)
        else:
            (text.tk_focusNext() if step > 0 else text.tk_focusPrev()).focus_set()
        return "break"

    def follow(self, event):
        text = self.reader
        if event.keysym == "Return":
            selected = text.tag_ranges("picked")
            if not selected:
                return "break"
            index = selected[0]
            url = text.notes.address(index)
            if url:
                webbrowser.open(url)
                return "break"
        else:
            index = f"@{event.x},{event.y}"
        for tag in text.tag_names(index):
            if tag in self.links:
                self.switch("map")
                self.pick(self.links[tag])
                break
        return "break"

    def start_editor(self):
        if not self.editor:
            self.editor = ttk.Frame(self)
            self.editor.columnconfigure(0, weight=1)
            for n, (key, label) in enumerate((("general", "The way through"), ("trash", "Trash"))):
                header = ttk.Frame(self.editor)
                header.grid(row=2*n, column=0, columnspan=2, sticky="ew", pady=3)
                ttk.Label(header, text=label, foreground=theme.GOLD).pack(side="left")
                row = 2*n + 1
                self.editor.rowconfigure(row, weight=1, uniform="notes")
                field = self.fields[key] = tk.Text(
                    self.editor, width=1, height=1, wrap="word", undo=True, padx=8, pady=6,
                    font=theme.font(1), relief="flat", bg=theme.PANEL, fg=theme.TEXT,
                    insertbackground=theme.TEXT, selectbackground=theme.SELECT)
                toolbar(header, field, self.save).pack(side="right")
                scroll = ttk.Scrollbar(self.editor, command=field.yview)
                scroll.grid(row=row, column=1, sticky="ns")
                field.configure(yscrollcommand=scroll.set)
                field.grid(row=row, column=0, sticky="nsew")
                field.bind("<<Modified>>", self.save)
                field.bind("<FocusOut>", self.save)
            formatting_hint(self.editor).grid(row=4, column=0, columnspan=2, sticky="ew")
        for key, field in self.fields.items():
            field.delete("1.0", "end")
            field.insert("1.0", self.data.get(key, ""))
            field.edit_reset()
            field.edit_modified(False)
        self.editor.pack(fill="both", expand=True)
        self.fields["general"].focus_set()


class StrategyBar(ttk.Frame):
    def __init__(self, parent, apply):
        super().__init__(parent)
        self.apply_change = apply
        self.instance = None
        bar = ttk.Frame(self)
        bar.pack(fill="x")
        ttk.Label(bar, text="Strategy", font=theme.font(0, True)).pack(side="left")
        self.pick = ttk.Combobox(bar, state="readonly", width=1, height=12)
        self.pick.bind("<<ComboboxSelected>>", self.choose)
        self.action = ttk.Button(bar)
        self.action.pack(side="right")
        self.credit = ttk.Label(bar, anchor="w")
        # Reserve the short source link and action before the flexible set picker.
        self.credit.pack(side="right", padx=(0, 10))
        self.pick.pack(side="left", padx=8, fill="x", expand=True)
        self.credit.bind("<Button-1>", self.open_credit)
        self.credit.bind("<Return>", self.open_credit)
        self.credit.bind("<space>", self.open_credit)
        self.panel = ttk.Frame(self)
        self.error = ttk.Label(self, foreground=theme.BAD, wraplength=600)

    def open_credit(self, _event):
        if self.url:
            webbrowser.open(self.url)
        elif self.attribution:
            self.begin()
            row = self.row()
            ttk.Button(row, text="Close", command=self.cancel).pack(side="right")
            ttk.Label(row, text=self.attribution, wraplength=max(100, self.winfo_width() - 150)).pack(side="left")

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
            labels.insert(0, strategies.DEFAULT)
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
        self.attribution = label + (" · " + host if host and host != label else "")
        self.credit.configure(text="Source" if self.url else "Credit" if label else "",
                              foreground=theme.LINK, cursor="hand2" if credit else "",
                              takefocus=bool(credit))
        if self.key == strategies.DEFAULT:
            self.action.configure(text="Copy to a new set", command=lambda: self.prompt("Copy"))
        else:
            self.action.configure(text="Edit source…" if credit else "Add source…",
                                  command=self.edit_source)

    def run(self, change):
        try:
            self.apply_change(self.instance, self.key, change)
        except journal.NotSaved as err:
            # The preview, its choices and any typed name stay open for another try.
            self.warn(str(err) + " Nothing was changed. Try again when the file can be written.")
            return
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
        sample = notemarkup.strip(notes.get("general") or notes.get("trash") or "") or next(
            (strategies.preview(s) for s in notes.get("bosses", {}).values() if s), "")
        if sample:
            ttk.Label(self.row(), text=" ".join(sample.split())[:120], wraplength=640).pack(anchor="w")
        mode = tk.StringVar(value="add")

        def select_mode(value):
            mode.set(value)
            accept.configure(text="Compare…" if value == "replace" else "Import")

        if has_notes:
            add, replace = self.row(), self.row()
            ttk.Radiobutton(add, text="Add as new set", variable=mode, value="add",
                            command=lambda: select_mode("add"), width=19).pack(side="left")
            name = ttk.Entry(add, width=28)
            name.insert(0, dungeonshare.suggested_set(self.entry, doc))
            name.pack(side="left")
            name.bind("<FocusIn>", lambda _: select_mode("add"))
            ttk.Radiobutton(replace, text="Compare with", variable=mode, value="replace",
                            command=lambda: select_mode("replace"), width=19).pack(side="left")
            targets = sorted(self.entry["strategies"], key=str.casefold)
            pick = ttk.Combobox(replace, state="readonly", values=targets, width=26)
            pick.current(targets.index(self.key) if self.key in targets else 0)
            pick.pack(side="left")
            pick.bind("<<ComboboxSelected>>", lambda _: select_mode("replace"))
            ttk.Label(replace, text="Choose notes boss by boss.", foreground=theme.DIM,
                      padding=(8, 0)).pack(side="left")
        matches = dungeonshare.matching_routes(doc, floors)
        route = tk.BooleanVar(value=bool(matches))
        row = self.row()

        def proceed():
            if mode.get() == "replace":
                bossreview.Review(self, pick.get(), doc, floors, route.get())
            else:
                target = name.get() if has_notes else ""
                self.run(lambda entry: dungeonshare.import_set(self.instance, entry, doc, floors,
                                                                target, include_routes=route.get()))

        accept = self.buttons(row, "Import", proceed)
        if doc["routes"]:
            text = f'Add separate route ({len(matches)} of {len(doc["routes"])} floors match)'
            check = ttk.Checkbutton(row, text=text, variable=route)
            check.pack(side="left")
            if not matches:
                check.state(["disabled"])
        else:
            ttk.Label(row, text="No routes in this file.", foreground=theme.DIM).pack(side="left")
