"""Who trains, sells and keeps an inn: one list behind every page, with Forever's own people in it."""
from itertools import product
from types import SimpleNamespace
import unittest

from forever_app.maps import outdoor, services
from forever_app.saved import charread
from tests import realistic
from forever_app.maps import travel, whoserves, zoneborders
from forever_app.quests import voidquest

NORTHSHIRE, COLDRIDGE, SHADOWGLEN = (1429, .48, .42), (1426, .29, .69), (1438, .59, .43)
VALLEY, DEATHKNELL, NARACHE = (1411, .43, .68), (1420, .31, .66), (1412, .45, .77)
STARTS = {"Human": (1, NORTHSHIRE), "Dwarf": (1, COLDRIDGE), "Gnome": (1, COLDRIDGE), "Night Elf": (1, SHADOWGLEN),
          "Orc": (2, VALLEY), "Troll": (2, VALLEY), "Undead": (2, DEATHKNELL), "Tauren": (2, NARACHE),
          "Skyborne": (1, whoserves.SKYBORNE_CAMP), "Skyborne (Horde)": (2, whoserves.SKYBORNE_CAMP)}
CAMPS = {start for _side, start in STARTS.values()}
CLASSES = [cls for cls in charread.CLASSES.values() if voidquest.trainers(cls, 1) or voidquest.trainers(cls, 2)]


def quest_data(*people):
    """(name, title, factions, flags, zone, x, y) as an installed Questie has them."""
    zones = {n: zone for n, zone in enumerate(sorted({p[4] for p in people}), 1)}
    ids = {zone: n for n, zone in zones.items()}
    rows = {n: {1: p[0], 14: p[1], 13: p[2], 15: p[3]} for n, p in enumerate(people, 1)}
    db = SimpleNamespace(
        npc_meta={"Npc-%d-S" % n: "" for n in rows}, npc=rows.get, npc_faction=lambda n: rows.get(n, {}).get(13),
        _small=lambda key: rows[int(key[4:-2])],
        npc_places=lambda n, most: [(ids[people[n-1][4]], *people[n-1][5:])] if n in rows else [])
    return SimpleNamespace(db=db, zones=zones)


ISLE = quest_data(
    ("Innkeeper Fen", "Innkeeper", "AH", 128 | 4, "Zephras Isle", 45, 44),
    ("Ulla Balm", "Medic", "AH", 16, "Zephras Isle", 45, 43),
    ("Oda Quill", "Banker", "AH", 256, "Zephras Isle", 44, 44),
    ("Tam Weft", "Tailor", "AH", 16, "Zephras Isle", 45, 45),
    ("Vex", "Banker", "H", 256, "Zephras Isle", 43, 43),
    ("A Second Allison", "Innkeeper", "A", 128, "Stormwind City", 50, 50))


def near(a, b):
    return a[0] == b[0] and travel.yards(a, b) < 400


def in_a_camp(place):
    return any(near(place["spot"], travel.to_world(*camp)) for camp in CAMPS)


