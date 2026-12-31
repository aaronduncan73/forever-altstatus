import unittest
from unittest.mock import Mock, patch

from forever_app.maps import services, travel
from forever_app.professions import profplan


def stock(*rows):
    return profplan.Holdings([dict(character=who, item=item, count=count, where=place, bound=0)
                              for who, item, count, place in rows])


class Supplies(unittest.TestCase):
    def test_running_ledger_and_vendor_exception(self):
        held = stock(("Ada", "Silverleaf", 6, "bags"), ("Ada", "Silverleaf", 9, "bank"),
                     ("Ada", "Silverleaf", 5, "mail"), ("Bram", "Silverleaf", 35, "bank"),
                     ("Ada", "Peacebloom", 45, "bags"), ("Ada", "Empty Vial", 12, "bags"),
                     ("Bram", "Empty Vial", 80, "bank"))
        result = profplan.plan(profplan.Route("alchemy", to=56), "Ada", held, 1)
        first, second = result["steps"]
        self.assertEqual(first["allocations"]["silverleaf"]["used"], {"bags": 6, "bank": 4})
        herb = second["allocations"]["silverleaf"]
        self.assertEqual(herb["before"], {"bags": 0, "bank": 5, "mail": 5})
        self.assertEqual(herb["used"], {"bank": 5, "mail": 5})
        self.assertEqual([(t["from"], t["count"]) for t in herb["send"]], [("Bram", 35)])
        self.assertEqual(second["allocations"]["empty vial"]["buy"], 43)
        self.assertEqual(result["vendor"], {"empty vial": 43})
        self.assertFalse(any(t["key"] == "empty vial" for t in result["transfers"]))

    def test_batch_and_reservations(self):
        held = stock(("Ada", "Firefin Snapper", 40, "bags"), ("Ada", "Empty Vial", 3, "bank"),
                     ("Bram", "Empty Vial", 17, "bank"))
        result = profplan.plan(profplan.Route("alchemy", to=150), "Ada", held, 130,
                               {"Ada": {"empty vial": 20}})
        step, = result["steps"]
        self.assertEqual(step["state"], "buy")
        self.assertEqual(step["totals"], {"firefin snapper": 40, "empty vial": 20})
        self.assertEqual(step["actual"]["batch"].needed["firefin snapper"], 2 * step["count"])
        self.assertEqual(result["vendor"], {"empty vial": 17})
        self.assertEqual(result["transfers"], [])

    def test_dynamic_vendor_ids_and_questie(self):
        for vendor_ids, sellers in (({785}, []), (set(), [66])):
            route = profplan.Route("alchemy", to=130)
            with patch.object(profplan.R, "A_FEW", ()):
                route.vendors({"mageroyal": 785}, vendor_ids, lambda _: sellers)
            held = stock(("Bram", "Mageroyal", 9, "bank"), ("Ada", "Stranglekelp", 9, "bags"))
            result = profplan.plan(route, "Ada", held, 121)
            self.assertEqual(result["vendor"]["mageroyal"], 9)
            self.assertEqual(result["transfers"], [])
        self.assertIn("Iron Buckle", profplan.R.NOT_VENDOR)

    def test_travel_time_and_faction(self):
        start = travel.to_world(1429, .2, .4)
        end = travel.to_world(1429, .8, .4)

        def plan(om, origin, goal, reach=None, **kw):
            if reach is not None:
                reach[0] = [(start, 0, 0), (end, 10, 0)]
            return {"seconds": 10, "legs": []}

        db = Mock()
        db.npc_faction.side_effect = {1: "A", 2: "H", 3: "AH"}.get
        db.npc.side_effect = lambda n: {1: str(n)}
        db.npc_places.side_effect = lambda n, most: [(12, {1: 38, 2: 20, 3: 80}[n], 40)]
        with patch.object(travel, "plan", side_effect=plan), patch.object(travel, "ground_speed", return_value=7):
            access = services.Access(None, start, 1, {"level": 20})
            sellers = access.vendors(db, {12: "Elwynn Forest"}, [1, 2, 3])
            self.assertEqual([p["name"] for p in sellers], ["3", "1"])
            self.assertEqual(access.visit(sellers[0])["journey"]["seconds"], 10)
