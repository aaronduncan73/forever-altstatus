"""Whole-quest orders against small, fixed cost tables."""
import itertools
import unittest
from dataclasses import replace

from forever_altstatus.quests import itinerary
from forever_altstatus.quests.destination import Place
from forever_altstatus.quests.itinerary import Wishes


def spot(name, x=0.0, y=0.0, target=True, **kw):
    return Place(name, 1, x, y, "Questie", ("item", name) if target is True else target, **kw)


def costs(table):
    """Legs from {(from, to): minutes}, with the player's position as "you"."""
    def legs(a, b, state):
        minutes = table.get((a.name if a else "you", b.name))
        return [] if minutes is None else [(minutes * 60, state, None)]
    return legs


A, B, NPC = spot("A", 1), spot("B", 2), spot("Giver", 3, target=("npc", 1))
FIXTURE = {("you", "A"): 2, ("you", "B"): 4, ("A", "B"): 5, ("B", "A"): 5, ("A", "Giver"): 9, ("B", "Giver"): 1,
           ("you", "Giver"): 1, ("Giver", "A"): 2, ("Giver", "B"): 4}


def names(trip):
    return [s.name for s in trip.stops]


class QuestItinerary(unittest.TestCase):
    def plan(self, places, role="do", wishes=Wishes(), table=FIXTURE):
        self.objectives = itinerary.outstanding(role, places)
        return itinerary.plan(self.objectives, costs(table), None, None, wishes)

    def test_nearest_stop_loses_to_the_whole_trip(self):
        places = {"do": [A, B], "end": [NPC]}
        result = self.plan(places)
        self.assertEqual((names(result.trip), result.trip.seconds), (["A", "B", "Giver"], 8 * 60))
        # The hand-in is quick from A only.
        table = {**FIXTURE, ("A", "Giver"): 1, ("B", "Giver"): 9}
        result = self.plan(places, table=table)
        self.assertEqual((names(result.trip), result.trip.seconds / 60), (["B", "A", "Giver"], 10))
        self.assertEqual((result.nearest, result.saving / 60), ("A", 6))
        self.assertTrue(result.trip.complete)
        chosen = Wishes().choose(self.objectives[0], A)
        result = self.plan(places, wishes=chosen, table=table)
        self.assertEqual((names(result.trip), result.trip.seconds / 60), (["A", "B", "Giver"], 16))
        self.assertEqual(result.extra / 60, 6)
        self.assertEqual(self.plan(places, wishes=chosen.recommended(), table=table).trip.seconds / 60, 10)
        # A is confirmed done: the old choice no longer applies.
        self.assertEqual(names(self.plan({"do": [B], "end": [NPC]}, wishes=chosen, table=table).trip), ["B", "Giver"])

    def test_summary_explains_the_recommendation(self):
        from forever_app.quests.questjourney import summary
        table = {**FIXTURE, ("A", "Giver"): 1, ("B", "Giver"): 9}
        places = {"do": [A, B], "end": [NPC]}
        self.assertEqual([text for text, _ in summary(self.plan(places, table=table))], [
            "Whole quest · about 10 min travelling · 3 stops",
            "A is closer, but starting there makes the whole trip about 6 min longer."])
        chosen = Wishes().choose(self.objectives[0], A)
        self.assertEqual(summary(self.plan(places, wishes=chosen, table=table))[1][0],
                         "Your choices add about 6 min to the recommended order.")
        cut_off = {("you", "A"): 2, ("A", "Giver"): 9}
        self.assertIn("at least about 2 min", summary(self.plan({"do": [A, B], "end": [NPC]}, table=cut_off))[0][0])
        self.assertEqual(summary(self.plan({"end": [NPC]}, "end")), [])

    def test_pick_up_comes_first_and_hand_in_last(self):
        result = self.plan({"start": [NPC], "do": [A, B], "end": [NPC]}, "start",
                           Wishes(order=(("end",), ("do", "item", "B"))))
        self.assertEqual(names(result.trip), ["Giver", "B", "A", "Giver"])
        self.assertEqual([s.fixed for s in result.trip.stops], [False, True, False, True])
        self.assertEqual(names(self.plan({"do": [A], "end": [NPC]}, "end").trip), ["Giver"])

    def test_every_order_with_alternatives_and_a_shared_visit(self):
        fish = [spot(n, i + 1, i) for i, n in enumerate("ABCD")]
        every = [*fish, NPC]
        table = {(a, b.name): 1 + (7 * i + 3 * j * j) % 11
                 for i, a in enumerate(["you", *"ABCD"]) for j, b in enumerate(every)}
        best = min(sum(table[leg] for leg in zip(("you", *order), (*order, "Giver")))
                   for order in itertools.permutations("ABCD"))
        result = self.plan({"do": fish, "end": [NPC]}, table=table)
        self.assertEqual(result.trip.seconds / 60, best)
        self.assertFalse(result.trip.approximate)
        # A second place for one fish is a choice, not a fifth objective.
        other = replace(fish[0], x=50)
        self.plan({"do": [*fish, other], "end": [NPC]}, table=table)
        self.assertEqual([len(o.places) for o in self.objectives], [2, 1, 1, 1, 1])
        # Two objectives at one place are one visit.
        together = self.plan({"do": [A, replace(B, x=A.x)], "end": [NPC]})
        self.assertEqual(names(together.trip), ["A, B", "Giver"])

    def test_a_used_ability_is_not_free_twice(self):
        def legs(a, b, ready):
            yield 600, ready, "walk"
            if ready:
                yield 60 if b is NPC else 500, False, "cast"
        result = itinerary.plan(itinerary.outstanding("do", {"do": [A], "end": [NPC]}), legs, None, True)
        self.assertEqual([s.route for s in result.trip.stops], ["walk", "cast"])
        self.assertEqual(result.trip.seconds, 660)

    def test_partial_trips_are_marked(self):
        lost = Place("Lost", None, None, None, "Questie", ("item", "Lost"))
        trip = self.plan({"do": [A, lost], "end": [NPC]}).trip
        self.assertEqual(([o.name for o in trip.unresolved], trip.complete), (["Lost"], False))
        self.assertEqual(self.plan({"do": [A]}).trip.unresolved[0].role, "end")
        cut_off = self.plan({"do": [A, B], "end": [NPC]}, table={("you", "A"): 2, ("A", "Giver"): 9}).trip
        self.assertEqual((cut_off.missing, cut_off.complete), (2, False))
        without = Wishes().leave_out(("do", "item", "A"))
        trip = self.plan({"do": [A, B], "end": [NPC]}, wishes=without).trip
        self.assertEqual((names(trip), [o.name for o in trip.excluded], trip.complete), (["B", "Giver"], ["A"], False))
        self.assertEqual(names(self.plan({"do": [A, B], "end": [NPC]}, wishes=without.put_back(
            ("do", "item", "A"))).trip), ["A", "B", "Giver"])

    def test_moving_a_stop_fixes_the_order_up_to_it(self):
        shown = ("a", "b", "c", "d")
        self.assertEqual(Wishes().move(shown, "c", -1).order, ("a", "c", "b"))
        self.assertEqual(Wishes().move(shown, "a", 1).order, ("b", "a"))
        self.assertEqual(Wishes().move(shown, "a", -1), Wishes())

    def test_unmatched_notes_are_only_visited_when_chosen(self):
        note = spot("Cove", 9, target=(), unmatched=True)
        table = {**FIXTURE, ("you", "Cove"): 1, ("Cove", "A"): 1}
        places = {"do": [A, note], "end": [NPC]}
        self.assertEqual(names(self.plan(places, table=table).trip), ["A", "Giver"])
        chosen = Wishes().choose(self.objectives[1], note)
        self.assertEqual(names(self.plan(places, wishes=chosen, table=table).trip), ["Cove", "A", "Giver"])

    def test_a_very_large_quest_is_bounded_and_says_so(self):
        many = [spot(f"T{i}", i, j) for i in range(8) for j in range(6)]

        def legs(a, b, state):
            return [(abs(b.x - (a.x if a else 0)) + abs(b.y - (a.y if a else 0)) + 1, state, None)]
        result = itinerary.plan(itinerary.outstanding("do", {"do": many, "end": [NPC]}), legs, None)
        self.assertTrue(result.trip.approximate)
        self.assertEqual(len(result.trip.stops), 9)
