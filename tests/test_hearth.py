import unittest
from unittest.mock import Mock, patch

from forever_app.equipment import gearplan
from forever_app.quests import hearth


class Hearth(unittest.TestCase):
    def test_total_xp_excludes_quick_handins_and_future_steps(self):
        z = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        z.records = {i: dict(req=20, level=22, zone=40) for i in range(8)}
        z.open_quests = Mock(return_value=(z.records, set(z.records)))
        z.zone_name = lambda i: "Westfall"
        z.instance_of = lambda i: None
        z.records[6]["pre_all"] = [99]
        z.xp_at = lambda i, level: [1500, 1500, 1500, 1000, 700, 700, 4000, 4000][i]
        z.quest_places = lambda i: {"do": (40, 10 if i < 4 else 75, 22)}
        row = {"class": "Mage", "race": "Human", "level": 22}
        h = hearth.richest(z, row, {7}, {0, 1, 2, 5}, {0, 1, 2})
        self.assertEqual((h["x"], h["xp"]), (75, 1400))

    def test_another_races_start_comes_last_as_in_the_list_of_zones(self):
        z = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        z.records = {i: dict(req=1, level=5, zone=i) for i in (12, 141)}
        z.open_quests = Mock(return_value=(z.records, set(z.records)))
        z.zone_name = {12: "Elwynn Forest", 141: "Teldrassil"}.get
        z.instance_of = lambda i: None
        z.xp_at = lambda i, level: {12: 2545, 141: 2895}[i]
        z.quest_places = lambda i: {"do": (i, 50, 50)}

        def best(race, home=None):
            return hearth.richest(z, {"class": "Mage", "race": race, "level": 5}, set(), set(), set(), home)["zone"]
        self.assertEqual(best("Human"), "Elwynn Forest")
        self.assertEqual(best("Night Elf"), "Teldrassil")
        self.assertEqual(best("Human", home="Teldrassil"), "Teldrassil")        # they are there already

    def test_the_hearthstone_they_have_now_doesnt_bring_an_inn_nearer(self):
        om = Mock(travel={"teleports": [(8690, 6948, None, 10, (), False)]})
        om.find.return_value = 1, 2, 3
        row = {"class": "Warrior", "level": 5, "bind": "Valley of Trials", "bags": {6948: 1}}
        self.assertTrue(list(hearth.travel.teleports(om, row, 2, 5)))
        journey = Mock(om=om, side=2, character=row)
        keeper = Mock(kinds=("Innkeeper",), zone=1451, spot=(1, 2, 3))
        with patch("forever_app.quests.hearth.whoserves.everyone", return_value=[keeper]), \
                patch("forever_app.quests.hearth.travel.plan", return_value={"seconds": 1}) as plan:
            hearth.inns((1, 2, 3), journey, None)
        self.assertFalse(list(hearth.travel.teleports(om, plan.call_args.kwargs["character"], 2, 5)))

    @patch("forever_app.quests.hearth.travel.plan")
    def test_friendly_inn_to_hub_not_reverse(self, plan):
        a = hearth.travel.to_world(1429, .42, .65)
        b = hearth.travel.to_world(1436, .52, .53)
        journey = Mock(side=1, known={3}, character={"class": "Mage", "level": 22, "bind": "Goldshire"})
        om = journey.om
        om.find.return_value = a
        om.place_name.return_value = ""
        om.subzones = []
        om.travel = {"services": [(i, name, "Innkeeper", side, p, 128, [])
                                  for i, name, side, p in [(1, "Farley", 1, a), (2, "Heather", 3, b),
                                                          (3, "Hostile", 2, b)]]}
        plan.side_effect = lambda om, start, *args, **kwargs: {"seconds": 400 if start == a else 100}
        advice = hearth.recommend(dict(zone="Westfall", x=55, y=50, xp=3000), journey, None)
        self.assertIn("Heather", advice.text)
        self.assertIn("5 min nearer", advice.text)
        self.assertEqual(plan.call_count, 2)
        self.assertEqual(plan.call_args.kwargs["known"], {3})
