"""After a refresh: bring the open side panel up to date, and say which files were damaged."""
import errlog

OWN = ("world", "setup", "help")            # these redraw in place when opened again
AS_IS = ("preferences", "quest-notes", "auction-help")      # a form or fixed text: nothing to go out of date
# Worked out from an earlier check, which a refresh throws away.
CHECKED = {"upgrade": "Find upgrades", "place": "Find upgrades", "compare": "Find upgrades",
           "zonestory": "Story and camps"}
PERSON = {"reputation": 2, "item": None, "market": None, "outdoor": None, "levelling": None, "quest": None}
BEFORE = "From before the last refresh."


def follow(window):
    """Redraw the panel on show from the new data, where the reader left it."""
    app, stack = window.app, window.app.panel.nav["stack"]
    if not app.panel.nav["open"] or not stack:
        return
    key, _title, reopen = stack[-1]
    kind = key[0]
    if kind == "quest_trip":
        app.panel.drawer_back()
    elif kind in OWN:
        reopen()
    elif kind in CHECKED:
        outdated(window, "press %s" % CHECKED[kind])
    elif kind not in AS_IS and not app.panel.editing_form():
        place = PERSON.get(kind, 1)
        person = key[place] if place is not None and len(key) > place else None
        if person and person not in app.by_name:
            app.panel.close_drawer()
        else:
            again(window)


def again(window):
    """Open the panel on show once more, keeping its place in Back and how far it is scrolled."""
    nav, text = window.app.panel.nav, window.details.drawer_text
    entry, visit, top = nav["stack"].pop(), nav.get("visit"), text.yview()[0]
    try:
        entry[2]()
    except Exception:
        errlog.note()
    if nav["open"] and nav.get("visit") is visit:       # nothing opened: what it showed has gone
        nav["stack"].append(entry)
        outdated(window, "open it again")
    elif nav["stack"] and nav["stack"][-1][0] == entry[0]:
        text.update_idletasks()
        text.yview_moveto(top)


def outdated(window, action):
    text = window.details.drawer_text
    if not text.get("1.0", "1.0 lineend").startswith(BEFORE):
        text.configure(state="normal")
        text.insert("1.0", "%s Close this and %s for current figures.\n\n" % (BEFORE, action), ("dim",))
        text.configure(state="disabled")


def damaged_files(app, warnings):
    """One line at the top of the window until it is dismissed or the files read well again."""
    bar = app.update_bar
    if not warnings or app.panel.nav.get("damage_seen") == warnings:
        bar.clear(bar.DAMAGED)
        return

    def dismiss():
        app.panel.nav["damage_seen"] = warnings
        bar.clear(bar.DAMAGED)
    more = " (and %d more)" % (len(warnings) - 1) if len(warnings) > 1 else ""
    bar.show(bar.DAMAGED, warnings[0] + more, [("Not now", dismiss)],
             hint="Everything else is shown as usual. The game writes these files again when a character logs out.")
