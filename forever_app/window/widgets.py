"""Widgets shared by every tab of the window: the sortable table, the
game-style tooltip, and a small "?" help button."""

import gc
import tkinter as tk
from tkinter import font as tkfont, ttk

from forever_app.window.listkeys import ListKeys
from forever_app.program import macos
from forever_app.window import theme


def on_width(widget, handler):
    """handler(width) when the width really changed. What it changes in the widget can't call it again for ever."""
    last = {"width": widget.winfo_width()}

    def changed(event):
        if event.width != last["width"]:
            last["width"] = event.width
            handler(event.width)
    widget.bind("<Configure>", changed, add="+")


def wrap_controls(bar, *groups):
    """Wrap left-packed controls at group boundaries, keeping labels with their inputs."""
    controls = bar.pack_slaves()
    assert sum(groups) == len(controls)
    blocks = []
    for count in groups:
        frame = ttk.Frame(bar)
        frame.lower()  # Controls belong to the bar, above their layout frames.
        for child in controls[:count]:
            child.pack(in_=frame, side="left", pady=0)       # it keeps its padx
        del controls[:count]
        blocks.append(frame)

    rows = []
    layout = None

    def reflow(_event=None):
        nonlocal layout
        width = bar.winfo_width()
        if width <= 1:
            return
        used = 0
        starts = [0]
        for i, block in enumerate(blocks):
            need = block.winfo_reqwidth()
            if used and used + need > width:
                starts.append(i)
                used = 0
            used += need
        if starts == layout:
            return
        layout = starts
        for block in blocks:
            block.pack_forget()
        while len(rows) < len(starts):
            rows.append(ttk.Frame(bar))
            rows[-1].lower()
        for row in rows:
            row.pack_forget()
        for index, first in enumerate(starts):
            row = rows[index]
            row.pack(fill="x", pady=(2 if index else 0, 0))
            for block in blocks[first:starts[index + 1] if index + 1 < len(starts) else None]:
                block.pack(in_=row, side="left")

    bar.bind("<Configure>", reflow, add="+")
    bar.bind("<Map>", lambda e: bar.after_idle(reflow), add="+")
    return reflow


def drop_when_narrow(bar, first, second, last=None):
    """`second` between the others, or on a row of its own when the bar is too narrow for all of them.
    -> call it when their contents change."""
    parts = [part for part in (first, second, last) if part]
    first.grid(row=0, column=0, sticky="w")
    if last:
        last.grid(row=0, column=2, sticky="e")
    bar.columnconfigure(1, weight=1)

    def reflow(_width=None):
        room = bar.winfo_width()
        below = room > 1 and sum(part.winfo_reqwidth() for part in parts) > room
        second.grid(row=1 if below else 0, column=0 if below else 1, columnspan=3 if below else 1, sticky="ew")
    on_width(bar, reflow)
    reflow()
    return reflow


def fresh_menu(owner):
    """A menu to open at the pointer. The one opened there before goes, with its commands."""
    before = getattr(owner, "last_menu", None)
    if before is not None:
        before.destroy()
    owner.last_menu = tk.Menu(owner, tearoff=False)
    return owner.last_menu


