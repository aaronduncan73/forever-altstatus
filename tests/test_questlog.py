"""The quest log in three parts, and the zones left out for being far below the character."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from forever_altstatus.quests import experience
from forever_altstatus.quests.headway import Headway
from forever_app.saved import questlog
from forever_app.quests.tab_zones import ZonesTab


def log(level=30, chain=(), checked=True, state=0, elites=()):
    one = object.__new__(questlog.QuestLog)
    one.who, one.row, one.done = "Ada", {"level": level}, set()
    one.wanted = {7} if checked else None
    one.progress = Mock(uncertain=False)
    one.progress.quest.return_value = Headway(state)
    one.progress.elites.return_value = elites
    one.zones = Mock(records={8: {"level": 12}, 9: {"level": 28}})
    one.zones.chain.return_value = list(chain)
    one.zones.xp_at.return_value = 450
    return one


class Sorting(unittest.TestCase):
    LOW = {"name": "Old Bones", "level": 20, "rewards": []}

    def test_half_xp_is_where_the_formula_says(self):
        for level in (10, 23, 40):
            for quest in range(1, level + 4):
                self.assertEqual(experience.far_below(quest, level), experience.quest_xp(10000, quest, level) == 5000, (quest, level))
        self.assertFalse(experience.far_below(1, experience.MAX_LEVEL))

    def test_the_rest_of_a_level_is_a_part_of_one(self):
        """Four fifths through a level, its last fifth is a fifth of a level, not a whole one."""
        need = experience.XP_TO_LEVEL[35]
        self.assertAlmostEqual(experience.levels_worth(36, need * 4 // 5, need // 5), .2)
        self.assertAlmostEqual(experience.levels_worth(36, need * 4 // 5, need // 10), .1)
        self.assertAlmostEqual(experience.levels_worth(36, need * 4 // 5, need // 5 + experience.XP_TO_LEVEL[36] // 2), .7)
        self.assertEqual(experience.levels_worth(36, 0, need), 1)
        self.assertEqual(experience.levels_worth(60, 0, need), 0)

    def test_the_three_parts(self):
        self.assertEqual(log(state=1).verdict(1, self.LOW), questlog.HAND_IN)
        self.assertEqual(log().verdict(1, self.LOW), questlog.LEAVE)
        self.assertEqual(log(level=25).verdict(1, self.LOW), questlog.DO)

    def test_kept_for_its_reward(self):
        paid = dict(self.LOW, rewards=[5])
        self.assertEqual(log().verdict(1, paid), questlog.LEAVE)
        self.assertEqual(log().verdict(7, paid), questlog.DO)
        self.assertEqual(log(checked=False).verdict(1, paid), questlog.DO)

    def test_kept_for_what_follows(self):
        self.assertEqual(log(chain=[(1, 1), (8, 2)]).verdict(1, self.LOW), questlog.LEAVE)
        self.assertEqual(log(chain=[(1, 1), (9, 2)]).verdict(1, self.LOW), questlog.DO)
        self.assertEqual(log(chain=[(9, 1), (1, 2)]).verdict(1, self.LOW), questlog.LEAVE)

    def test_each_says_what_it_gives(self):
        facts = log(chain=[(7, 1), (8, 2)]).facts(7, self.LOW, Headway(0))
        self.assertEqual(facts, ["[20]", "450 XP", "gives an upgrade", "step 1 of 2", "not finished yet"])

    def test_elites_are_marked_as_in_the_game(self):
        for level, found in ((21, ["[20+]", "elite, bring a group"]), (30, ["[20+]", "450 XP"])):
            facts = log(level=level, elites=[("Old Bones", 20)]).facts(7, self.LOW, Headway(0))
            self.assertEqual(facts[:2], found)
        self.assertEqual(log(level=21, elites=[("Old Bones", 20)]).facts(7, self.LOW, Headway(1))[0], "[20]")


class EasyZones(unittest.TestCase):
    def tab(self, easy=False, target=None):
        return SimpleNamespace(easy_var=Mock(get=lambda: easy), zone_target=target, easy_hidden=0)

    def test_left_out_unless_wanted(self):
        xp = {name: {"quests": [1], "hi": hi} for name, hi in (("Low", 10), ("Gear", 11), ("Near", 24))}
        for tab, names, hidden in ((self.tab(), {"Gear", "Near"}, 1), (self.tab(easy=True), {"Low", "Gear", "Near"}, 0),
                                   (self.tab(target=("Ada", "Low")), {"Low", "Gear", "Near"}, 0)):
            self.assertEqual(ZonesTab.zones_shown(tab, "Ada", 25, xp, {"Gear": {}}), names)
            self.assertEqual(tab.easy_hidden, hidden)

    def test_never_an_empty_list(self):
        tab = self.tab()
        self.assertEqual(ZonesTab.zones_shown(tab, "Ada", 40, {"Low": {"quests": [1], "hi": 10}}, {}), {"Low"})
        self.assertEqual(ZonesTab.easy_words(tab), "")


if __name__ == "__main__":
    unittest.main()
