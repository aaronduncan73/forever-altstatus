"""What things sell for at the auction house on a character's own side, and how old those prices are."""
import datetime as dt

from forever_app.equipment import gearplan
from forever_app.saved import altdata
from forever_altstatus.market import prices

AGED = 7                        # days: from then on Market tells the age in amber
DOUBT = " ?"                    # after a price that may be far out: the item's page in Market says why


def today():
    return dt.date.today()


class Auctions:
    """Answers for one window, from the scans it has loaded. `who` is the picked character unless one is given."""

    def __init__(self, app):
        self.app = app
        self.found = None, None             # a table, and the day of its last full scan

    def side(self, who=None):
        row = self.app.by_name.get(who or self.app.who.picked()) or {}
        return "H" if row.get("race") in gearplan.HORDE_RACES else "A"

    def table(self, who=None):
        """{item: what the scans saw of it}, for the side `who` is on."""
        return prices.own(self.app.loaded.get("markets") or {}, self.side(who))

    def endings(self, who=None):
        """{(item, ending): the same}, for the gear that somebody has"""
        return prices.own_endings(self.app.loaded, self.side(who))

    def record(self, kind, who=None):
        """What the scans saw of an item, or of gear with this ending."""
        return prices.of(kind, self.table(who), self.endings(who))

    def usual(self, kind, who=None):
        """What one usually costs, or None."""
        record = self.record(kind, who)
        return prices.usual_price(record) if record else None

    def doubt(self, kind, who=None):
        """The mark for a price that may be far out, or ""."""
        return DOUBT * bool(prices.doubt(self.record(kind, who) or {}))

    # ---- How old they are ---------------------------------------------------------------
    def scanned(self, who=None):
        """The day of the last full scan, or None."""
        table = self.table(who)
        if self.found[0] is not table:
            self.found = table, prices.last_scan(table)
        return self.found[1]

    def age(self, who=None):
        """"last full scan 8 days ago", or "" without any price."""
        table, day = self.table(who), self.scanned(who)
        if day:
            return "last full scan " + altdata.day_words(day, today())
        newest = next((record["today"] for record in table.values()), None)
        return "no full scan yet, newest price " + altdata.day_words(newest, today()) if newest else ""

    def aged(self, who=None):
        day = self.scanned(who)
        return bool(day) and (today() - day).days >= AGED
