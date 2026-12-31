"""Controls embedded in the detail drawer. No separate editor windows."""
from datetime import date
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from forever_app.maps import outdoor
from forever_app.quests import questnotes as q
from forever_app.window import theme
from forever_altstatus.maps import towns


def line(parent, text="", colour=None):
    label = ttk.Label(parent, text=text, wraplength=theme.dense(300), justify="left",
                      foreground=colour or theme.TEXT)
    label.pack(anchor="w", fill="x", pady=2)
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(e.width - theme.dense(6), 120)))
    return label


def bar(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=3)
    return frame


def button(parent, text, action):
    b = ttk.Button(parent, text=text, command=action, width=-1, takefocus=True)
    b.pack(side="left", padx=(0, 5))
    return b


def field(parent, initial=""):
    widget = ttk.Entry(parent, width=12, font=theme.font())
    widget.insert(0, initial)
    widget.pack(fill="x", pady=(0, 3))
    return widget


def box(parent, height=3):
    frame = ttk.Frame(parent)
    frame.pack(fill="x")
    result = tk.Text(frame, width=10, height=height, wrap="word", font=theme.font(),
                     bg=theme.BG, fg=theme.TEXT, insertbackground=theme.TEXT,
                     relief="flat", highlightbackground=theme.BORDER, highlightthickness=1,
                     padx=6, pady=4, undo=True)
    if height > 3:
        scroll = ttk.Scrollbar(frame, command=result.yview)
        scroll.pack(side="right", fill="y")
        result.configure(yscrollcommand=scroll.set)
    result.pack(fill="x", expand=True)
    return result


def embed(text, widget, index="end"):
    text.configure(state="normal")
    text.window_create(index, window=widget, pady=theme.dense(3))
    text.tag_remove("hang", index + " linestart", index + " lineend")
    text.configure(state="disabled")


def while_open(widget, callback):
    """Cancel work scheduled on a child if Back destroys it before Tk goes idle."""
    def run():
        widget.unbind("<Destroy>", binding)
        callback()

    job = widget.after_idle(run)
    binding = widget.bind("<Destroy>", lambda _: widget.after_cancel(job), add="+")


