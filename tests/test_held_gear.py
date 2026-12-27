"""Gear somebody already holds, and what counts as gear at all."""
from functools import partial
import time
import unittest
from unittest.mock import patch

from forever_app.saved import accounts, addonsource
from forever_altstatus import makeroom, todo
from forever_altstatus.equipment import held
from forever_altstatus.equipment.held import Copy
from forever_app.equipment import gearplan, itemstats
from forever_app.saved import inventoryfacts
from tests import realistic
from tests.window_fixture import until


def row(item, slot, gain, best=True, kind=None):
    return {"item": item, "slot_id": slot, "gain": gain, "best": best, "info": {"slot": kind}}


class Sharing(unittest.TestCase):
    def test_who_can_get_it(self):
        mine, bound, loose = Copy(1, "Ada", "bags", bound=True), Copy(2, "Bram", "bank", bound=True), Copy(3, "Bram", "mail", bound=False)
        unread = Copy(4, "Bram", "bags")
        self.assertEqual(held.within_reach([mine, bound, loose, unread], "Ada", ["Bram"]), [mine, loose])
        self.assertEqual(held.within_reach([loose], "Ada", ["Cora"]), [])

    def test_each_piece_goes_to_one_character(self):
        shared = held.shared_out({"Ada": [row(1, 5, 4), row(2, 5, 3)], "Bram": [row(1, 5, 9), row(3, 1, .5)]})
        self.assertEqual({who: [r["item"] for r in rows] for who, rows in shared.items()}, {"Bram": [1], "Ada": [2]})

    def test_a_two_handed_weapon_fills_both_hands(self):
        shared = held.shared_out({"Ada": [row(1, 16, 9, kind="twohand"), row(2, 17, 5), row(3, 16, 8, best=False)]})
        self.assertEqual([r["item"] for r in shared["Ada"]], [1])

    def test_after_goals_in_the_list(self):
        self.assertLess(todo.ORDER.index(todo.GOAL), todo.ORDER.index(todo.GEAR))
        self.assertEqual(set(todo.ORDER) - {todo.NEXT}, set(todo.WORTH))        # everybody has a next stop


class WhatIsGear(unittest.TestCase):
    def test_a_recipe_is_not_what_it_makes(self):
        name, _quality, lines = realistic.ITEMS[900008]
        info = itemstats.parse_tooltip([name, *lines.split("|")])
        self.assertIsNone(info["slot"])
        self.assertFalse(info["stats"])

    def test_the_journal_adds_what_the_loot_list_lacks(self):
        plan = object.__new__(gearplan.Planner)
        plan.journal = {"The Mill": [("Grimble", [1, 2]), ("Squint", [3])]}
        listed = {"name": "The Mill", "bosses": [{"name": "Grimble", "items": [1], "rates": {1: 20}}]}
        self.assertEqual(plan.bosses(listed), [("Grimble", [1], {1: 20}), ("Grimble", [2], {1: 20}), ("Squint", [3], {})])

    def test_each_dungeon_is_paired_once(self):
        class Journal:
            order = ["The Mill", "Elsewhere"]
            dungeons = {"The Mill": "a", "Elsewhere": "b"}
        mill = {"key": "m", "name": "Mill", "raid": False}
        self.assertEqual(addonsource.paired(Journal, [mill]), [("The Mill", "a", mill), ("Elsewhere", "b", None)])
        self.assertEqual(addonsource.paired(None, [mill]), [])


class InTheWindow(unittest.TestCase):
    def test_a_refresh_with_nothing_new_scores_nothing_again(self):
        with realistic.window(self) as ui:
            gear = ui.app.held
            end = time.monotonic() + 20
            while gear.search.owner or not gear.made_from:
                ui.app.root.update()
                self.assertLess(time.monotonic(), end)
            with patch.object(gear, "score", side_effect=AssertionError("scored again")):
                ui.apply(accounts.load(ui.app.folders, publish_roster=False))
                self.assertIsNone(gear.search.owner)
            fresh = accounts.load(ui.app.folders, publish_roster=False)
            fresh["skills"]["Ada"] = {}
            ui.apply(fresh)
            self.assertIsNotNone(gear.search.owner)

    def test_everyone_who_asks_meanwhile_hears_of_it(self):
        with realistic.window(self) as ui:
            gear, told = ui.app.held, []
            until(ui, lambda: gear.made_from and not gear.looking())
            gear.look(lambda: told.append("nothing new"))
            ui.app.skills["Ada"] = {}
            for name in ("the list", "a page"):
                gear.look(partial(told.append, name))
            self.assertTrue(gear.looking())
            until(ui, lambda: not gear.looking())
            self.assertEqual((told, gear.waiting), (["the list", "a page"], []))

    def test_found_listed_and_explained(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            slot = next(s for _where, s in inventoryfacts.placed(ui.app.bags["Cora"]) if s["id"] == 900003)
            slot.update(id=900002, name="Damp Pantry Hood", link=None, bound=False)
            ui.characters.fill_characters()
            end = time.monotonic() + 20
            while not ui.app.held.shared and time.monotonic() < end:
                ui.app.root.update()
                time.sleep(.01)
            shared = ui.app.held.shared
            self.assertEqual({who: [r["item"] for r in rows] for who, rows in shared.items()}, {"Bram": [900002]})
            (who, rows), = shared.items()
            self.assertNotIn(900008, {r["item"] for found in shared.values() for r in found})
            tasks = [t for t in ui.characters.todo.tasks if t.kind == todo.GEAR]
            self.assertEqual({t.who for t in tasks}, set(shared))
            ui.app.held.open(who)
            text = ui.app.panel.drawer_text.get("1.0", "end")
            self.assertIn(ui.app.held.name(rows[0]), text)
            self.assertIn("in Cora's bags, instead of nothing", text)
            line, = [x for x in ui.bags.room.lines("Cora") if x.item.id == 900002]
            self.assertEqual((line.action, line.to), (makeroom.SEND, "Bram"))
            ui.app.held.compare(who, rows[0])


if __name__ == "__main__":
    unittest.main()
