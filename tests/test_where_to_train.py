"""Which trainer is the nearest, what a class can learn, and when the next rank comes (invented trainers)."""
import unittest

from forever_altstatus.professions import training

ELWYNN, WESTFALL, STORMWIND, DARNASSUS, DARKSHORE, ORGRIMMAR, OUTLAND = 12, 40, 1519, 1657, 148, 1637, 3483


class Land:
    """`people`: {npcID: (whose side, title, [(zone, x, y)])}"""

    def __init__(self, **people):
        self.people = {int(key[1:]): row for key, row in people.items()}
        self.npc_meta = {f"Npc-{npc}-S": 1 for npc in self.people} | {"Npc-1-Q": 1, "Obj-2-S": 1}

    def npc(self, npc):
        side, title, _places = self.people[npc]
        return {1: f"Trainer {npc}", 13: side, 14: title, 15: 16}

    def _small(self, key):
        return self.npc(int(key[4:-2]))

    def npc_places(self, npc, most):
        return self.people[npc][2][:most]


class Nearest(unittest.TestCase):
    LAND = Land(n1=("A", "Mining Trainer", [(ELWYNN, 40, 60)]), n2=("A", "", [(ELWYNN, 50, 50)]), n3=("AH", "", [(WESTFALL, 1, 1)]),
                n4=("A", "", [(STORMWIND, 1, 1)]), n5=("A", "", [(DARKSHORE, 1, 1)]), n6=("A", "", [(DARNASSUS, 1, 1)]), n7=("H", "", [(ELWYNN, 45, 55)]),
                n8=(None, "", [(OUTLAND, 1, 1)]), n9=("A", "", [(DARKSHORE, 1, 1), (ELWYNN, 90, 90)]))

    def near(self, where, faction="A", most=9, ids=(1, 2, 3, 4, 5, 6, 7, 8, 9)):
        return [(place["id"], place["near"]) for place in training.nearest_places(self.LAND, ids, where, faction, most)]

    def test_here_then_the_capital_then_this_side_of_the_sea(self):
        """Somebody who walks two places stands at the nearest one. The other side's trainers are left out."""
        self.assertEqual(self.near((ELWYNN, 48, 52)), [(2, "here"), (1, "here"), (9, "here"), (4, "same continent"), (3, "same continent"), (6, "far"), (5, "far"), (8, "far")])
        self.assertEqual(self.near((ELWYNN, 48, 52), most=2), [(2, "here"), (1, "here")])

    def test_the_other_side(self):
        self.assertEqual(self.near((ELWYNN, 48, 52), faction="H"), [(7, "here"), (3, "same continent"), (8, "far")])

    def test_when_nobody_knows_where_they_stand(self):
        self.assertEqual(self.near((WESTFALL, None, None), ids=[1, 3, 4]), [(3, "here"), (4, "same continent"), (1, "same continent")])
        self.assertEqual(self.near(None, ids=[5, 6, 1]), [(6, "far"), (5, "far"), (1, "far")])

    def test_the_line_of_a_place(self):
        place, = training.nearest_places(self.LAND, [1], (ELWYNN, 40, 60), "A")
        self.assertEqual(place, {"id": 1, "name": "Trainer 1", "title": "Mining Trainer", "zone": ELWYNN, "x": 40, "y": 60, "near": "here"})


class Ranks(unittest.TestCase):
    def test_when_the_next_one_comes(self):
        for rank, top, level, state in ((49, 75, 60, "soon"), (39, 75, 60, None), (40, 75, 1, "soon"), (50, 75, 9, "level"), (50, 75, 10, "ready"), (75, 75, 10, "ready"),
                                        (125, 150, 20, "ready"), (125, 150, 19, "level"), (200, 225, 35, "ready"), (200, 225, 34, "level"), (300, 300, 60, None)):
            with self.subTest(rank=rank, top=top, level=level):
                self.assertEqual((training.next_rank("Blacksmithing", rank, top, level) or [None])[0], state)

    def test_what_a_profession_asks_for_itself(self):
        self.assertEqual(training.next_rank("Mining", 57, 75, 7)[0], "ready")               # gathering is taught at any level
        self.assertEqual(training.next_rank("Herbalism", 130, 150, 9)[1], "Herbalism 130/150: Expert needs level 10")
        self.assertEqual(training.next_rank("First Aid", 130, 150, 9)[0], "ready")          # the book asks for no level
        for profession in ("Cooking", "First Aid", "Fishing"):                              # their Artisan quests ask for 225
            self.assertIsNone(training.next_rank(profession, 205, 225, 40))
            self.assertEqual(training.next_rank(profession, 225, 225, 40)[0], "ready")

    def test_how(self):
        for profession, top, words in (("Mining", 150, "visit a trainer"), ("Cooking", 75, "visit a trainer"), ("Cooking", 150, "buy the book"), ("Fishing", 225, "do the quest")):
            self.assertIn(words, training.rank_after(profession, top, 60))
        self.assertEqual(training.rank_after("Blacksmithing", 75, 9), "Journeyman can be learned from 50 on (visit a trainer), at level 10. Without it, skill stops at 75.")
        self.assertNotIn("at level", training.rank_after("Blacksmithing", 75, 10))
        self.assertEqual(training.rank_after("Mining", 300, 60), "")


class Weapons(unittest.TestCase):
    def test_what_a_class_can_learn(self):
        """Nobody can use everything. A wand needs no trainer, so none is known for it."""
        swords, axes, great_axes, staves, polearms, wands = 43, 44, 172, 136, 229, 228
        self.assertEqual(training.class_weapon_skills("Priest"), {54, 173, staves, wands})
        self.assertEqual(training.class_weapon_skills("Rogue") & {swords, axes, great_axes, staves, polearms, wands}, {swords, axes})
        self.assertLessEqual({swords, axes, great_axes, staves, polearms}, training.class_weapon_skills("Warrior"))

    def test_who_teaches_it(self):
        land = Land(**{f"n{npc}": ("A" if npc in (11867, 13084, 11865, 11866) else "H", "", [(STORMWIND if npc == 11867 else ORGRIMMAR, 1, 1)]) for npc in training.WEAPON_MASTERS})
        self.assertEqual([place["id"] for place in training.weapon_trainers(land, 43, "A", None)], [11867])
        self.assertEqual({place["id"] for place in training.weapon_trainers(land, 46, "H", None)}, {2704, 11869} & {npc for npc, taught in training.WEAPON_MASTERS.items() if 46 in taught})
        self.assertEqual(training.weapon_trainers(land, 228, "A", None), [])


if __name__ == "__main__":
    unittest.main()
