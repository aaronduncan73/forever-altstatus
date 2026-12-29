"""The windows that share hazards and saved journeys, and that bring in another player's."""
import tkinter as tk
from tkinter import ttk

from forever_app.window import theme
from forever_altstatus.journeys import exchange
from forever_altstatus.journeys.book import Named
from forever_altstatus.journeys.hazards import STRENGTHS, Rule
from forever_altstatus.journeys.tracks import Track
from forever_ui.hazard_edit import HazardEdit, HazardLayer
from forever_ui.visits import Visits

TICK = {True: "☑", False: "☐"}
KINDS = {exchange.HAZARDS: "Hazard", exchange.JOURNEYS: "Journey", exchange.PATHS: "Path"}


def describe(item, position):
    """Everything a record says, for the player to read before it is sent or accepted."""
    if isinstance(item, Named):
        lines = [item.name, f"Journey from {item.start_name or 'a spot'} ({position(item.start)})",
                 f"to {item.end_name or 'a spot'} ({position(item.end)})",
                 f"{len(item.points)} waypoints" + (", prefers roads" if item.roads else "")
                 + (", walked in game" if item.walked else "")]
        if item.quest:
            lines.append(f"Quest {item.quest}")
        if item.rules:
            lines.append("Hazards kept with it: " + ", ".join(r.name for r in item.rules))
        lines += [item.notes] if item.notes else []
    elif isinstance(item, Track):
        ends = [position((item.continent, *item.points[i])) for i in (0, -1)]
        lines = [item.name, "Walked path from %s to %s" % tuple(ends),
                 "%.0f yards, %s" % (item.yards, "one way" if item.way else "both ways")]
    else:
        spot = position((item.continent, *item.points[0]))
        lines = [item.name, f"Hazard at {spot}", STRENGTHS[item.strength] + (", one way" if item.way else "")]
        if item.levels:
            lines.append("Levels %d–%d only" % item.levels)
    who = item.by or "No credit given"
    allowed = "may be shared on with credit" if item.reuse else "please don't share it on"
    return "\n".join([lines[0], f"By: {who} · {allowed}", *lines[1:]])


def table(parent, columns, height):
    box = ttk.Frame(parent)
    box.pack(fill="both", expand=True)
    tree = ttk.Treeview(box, columns=[c[0] for c in columns[1:]], height=height, selectmode="browse")
    for name, text, width in columns:
        tree.heading(name, text=text, anchor="w")
        tree.column(name, width=theme.dense(width))
    bar = ttk.Scrollbar(box, orient="vertical", command=tree.yview)

    def scrolled(first, last):
        """The bar is there only while some rows are out of sight."""
        bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            bar.pack_forget()
        elif not bar.winfo_manager():
            bar.pack(side="right", fill="y", before=tree)
    tree.configure(yscrollcommand=scrolled)
    tree.pack(side="left", fill="both", expand=True)
    return tree


def reading(parent, height):
    text = tk.Text(parent, width=60, height=height, wrap="word", bg=theme.PANEL, fg=theme.TEXT, relief="flat",
                   font=theme.font(), padx=8, pady=6, state="disabled")
    text.pack(fill="x", pady=(6, 0))
    return text


def show(text, words):
    text.configure(state="normal")
    text.delete("1.0", "end")
    text.insert("1.0", words)
    text.configure(state="disabled")


