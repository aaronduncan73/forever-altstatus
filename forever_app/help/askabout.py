"""What's this? The next click says what a button, column or symbol is, instead of using it."""
from operator import attrgetter
import re
import tkinter as tk

from forever_app.help import buttontips, helptopics, whatsthis
from forever_app.window import widgets

WIDE = 380
ASK = "Click anything to see what it is. Enter is for the control you were on, and Escape stops."


def plain(text):
    """A heading or label without its arrow, picture gap or dots."""
    return " ".join(re.sub(r"[▲▼▸▾…]", " ", str(text)).split())


class AskAbout:
    """While it waits, a grab sends every click here, so nothing in the window reacts."""

    def __init__(self, app, window):
        self.app, self.window, self.root = app, window, app.root
        self.catcher = None
        self.asked_from = None
        self.card = widgets.Tooltip(app.root)
        for event in ("<ButtonPress>", "<Key>", "<Configure>"):
            app.root.bind_all(event, self.put_away, add="+")

    # ---- Waiting for the click ---------------------------------------------------
    def start(self):
        if self.catcher:
            self.stop()
            return
        self.put_away()
        self.app.tooltip.hide()
        self.asked_from = self.root.focus_get()
        self.catcher = tk.Frame(self.root, cursor="question_arrow")
        self.catcher.place(x=0, y=0, width=1, height=1)
        self.root.update_idletasks()
        for event, action in (("<ButtonRelease-1>", self.clicked), ("<ButtonRelease-2>", self.stop),
                              ("<ButtonRelease-3>", self.stop), ("<Escape>", self.stop),
                              ("<Return>", self.chosen), ("<Shift-F1>", self.stop)):
            self.catcher.bind(event, action)
        self.cursor = self.root.cget("cursor")
        self.root.configure(cursor="question_arrow")
        self.catcher.focus_set()
        self.said = self.window.status.cget("text")
        self.app.say(ASK)
        self.app.callbacks.after(20, self.hold, name="ask-about")

    def hold(self):
        """A grab needs the catcher on screen, which takes a moment."""
        if self.catcher and self.catcher.winfo_viewable():
            self.catcher.grab_set()
        elif self.catcher:
            self.app.callbacks.after(20, self.hold, name="ask-about")

    def stop(self, _event=None):
        if self.catcher:
            self.app.callbacks.cancel("ask-about")
            self.catcher.grab_release()
            self.catcher.destroy()
            self.catcher = None
            self.root.configure(cursor=self.cursor)
            if self.asked_from and self.asked_from.winfo_exists():
                self.asked_from.focus_set()
            self.app.say(self.said)
        return "break"

    def clicked(self, event):
        self.stop()
        target = self.root.winfo_containing(event.x_root, event.y_root)
        if target:
            self.show(event, target, event.x_root, event.y_root)
        return "break"

    def chosen(self, event):
        target = self.asked_from
        self.stop()
        if target and target.winfo_exists():
            event.x_root, event.y_root = target.winfo_rootx() + 12, target.winfo_rooty() + target.winfo_height() - 8
            self.show(event, target, event.x_root, event.y_root)
        return "break"

    # ---- The answer --------------------------------------------------------------
    def show(self, event, target, x, y):
        self.app.tooltip.quiet = True
        self.app.tooltip.hide()
        self.card.show(event, self.about(target, x, y), wrap=WIDE)

    def put_away(self, event=None):
        """Any click or key closes the card. Moving about under it does not."""
        if self.card.window and not (event and event.type == tk.EventType.Configure and event.widget is not self.root):
            self.card.hide()
            self.app.tooltip.quiet = False

    def about(self, target, x, y):
        """[a name, what it is] for whatever is at that point of the screen."""
        known = self.known()
        widget = target
        while widget is not None and not isinstance(widget, (tk.Tk, tk.Toplevel)):
            found = (self.table(widget, x, y) or self.tab(widget, x, y) or self.control(widget)
                     or known.get(str(widget)) or whatsthis.PARTS.get(self.part(widget)))
            if found:
                return list(found)
            widget = widget.master
        tab, page = self.window.help.where()
        return [tab if not page else "%s  ›  %s" % (tab, page), helptopics.find(tab, page).about]

    @staticmethod
    def part(widget):
        """The class it goes by. A canvas with no name of its own is an outdoor map in the details panel."""
        return "LargeMap" if widget.winfo_class() == "Canvas" and type(widget) is tk.Canvas else type(widget).__name__

    def known(self):
        """{widget: (name, words)} for what is named by its path. Some of it is only made when first shown."""
        found = {}
        for path, words in whatsthis.THINGS.items():
            try:
                found[str(attrgetter(path)(self.window))] = words
            except AttributeError:
                continue
        return found

    @staticmethod
    def table(widget, x, y):
        if widget.winfo_class() != "Treeview":
            return None
        at_x, at_y = x - widget.winfo_rootx(), y - widget.winfo_rooty()
        column = widget.identify_column(at_x)
        if not column:
            return None
        heads = [plain(widget.heading(c, "text")) for c in ("#0", *widget["columns"])]
        first = heads[0] or heads[1]
        name = plain(widget.heading(column, "text"))
        words = whatsthis.IN_TABLE.get((first, name)) or whatsthis.COLUMNS.get(name)
        if not words and first == "Character":
            words = whatsthis.A_WEAPON if "Lvl" in heads else whatsthis.A_RANK
        row = widget.identify_row(at_y) if widget.identify_region(at_x, at_y) in ("cell", "tree") else ""
        cell = (widget.item(row, "text") if column == "#0" else str(widget.set(row, column))) if row else ""
        return [name, words or "", *(said for symbol, said in whatsthis.SYMBOLS.items() if symbol in cell)]

    def tab(self, widget, x, y):
        if widget.winfo_class() != "TNotebook":
            return None
        at = "@%d,%d" % (x - widget.winfo_rootx(), y - widget.winfo_rooty())
        try:
            name = widget.tab(at, "text")
        except tk.TclError:             # below the tabs, or beside them
            return None
        if widget is self.window.notebook:
            return name, helptopics.VISITS[name]
        return name, helptopics.find(self.window.help.where()[0], name).about

    @staticmethod
    def control(widget):
        kind = widget.winfo_class()
        if kind in buttontips.CLASSES:
            said = buttontips.lines(widget)
            if said:
                return said
        if kind in ("TCheckbutton", "TRadiobutton", "Radiobutton", "Checkbutton", "TMenubutton", "Menubutton", "Label"):
            name = plain(widget.cget("text"))
            if name in whatsthis.CHOICES:
                return name, whatsthis.CHOICES[name]
        return None
