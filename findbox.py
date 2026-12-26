"""The box to type in above a list: what was typed, how much of the list is left, and a cross to clear it."""
from tkinter import ttk


class FindBox(ttk.Entry):
    """`words` is the variable the list follows. The page says how many rows are left with found()."""

    def __init__(self, parent, words, width=20):
        super().__init__(parent, textvariable=words, width=width, style="Find.TEntry")
        self.words = words
        self.count = ttk.Label(self, style="Find.TLabel", cursor="xterm")
        self.cross = ttk.Button(self, text="×", width=1, style="Find.TButton", cursor="hand2", takefocus=False,
                                command=self.clear)
        self.count.bind("<Button-1>", lambda _e: self.focus_set())
        self.bind("<Escape>", self.escape)
        words.trace_add("write", self.typed)
        self.typed()

    def typed(self, *_):
        """The count and the cross are only there while something is typed."""
        if self.words.get():
            self.cross.place(relx=1, rely=.5, x=-2, anchor="e")
            self.count.place(in_=self.cross, relx=0, rely=.5, anchor="e")
        else:
            self.count.place_forget()
            self.cross.place_forget()

    def leads_to(self, *lists):
        """Down goes from the words to the first row they left, in whichever of these is on show. Each is a ListKeys."""
        self.bind("<Down>", lambda _e: next((keys.first() for keys in lists if keys.tree.winfo_viewable()), None))

    def found(self, left, total):
        """`left` rows of the `total` there are with nothing typed. Without a list there is nothing to say."""
        self.count.configure(text="%d of %d" % (left, total) if total else "")

    def clear(self):
        self.words.set("")
        self.focus_set()

    def escape(self, _event):
        """The first Escape clears the box. With nothing typed it does what it does elsewhere."""
        if not self.words.get():
            return None
        self.clear()
        return "break"
