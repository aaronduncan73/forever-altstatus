"""What quests take and give a character, kills included: for the tables on Zones and for a quest's own page."""
from functools import partial

from forever_altstatus.quests import effort, experience, handins
from forever_app.equipment.gearplan import HORDE_RACES


class QuestWork:
    """`zones` is the Zones tab, which knows how long quests took."""

    def __init__(self, zones):
        self.zones, self.app = zones, zones.app
        self.known = {}             # (character, quest) -> what it takes and gives by itself
        self.app.snapshot.register_cache(self.known)

    def of(self, who, quest, zone):
        """What it "asks" for, its "minutes" and "how" they are known (None where nothing is), and the XP of its "kills"."""
        if (who, quest) not in self.known:
            row, source = self.app.by_name[who], self.app.reference.zones
            asks, minutes, how = effort.of(source, quest, zone, "H" if row.get("race") in HORDE_RACES else "A", self.zones.zone_pace(),
                                           partial(handins.walk, estimate=source.travel_minutes, far=handins.FAR))
            asks = asks or effort.NOTHING
            self.known[who, quest] = {"asks": asks, "work": minutes, "minutes": minutes, "how": how, "kills": asks.xp(row["level"])}
        return self.known[who, quest]

    def together(self, who, zone):
        """(minutes, XP of the kills) for all quests of a zone. A creature counts for every quest that asks for it. A quest whose time
        nobody knows is counted at the average of the others. The minutes are None when there are only such quests."""
        quests = [dict(self.of(who, row[0], zone["zone"])) for row in zone["quests"]]
        known = [quest for quest in quests if quest["minutes"] is not None]
        effort.share(known, self.app.by_name[who]["level"])
        minutes = sum(quest["minutes"] for quest in known) * len(quests) / len(known) if known else None
        return minutes, sum(quest["kills"] for quest in known)

    def levels(self, who, xp):
        """How many levels that much XP is worth to them now."""
        row = self.app.by_name[who]
        return experience.levels_worth(row["level"], row.get("xp") or 0, xp)
