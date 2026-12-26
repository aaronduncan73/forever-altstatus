"""Search follows what is typed, finds places and people, and forgives a slip."""
import unittest

import search
from tests import realistic
from tests.window_fixture import until


class Folk:
    npc_meta = {"Npc-1-S": 1, "Npc-1-7": 1, "Npc-2-S": 1, "Npc-3-S": 1, "Object-4-S": 1}
    rows = {1: {1: "Innkeeper Pim", 14: "Innkeeper", 13: "A"}, 2: {1: "Marsh Heron"}, 3: {1: "Nobody Knows"}}

    def npc(self, npc):
        return self.rows[npc]

    def npc_places(self, npc, most):
        return {1: [(10, 40.0, 60.5)], 2: [(10, None, None)]}.get(npc, [])


class Matching(unittest.TestCase):
    def test_people_with_a_place(self):
        folk = search.people(Folk(), {10: "Duskwood"})
        self.assertEqual(folk, {1: search.Person("Innkeeper Pim", "Innkeeper", "Alliance", "Duskwood", (40.0, 60.5)),
                                2: search.Person("Marsh Heron", "", "", "Duskwood", None)})
        self.assertEqual(search.rank_people("innkeeper", folk, 5), [(1,)])
        self.assertEqual(search.rank_people("heron", folk, 5), [(2,)])

    def test_the_nearest_words(self):
        words = search.vocabulary(["Copper Ore", "Heavy Copper Axe", "Silk Cloth"])
        self.assertEqual(words, {"copper", "ore", "heavy", "axe", "silk", "cloth"})
        self.assertEqual(search.respell("cooper ore", words), ["copper ore"])
        self.assertEqual(search.respell("Slik", words), ["silk"])
        self.assertEqual(search.respell("copper silk", words), [])     # both words are known
        self.assertEqual(search.respell("xylophone", words), [])


class InTheWindow(unittest.TestCase):
    def setUp(self):
        self.enter = realistic.window(self)
        self.ui = self.enter.__enter__()
        self.addCleanup(self.enter.__exit__, None, None, None)
        self.app, self.search = self.ui.app, self.ui.search

    def page(self):
        return self.app.panel.drawer_text.get("1.0", "end") if self.app.panel.nav["open"] else ""

    def look(self, words):
        self.search.open_search(words)
        until(self.ui, lambda: "Reading the quest data" not in self.page())
        return self.page()

    def test_it_follows_the_keys(self):
        self.app.panel.open_item(2589)
        for typed in ("l", "lin", "linen clo"):
            self.search.search_var.set(typed)
            self.search.typed()
            until(self.ui, lambda typed=typed: len(typed) < 2 or self.search.shown == typed)
        until(self.ui, lambda: "Linen Cloth  #2589" in self.page())
        # The searches on the way there are not pages to come back to.
        self.assertEqual([page.key[0] for page in self.app.panel.nav["stack"]], ["item", "search"])

    def test_zones_factions_and_people(self):
        self.app.factions[930] = "Friends of the Pantry"
        self.assertIn("Zones\nDuskwood  map", self.look("duskwood"))
        self.assertIn("Factions\nFriends of the Pantry", self.look("friends of"))
        npc, person = next((n, p) for n, p in self.search.people().items() if p.spot)
        self.assertIn(person.zone, self.look(person.name).partition("People and monsters")[2])
        self.assertTrue(npc)

    def test_a_slip_is_forgiven(self):
        page = self.look("lienn cloth")
        self.assertIn("Did you mean linen cloth?", page)
        self.assertIn("Linen Cloth  #2589", page)
        self.assertIn("Nothing found for 'qqqqqqqq'", self.look("qqqqqqqq"))


if __name__ == "__main__":
    unittest.main()
