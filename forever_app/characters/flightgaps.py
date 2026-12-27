"""Flight points a character hasn't learned yet, those in zones worth questing in first."""
from functools import partial

from forever_app.maps import travel, zoneborders
from forever_app.program import errlog
from forever_altstatus.wording import plural

SOON = 3                        # levels: quests this far above them are worth travelling to
OTHERS = 6                      # further points to name


class FlightGaps:
    """The Flight points to pick up page of the details panel."""

    def __init__(self, app):
        self.app = app
        app.commands.add("flight-points", "Flight points to pick up", lambda: self.open(app.panel.detail_who()),
                         aliases=("flight paths", "taxi", "flight master"), enabled=lambda: bool(app.panel.detail_who()))

    def missing(self, who):
        """[(seconds or None, name, zone, place)], the nearest first. `place` is as the maps and links want it."""
        access = self.app.routes.access_for(who)
        known = self.app.zones_tab.known_fp(access.om, who) or set()
        points = [(nid, name, spot) for nid, name, spot, _side in access.om.flight_points(access.side) if nid not in known]
        rows = access.ranked((nid, name, "", zoneborders.zone_of(spot), spot, "Shortest Path Forever") for nid, name, spot in points)
        out = []
        for place in rows:
            zone = access.om.nodes[place["npc"]][0].partition(",")[2].strip() or place["zone"]
            seconds = None if place["estimate"] == float("inf") else place["estimate"]
            out.append((seconds, place["name"], zone, place))
        return out

    def quest_zones(self, who):
        """zone -> what is left to do there, for zones whose easiest quests they could take soon."""
        tab, level = self.app.zones_tab, self.app.by_name[who]["level"]
        try:
            zones = tab.zone_xp(who, tab.zone_above()) or {}
        except (AttributeError, LookupError, TypeError, ValueError):       # missing or unexpected quest data
            errlog.note()
            return {}
        return {name: z for name, z in zones.items() if z["quests"] and z["xp"] and z["lo"] <= level + SOON}

    def open(self, who):
        panel = self.app.panel
        if who not in self.app.by_name:
            return
        text = panel.detail_window(("flight-gaps", who), "Flight points", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        parts = [("Flight points %s hasn't learned\n" % who, "head")]
        record = self.app.taxi.get(who)
        if not record:
            panel.rich_text(text, [*parts, (
                "Not known yet. With the companion addon installed, open a flight master's map in the game with %s, then log "
                "out.\n" % who, "")])
            return
        missing, zones = self.missing(who), self.quest_zones(who)
        parts.append(("They have %d. A new one is learned by talking to its flight master.\n" % len(record[0]), "directions"))
        useful = [row for row in missing if self.quests(row, zones)]
        if useful:
            parts.append(("\nWhere they have quests\n", "sub"))
        for row in useful:
            self.line(parts, who, row, self.quests(row, zones))
        others = [row for row in missing if row not in useful and row[0] is not None]
        if others:
            parts.append(("\nThe nearest of the others\n" if useful else "\nThe nearest\n", "sub"))
        for row in others[:OTHERS]:
            self.line(parts, who, row)
        if not missing:
            parts.append(("\nThey have them all.\n", "gain"))
        panel.rich_text(text, parts)

    @staticmethod
    def quests(row, zones):
        """The zone's quests. Its flight point may say "Westfall" or "Stranglethorn" where the quest list has the full name."""
        _seconds, _name, zone, place = row
        return next((z for name, z in zones.items() if name.startswith(zone or place["zone"])), None)

    def line(self, parts, who, row, quests=None):
        seconds, name, zone, place = row
        spot = place["x"] * 100, place["y"] * 100, self.app.routes.access_for(who).visit(place)["journey"], name, place["source"]
        parts += [("\t%s, %s   " % (name, zone), ""),
                  ("Map", "link", ("call", partial(self.app.zones_tab.open_outdoor, zone=place["zone"], who=who, stop=spot))),
                  ("   %s" % (travel.minutes(max(60, seconds)) if seconds is not None else "no way there is known"), "dim")]
        if quests:
            parts.append(("  ·  %s, %s XP" % (plural(len(quests["quests"]), "quest"), format(quests["xp"], ",")), "gain"))
        parts.append(("\n", ""))
