"""Inline strategy controls shared by Dungeons and Raids."""
from datetime import date
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
import textwrap
import webbrowser

import dungeonshare
import instanceref
import notemarkup
import strategies
import theme
import widgets


class NoteWriter:
    """Render only explicitly identified strategy text, never arbitrary UI labels."""

    def __init__(self, text, size=1):
        self.text = text
        self.size = size
        self.urls = {}
        self.tip = widgets.Tooltip(text)
        self.hovered = None
        self.fonts = set()
        text.tag_configure("note_heading", foreground=theme.GOLD)
        text.tag_configure("note_small", foreground=theme.DIM)
        text.tag_configure("note_underline", underline=True)
        text.tag_configure("note_bullet", lmargin2="14p")
        text.tag_configure("note_web", foreground=theme.LINK, underline=True)
        text.tag_bind("note_web", "<Enter>", self.hover)
        text.tag_bind("note_web", "<Motion>", self.hover)
        text.tag_bind("note_web", "<Leave>", self.leave)
        text.tag_bind("note_web", "<Button-1>", self.open)
        text.bind("<Unmap>", self.leave, add="+")

    def address(self, index):
        return next((self.urls[t] for t in self.text.tag_names(index) if t in self.urls), None)

    def hover(self, event):
        url = self.address(f"@{event.x},{event.y}")
        if url and url != self.hovered:
            self.hovered = url
            self.text.configure(cursor="hand2")
            self.tip.show(event, textwrap.wrap(url, 68), theme.LINK)

    def leave(self, _event=None):
        self.hovered = None
        self.tip.hide()
        self.text.configure(cursor="arrow")

    def open(self, event):
        url = self.address(f"@{event.x},{event.y}")
        if url:
            self.leave()
            webbrowser.open(url)
        return "break"

    def insert(self, value, head=False):
        self.runs(notemarkup.parse(value), head)

    def runs(self, chunks, head=False):
        previous = None
        for chunk, styles, url in chunks:
            tags = ["head"] if head else []
            tags.extend("note_" + style for style in styles)
            if styles:
                # Tk picks just one font per character. Resolve its attributes
                # together, using named fonts that follow View > Text size.
                bold = head or "bold" in styles or "heading" in styles
                italic = "italic" in styles
                size = self.size + int(head)
                if "heading" in styles:
                    size = self.size + 2
                if "small" in styles:
                    size = self.size - 2
                font = f"note_font_{size}_{int(bold)}_{int(italic)}"
                if font not in self.fonts:
                    self.text.tag_configure(font, font=theme.font(size, bold, italic))
                    self.fonts.add(font)
                tags.append(font)
            if url:
                if url != previous:
                    target = "note_url_%d" % len(self.urls)
                    self.urls[target] = url
                tags.extend(("note_web", target))
            previous = url
            self.text.insert("end", chunk, tuple(tags))


def note_writer(text, size=1):
    """Start a redraw, reusing the widget's bindings for all URLs."""
    if not hasattr(text, "notes"):
        text.notes = NoteWriter(text, size)
    else:
        text.notes.leave()
        text.notes.urls.clear()
    return text.notes


def format_selection(field, marker, save):
    """Edit the raw text as one operation, including in the One line Entry."""
    single = isinstance(field, ttk.Entry)
    if single:
        start, end = ((field.index("sel.first"), field.index("sel.last"))
                      if field.selection_present() else (field.index("insert"),) * 2)
        if marker == "#":
            start = 0
        selected = field.get()[start:end]
    else:
        start, end = field.tag_ranges("sel") or (field.index("insert"),) * 2
        if marker == "#":
            start = field.index(f"{start} linestart")
        selected = field.get(start, end)

    def wrap(line):
        core = line.strip()
        if not core:
            return line
        offset = line.index(core)
        if marker == "#":
            return "# " + line
        if marker == "link":
            return line[:offset] + f"[{core}](https://)" + line[offset + len(core):]
        return line[:offset] + marker + core + marker + line[offset + len(core):]

    if marker == "link":
        if selected.strip():
            value = "\n".join(wrap(line) for line in selected.split("\n"))
        else:
            value = selected + "[label](https://)"
        offset = value.index("](https://)") + len("](https://")
    elif not selected:
        value = "# " if marker == "#" else marker * 2
        offset = 2 if marker == "#" else len(marker)
    else:
        value = "\n".join(wrap(line) for line in selected.split("\n"))
        offset = len(value)

    field.focus_set()
    if single:
        field.selection_clear()
        field.delete(start, end)
        field.insert(start, value)
        field.icursor(start + offset)
    else:
        field.edit_separator()
        field.replace(start, end, value)
        field.edit_separator()
        field.tag_remove("sel", "1.0", "end")
        field.mark_set("insert", f"{start}+{offset}c")
        field.see("insert")
    save()
    return "break"


def toolbar(parent, field, save):
    bar = ttk.Frame(parent)
    for label, marker in (("B", "**"), ("I", "*"), ("U", "__"), ("Heading", "#"),
                          ("Small", "~"), ("Link", "link")):
        def apply(event=None, mark=marker):
            return format_selection(field, mark, save)
        ttk.Button(bar, text=label, width=max(2, len(label)), padding=(5, 3),
                   command=apply).pack(side="left", padx=(0, 2))
        if len(label) == 1:
            field.bind(f"<Control-{label.lower()}>", apply)
    return bar


def formatting_hint(parent):
    hint = ttk.Label(parent, text="Formatting: **bold**, *italic*, __underline__, # heading, "
                     "~small~, [label](https://…), - bullet", foreground=theme.DIM,
                     font=theme.font(-1), anchor="w")
    hint.bind("<Configure>", lambda e: hint.configure(wraplength=max(60, e.width - 6)))
    return hint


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
        same = owner == self.owner
        self.save()
        self.owner, self.data, self.readonly, self.credit = owner, data, readonly, credit
        self.snapshot = None
        mode = self.mode if same else ("read" if self.has_notes() else "map")
        self.show("read" if mode == "edit" else mode)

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
            label.bind("<Configure>", lambda e: label.configure(wraplength=max(64, e.width - 14)))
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
            ttk.Label(table, text=slot, wraplength=135).grid(row=row, column=0, sticky="w", padx=5)
            label = ttk.Label(table, text=notemarkup.strip(task), width=1)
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
        ttk.Button(self.tools, text="Card source…", command=self.source_form).pack(side="right", padx=6)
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