class UpdateBar(ttk.Frame):
    """One toolbar neighbour. Each update owns only its slot. The most important notice takes
    one row, and a link opens the others and their longer explanations."""

    EXAMPLE, OWN, DAMAGED, QUESTS, APP, ADDON, NEWS = range(7)  # most important first

    def __init__(self, root, toolbar):
        super().__init__(root)
        self.toolbar = toolbar
        self.columnconfigure(0, weight=1)
        self.notices = {}           # slot: (row, its hint or None)
        self.put_away = {}          # slot: the trouble that "Not now" was said to
        self.expanded = False
        self.more = clickable(self, "", self.toggle)

    def toggle(self):
        self.expanded = not self.expanded
        self.arrange()

    def clear(self, slot):
        if slot in self.notices:
            self.notices.pop(slot)[0].destroy()
        self.arrange()

    def arrange(self):
        if not self.notices:
            self.expanded = False
            self.pack_forget()
            return
        first = min(self.notices)
        for slot, (row, hint) in self.notices.items():
            if self.expanded or slot == first:
                row.grid(row=slot, column=0, sticky="ew", pady=(4, 0))
            else:
                row.grid_remove()
            if hint:
                (hint.grid if self.expanded else hint.grid_remove)()
        others = len(self.notices) - 1
        if others or self.notices[first][1]:
            self.more.configure(text="Show less" if self.expanded else
                                "%d notices" % (others + 1) if others else "Details")
            self.more.grid(row=first, column=1, sticky="ne", padx=(12, 0), pady=(8, 0))
        else:
            self.more.grid_remove()
        if not self.winfo_manager():
            self.pack(fill="x", padx=12, pady=(2, 0), after=self.toolbar)

    def show(self, slot, message, actions, *, colour=theme.GOLD, link=None, hint=None):
        if slot in self.notices:
            self.notices.pop(slot)[0].destroy()
        row = ttk.Frame(self)
        row.columnconfigure(0, weight=1)

        def label(text, foreground, line, span):
            # Give the actions their requested width and wrap the message
            # into the remaining space at large text sizes.
            widget = ttk.Label(row, text=text, foreground=foreground, width=1)
            widget.grid(row=line, column=0, columnspan=span, sticky="ew")
            widget.bind("<Configure>", lambda e: widget.configure(wraplength=max(1, e.width - theme.dense(4))))
            return widget

        controls = ttk.Frame(row)
        controls.grid(row=0, column=1, sticky="e")
        label(message, colour, 0, 1)
        for title, command in actions:
            ttk.Button(controls, text=title, width=0, command=command).pack(side="left", padx=(8, 0))
        if link:
            clickable(controls, *link).pack(side="left", padx=(12, 0))
        self.notices[slot] = row, label(hint, theme.DIM, 1, 2) if hint else None
        self.arrange()


def clickable(parent, title, command):
    """A link that also works from the keyboard."""
    label = ttk.Label(parent, text=title, foreground=theme.LINK, cursor="hand2", takefocus=True)
    for event in ("<Button-1>", "<Return>", "<space>"):
        label.bind(event, lambda _e: command())
    return mark_reached(label)


def mark_reached(label):
    """While the keyboard is on it, a link looks like the marked one in the details panel."""
    usual = {name: str(label.cget(name)) for name in ("background", "foreground")}
    label.bind("<FocusIn>", lambda _e: label.configure(background=theme.SELECT, foreground="#ffffff"), add="+")
    label.bind("<FocusOut>", lambda _e: label.configure(**usual), add="+")
    return label


def child_window(root, title):
    """A window that belongs to this one: same icon, same dark frame,
    kept above the main window and opened over it, Escape to close."""
    win = tk.Toplevel(root)
    win.title("%s  ·  %s" % (title, theme.APP_NAME))
    win.configure(bg=theme.BG)
    win.transient(root)
    try:
        win.iconphoto(False, root.app_icon)
    except (AttributeError, tk.TclError):
        pass
    win.geometry("+%d+%d" % (root.winfo_rootx() + theme.dense(60), root.winfo_rooty() + theme.dense(70)))
    win.bind("<Escape>", lambda e: win.destroy())
    theme.window_chrome(win)
    return win


