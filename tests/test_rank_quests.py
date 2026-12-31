"""Ranks that a quest earns: said as far as the quest is, and never sent back to its start."""
import itertools
import time
import unittest
from unittest.mock import patch

from forever_altstatus.professions import training
from forever_altstatus.todo import RANK
from forever_app.quests import questdata
from tests import realistic

FISH = {16967: "Feralas Ahi", 16970: "Misty Reed Mahi Mahi", 16968: "Sar'theris Striker", 16969: "Savage Coast Blue Sailfin"}
WATERS = {16967: 357, 16970: 8, 16968: 405, 16969: 33}
PAGLE = 6607


class WhichQuest(unittest.TestCase):
    def test_the_furthest_that_is_started(self):
        line = training.RANK_QUESTS["Cooking", "Artisan"]["A"]
        for log, done, quest in (((), (), 6612), ({6612}, (), 6612), ((), {6612}, 6610), ({6610}, {6612}, 6610),
                                 ({6610, 6612}, (), 6610), ((), {6612, 6610}, 6610)):
            self.assertEqual(training.next_in_line(line, log, done), quest, (log, done))

    def test_the_lines_are_in_the_quest_data(self):
        db = questdata.BundledDB()
        for line in {line for sides in training.RANK_QUESTS.values() for line in sides.values()}:
            for first, second in itertools.pairwise(line):
                self.assertEqual([q for q, _name in db.quest_details(first)["next"]], [second])


class InTheWindow(unittest.TestCase):
    def questie(self, ui):
        """What an installed Questie knows of this quest. The data that comes with the program has no fish."""
        db = ui.app.reference.plan.db
        db.meta["Quest-%d-10" % PAGLE] = [[], [], [[item] for item in FISH], [], []]
        db.meta["Quest-%d-8" % PAGLE] = ["Catch these fish:", *("A %s." % name for name in FISH.values())]
        for item, name in FISH.items():
            place = item + 383039
            db.meta.update({"Item-%d-S" % item: {1: name}, "Item-%d-3" % item: [place]})
            db.npc_meta.update({"Object-%d-S" % place: {1: name + " Fishing Location"},
                                "Object-%d-4" % place: {WATERS[item]: [[50, 50]]}})

    def fishing(self, ui, log=(), state=0, fish=()):
        """Bram is ready for Artisan Fishing. -> (his alert, the Errands page)"""
        app = ui.app
        app.prof_rows["Bram"] = {"Fishing": (225, 225)}
        app.quest_logs["Bram"], app.quest_progress["Bram"] = set(log), dict.fromkeys(log, state)
        app.items = [r for r in app.items if r.get("id") not in FISH] + [
            {"character": "Bram", "where": "bags", "id": i, "item": FISH[i], "count": 1, "bound": 0} for i in fish]
        app.gear_tab.planner.rank_hints.clear()
        ui.characters.fill_characters()
        alert, = [a for a in ui.characters.found_for("Bram") if a.kind == RANK]
        return alert, self.errands(ui, "Bram")

    def errands(self, ui, who):
        page, end = ui.app.routes.errands, time.monotonic() + 5
        page.trips.clear()
        ui.app.panel.nav["stack"].clear()
        page.open(who)
        while who not in page.trips and time.monotonic() < end:
            ui.app.root.update()
            time.sleep(.01)
        return ui.app.panel.drawer_text.get("1.0", "end")

    def test_a_quest_in_the_log_is_finished_not_taken_again(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            self.questie(ui)
            alert, page = self.fishing(ui)
            self.assertIn('quest "Nat Pagle, Angler Extreme" from Nat Pagle', alert.where)
            self.assertIn("Learn Artisan Fishing: take the quest", page.split("Not on this trip")[0])

            alert, page = self.fishing(ui, {PAGLE}, fish=[16969])
            self.assertEqual(alert.where, 'finish "Nat Pagle, Angler Extreme": 1 of 4 items')
            rest = page.split("Not on this trip")[1]
            self.assertIn("Learn Artisan Fishing  first finish Nat Pagle, Angler Extreme: 1 of 4 items\n", rest)
            for item, name in FISH.items():
                self.assertEqual(name in rest, item != 16969, name)
            self.assertIn("Feralas Ahi  fish for it in Feralas\n", rest)

            alert, page = self.fishing(ui, {PAGLE}, state=1)
            self.assertIn('hand in "Nat Pagle, Angler Extreme" to Nat Pagle', alert.where)
            self.assertIn("Learn Artisan Fishing: hand in the quest", page.split("Not on this trip")[0])

    def test_the_rank_page_and_the_characters_page_say_the_same(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            self.questie(ui)
            self.fishing(ui, {PAGLE}, fish=[16969])
            ui.app.routes.open_rank("Bram", "Fishing")
            page = ui.app.panel.drawer_text.get("1.0", "end")
            self.assertIn("Finish the quest\nNat Pagle, Angler Extreme  1 of 4 items\n", page)
            self.assertIn("Sar'theris Striker  fish for it in Desolace\n", page)
            short = "".join(p[0] for p in ui.app.routes.rank_hint("Bram", "Fishing", 225)[1])
            self.assertEqual(short, "\t\tQuest: Nat Pagle, Angler Extreme  1 of 4 items\n")

    def test_the_bags_come_before_the_mailbox(self):
        letter = {"item_id": 2589, "id": 2589, "name": "Linen Cloth", "count": 20, "left": 20, "money": 0, "sender": "Ada", "bound": False}
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            app = ui.app
            app.mail["Ada"] = [dict(letter) for _ in range(5)] + [dict(letter, item_id=None, money=500)]
            bags = app.bags["Ada"]
            for bag in bags["bags"]:
                bag["free"] = 0
            bags["bags"][0]["free"] = 5
            self.assertRegex(self.errands(ui, "Ada"), r"On the way\n(\tVendor .*\n)?\tCollect 6 mail items  at any mailbox\n")
            bags["bags"][0]["free"] = 2
            for frees, words in ((0, "Only 2 of the 5 with an item fit: 2 bag slots are free."),
                                 (1, "2 bag slots are free, and Make room frees 1 more: 3 of the 5 with an item fit then."),
                                 (9, "2 bag slots are free, and Make room frees 9 more, enough for all of them.")):
                line = type("Line", (), {"frees": frees, "action": "vendor", "why": "", "worth": 0})
                with patch.object(app.bags_tab.room, "lines", return_value=[line]):
                    page = self.errands(ui, "Ada")
                self.assertIn("After making room\n\tCollect 6 mail items  at any mailbox\n\t\t" + words, page)


if __name__ == "__main__":
    unittest.main()
