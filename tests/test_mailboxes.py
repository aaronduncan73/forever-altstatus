"""Where the mailboxes stand, and who can use them."""
from types import SimpleNamespace
import unittest

from forever_altstatus.saved import companion
from forever_app.maps import mailboxes, services, travel

ZONES = {1: "Stormwind City", 2: "Orgrimmar", 3: "Duskwood"}
STORMWIND, ORGRIMMAR = 1453, 1454


def quest_data(boxes, people):
    """boxes: (name, faction number or None, zone, x, y). people: (name, sides, zone, x, y), all of them bankers."""
    rows = {"Object-%d-S" % n: {1: b[0], 6: b[1]} for n, b in enumerate(boxes, 1)}
    npcs = {n: {1: p[0], 13: p[1], 14: "Banker", 15: 256} for n, p in enumerate(people, 1)}
    rows.update(("Npc-%d-S" % n, row) for n, row in npcs.items())
    db = SimpleNamespace(npc_meta=rows, _small=rows.get, npc=npcs.get, npc_places=lambda n, most: [people[n-1][2:]],
                         object_places=lambda n, most: [boxes[n-1][2:]])
    return SimpleNamespace(db=db, zones=ZONES)


class Opened(unittest.TestCase):
    """Those of the companion addon."""

    def test_only_what_is_a_place(self):
        good = {"map": STORMWIND, "x": .5, "y": .25, "side": 1, "at": 9}
        bad = [dict(good, **change) for change in ({"map": "1"}, {"x": 2}, {"y": None}, {"side": 4}, {"x": True})]
        for rows in ([good, *bad, 7], {1: good, 3: bad[0]}):
            self.assertEqual(companion.mailboxes({"mailboxes": rows}), [(STORMWIND, .5, .25, 1)])
        self.assertEqual(companion.mailboxes({}), [])
        self.assertEqual(companion.mailboxes({"mailboxes": 5}), [])

    def test_beside_the_quest_data(self):
        """One that it has already is no other one, and two accounts can have opened the same."""
        def found(side, *opened, plan=Boxes.PLAN):
            return [source for _zone, _spot, source in mailboxes.usable(plan, side, opened)].count("Mailbox · Companion addon")
        near, new = (STORMWIND, .501, .5, 1), (STORMWIND, .3, .3, 1)
        self.assertEqual(found(1, near, new, (STORMWIND, .301, .3, 3)), 1)
        self.assertEqual(found(2, new), 0)
        self.assertEqual(found(2, (STORMWIND, .3, .3, 3)), 1)
        self.assertEqual(found(1, near, new, (999999, .5, .5, 1), plan=None), 2)


class Boxes(unittest.TestCase):
    PLAN = quest_data(
        [("Mailbox", 12, 1, 50, 50), ("Mailbox", 29, 3, 50, 50), ("Mailbox", None, 1, 60, 70), ("Mailbox", None, 2, 50, 50),
         ("Mail Armor", 12, 1, 50, 50), ("Mailbox", 12, 1, -1, -1), ("Mailbox", 12, 1, None, None), ("Mailbox", 12, 99, 50, 50)],
        [("Olivia", "A", 1, 60, 71), ("Karus", "H", 2, 50, 51)])

    def places(self, plan, side):
        return [(zone, *(round(100 * v) for v in travel.to_zone(zone, *spot))) for zone, spot, _source in mailboxes.usable(plan, side)]

    def test_each_side_has_its_own(self):
        """A box that doesn't say whose it is belongs to the people beside it."""
        self.assertEqual(self.places(self.PLAN, 1), [(STORMWIND, 50, 50), (STORMWIND, 60, 70)])
        self.assertEqual([zone for zone, *_ in self.places(self.PLAN, 2)][1:], [ORGRIMMAR])

    def test_without_the_data(self):
        self.assertEqual(mailboxes.usable(None, 1), [])
        self.assertEqual(mailboxes.usable(SimpleNamespace(db=None), 1), [])
        self.assertEqual(self.places(quest_data([("Mailbox", None, 1, 50, 50)], []), 1), [])    # nobody there says whose it is

    def test_the_nearest_first(self):
        access = services.Access(travel.OpenMap(None), travel.to_world(STORMWIND, .6, .69), 1, {"class": "Mage", "level": 20}, plan=self.PLAN)
        found = access.mailboxes
        self.assertEqual([(p["name"], p["zone"], round(p["x"], 1)) for p in found], [("Mailbox", "Stormwind City", .6), ("Mailbox", "Stormwind City", .5)])
        self.assertLess(found[0]["estimate"], found[1]["estimate"])


if __name__ == "__main__":
    unittest.main()
