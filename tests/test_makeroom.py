"""Full bags: what to sell, send, bank or keep."""
import unittest

from forever_altstatus import makeroom
from forever_altstatus.makeroom import BANK, DESTROY, KEEP, SELL, SEND, STACK, Around, Item, Room, Use
from roomui import TITLES
from tests import realistic


def about(item, **around):
    return Room(Around("Ada", around.pop("level", 30), **around)).advise([item])[0]


class Advice(unittest.TestCase):
    def test_sell_where_it_pays_more(self):
        cloth = Item(1, "Cloth", 20, 1, stack=20)
        self.assertEqual(about(cloth, asks={1: 100}, vendor={1: 10})[:4], (SELL, cloth, "at the auction house", 1))
        cheap = about(cloth, asks={1: 11}, vendor={1: 10})
        self.assertEqual((cheap.why, cheap.worth), ("to any vendor", 200))
        self.assertEqual(about(cloth).action, KEEP)                         # no price, and no bank seen
        self.assertEqual(about(cloth, bank={}, bank_free=1).action, BANK)
        junk = Item(2, "Broken Tooth", 3, 1, quality=0)
        self.assertEqual(about(junk, asks={2: 900}).why, "junk, to any vendor")

    def test_what_is_needed_stays(self):
        prices = {"asks": {1: 9999}, "vendor": {1: 9999}}
        for item, around in ((Item(1, "Letter", 1, 1, quest=True), {}), (Item(1, "Pole", 1, 1, tool="for fishing"), {}),
                             (Item(1, "Iron Bar", 5, 1), {"kept": frozenset(["iron bar"])}),
                             (Item(1, "Fang", 5, 1), {"uses": {1: [Use("Ada", "for a quest in the log", True)]}}),
                             (Item(1, "Helm", 1, 1, gear=40, requires=35), {}), (Item(1, "Potion", 5, 1, usable=True), {}),
                             (Item(1, "Mystery", 5, 1, known=False), {})):
            self.assertEqual(about(item, **prices, **around).action, KEEP, item.name)
        self.assertEqual(about(Item(6948, "Hearthstone", 1, 1), **prices).action, KEEP)
        weak = about(Item(1, "Potion", 5, 1, usable=True, requires=5), **prices)
        self.assertEqual(weak.action, SELL)
        self.assertIn("weak for level 30", weak.why)

    def test_a_quest_nobody_can_do_again(self):
        self.assertEqual(about(Item(1, "Letter", 1, 1, quest=True, leftover=("A Quest — completed",))).action, DESTROY)

    def test_send_to_whoever_has_a_use(self):
        cloth = Item(1, "Cloth", 20, 1, stack=20)
        line = about(cloth, uses={1: [Use("Bram", "for Tailoring")]}, asks={1: 100})
        self.assertEqual((line.action, line.why, line.to), (SEND, "to Bram, for Tailoring", "Bram"))
        self.assertEqual(about(cloth, held={1: {"Bram": 40, "Cora": 60}}, asks={1: 100}).to, "Cora")
        self.assertEqual(about(cloth, held={1: {"Bram": 5}}, asks={1: 100}).action, SELL)
        bound = Item(1, "Cloth", 20, 1, bound=True, stack=20)
        self.assertNotEqual(about(bound, uses={1: [Use("Bram", "for Tailoring")]}).action, SEND)

    def test_the_bank_fills_up(self):
        uses = {n: [Use("Ada", "for Alchemy")] for n in (1, 2, 3)}
        items = [Item(1, "A", 20, 1, stack=20), Item(2, "B", 20, 1, stack=20), Item(3, "C", 5, 1, stack=20)]
        lines = Room(Around("Ada", 30, uses=uses, bank={3: 12}, bank_free=1)).advise(items)
        self.assertEqual([(e.item.name, e.action) for e in lines], [("A", BANK), ("C", BANK), ("B", KEEP)])
        self.assertIn("onto the stack there", lines[1].why)
        self.assertIn("the bank is full", lines[2].why)
        self.assertIn("hasn't been opened", about(items[0], uses=uses).why)

    def test_split_stacks_and_old_gear(self):
        line = about(Item(1, "Potion", 7, 3, usable=True, stack=5))
        self.assertEqual((line.action, line.frees), (STACK, 1))
        old = Item(1, "Vest", 1, 1, bound=True, gear=18, worn=27)
        self.assertIn("item level 27 against 18", about(old, vendor={1: 50}).why)
        self.assertEqual(about(Item(1, "Vest", 1, 1, bound=True, gear=30, worn=27), vendor={1: 50}, bank={},
                               bank_free=1).action, BANK)

    def test_every_action_has_a_heading(self):
        self.assertEqual(set(TITLES), set(makeroom.ORDER))


class InTheWindow(unittest.TestCase):
    def test_the_page_accounts_for_every_item(self):
        with realistic.window(self) as ui:
            ui.notebook.select(ui.bags.bag_frame)
            ui.app.root.update()
            for who in ui.app.bags:
                ui.who.pick(who)
                ui.bags.make_room(who)
                text = ui.app.panel.drawer_text.get("1.0", "end")
                self.assertIn("Make room for %s" % who, text)
                carried = {s["id"] for group in ui.app.bags[who]["bag_slots"] for s in group if s and s["id"]}
                self.assertTrue(carried)
                lines = ui.bags.room.lines(who)
                self.assertEqual({line.item.id for line in lines}, carried)
                for line in lines:
                    self.assertIn(line.item.name, text)
                    self.assertNotEqual(line.to, who)


if __name__ == "__main__":
    unittest.main()
