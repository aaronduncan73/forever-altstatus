"""The pages of the details panel you looked at last, listed when Search is empty. Items and quests are kept for next time."""
SETTING = "recent_pages"
MOST = 12
KEPT = "item", "quest"                      # pages that a saved id is enough to open
PASSING = "search", "alerts"                # not worth coming back to


class RecentPages:
    def __init__(self, panel):
        self.panel = panel
        self.pages = {}                     # key -> (title, link)
        for kind, number, title in self.saved():
            self.pages[kind, number] = title, (kind, number)

    def saved(self):
        """The saved ones that can be read, the oldest first."""
        rows = self.panel.app.settings.get(SETTING)
        return [r for r in (rows if isinstance(rows, list) else ()) if isinstance(r, list) and len(r) == 3
                and r[0] in KEPT and type(r[1]) is int and isinstance(r[2], str)][-MOST:]

    def note(self, page):
        """This page is the newest now."""
        key = page.key
        if key[0] in PASSING:
            return
        self.pages.pop(key, None)
        self.pages[key] = page.title, key if key[0] in KEPT else ("call", page.reopen)
        while len(self.pages) > MOST:
            self.pages.pop(next(iter(self.pages)))
        # Written with the other settings when the window closes.
        self.panel.app.settings[SETTING] = [[*k, title] for k, (title, _link) in self.pages.items() if k[0] in KEPT and len(k) == 2]

    def parts(self):
        """For the details panel, the newest first."""
        if not self.pages:
            return []
        out = [("\nLooked at last\n", "sub")]
        for title, link in reversed(self.pages.values()):
            out += [("\t", ""), (title, "", link), ("\n", "")]
        return out
