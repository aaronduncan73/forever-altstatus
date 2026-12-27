"""The pages of the details panel, and what each does when the data or the character changes.

Whoever opens a page says so there, in its call of `detail_window`:
    who      whose page it is, if it is one character's
    after    what happens after a refresh (one of the functions below)
    follow   how to show the same page for another character
"""
from collections.abc import Callable
from functools import partial
from tkinter import TclError
from typing import NamedTuple

from forever_app.program import errlog

BEFORE = "From before the last refresh."


def redraw(panel, page):
    """Open it once more, keeping its place in Back, how far it is scrolled and the link the keyboard is on."""
    if panel.editing_form():
        return
    nav, text = panel.nav, panel.drawer_text
    stack, visit, top, link = nav["stack"], nav.get("visit"), text.yview()[0], panel.links.at
    stack.pop()
    try:
        page.reopen()
    except (ArithmeticError, AttributeError, LookupError, OSError, RuntimeError, TypeError, ValueError, TclError):
        errlog.note()
    if nav["open"] and nav.get("visit") is visit:       # nothing opened: what it showed has gone
        stack.append(page)
        outdated(panel, "open it again")
    elif stack and stack[-1][0] == page.key:
        panel.links.at = link
        text.update_idletasks()
        text.yview_moveto(top)


def redraw_or_close(panel, page):
    """The same, and close it when the character it is about has gone."""
    if page.who and page.who not in panel.app.by_name and not panel.editing_form():
        panel.close_drawer()
    else:
        redraw(panel, page)


def in_place(_panel, page):
    """It redraws by itself when opened again."""
    page.reopen()


def keep(_panel, _page):
    """A form or fixed text: nothing to go out of date."""


def go_back(panel, _page):
    panel.drawer_back()


def outdated(panel, action):
    text = panel.drawer_text
    if not text.get("1.0", "1.0 lineend").startswith(BEFORE):
        text.configure(state="normal")
        text.insert("1.0", "%s Close this and %s for current figures.\n\n" % (BEFORE, action), ("dim",))
        text.configure(state="disabled")


def check_again(button):
    """Worked out from an earlier check, which a refresh throws away."""
    return partial(_checked, "press %s" % button)


def _checked(action, panel, _page):
    outdated(panel, action)


class Page(NamedTuple):
    key: tuple                      # one page is the same as another when their keys are
    title: str
    reopen: Callable
    who: str | None = None
    after: Callable = redraw_or_close
    follow: Callable | None = None
    place: tuple = ("1.0", 0)       # the line at the top and the link the keyboard was on, when the reader left it


def refresh(panel):
    """The data was read again: bring the page on show up to date."""
    if panel.nav["open"] and panel.nav["stack"]:
        page = panel.nav["stack"][-1]
        page.after(panel, page)


def follow_character(panel, who):
    """Show the page for the character just chosen, in the same place in Back."""
    stack = panel.nav["stack"]
    if not panel.nav["open"] or not stack:
        return
    page = stack[-1]
    if page.follow is None or page.who == who or panel.editing_form():
        return
    stack.pop()
    if stack and stack[-1].key == tuple(who if part == page.who else part for part in page.key):
        stack.pop()  # Repaint even if the entry below already shows them.
    page.follow(who)
