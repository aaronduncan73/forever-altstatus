"""City streets from walks recorded by the companion addon. The walks here are made up."""
import json
import math
from pathlib import Path
import tempfile
import unittest

from tests.test_citystreets import CITY, DAY, recorder, trail, world
from tools import companionwalks, make_citystreets as make
from tools.streetfill import project

COURSE = (4800, 5400), (4800, 4800), (5000, 4700), (5200, 4800), (5200, 5400)


def xy(*corners):
    return ";".join(f"{x/10000:.5f},{y/10000:.5f}" for x, y in corners)


def leg(*corners, mid=CITY, gap=None):
    return dict(map=mid, seconds=60, xy=xy(*corners), **({"gap": gap} if gap else {}))


def lua(value):
    if isinstance(value, dict):
        return "{" + ",".join(f"[{json.dumps(k)}]={lua(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list):
        return "{" + ",".join(map(lua, value)) + "}"
    return json.dumps(value)


def spots(doc):
    return [world(x*10000, y*10000)[1:] for x, y in doc["nodes"]]


def farthest(doc, other):
    """The most yards from a point of one street map to the nearest street of the other."""
    ends = spots(other)
    lines = [(ends[a], ends[b]) for a, b, _ in other["edges"]]
    return max(min(math.dist(p, project(p, a, b)) for a, b in lines) for p in spots(doc))


class CompanionStreets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def addon(self, *walks, name="ForeverAltStatus.lua"):
        rows = [dict(at=100+i, level=20, side=1, **walk) for i, walk in enumerate(walks)]
        path = self.home/name
        path.write_text("ForeverAltStatusDB = " + lua({"walks": {"rows": rows}}))
        return path

    def build(self, *walks, names=("Streets",)):
        return make.build([self.addon(*walks)], DAY, names)

    def test_both_addons_give_the_same_streets(self):
        ours = self.build(dict(name="Streets", legs=[leg(*COURSE)]))[CITY]
        theirs = make.build([recorder(self.home/"Polestar.lua", trail(*COURSE))], DAY)[CITY]
        self.assertLess(farthest(ours, theirs), 2)
        self.assertLess(farthest(theirs, ours), 2)
        yards = [sum(edge[2] for edge in doc["edges"]) for doc in (ours, theirs)]
        self.assertAlmostEqual(*yards, delta=2)

    def test_both_can_make_one_map(self):
        across = recorder(self.home/"Polestar.lua", trail((5000, 4600), (5000, 5400)))
        path = self.addon(dict(name="Streets", legs=[leg((4800, 5000), (5200, 5000))]))
        doc = make.build([across, path], DAY, ["streets"])[CITY]
        degrees = [0]*len(doc["nodes"])
        for a, b, _ in doc["edges"]:
            degrees[a] += 1
            degrees[b] += 1
        self.assertIn(4, degrees)       # a junction where they cross

    def test_nothing_crosses_a_break(self):
        first, second = ((4700, 5000), (4900, 5000)), ((5000, 5000), (5200, 5000))
        whole = self.build(dict(name="Streets", legs=[leg(*first), leg(first[1], second[0]), leg(*second)]))[CITY]
        self.assertEqual(len(whole["nodes"]) - len(whole["edges"]), 1)
        far, near = ((5010, 5000), (5200, 5000)), ((4950, 5000), (5200, 5000))
        for legs in ([leg(*first), leg(*far)],                                  # too far apart
                     [leg(*first), leg((3000, 3000), (3100, 3000), mid=1429), leg(*near)],     # left the city
                     *([leg(*first), leg(*near, gap=why)] for why in ("jump", "carried", "flight", "paused", "loading"))):
            with self.subTest(legs=legs):
                doc = self.build(dict(name="Streets", legs=legs))[CITY]
                self.assertEqual(len(doc["nodes"]) - len(doc["edges"]), 2)

    def test_walks_are_chosen_by_name(self):
        rows = dict(name="Streets", legs=[leg((4800, 5000), (5200, 5000))]), \
            dict(name="Herbs", legs=[leg((4800, 6000), (5200, 6000))])
        doc = self.build(*rows, names=["  STREETS "])[CITY]
        self.assertTrue(all(y < .55 for _, y in doc["nodes"]))
        self.assertEqual(self.build(*rows, rows[0]), {CITY: doc})
        for names in ((), ["Canals"], ["Streets", "Canals"]):
            with self.assertRaisesRegex(companionwalks.Choice, "Herbs, Streets"):
                self.build(*rows, names=names)

    def test_only_walks_on_foot(self):
        for how in ("mounted", "swam"):
            with self.assertRaisesRegex(companionwalks.Choice, "on foot"):
                self.build({"name": "Streets", how: True, "legs": [leg(*COURSE)]})

    def test_a_name_needs_the_companions_file(self):
        with self.assertRaises(companionwalks.Choice):
            make.build([recorder(self.home/"Polestar.lua", trail(*COURSE))], DAY, ["Streets"])


if __name__ == "__main__":
    unittest.main()
