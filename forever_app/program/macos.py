"""What the window does differently on a Mac. Every function does nothing elsewhere."""
import sys

ON = sys.platform == "darwin"
# Windows draws a point as 4/3 of a pixel and the layout was made for that.
# A Mac draws it as one, which leaves the text too small.
POINT = 4 / 3 if ON else 1
_open = []                                  # how the window that is open closes


def points(size):
    """The font size to ask Tk for."""
    return round(size * POINT)


def prepare(root):
    """Before the theme: make "14p" the same distance as on Windows."""
    if ON:
        root.tk.call("tk", "scaling", POINT)


def dark(window):
    """A dark title bar. Tk can only set it once the window has been made."""
    if ON:
        window.update_idletasks()
    _style(window, "appearance", window, "darkaqua")


def tooltip(window):
    """A small window that never takes the keyboard from the one below it."""
    _style(window, "style", window, "help", "noActivates")


def _style(window, *args):
    if not ON:
        return
    from tkinter import TclError
    try:
        window.tk.call("::tk::unsupported::MacWindowStyle", *args)
    except TclError:                          # this Tk is too old or too new for it
        pass


def keys(sequences):
    """The same shortcuts with Command, beside the ones with Control."""
    if not ON:
        return tuple(sequences)
    return (*sequences, *(s.replace("<Control-", "<Command-") for s in sequences if "<Control-" in s))


def shortcut(text):
    """A menu's shortcut as a Mac names it."""
    return text.replace("Ctrl+", "Cmd+") if ON else text


def _handles(widget, sequence):
    if widget.bind(sequence):
        return True
    if widget.winfo_class() != "Canvas":
        return False
    return any(widget.tag_bind(tag, sequence) for tag in widget.gettags("current"))


def _right_click(event):
    """Tk on a Mac calls the right button 2; most of the window listens for 3."""
    widget = event.widget
    if not isinstance(widget, str) and not _handles(widget, "<Button-2>"):
        widget.event_generate("<Button-3>", x=event.x, y=event.y, rootx=event.x_root, rooty=event.y_root)


def _control_click(event):
    if not isinstance(event.widget, str):
        event.widget.event_generate("<Button-2>", x=event.x, y=event.y, rootx=event.x_root, rooty=event.y_root)


def _quit():
    for close in _open:
        close()


def closed():
    """The window has gone, and nothing here holds on to what it had read."""
    _open.clear()


def connect(root, close):
    """Quit from the Mac's own menu saves first; right-click and Control-click both open menus."""
    if not ON:
        return
    _open[:] = [close]
    root.createcommand("::tk::mac::Quit", _quit)    # a Mac asks the first window, also when another account is open
    root.bind_all("<Button-2>", _right_click, add="+")
    root.bind_all("<Control-Button-1>", _control_click, add="+")
