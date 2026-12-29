"""Render player notes in a Text widget, and the buttons that format them."""
import textwrap
from tkinter import ttk
import webbrowser

from forever_app.dungeons import notemarkup
from forever_app.window import theme
from forever_ui import textlinks


class NoteWriter:
    """Render only explicitly identified strategy text, never arbitrary UI labels."""

    def __init__(self, text, size=1):
        self.text = text
        self.size = size
        self.links = textlinks.of(text)
        self.fonts = set()
        text.tag_configure("note_heading", foreground=theme.GOLD)
        text.tag_configure("note_small", foreground=theme.DIM)
        text.tag_configure("note_underline", underline=True)
        text.tag_configure("note_bullet", lmargin2="14p")
        text.tag_configure("note_web", foreground=theme.LINK, underline=True)

    def link(self, url):
        """-> the tag for words that open this address. The mouse shows it in full."""
        return self.links.add(lambda: webbrowser.open(url), lambda: (textwrap.wrap(url, 68), theme.LINK))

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
                    target = self.link(url)
                tags.extend(("note_web", target))
            previous = url
            self.text.insert("end", chunk, tuple(tags))


def note_writer(text, size=1):
    """The one that writes notes in this text. Whoever empties the text also clears its links."""
    if not hasattr(text, "notes"):
        text.notes = NoteWriter(text, size)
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
    hint.bind("<Configure>", lambda e: hint.configure(wraplength=max(60, e.width - theme.dense(6))))
    return hint