class ShareJourneys:
    """Tick records, read exactly what will be sent, and save it as a file."""

    def __init__(self, window, owner):
        self.window, self.owner = window, owner
        self.scrub = owner.names()
        self.items = {item.id: item for item in (*owner.book.journeys, *owner.book.paths, *owner.book.hazards)}
        self.picked = set()
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text="Tick what to share. Click a row to read exactly what will be sent.").pack(anchor="w", pady=(0, 6))
        self.list = table(box, (("#0", "Name", 260), ("kind", "Kind", 90), ("by", "By", 170)), 9)
        for id, item in self.items.items():
            self.list.insert("", "end", iid=id, values=(KINDS[exchange.kind(item)],
                             item.by if exchange.shareable(item) else f"{item.by} (not to be shared on)"))
            self.label(id)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.read())
        self.list.bind("<Button-1>", self.click)
        self.list.bind("<space>", lambda _: self.toggle())
        self.text = reading(box, 7)
        form = ttk.Frame(box)
        form.pack(fill="x", pady=(8, 0))
        self.credit = tk.StringVar(window, owner.credit)
        self.reuse = tk.BooleanVar(window, False)
        ttk.Label(form, text="Credit me as (optional)").pack(side="left")
        ttk.Entry(form, textvariable=self.credit, width=28).pack(side="left", padx=6)
        ttk.Checkbutton(box, text="Others may share these on, with credit to me (CC BY 4.0)", variable=self.reuse,
                        command=self.read).pack(anchor="w", pady=4)
        self.credit.trace_add("write", lambda *_: self.read())
        bar = ttk.Frame(box)
        bar.pack(anchor="w")
        self.button = ttk.Button(bar, text="Save file…", command=self.save)
        self.button.pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Close", command=window.destroy).pack(side="left")
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(520))
        self.note.pack(anchor="w", pady=(6, 0))
        if self.scrub is None:
            self.note.configure(text="Can't check for your character names. Check access to SavedVariables.")
        elif not self.items:
            self.note.configure(text="Nothing to share yet. Save a journey or draw a hazard on a map first.")
        self.sync()

    def label(self, id):
        self.list.item(id, text=f"{TICK[id in self.picked]}  {self.items[id].name}")

    def sync(self):
        self.button.state(["!disabled" if self.picked and self.scrub else "disabled"])

    def click(self, event):
        id = self.list.identify_row(event.y)
        if id:
            self.list.selection_set(id)
            self.toggle()
            return "break"
        return None

    def toggle(self):
        for id in self.list.selection():
            if exchange.shareable(self.items[id]):
                self.picked ^= {id}
                self.label(id)
        self.sync()
        return "break"

    def read(self):
        chosen = self.list.selection()
        if chosen and self.scrub:
            sent = exchange.outgoing(self.items[chosen[0]], self.credit.get(), self.reuse.get(), self.scrub)
            show(self.text, describe(sent, self.owner.position))

    def save(self):
        try:
            credit = exchange.credit(self.credit.get())
            if self.scrub(credit) != credit:
                raise ValueError("That credit holds one of your character, realm or account names. Use another alias.")
            chosen = [item for id, item in self.items.items() if id in self.picked]
            name = self.owner.save(self.window, self.owner.pack(chosen, credit, self.reuse.get(), self.scrub))
        except (ValueError, OSError) as err:
            self.note.configure(text=str(err), foreground=theme.BAD)
        else:
            if name:
                self.note.configure(text=f"Saved {len(chosen)} in {name}. Send that file.", foreground=theme.GOOD)