def text_area(window, width, height):
    """Text to read in a window of its own, no taller than the screen has room for."""
    height = min(height, max(12, (window.winfo_screenheight() - theme.dense(160)) // theme.row_height()))
    box = ttk.Frame(window)
    box.pack(fill="both", expand=True, padx=10, pady=10)
    text = tk.Text(box, width=width, height=height, wrap="word", bg=theme.PANEL, fg=theme.TEXT, relief="flat", padx=14, pady=10,
                   font=theme.font(), cursor="arrow", highlightthickness=0)
    bar = ttk.Scrollbar(box, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    text.pack(side="left", fill="both", expand=True)
    text.tag_configure("h", font=theme.font(2, True), foreground=theme.GOLD, spacing1=theme.dense(10), spacing3=theme.dense(4))
    text.tag_configure("ok", foreground=theme.GOOD)
    text.tag_configure("bad", foreground=theme.BAD)
    text.tag_configure("dim", foreground=theme.DIM)
    text.tag_configure("b", font=theme.font(0, True))
    return text


class Table:
    """One sortable table. Each row carries its own sort values, so the
    ordering never has to be guessed back out of the formatted text.
    Rows are striped and the one under the mouse is highlighted."""

    def __init__(self, notebook, title, columns, widths, right_aligned, parent=None,
                 stretch=None):
        self.columns = columns
        # Columns that give up width when the table is narrow (and take
        # any spare). The first column unless told otherwise.
        self.stretch = set(stretch) if stretch else None
        self.hidden = ()                 # columns left out for now
        self.keys = {}
        self.descending = {}
        self.last_sort = None            # re-applied after a refresh
        self.below = None           # the key whose rows were put last
        self.kept_as = title             # the name its order is saved under
        self.chosen = {}                 # the order the player asked for by clicking a heading: column -> descending
        self._hover = None
        self.identity = None             # the columns that tell one row from another: the first unless told otherwise
        self.about = None                # whose list it is, or which one, when it is not always the same
        self.left = None                 # where the reader was when the rows were taken away: _place()

        # With a parent the table sits inside another tab (the recipe list
        # under Professions); without one it is a notebook tab of its own.
        self.frame = ttk.Frame(parent if parent is not None else notebook)
        if parent is None:
            notebook.add(self.frame, text=title)
        self.body = ttk.Frame(self.frame)
        self.body.pack(side="top", fill="both", expand=True)

        self.tree = ttk.Treeview(self.body, columns=columns, show="headings",
                                 selectmode="browse")
        self.keyboard = ListKeys(self.tree)
        bar = self.bar = ttk.Scrollbar(self.body, orient="vertical", command=self.tree.yview)
        self.sought = None               # a row to go to once the list is drawn
        self.view, self.tall = (0, 0), 0        # what part was in view, and in how many pixels
        self.tree.configure(yscrollcommand=self._scrolled)
        self.tree.bind("<Configure>", self._resized, add="+")
        # A sideways bar, only while the columns are wider than the table
        # (large text sizes, narrow windows).
        xbar = ttk.Scrollbar(self.body, orient="horizontal", command=self.tree.xview)

        def xset(first, last):
            xbar.set(first, last)
            wide = float(first) > 0 or float(last) < 1
            if wide and self.tree.winfo_ismapped() and self._recover_space():
                return
            if wide and not xbar.winfo_ismapped():
                xbar.pack(side="bottom", fill="x", before=self.tree)
            elif not wide and xbar.winfo_ismapped():
                xbar.pack_forget()
        self.tree.configure(xscrollcommand=xset)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        # Tag order sets priority: later tags win, so hover beats the stripe.
        self.tree.tag_configure("stripe", background=theme.STRIPE)
        self.solid_tags = set()       # tags with a background of their own: no stripe
        self.tree.tag_configure("hover", background=theme.HOVER)
        self.tree.tag_configure("dim", foreground=theme.DIM)
        self.tree.bind("<Motion>", self._on_motion, add="+")
        for key in macos.keys(("<Control-c>",)):
            self.tree.bind(key, lambda e: self.copy_selected(), add="+")
        self.tree.bind("<Leave>", self._on_leave, add="+")
        self.tree.bind("<Map>", lambda _e: self.unshared and self.share(), add="+")

        self.set_columns(columns, widths, right_aligned)

        self.footer = ttk.Label(self.frame, anchor="w", padding=(4, 6),
                                justify="left", style="Small.TLabel")
        self.footer.pack(side="bottom", fill="x", before=self.body)
        # Wrap the footer to the table's width rather than run off the edge.
        self.footer.bind("<Configure>", lambda e: self.footer.configure(
            wraplength=max(200, e.width - theme.dense(12))))

    def set_columns(self, columns, widths, right_aligned):
        """(Re)define the columns - Professions changes them on refresh."""
        self.columns = columns
        self.heading_labels = {}
        self.samples = {}
        self.natural = {}               # column: its width before any spare is shared
        self.fit_content = False
        self.hidden = ()
        self.tree.configure(displaycolumns="#all")          # it may name a column that is about to go
        self.tree.configure(columns=columns)
        for column, width in zip(columns, widths):
            self.tree.heading(column, text=column,
                              anchor="e" if column in right_aligned else "w",
                              command=lambda c=column: self.sort_by_hand(c))
            # Spare width goes to the named text columns, or else to every column, so that
            # a name never sits far from its numbers.
            stretchy = not self.stretch or column in self.stretch
            # Never narrower than the heading itself, sort arrow included.
            least = max(theme.dense(width), self._heading_width(column + " \u25b2"))
            width = self.natural[column] = max(least, round(width * theme.scale()))
            self.tree.column(column, width=width, stretch=stretchy,
                             minwidth=self._narrowest(column),
                             anchor="e" if column in right_aligned else "w")
        if self.last_sort not in columns:
            self.last_sort = None
            self.below = None
        self.share()

    def hide_empty(self, *columns):
        """Leave out those of `columns` with nothing in any row. They come back once there is something."""
        rows = self.tree.get_children("")
        self.hide_columns(*(c for c in columns if not any(self.tree.set(iid, c) for iid in rows)))

    def hide_columns(self, *columns):
        self.hidden = columns
        self.tree.configure(displaycolumns=[c for c in self.columns if c not in columns])
        self.share()

    def _narrowest(self, column):
        """How far a shortage may narrow a column. Names give up least, headings stay whole."""
        if self.stretch:
            return theme.dense(40)
        if column == self.columns[0]:
            return round(min(self.natural[column] * 0.9, 150 * theme.scale()))
        return max(self._heading_width(column + " \u25b2"), round(self.natural[column] * 0.6))

    def share(self, _event=None):
        """Fit the columns to the table: spare width is shared out equally, and a shortage
        comes off the columns that can give it up."""
        room = self.tree.winfo_width() - 2
        self.unshared = room < 50 or self.fit_content
        if self.unshared:
            return
        shown = self.tree.cget("displaycolumns")
        columns = self.columns if shown in ("#all", ("#all",)) else shown
        if "tree" in str(self.tree.cget("show")):
            room -= self.tree.column("#0", "width")
        spare = room - sum(self.natural[c] for c in columns)
        elastic = [c for c in columns if not self.stretch or c in self.stretch]
        give = {c: 1 if spare > 0 else max(0, self.natural[c] - self.tree.column(c, "minwidth")) for c in elastic}
        spare = max(spare, -sum(give.values())) if spare < 0 else spare
        for c in columns:
            part = spare * give.get(c, 0) / (sum(give.values()) or 1)
            self.tree.column(c, width=int(self.natural[c] + part))

    def full_names(self, tooltip):
        """Show the whole text of a cell that is cut short, while the mouse is over it."""
        over = [None]

        def moved(event):
            cell = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
            if cell == over[0]:
                return
            over[0] = cell
            tooltip.hide()
            if not all(cell) or cell[1] == "#0" or self.tree.identify_region(event.x, event.y) != "cell":
                return
            text = str(self.tree.set(*cell))
            if int(self.tree.tk.call("font", "measure", theme.font(), text)) + theme.dense(8) > self.tree.column(cell[1], "width"):
                tooltip.show(event, [text])

        def left(_event):
            over[0] = None
            tooltip.hide()
        self.tree.bind("<Motion>", moved, add="+")
        self.tree.bind("<Leave>", left, add="+")
        self.tree.bind("<ButtonPress>", left, add="+")

    def see(self, iid):
        """Bring a row into view. A list that was never drawn doesn't know how many rows fit, so it does it then."""
        self.sought = iid
        if self.tree.yview()[1]:
            self._seek()

    def _seek(self):
        iid, self.sought = self.sought, None
        if iid and self.tree.exists(iid):
            self.keyboard.see(iid)

    def _scrolled(self, first, last):
        self.bar.set(first, last)
        self.view = float(first), float(last)
        if self.sought and self.view[1]:
            self._seek()

    def _resized(self, event):
        """A picked row that was in view stays there when the list gets shorter."""
        shorter, self.tall = event.height < self.tall, event.height
        for iid in self.tree.selection()[:1] if shorter else ():
            if self.view[0] <= self.tree.index(iid) / len(self.tree.get_children("")) < self.view[1]:
                self.see(iid)

    def clear(self, about=None):
        """Take every row away. The next sort() or resort() goes back to the row that was selected, if the
        new rows are `about` the same thing."""
        if self.tree.get_children(""):
            self.left = self._place()
        if about != self.about:
            self.left, self.about = None, about
        self.tree.delete(*self.tree.get_children(""))
        self.keys.clear()
        self._hover = None

    def _names(self):
        """{what a row is known by after a refresh: its iid}. A second one just like it counts on from the first."""
        seen, names = {}, {}
        for iid in self.tree.get_children(""):
            name = tuple(str(self.keys[iid].get(c)) for c in self.identity or self.columns[:1])
            seen[name] = seen.get(name, 0) + 1
            names[name, seen[name]] = iid
        return names

    def _place(self):
        """(what is selected, the first row in view, the rows in all)."""
        names, picked = self._names(), set(self.tree.selection())
        return [name for name, iid in names.items() if iid in picked], round(self.tree.yview()[0] * len(names)), len(names)

    def _return(self):
        """Select what was selected, and scroll back if the list is as long as it was."""
        if self.left is None:
            return
        (picked, top, count), self.left = self.left, None
        names = self._names()
        rows = [names[name] for name in picked if name in names]
        if rows and not self.tree.selection():
            self.tree.selection_set(rows)
            self.tree.focus(rows[0])
        if rows and (self.sought or count != len(names)):       # sought: it was still on its way there
            self.see(rows[0])
        elif count == len(names):
            self.tree.yview_moveto(top / max(1, count))

    def add(self, values, sort_values, tags=()):
        tags = tuple(tags)
        if len(self.keys) % 2 and not self.solid_tags.intersection(tags):
            tags += ("stripe",)
        iid = self.tree.insert("", "end", values=values, tags=tags)
        self.keys[iid] = sort_values
        return iid

    def restripe(self):
        for n, iid in enumerate(self.tree.get_children("")):
            tags = [t for t in self.tree.item(iid, "tags") if t not in ("stripe", "hover")]
            if n % 2 and not self.solid_tags.intersection(tags):
                tags.append("stripe")
            if iid == self._hover:
                tags.append("hover")
            self.tree.item(iid, tags=tags)

    def sort_by_hand(self, column):
        """A click on a heading: this is the order to come back to next time."""
        self.sort(column, toggle=not (self.below and column == self.last_sort))     # first this order without the exception
        self.chosen = {column: self.descending[column]}

    def start_sorted(self, saved):
        """Put back the order that was chosen in an earlier session, once there are rows."""
        for column, down in saved.items():
            if column in self.columns and isinstance(down, bool):
                self.chosen, self.last_sort = {column: down}, column
                self.descending[column] = down

    def sort(self, column, toggle=True, below=None):
        if toggle:
            self.descending[column] = not self.descending.get(column, False)
        down = self.descending.get(column, False)
        self.last_sort, self.below = column, below
        # An explicit None means unknown (e.g. unrecorded recipe materials).
        # Keep those rows below real values, including zero, in either direction.
        rows, unknown = [], []
        for iid in self.tree.get_children(""):
            (unknown if self.keys[iid].get(column, 0) is None else rows).append(iid)
        rows.sort(key=lambda iid: self.keys[iid].get(column, 0), reverse=down)
        rows.extend(unknown)
        if below:
            rows.sort(key=lambda iid: bool(self.keys[iid].get(below)))
        for position, iid in enumerate(rows):
            self.tree.move(iid, "", position)
        for c in self.columns:          # an arrow on the sorted heading
            label = self.heading_labels.get(c, c)
            arrow = (" ▼" if down else " ▲") if c == column else ""
            self.tree.heading(c, text=label + arrow)
        self._fit_heading(column, self.heading_labels.get(column, column) + " ▲")
        self.restripe()
        self._return()

    @staticmethod
    def _heading_width(text):
        import tkinter.font as tkfont
        try:
            return tkfont.Font(font=theme.font(0, True)).measure(text) + theme.dense(20)
        except tk.TclError:
            return 0

    def _recover_space(self):
        """Return surplus column space after zoom or a sash move before showing a bar."""
        if not self.samples and not self.fit_content:
            return False
        shown = self.tree.cget("displaycolumns")
        columns = self.columns if shown in ("#all", ("#all",)) else shown
        widths = {c: self.tree.column(c, "width") for c in columns}
        excess = sum(widths.values()) - self.tree.winfo_width() + 2
        if excess <= 0:
            return False
        adjustable = columns if self.fit_content else self.stretch or columns
        spare = {c: max(0, widths[c] - self._floor(c)) for c in adjustable if c in widths}
        remaining = sum(spare.values())
        if not remaining:
            return False
        excess = min(remaining, excess)
        for col, room in spare.items():
            if room:
                take = round(room * excess / remaining)
                self.tree.column(col, width=widths[col] - take)
                remaining -= room
                excess -= take
        return True

    def _floor(self, column):
        minimum = self.tree.column(column, "minwidth")
        if not self.fit_content:
            return minimum
        label = self.tree.heading(column, "text")
        width = max(minimum, self._heading_width(label))
        for item in self.tree.get_children():
            value = self.tree.set(item, column)
            width = max(width, int(self.tree.tk.call("font", "measure", theme.font(), value)) + theme.dense(12))
        return width

    def minimums(self, **samples):
        """Declare representative cell text. Re-measure it and the sorted header on zoom."""
        self.samples.update(samples)
        for column, sample in samples.items():
            label = self.heading_labels.get(column, column)
            header = self._heading_width(label + " ▲")
            value = int(self.tree.tk.call("font", "measure", theme.font(), sample)) + theme.dense(14)
            width = max(header, value)
            self.natural[column] = width
            self.tree.column(column, minwidth=width, width=width)

    def rescale(self, factor):
        """Widen or narrow every column for a new text size."""
        self.minimums(**self.samples)
        if not self.fit_content:
            for column in self.columns:
                if column not in self.samples:
                    heading = self._heading_width(column + " \u25b2")
                    self.natural[column] = max(round(self.natural[column] * factor), heading)
                    self.tree.column(column, minwidth=self._narrowest(column))
            self.share()
            return
        for column in self.columns:
            try:
                if column in self.samples:
                    continue
                width = int(self.tree.column(column, "width") * factor)
                self.tree.column(column, width=max(width, self._heading_width(column + " \u25b2")))
            except tk.TclError:
                pass

    def _fit_heading(self, column, text):
        """Widen a column just enough that its heading (with the arrow)
        isn't clipped."""
        import tkinter.font as tkfont
        try:
            need = tkfont.Font(font=theme.font(0, True)).measure(text) + theme.dense(16)
            if self.tree.column(column, "width") < need:
                self.tree.column(column, width=need)
        except tk.TclError:
            pass

    def resort(self):
        """Put back the user's last column sort after the rows are refilled."""
        if self.last_sort:
            self.sort(self.last_sort, toggle=False, below=self.below)
        else:
            self._return()

    def sort_unless_chosen(self, column, down, below=None):
        """This order, unless the player asked for another by clicking a heading.
        Rows whose key `below` is true come after the others."""
        for asked in self.chosen:
            if asked in self.columns and asked not in self.hidden:
                column, down, below = asked, self.chosen[asked], None
        self.descending[column] = down
        self.sort(column, toggle=False, below=below)

    # ---- hover highlight ----------------------------------------------------
    def _set_hover(self, iid):
        if iid == self._hover:
            return
        for row, add in ((self._hover, False), (iid, True)):
            if row and self.tree.exists(row):
                tags = [t for t in self.tree.item(row, "tags") if t != "hover"]
                if add:
                    tags.append("hover")
                self.tree.item(row, tags=tags)
        self._hover = iid

    def _on_motion(self, event):
        self._set_hover(self.tree.identify_row(event.y) or None)

    def _on_leave(self, _event):
        self._set_hover(None)

    # ---- right-click menu ---------------------------------------------------
    def context_menu(self, build=None):
        """Right-click a row, or press the menu key, for a menu: build(iid) gives
        [(label, command)] (None for a separator) for that row; "Copy" is always added."""
        def popup(event):
            iid = self.tree.identify_row(event.y)
            if iid:
                self.popup(iid, build)
        self.tree.bind("<Button-3>", popup, add="+")
        self.tree.bind("<Button-2>", popup, add="+")      # macOS right button
        self.keyboard.popup = lambda iid, *place: self.popup(iid, build, place)

    def popup(self, iid, build=None, place=None):
        """Open that menu for a row, at the pointer unless a place is given."""
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.tree.focus(iid)
        menu = fresh_menu(self.tree)
        entries = list(build(iid) or []) if build else []
        if entries and entries[-1] is not None:
            entries.append(None)
        entries.append(("Copy row", lambda: self.copy(iid)))
        entries.append(("Copy the whole list", self.copy_all))
        for entry in entries:
            if entry is None:
                menu.add_separator()
            else:
                menu.add_command(label=entry[0], command=entry[1])
        show_menu(menu, *(place or self.tree.winfo_pointerxy()))

    def copy_selected(self):
        """Ctrl+C: every selected row, one per line."""
        rows = [self._row_text(iid) for iid in self.tree.selection()]
        if rows:
            self.tree.clipboard_clear()
            self.tree.clipboard_append("\n".join(rows))

    def copy_all(self):
        """Every row below its headings, ready to paste into a spreadsheet."""
        shown = self.tree.cget("displaycolumns")
        columns = self.columns if shown in ("#all", ("#all",)) else shown
        rows = ["\t".join(self.heading_labels.get(c, c) for c in columns), *map(self._row_text, self.tree.get_children(""))]
        self.tree.clipboard_clear()
        self.tree.clipboard_append("\n".join(rows))

    def _row_text(self, iid):
        shown = self.tree.cget("displaycolumns")
        columns = self.columns if shown in ("#all", ("#all",)) else shown
        return "\t".join(str(self.tree.set(iid, c)) for c in columns)

    def copy(self, iid):
        """The row's visible values, tab-separated, onto the clipboard."""
        shown = self.tree.cget("displaycolumns")
        columns = self.columns if shown in ("#all", ("#all",)) else shown
        values = [str(self.tree.set(iid, c)) for c in columns]
        self.tree.clipboard_clear()
        self.tree.clipboard_append("\t".join(values))


class MoreButton(ttk.Menubutton):
    """Opens a menu of what a row has no room for, and says how many of the choices in it are on."""

    def __init__(self, parent, fill):
        """`fill(menu)` writes the menu, each time it opens."""
        super().__init__(parent, text="More")
        self.now = []                           # those choices in words, for the button's tooltip
        self.choices = tk.Menu(self, tearoff=False, postcommand=lambda: (self.choices.delete(0, "end"), fill(self.choices)))
        self.configure(menu=self.choices)

    def mark(self, on):
        self.now = on
        self.configure(text="More (%d on)" % len(on) if on else "More")


def show_menu(menu, x, y):
    """Open a menu there. A Mac waits here until the menu's command has finished, and that
    may have closed the window. -> whether the window is still open"""
    try:
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
    except tk.TclError:
        if is_open(menu):
            raise
        return False
    return True


def is_open(widget):
    try:
        return bool(widget.winfo_exists())
    except tk.TclError:                       # the whole window has gone
        return False


def close(root):
    """Close the program's window for good. Tcl holds on to what was to be called when a box changes, and that
    holds on to everything the window has read. tkinter's names for these start with a number."""
    if is_open(root):
        root.destroy()
    for name in root.tk.splitlist(root.tk.call("info", "commands", "[0-9]*")):
        root.tk.createcommand(name, _nothing)
    macos.closed()


def _nothing(*_):
    pass


def let_go(root):
    """The variables, fonts and pictures of a closed window tell Tcl when they are thrown away. A worker that was still busy for it
    may be the one to do that. It would wait a second for each of hundreds, and the next window with it."""
    from PIL import ImageTk
    for part in gc.get_objects():
        kind = type(part)
        if issubclass(kind, tk.Variable) and part._tk is root.tk:
            part._tk = None
        elif issubclass(kind, tk.Image) and part.tk is root.tk:
            part.name = None
        elif issubclass(kind, tkfont.Font) and part._tk is root.tk:
            part.delete_font = False
        elif issubclass(kind, ImageTk.PhotoImage):
            photo = getattr(part, "_PhotoImage__photo", None)
            if photo is not None and photo.tk is root.tk:
                del part._PhotoImage__photo


class MenuBar(tk.Frame):
    """A menu bar drawn in the app's colours. Windows paints the standard
    one (root.config(menu=...)) itself, white whatever the theme says; the
    drop-down menus do take the theme. Same add_cascade() as a tk.Menu,
    and Alt+the underlined letter opens a menu from the keyboard."""

    def __init__(self, root):
        super().__init__(root, bg=theme.HEAD)
        self.root = root
        self.buttons = []
        self.open_menu = None

    def add_cascade(self, label, menu, underline=0):
        button = tk.Label(self, text=label, bg=theme.HEAD, fg=theme.TEXT, padx=10, pady=3,
                          font=theme.font(), underline=underline)
        button.pack(side="left")
        self.buttons.append((button, menu))
        button.bind("<Enter>", lambda e: self._hover(button, menu))
        button.bind("<Leave>", lambda e: button.configure(
            bg=theme.HEAD if self.open_menu is not menu else theme.SELECT))
        button.bind("<Button-1>", lambda e: self.post(button, menu))
        if underline is not None and 0 <= underline < len(label):
            key = label[underline].lower()
            self.root.bind("<Alt-%s>" % key, lambda e: (self.post(button, menu), "break")[1])
        menu.bind("<Unmap>", lambda e: self._closed(button, menu), add="+")

    def _hover(self, button, menu):
        button.configure(bg=theme.HEAD_ACTIVE)

    def _closed(self, button, menu):
        if self.open_menu is menu:
            self.open_menu = None
        button.configure(bg=theme.HEAD)

    def post(self, button, menu):
        self.open_menu = menu
        button.configure(bg=theme.SELECT)
        x, y = button.winfo_rootx(), button.winfo_rooty() + button.winfo_height()
        if show_menu(menu, x, y):
            self._closed(button, menu)


class Tooltip:
    """A game-style tooltip: dark panel, first line in the item's colour."""

    def __init__(self, root):
        self.root = root
        self.window = None
        self.controls = True        # whether buttons and other controls show theirs
        self.quiet = False          # "What's this?" has an answer on screen
        self.own = set()            # the widgets with a tooltip of their own

    def hide(self, _event=None):
        if self.window:
            self.window.destroy()
            self.window = None

    def show(self, event, lines, colour=None, wrap=0):
        """`wrap` is the longest a line may be, in pixels at text size 9."""
        self.hide()
        if not lines or self.quiet:
            return
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        macos.tooltip(window)
        window.attributes("-topmost", True)
        panel = tk.Frame(window, bg=theme.TIP_BG, highlightbackground=theme.BORDER,
                         highlightthickness=1)
        panel.pack()
        for position, line in enumerate(lines):
            tk.Label(panel, text=line, bg=theme.TIP_BG, anchor="w", justify="left",
                     fg=(colour or theme.TEXT) if position == 0 else "#dcdcdc",
                     font=theme.font(1 if position == 0 else -1, position == 0),
                     wraplength=round(wrap * theme.scale())
                     ).pack(fill="x", padx=9, pady=(6 if position == 0 else 1, 0))
        tk.Frame(panel, bg=theme.TIP_BG, height=theme.dense(7)).pack()
        # Keep it on screen: flip to the left or above near the edges.
        window.update_idletasks()
        w, h = window.winfo_reqwidth(), window.winfo_reqheight()
        x, y = event.x_root + 18, event.y_root + 14
        if x + w > window.winfo_screenwidth():
            x = max(0, event.x_root - w - 12)
        if y + h > window.winfo_screenheight():
            y = max(0, event.y_root - h - 12)
        window.geometry("+%d+%d" % (x, y))
        self.window = window

    def bind(self, widget, lines, colour=None):
        """Labels inside a frame swallow <Enter>, so bind the children too."""
        control = isinstance(widget, (ttk.Button, ttk.Checkbutton, ttk.Entry, ttk.Menubutton))
        self.own.add(str(widget))
        widget.bind("<Enter>", lambda e: (self.controls or not control) and self.show(e, lines, colour))
        widget.bind("<Leave>", self.hide)
        for child in widget.winfo_children():
            self.bind(child, lines, colour)


def give_way(canvas):
    """In a small window the map gets smaller, and not what stands below it: whatever was packed last is the first without room."""
    parts = canvas.master.pack_slaves()
    for part in reversed(parts[parts.index(canvas) + 1:]):
        part.pack(before=canvas, side="bottom")


def map_button(parent, text, command=None, **options):
    """A button that opens or enlarges a map: the same colour and picture everywhere."""
    return ttk.Button(parent, text=" " + text, command=command, style="Map.TButton", compound="left",
                      image=theme.map_picture(parent), **options)
