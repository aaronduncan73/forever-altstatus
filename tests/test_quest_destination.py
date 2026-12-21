"""No live account files or addon installation required."""
import unittest
from dataclasses import replace

from forever_altstatus.quests.destination import Place, Step, resolve

NAT = Place("Nat Pagle", 1445, 58.61, 60.06, "Questie", ("npc", 12919))
FISH = tuple(Place(name, mid, x, y, "Personal", ("item", i))
             for i, (name, mid, x, y) in enumerate((
                 ("Misty Reed Mahi Mahi", 1435, 90.3, 73.1), ("Sar'theris Striker", 1443, 40, 22),
                 ("Feralas Ahi", 1444, 63, 53), ("Savage Coast Blue Sailfin", 1434, 34.9, 32.6))))
PAGLE = Step(6607, "Nat Pagle, Angler Extreme", "open")
LEAD = Step(6609, "I Got Nothin' Left!", "log", 6607)
PLACES = {(6607, "start"): [NAT], (6607, "end"): [NAT], (6607, "do"): FISH, (6609, "end"): [NAT]}


class QuestDestination(unittest.TestCase):
    def test_optional_lead_does_not_block_pickup(self):
        for lead, phrase in (([], ""), ([LEAD], "in the log"), ([replace(LEAD, ready=True)], "Hand in")):
            dest = resolve(6607, [*lead, PAGLE], PLACES, FISH[0].key)
            self.assertEqual((dest.kind, dest.place), ("giver", NAT))
            self.assertTrue(phrase in dest.note + dest.action if lead else not dest.note)
        elsewhere = dict(PLACES)
        for other in (replace(NAT, x=10), replace(NAT, target=("npc", 5))):
            elsewhere[6609, "end"] = [other]
            self.assertNotIn("Hand in", resolve(6607, [replace(LEAD, ready=True), PAGLE], elsewhere).action)

    def test_progress_and_eligibility(self):
        blocked = replace(PAGLE, state="locked")
        prior = Step(7, "Ada", "open")
        self.assertEqual(resolve(6607, [prior, blocked], {}).kind, "prerequisite")
        self.assertEqual(resolve(6607, [blocked], {}).kind, "blocked")
        accepted = replace(PAGLE, state="log")
        self.assertEqual(resolve(6607, [accepted], PLACES).kind, "objective")
        hand_in = resolve(6607, [replace(accepted, ready=True)], PLACES, FISH[0].key)
        self.assertEqual((hand_in.kind, hand_in.place), ("hand-in", NAT))
        done = replace(PAGLE, state="done")
        follow = Step(8, "Bram", "open")
        self.assertEqual(resolve(6607, [done, follow], {}).kind, "follow-up")
        self.assertIsNone(resolve(6607, [done, replace(follow, state="level")], {}).place)
        self.assertEqual(resolve(6607, [PAGLE, follow], PLACES).kind, "giver")

    def test_times_override_restore_and_sources(self):
        accepted = replace(PAGLE, state="log")
        other = replace(FISH[0], x=80)
        unknown = replace(other, x=60, name="Cove", target=(), unmatched=True)
        places = {(6607, "do"): [*FISH, replace(FISH[0], source="Questie"), other, unknown]}
        times = {FISH[1].point: 17, FISH[2].point: 5, unknown.point: 1}

        def choose(key=None):
            return resolve(6607, [accepted], places, key, times)

        self.assertEqual(choose().place, FISH[2])
        self.assertEqual(choose(other.key).place, other)
        self.assertEqual(choose(unknown.key).place, unknown)
        self.assertEqual(choose().place, FISH[2])
        self.assertEqual(len(choose().alternatives), 6)
        self.assertEqual(choose().alternatives[0].source, "Personal + Questie")
        self.assertIsNone(resolve(6607, [accepted], {}).place)