class ImportJourneys:
    """Show what a file holds beside what is here, on a map. Nothing changes until Import."""

    def __init__(self, window, owner):
        self.window, self.owner = window, owner
        self.rows, self.before, self.photo = {}, None, None
        self.visits = Visits()
        box = ttk.Frame(window, padding=12)
        box.pack(fill="both", expand=True)
        self.head = ttk.Label(box, text="Choose a file another player sent you.", foreground=theme.GOLD)
        self.head.pack(anchor="w", pady=(0, 6))
        self.list = table(box, (("#0", "Name", 230), ("kind", "Kind", 70), ("state", "", 140), ("what", "What to do", 100)), 7)
        self.list.bind("<<TreeviewSelect>>", lambda _: self.read())
        self.list.bind("<Double-1>", lambda _: self.turn())
        self.size = theme.dense(460), theme.dense(300)
        self.canvas = tk.Canvas(box, width=self.size[0], height=self.size[1], bg=theme.PANEL, highlightthickness=0)
        self.canvas.pack(pady=(6, 0))
        self.text = reading(box, 7)
        bar = ttk.Frame(box)
        bar.pack(anchor="w", pady=(8, 0))
        self.buttons = {}
        for text, action in (("Choose file…", self.choose), ("Change what to do", self.turn), ("Import", self.accept),
                             ("Undo import", self.undo), ("Close", window.destroy)):
            self.buttons[text] = ttk.Button(bar, text=text, width=0, command=action)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.note = ttk.Label(box, foreground=theme.DIM, justify="left", wraplength=theme.dense(520))
        self.note.pack(anchor="w", pady=(6, 0))
        window.bind("<Destroy>", lambda e: e.widget is window and self.visits.end(), add="+")
        self.sync()

    def choose(self):
        try:
            found = self.owner.choose(self.window)
        except (ValueError, OSError) as err:
            self.note.configure(text=f"{err} Nothing was changed.", foreground=theme.BAD)
            return
        if found:
            self.load(*found)

    def load(self, name, incoming):
        self.name, self.incoming, self.before = name, incoming, None
        self.head.configure(text=name)
        self.note.configure(text="Double-click a row to change what happens to it. Nothing is stored until you press Import.",
                            foreground=theme.DIM)
        self.fill()

    def fill(self):
        self.list.delete(*self.list.get_children())
        self.rows = {}
        for offer in exchange.offers(self.owner.book, self.incoming):
            id = self.list.insert("", "end", text=offer.item.name, values=(
                KINDS[offer.kind], offer.state, offer.choices[0]))
            self.rows[id] = [offer, offer.choices[0]]
        self.list.selection_set(next(iter(self.rows)))
        self.sync()

    def sync(self):
        count = sum(choice != exchange.SKIP for _, choice in self.rows.values())
        self.buttons["Import"].configure(text=f"Import {count}" if count else "Import")
        for name, ready in (("Import", count), ("Change what to do", self.rows), ("Undo import", self.before)):
            self.buttons[name].state(["!disabled" if ready else "disabled"])

    @property
    def chosen(self):
        picked = self.list.selection()
        return self.rows.get(picked[0]) if picked else None

    def turn(self):
        row = self.chosen
        if row:
            offer, choice = row
            row[1] = offer.choices[(offer.choices.index(choice) + 1) % len(offer.choices)]
            self.list.set(self.list.selection()[0], "what", row[1])
            self.sync()

    def read(self):
        if not self.chosen:
            return
        offer = self.chosen[0]
        words = describe(offer.item, self.owner.position)
        if offer.state == exchange.CHANGED:
            words = "Different from yours: " + ", ".join(exchange.differences(offer.old, offer.item)) + "\n" + words
        show(self.text, words)
        self.canvas.delete("all")
        self.owner.preview(offer.item, lambda image, bounds: self.draw(offer.item, image, bounds), self.visits.begin())

    def draw(self, item, image, bounds):
        if image is None:
            return
        from PIL import ImageTk
        picture = image.copy()
        picture.thumbnail(self.size)
        left, top = (self.size[0]-picture.width)//2, (self.size[1]-picture.height)//2
        self.photo = ImageTk.PhotoImage(picture, master=self.canvas)
        self.canvas.create_image(left, top, anchor="nw", image=self.photo)
        hazards = getattr(item, "rules", None) or () if not isinstance(item, Rule) else (item,)
        layer = HazardLayer(self.canvas, HazardEdit(bounds[0], hazards, None, None, None), bounds,
                            lambda: (left, top, picture.width, picture.height))
        layer.draw()
        if not isinstance(item, Rule):
            spots = [layer.place(spot[1:]) for spot in exchange.spots(item)]
            self.canvas.create_line(*[v for s in spots for v in s], fill="#39e6ff", width=theme.dense(3), dash=(7, 4))
            r = theme.dense(4)
            for x, y in spots:
                self.canvas.create_oval(x-r, y-r, x+r, y+r, fill="#39e6ff", outline="black")

    def accept(self):
        before = self.owner.book
        chosen = [tuple(row) for row in self.rows.values() if row[1] != exchange.SKIP]
        try:
            self.owner.keep(exchange.accept(before, chosen))
        except ValueError as err:
            self.note.configure(text=f"{err}. Nothing was changed.", foreground=theme.BAD)
            return
        self.before, self.after = before, self.owner.book
        self.note.configure(text=f"Imported {len(chosen)}. Hazards apply to your directions from now on.",
                            foreground=theme.GOOD)
        self.fill()

    def undo(self):
        if self.owner.book != self.after:
            self.note.configure(text="Your journeys or hazards changed since. Delete the imported ones by hand instead.",
                                foreground=theme.BAD)
            return
        self.owner.keep(self.before)
        self.before = None
        self.note.configure(text="Back to how it was before the import.", foreground=theme.GOOD)
        self.fill()