def fit(frame):
    """Text clips oversized embedded windows. Give tall forms a bounded viewport."""
    text = frame.master
    body = frame.body
    canvas = tk.Canvas(frame, highlightthickness=0, bg=theme.BG, width=1, height=1)
    canvas.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(frame, command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    window = canvas.create_window(0, 0, window=body, anchor="nw")
    body.lift(canvas)

    def resize(event=None):
        if not frame.winfo_exists():
            return
        width = max(200, text.winfo_width() - theme.dense(38))
        height = max(120, text.winfo_height() - theme.dense(56))
        content = body.winfo_reqheight()
        if content > height:
            scroll.grid(row=0, column=1, sticky="ns")
            width -= scroll.winfo_reqwidth()
        else:
            scroll.grid_remove()
        canvas.itemconfigure(window, width=width)
        canvas.configure(width=width, height=min(content, height),
                         scrollregion=(0, 0, width, content))

    binding = text.bind("<Configure>", resize, add="+")
    body.bind("<Configure>", resize, add="+")
    frame.bind("<Destroy>", lambda e: text.unbind("<Configure>", binding))
    while_open(frame, resize)


class Editor(ttk.Frame):
    def __init__(self, text, book, qid, position, redraw, suggestions=()):
        super().__init__(text)
        self.book, self.qid, self.redraw = book, qid, redraw
        self.position = position if position and not position.get("instance") else None
        self.note = book.personal["notes"].get(str(qid), {})
        self.spots = list(self.note.get("spots", []))
        self.active = None
        self.form = None
        self.body = ttk.Frame(self)
        actions = bar(self.body)
        button(actions, "Edit note" if self.note else "Add note", self.edit)
        button(actions, "Add spot", lambda: self.edit(True))
        if self.note:
            self.delete = button(actions, "Delete", self.ask_delete)
        self.status = line(self.body, book.problem, theme.BAD)
        if suggestions:
            line(self.body, "Companion · save a personal spot", theme.GOLD)
            for s in suggestions:
                zone = towns.named(outdoor.ZONES[s["zone"]][0], s["x"], s["y"])
                row = bar(self.body)
                button(row, "Use", lambda p=s: self.accept(p))
                line(row, f"{s['kind'].title()} · {zone} {s['x']:g}, {s['y']:g}")
        fit(self)
        if qid in book.drafts:
            self.edit()

    def accept(self, s):
        if self.form:
            self.status.configure(text="Save or cancel your edit first.")
            return
        self.persist(dict(self.note, tip=self.note.get("tip", ""), spots=self.spots + [s],
                          checked=date.today().isoformat()))

    def ask_delete(self):
        self.status.configure(text="Delete this personal entry and its spots?")
        self.delete.configure(text="Confirm", command=lambda: self.persist(None))

    def persist(self, note):
        try:
            if not self.book.save(self.qid, note, keep_edit=True):
                self.status.configure(text="Couldn’t save. Edit kept in memory. Try Save again.")
                return
        except (OSError, ValueError) as error:
            self.status.configure(text=str(error))
            return
        self.book.drafts.pop(self.qid, None)
        self.redraw()

    def edit(self, adding=False):
        if self.form:
            if adding:
                self.edit_spot()
            return
        while_open(self, lambda: self.master.yview(str(self)))
        self.form = panel = ttk.Frame(self.body)
        panel.pack(fill="x")
        line(panel, "Personal tip · up to 300 characters", theme.GOLD)
        typed = self.book.drafts.get(self.qid)
        note = self.note | (typed or {})
        self.spots = list(note.get("spots", []))
        self.tip = box(panel)
        self.tip.insert("1.0", note.get("tip", ""))
        line(panel, "Source · optional HTTPS link")
        self.source = field(panel, note.get("source", ""))
        line(panel, "Public credit · optional alias")
        self.credit = field(panel, note.get("by", ""))
        for part in self.tip, self.source, self.credit:
            part.bind("<KeyRelease>", self.keep, add="+")
        self.items = bar(panel)
        self.render_spots()
        self.coords = ttk.Frame(panel)
        self.coords.pack(fill="x")
        self.status.pack_forget()
        self.status.pack(in_=self.body, fill="x", after=panel)
        footer = bar(panel)
        button(footer, "Save note", self.save)
        button(footer, "Cancel", self.cancel)
        if typed:
            self.status.configure(text="Not saved yet. Save note to keep it.", foreground=theme.GOLD)
        if adding:
            self.edit_spot()
        else:
            self.tip.focus_set()

    def keep(self, _event=None):
        """The page can close at any time: Escape, a link, a row in a list."""
        self.book.drafts[self.qid] = dict(tip=self.tip.get("1.0", "end-1c"), source=self.source.get(), by=self.credit.get(),
                                          spots=list(self.spots))

    def cancel(self):
        self.book.drafts.pop(self.qid, None)
        self.redraw()

    def render_spots(self):
        for w in self.items.winfo_children():
            w.destroy()
        if not self.spots:
            return
        view = tk.Listbox(self.items, height=min(3, len(self.spots)), width=16,
                          exportselection=False, font=theme.font(), bg=theme.BG,
                          fg=theme.TEXT, selectbackground=theme.SELECT)
        view.pack(fill="x")
        for s in self.spots:
            zone = towns.named(outdoor.ZONES.get(s["zone"], (s["zone"],))[0], s["x"], s["y"])
            view.insert("end", f"{s['kind'].title()} · {zone} {s['x']:g}, {s['y']:g}")
        view.selection_set("end")
        view.see("end")
        row = bar(self.items)
        button(row, "Edit spot", lambda: self.edit_spot(view.index("active") if not view.curselection()
                                                       else view.curselection()[0]))
        button(row, "Remove", lambda: view.curselection() and self.remove(view.curselection()[0]))

    def remove(self, index):
        if self.active is not None:
            self.status.configure(text="Finish or cancel the current spot first.")
            return
        self.spots.pop(index)
        self.render_spots()

    def edit_spot(self, index=-1):
        if self.active is not None:
            self.status.configure(text="Finish or cancel the current spot first.")
            return
        self.active = index
        parent = self.coords
        s = self.spots[index] if index >= 0 else {}
        line(parent, "Spot · kind and map", theme.GOLD)
        self.kind = ttk.Combobox(parent, values=q.KINDS, state="readonly", width=10)
        self.kind.set(s.get("kind", "start"))
        self.kind.pack(fill="x")
        self.maps = {f"{name} ({mid})": mid for mid, (name, _) in outdoor.ZONES.items()}
        self.zone = ttk.Combobox(parent, values=sorted(self.maps), state="readonly", width=15)
        self.zone.pack(fill="x", pady=4)
        pair = bar(parent)
        self.xy = []
        for key in ("X", "Y"):
            ttk.Label(pair, text=key + " % ").pack(side="left")
            val = ttk.Entry(pair, width=7, font=theme.font())
            val.pack(side="left", padx=(0, 6))
            self.xy.append(val)
        line(parent, "Label · optional")
        self.label = field(parent, s.get("label", ""))

        def fill(mid, x, y):
            key = next((k for k, v in self.maps.items() if v == mid), f"Map #{mid}")
            self.maps[key] = mid
            self.zone.set(key)
            for field_, value in zip(self.xy, (x, y)):
                field_.delete(0, "end")
                field_.insert(0, f"{value:.6f}".rstrip("0").rstrip("."))

        pos = self.position
        if s:
            fill(s["zone"], s["x"], s["y"])
        if pos and pos["map"] in outdoor.ZONES:
            def last():
                fill(pos["map"], 100 * pos["x"], 100 * pos["y"])
            button(bar(parent), "Use last recorded position", last)
        actions = bar(parent)
        button(actions, "Keep spot", self.finish)
        button(actions, "Cancel spot", self.close_spot)

    def close_spot(self):
        self.active = None
        for w in self.coords.winfo_children():
            w.destroy()

    def finish(self):
        try:
            x, y = (float(f.get()) for f in self.xy)
            s = q.spot(dict(kind=self.kind.get(), zone=self.maps.get(self.zone.get()),
                            x=x, y=y, label=self.label.get().strip()))
        except ValueError:
            self.status.configure(text="Choose a map and enter 0–100 coordinates and a plain label.")
            return False
        if self.active < 0:
            self.spots.append(s)
        else:
            self.spots[self.active] = s
        self.close_spot()
        self.render_spots()
        self.status.configure(text="Spot ready. Save note to keep your changes.", foreground=theme.GOLD)
        return True

    def save(self):
        if self.active is not None and not self.finish():
            return
        note = dict(tip=self.tip.get("1.0", "end-1c").strip(), spots=self.spots,
                    by=self.credit.get().strip(), checked=date.today().isoformat())
        if self.source.get().strip():
            note["source"] = self.source.get().strip()
        self.status.configure(foreground=theme.BAD)
        self.persist(note)


def show_text(widget, text):
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", text)
    widget.configure(state="disabled")


def summary(note):
    if not note:
        return "No shared entry"
    lines = [note["tip"]] if note["tip"] else []
    for s in note["spots"]:
        zone = towns.named(outdoor.ZONES.get(s["zone"], (s["zone"],))[0], s["x"], s["y"])
        lines.append(f"{s['kind'].title()} · {zone} {s['x']:g}, {s['y']:g}")
        if s.get("label"):
            lines.append(s["label"])
    lines.append(f"Checked {note['checked']} {note.get('by', '')}".strip())
    if note.get("source"):
        lines.append(note["source"])
    return "\n".join(lines)


def save_new(parent, initial, data):
    from tkinter import filedialog
    path = filedialog.asksaveasfilename(parent=parent, initialfile=initial,
                                        defaultextension=".json", filetypes=[("JSON", "*.json")])
    if not path:
        return False
    target = Path(path)
    if not target.name.lower().endswith(initial[initial.index("."):]):
        raise ValueError("Use the suggested file extension.")
    if target.name.lower() in (q.BUNDLE.name, q.PERSONAL, q.CACHE, q.INFO_CACHE, q.DELIVERY.name,
                               "altstatus-settings.json"):
        raise ValueError("Choose a separate working file.")
    try:
        stream = target.open("xb")
    except FileExistsError:
        raise ValueError("Choose a new filename to avoid replacing existing data.") from None
    try:
        with stream:
            stream.write(data)
    except OSError:
        target.unlink(missing_ok=True)
        raise
    return True


class Sheet(ttk.Frame):
    def __init__(self, text, book):
        super().__init__(text)
        self.book = book
        self.body = ttk.Frame(self)
        fit(self)

    def listing(self, height, selected):
        parent = bar(self.body)
        listing = tk.Listbox(parent, width=15, height=height, activestyle="none", font=theme.font(),
                             exportselection=False, bg=theme.BG, fg=theme.TEXT,
                             selectbackground=theme.SELECT, selectforeground=theme.GOLD)
        scroll = ttk.Scrollbar(parent, command=listing.yview)
        scroll.pack(side="right", fill="y")
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(fill="x", expand=True)
        listing.bind("<<ListboxSelect>>", lambda e: selected(listing.curselection()[0])
                     if listing.curselection() else None)
        return listing


class Share(Sheet):
    def __init__(self, text, book, names, options):
        super().__init__(text, book)
        self.names = names
        self.options = options
        self.picked = set()
        line(self.body, "Tick the notes and observations to send. Check the preview for private details. "
             "Notes you send are shared under CC BY 4.0, credited to the public credit on each one.")
        self.rows = self.listing(5, self.preview)
        for title, _, _ in options:
            self.rows.insert("end", "☐  " + title)
        self.rows.bind("<Button-1>", self.click)
        self.rows.bind("<space>", lambda e: self.toggle(self.rows.index("active")))
        line(self.body, "Public preview · highlighted row", theme.GOLD)
        self.detail = box(self.body, 5)
        show_text(self.detail, "No contributions yet. Add a personal note from a quest.")
        self.actions = bar(self.body)
        self.save = button(self.actions, "Save and copy", self.send)
        self.status = line(self.body)
        self.how = line(self.body, "", theme.GOLD)
        self.issue_bar = bar(self.body)
        self.open_button = None
        if options:
            self.rows.selection_set(0)
            self.preview(0)
        else:
            self.save.configure(state="disabled")

    def click(self, event):
        index = self.rows.nearest(event.y)
        bounds = self.rows.bbox(index) if index >= 0 else None
        if bounds and bounds[1] <= event.y < bounds[1] + bounds[3]:
            self.rows.focus_set()
            return self.toggle(index)
        return "break"

    def toggle(self, i):
        if 0 <= i < len(self.options):
            self.picked.symmetric_difference_update({i})
            self.rows.delete(i)
            self.rows.insert(i, ("☑  " if i in self.picked else "☐  ") + self.options[i][0])
            self.rows.selection_clear(0, "end")
            self.rows.selection_set(i)
            self.rows.activate(i)
            self.preview(i)
            self.status.configure(text=f"{len(self.picked)} selected", foreground=theme.DIM)
            self.how.configure(text="")
            if self.open_button:
                self.open_button.destroy()
                self.open_button = None
        return "break"

    def export(self, indices):
        chosen, points = [], []
        for i in sorted(indices):
            _, key, spot = self.options[i]
            if spot:
                points.append((key, spot))
            else:
                chosen.append(key)
        return q.export(self.book.personal, chosen, points, self.names)

    def preview(self, i):
        try:
            note = next(iter(self.export([i])["notes"].values()))
            show_text(self.detail, summary(note))
        except ValueError as exc:
            show_text(self.detail, str(exc))

    def send(self):
        try:
            data = q.encode(self.export(self.picked))
            if not save_new(self, "contribution.questnotes.json", data):
                return
        except (ValueError, OSError) as exc:
            self.status.configure(text=str(exc), foreground=theme.BAD)
            return
        text = data.decode("utf-8")
        message = "Saved and copied."
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except tk.TclError:
            message = "Saved. Clipboard unavailable."
        self.url, attach = q.issue(text)
        if attach:
            message += " Too long for a link. Attach the saved file."
        self.status.configure(text=message, foreground=theme.GOOD)
        self.how.configure(text="How to send\n" + q.instructions(self.book.folder))
        if not self.open_button:
            self.open_button = button(self.issue_bar, "Open GitHub issue", self.open_issue)

    def open_issue(self):
        import webbrowser
        if not webbrowser.open(self.url):
            self.status.configure(text="Browser unavailable. Send the saved file manually.", foreground=theme.BAD)


class Review(Sheet):
    def __init__(self, text, book):
        super().__init__(text, book)
        line(self.body, "Review contributions against the shared database. Choose one proposal per quest.")
        pick = bar(self.body)
        button(pick, "Choose files…", self.files)
        button(pick, "Choose folder…", self.folder)
        self.info = line(self.body, "Folders include *.questnotes.json files.")
        self.rows = self.listing(4, self.display)
        pair = bar(self.body)
        pair.columnconfigure((0, 1), weight=1, uniform="compare")
        self.panes = []
        for i, label in enumerate(("Shared", "Proposed")):
            side = ttk.Frame(pair)
            side.grid(row=0, column=i, sticky="ew", padx=(0, 3))
            line(side, label, theme.GOLD)
            pane = box(side, 9 if theme.SIZE <= 11 else 6)
            show_text(pane, "")
            self.panes.append(pane)
        actions = bar(self.body)
        button(actions, "Accept entry", self.accept)
        button(actions, "Add spots", lambda: self.accept(True))
        button(actions, "Undo", self.undo)
        self.status = line(self.body, "Accept entry replaces the whole record. Add spots keeps the shared text.")
        self.write = button(bar(self.body), "Save working copy…", self.save)
        self.write.configure(state="disabled")
        self.selected = None
        self.accepted = {}

    def files(self):
        from tkinter import filedialog
        paths = filedialog.askopenfilenames(parent=self, filetypes=[("Quest notes", "*.questnotes.json"),
                                                                     ("JSON", "*.json")])
        if paths:
            self.review(paths)

    def folder(self):
        from tkinter import filedialog
        folder = filedialog.askdirectory(parent=self, mustexist=True)
        if folder:
            try:
                self.review(p for p in Path(folder).glob("*.questnotes.json") if p.is_file())
            except OSError:
                self.info.configure(text="Cannot read folder.", foreground=theme.BAD)

    def review(self, paths):
        self.base = self.book.shared
        self.candidates, errors = q.preview(self.base, paths)
        self.info.configure(text=(f"{len(errors)} rejected · " + errors[0] if errors else
                                  f"{len(self.candidates)} proposals · shared v{self.base['version']}"),
                            foreground=theme.BAD if errors else theme.DIM)
        self.accepted.clear()
        self.selected = None
        for pane in self.panes:
            show_text(pane, "")
        self.rows.delete(0, "end")
        for i in range(len(self.candidates)):
            self.rows.insert("end", self.title(i))
        if self.candidates:
            self.display(0)
        self.count()

    def title(self, i):
        key, state, _, note = self.candidates[i]
        chosen = self.accepted.get(key)
        prefix = ("✓ Spots" if chosen[1] else "✓ Entry") if chosen and chosen[0] == i else state
        return f"{prefix}  ·  #{key}  ·  {note['tip'] or 'Spots only'}"

    def display(self, i):
        self.selected = i
        self.rows.selection_clear(0, "end")
        self.rows.selection_set(i)
        self.rows.activate(i)
        key, _, old, entry = self.candidates[i]
        show_text(self.panes[0], summary(old))
        show_text(self.panes[1], summary(entry))

    def count(self):
        self.write.configure(state="normal" if self.accepted else "disabled")
        self.status.configure(text=f"{len(self.accepted)} accepted · working v{self.base['version'] + 1}. "
                              "Accept entry replaces the whole record. Add spots keeps shared text.",
                              foreground=theme.DIM)

    def update_row(self, i):
        self.rows.delete(i)
        self.rows.insert(i, self.title(i))
        self.display(self.selected)
        self.count()

    def accept(self, only_spots=False):
        i = self.selected
        if i is None:
            return
        key, _, old, note = self.candidates[i]
        if only_spots and old:
            try:
                note = q.add_spots(old, note)
            except ValueError as exc:
                self.status.configure(text=str(exc), foreground=theme.BAD)
                return
        self.undo()
        self.accepted[key] = (i, bool(only_spots and old), note)
        self.update_row(i)

    def undo(self):
        if self.selected is not None:
            previous = self.accepted.pop(self.candidates[self.selected][0], None)
            if previous:
                self.update_row(previous[0])

    def save(self):
        if not self.accepted:
            return
        if self.book.shared != self.base or q.load(self.book.folder)["version"] > self.base["version"]:
            self.status.configure(text="Shared notes changed. Review the files again.", foreground=theme.BAD)
            return
        try:
            data = q.merge(self.base, {k: v[2] for k, v in self.accepted.items()})
            if save_new(self, "questnotes-review.json", q.encode(data)):
                self.status.configure(text=f"Working copy v{data['version']} saved. Live data unchanged.",
                                      foreground=theme.GOOD)
        except (ValueError, OSError) as exc:
            self.status.configure(text=str(exc), foreground=theme.BAD)
