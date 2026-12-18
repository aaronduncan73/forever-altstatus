import unittest
from unittest.mock import Mock, patch

import gearplan
import hearth


class Hearth(unittest.TestCase):
    def test_total_xp_excludes_quick_handins_and_future_steps(self):
        z = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        z._all = {i: dict(req=20, level=22, zone=40) for i in range(8)}
        z._open_quests = Mock(return_value=(z._all, set(z._all)))
        z.zone_name = lambda i: "Westfall"
        z.instance_of = lambda i: None
        z.ready = lambda q, done: q is not z._all[6]
        z.xp_at = lambda i, level: [1500, 1500, 1500, 1000, 700, 700, 4000, 4000][i]
        z.quest_places = lambda i: {"do": (40, 10 if i < 4 else 75, 22)}
        row = {"class": "Mage", "race": "Human", "level": 22}
        h = hearth.richest(z, row, {7}, {0, 1, 2, 5}, {0, 1, 2})
        self.assertEqual((h["x"], h["xp"]), (75, 1400))

    def test_three_minute_margin(self):
        self.assertIn("fine", hearth.comparison(300, 120))
        self.assertIn("Move", hearth.comparison(301, 120))
        self.assertIn("unknown", hearth.comparison(None, 120))

    @patch("hearth.travel.plan")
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
        text, _, _ = hearth.recommend(dict(zone="Westfall", x=55, y=50, xp=3000), journey, None)
        self.assertIn("Heather", text)
        self.assertIn("5 min per trip", text)
        self.assertEqual(plan.call_count, 2)
        self.assertEqual(plan.call_args.kwargs["known"], {3})
