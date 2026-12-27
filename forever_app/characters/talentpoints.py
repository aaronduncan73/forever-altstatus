"""Talent and Legacy points still to spend: a line in the to-do list, and a page with everyone's."""
from forever_app.saved.accounts import display
from forever_altstatus import talents, todo


def of(app, who):
    """What is known of one character's talents."""
    return (app.loaded.get("talents") or {}).get(who, talents.UNKNOWN)


class TalentPoints:
    def __init__(self, app):
        self.app = app

    def tasks(self, names):
        points = {who: of(self.app, who) for who in names}
        return [todo.Task(todo.POINTS, who, "Spend " + talents.waiting(theirs), "Anywhere, once logged in", ("call", self.open),
                          -(theirs.left or 0)) for who, theirs in points.items() if theirs.waiting]

    def open(self):
        """Everyone who has points to spend, whoever's line was clicked."""
        panel = self.app.panel
        text = panel.detail_window(("points",), "Points to spend", self.open)
        if text is None:
            return
        parts = [("Points to spend\n", "head"),
                 ("Every level from %d brings a talent point. Legacy points are earned by the whole account, and each character spends "
                  "them all over again.\n" % talents.FIRST, "dim")]
        for who in self.app.who.visible():
            theirs, row = of(self.app, who), self.app.by_name[who]
            if theirs.waiting:
                so_far = talents.spread(row["class"], theirs.trees)
                parts += [("\n", ""), (display(row), "", ("char", who)), ("   level %d %s\n" % (row["level"], row["class"]), ""),
                          ("\t%s\n" % talents.waiting(theirs), "gain"), ("\tTalents so far: %s\n" % so_far if so_far else "", "dim")]
        if len(parts) == 2:
            parts.append(("\nNobody has any.\n", ""))
        panel.rich_text(text, parts)