class Trainers(unittest.TestCase):
    om = travel.OpenMap(None)

    def access(self, cls, side, level, start, plan=None):
        return services.Access(self.om, travel.to_world(*start), side, {"class": cls, "level": level}, plan=plan)

    def test_every_race_class_and_side(self):
        """With the installed quest data and without. Beginners learn where they start, if anyone teaches their class
        there. From level 7 nobody is sent back to a starting camp."""
        for race, cls, plan in product(STARTS, CLASSES, (None, ISLE)):
            side, start = STARTS[race]
            with self.subTest(race=race, cls=cls, quests=bool(plan)):
                here = travel.to_world(*start)
                if any(near(travel.to_world(*t[1:4]), here) for t in voidquest.trainers(cls, side)):
                    first = self.access(cls, side, 1, start, plan).serving(cls)[0]
                    self.assertTrue(near(first["spot"], here), first)
                later = self.access(cls, side, 10, start, plan).serving(cls)
                self.assertTrue(later)
                self.assertFalse([p["name"] for p in later if in_a_camp(p)])

    def test_the_classes_that_forever_opened_to_a_side(self):
        access = self.access("Shaman", 1, 36, (1431, .74, .44))
        self.assertEqual(access.nearest()["Shaman"]["zone"], "Ironforge")
        self.assertEqual(self.access("Paladin", 2, 20, (1420, .61, .52)).nearest()["Paladin"]["name"], "Shari Stilwell")

    def test_the_isle_teaches_its_own(self):
        """A druid there was sent to Stormwind, 34 minutes away."""
        near = self.access("Druid", 1, 10, (2521, .64, .72)).nearest()["Druid"]
        self.assertEqual((near["zone"], near["name"], near["title"]), ("Zephras Isle", "Lotheluum Starbreeze", "Druid Trainer"))
        self.assertLess(near["journey"]["seconds"], 120)

    def test_the_quest_data_adds_the_zones_that_forever_added(self):
        access = self.access("Druid", 1, 10, (2521, .45, .45), ISLE)
        found = access.nearest()
        self.assertEqual([found[k]["name"] for k in ("Innkeeper", "Food", "Banker", "Tailoring", "First Aid")],
                         ["Innkeeper Fen", "Innkeeper Fen", "Oda Quill", "Tam Weft", "Ulla Balm"])
        self.assertNotIn("A Second Allison", [p["name"] for p in access.serving("Innkeeper")])
        self.assertEqual(self.access("Druid", 2, 10, (2521, .43, .43), ISLE).nearest()["Banker"]["name"], "Vex")
        self.assertNotEqual(self.access("Druid", 1, 10, (2521, .45, .45)).nearest()["Innkeeper"]["zone"], "Zephras Isle")
        tailors = access.trainers("Tailoring", ISLE.db, ISLE.zones, rank="Apprentice")
        self.assertEqual(tailors[0]["name"], "Tam Weft")

    def test_nearest_and_all_agree(self):
        access = self.access("Mage", 1, 20, (1436, .56, .47))
        for kind, place in access.nearest().items():
            if not isinstance(kind, tuple):
                self.assertEqual(place["name"], access.serving(kind)[0]["name"], kind)


class Zones(unittest.TestCase):
    def test_towns_near_a_border(self):
        """A zone's rectangle reaches into its neighbours: Darkshire's innkeeper was given in Deadwind Pass."""
        people = {p.name: p for side in (1, 2) for p in whoserves.everyone(travel.OpenMap(None).travel, side, None, 60)}
        for name, zone in {"Innkeeper Trelayne": "Duskwood", "Innkeeper Renee": "Tirisfal Glades", "Innkeeper Thulfram":
                           "The Hinterlands", "Innkeeper Shaussiy": "Darkshore", "Innkeeper Wiley": "The Barrens",
                           "Innkeeper Allison": "Stormwind City", "Innkeeper Gryshka": "Orgrimmar",
                           "Innkeeper Norman": "Undercity"}.items():
            self.assertEqual(outdoor.ZONES[people[name].zone][0], zone, name)
        self.assertIsNone(zoneborders.zone_of((9999, 0, 0)))


class Pages(unittest.TestCase):
    def test_one_answer(self):
        """The character page, the training page, the to-do list and Errands name the same trainer."""
        with realistic.window(self) as ui:
            app, who = ui.app, "Bram"           # an Alliance shaman, for whom no page knew anyone
            place = app.routes.nearby(who)[0]["Shaman"]
            self.assertEqual(place["zone"], "Ironforge")
            self.assertEqual(app.routes.access_for(who).serving("Shaman")[0]["name"], place["name"])
            self.assertIn(place["name"], app.characters_tab.todo.nearest(who, "Shaman"))
            app.panel.open_training(who)
            text = app.panel.drawer_text.get("1.0", "end")
            self.assertIn("Quickest trainer from", text)
            self.assertIn(place["name"], text)
            self.assertNotIn("Class trainers", text)


if __name__ == "__main__":
    unittest.main()
