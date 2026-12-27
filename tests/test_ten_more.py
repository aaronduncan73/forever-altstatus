"""Parcels, supplies, bigger bags, price watches, spread-out items, the change notes and narrow lists."""
import datetime as dt
from pathlib import Path
import unittest
from unittest.mock import patch

from forever_app.saved import altdata
from forever_app.dungeons.dungeonindex import wing
from forever_altstatus import bagsize, stocks, todo
from forever_altstatus.bagsize import BUY, HAVE, MAKE, Offer
from forever_altstatus.equipment import behind
from forever_altstatus.market import watch
from forever_altstatus.market.watch import Watch
from forever_altstatus.parcels import Want, shared_out
from forever_altstatus.spread import freed
from forever_altstatus.quests.headway import Headway, Need
from tests import realistic
from forever_app.help import whatsnew
from forever_app.saved import questheadway
from forever_app.window import theme


class Parcels(unittest.TestCase):
    def test_one_sender_for_as_much_as_possible(self):
        wants = [Want("Ada", 1, 3, "x"), Want("Ada", 2, 2, "y")]
        found = shared_out(wants, {("Bram", 1): 90, ("Cora", 1): 3, ("Cora", 2): 2})
        self.assertEqual([p.sender for p in found], ["Cora", "Cora"])

    def test_nothing_that_would_not_finish_it(self):
        self.assertEqual(shared_out([Want("Ada", 1, 3, "x")], {("Bram", 1): 2, ("Ada", 1): 9}), [])

    def test_nothing_is_promised_twice(self):
        wants = [Want("Ada", 1, 3, "x"), Want("Dora", 1, 3, "y")]
        self.assertEqual(len(shared_out(wants, {("Bram", 1): 5})), 1)


class Stocks(unittest.TestCase):
    def test_only_for_spells_they_know(self):
        self.assertEqual(stocks.reagents([3561], {}), [stocks.Low(17031, 0, 0, "to teleport")])
        self.assertEqual(stocks.reagents([3561], {17031: (2, 0)}), [])
        self.assertEqual(stocks.reagents([1], {}), [])

    def test_only_the_seed_for_the_best_rebirth(self):
        self.assertEqual([low.item for low in stocks.reagents([20484, 20739], {})], [17035])

    def test_tools_and_rounds(self):
        self.assertEqual([low.item for low in stocks.tools(["Mining", "Cooking"], {2901: (0, 1)})], [2901])
        self.assertEqual(stocks.tools(["Mining"], {778: (1, 0)}), [])
        self.assertIsNone(stocks.rounds("Gun", 200, 0))
        self.assertEqual(stocks.rounds("Bow", 57, 0).words("arrows"), "Buy arrows for their bow: 57 left")
        self.assertEqual(stocks.Low(1, 0, 3, "to mine").words("Mining Pick"), "Fetch Mining Pick from the bank or mail to mine: none left")


class Bags(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(bagsize.slots_of(["Green Sack", "Item Level 15", "10 Slot Bag"]), 10)
        self.assertIsNone(bagsize.slots_of(["Herb Pouch", "12 Slot Herb Bag"]))

    def test_most_slots_then_only_what_is_easier(self):
        offers = [Offer(1, 10, BUY, price=2000), Offer(2, 8, BUY, price=300), Offer(3, 10, MAKE, "Ada", count=1),
                  Offer(4, 6, BUY, price=900)]
        found = bagsize.swaps([6, 8, 6, 0], offers, 100000)
        self.assertEqual([(s.offer.item, s.bags, s.more) for s in found], [(1, 4, 20), (2, 3, 12), (3, 1, 10)])

    def test_what_they_can_pay(self):
        self.assertEqual([s.bags for s in bagsize.swaps([0, 0], [Offer(1, 10, BUY, price=60)], 100)], [1])
        self.assertEqual(bagsize.swaps([0, 0], [Offer(1, 10, BUY, price=60)], 50), [])
        self.assertEqual(bagsize.swaps([12, 12], [Offer(1, 10, HAVE, "Ada", count=4)], 0), [])


class Watches(unittest.TestCase):
    def test_reading_a_price(self):
        for text, copper in (("1g 50s", 15000), ("80s", 8000), ("2.5g", 25000), ("15", 1500), ("1g50s2c", 15002), ("3 silver", 300)):
            self.assertEqual(watch.copper(text), copper, text)
        for text in ("", "cheap", "1x", "0", "about 5s"):
            self.assertIsNone(watch.copper(text), text)

    def test_when_it_is_met(self):
        day = dt.date(2026, 12, 20)
        record = {"m": 100, "today": day, "days": [(day - dt.timedelta(days=6), 1, 1, 1)]}
        self.assertTrue(watch.met(Watch("a", 1, watch.BUY, 100), record))
        self.assertFalse(watch.met(Watch("a", 1, watch.BUY, 99), record))
        self.assertTrue(watch.met(Watch("a", 1, watch.SELL, 100), record))
        self.assertFalse(watch.met(Watch("a", 1, watch.BUY, 100), {**record, "today": day + dt.timedelta(days=9)}))
        self.assertFalse(watch.met(Watch("a", 1, watch.BUY, 100), None))

    def test_saved_and_changed(self):
        one = Watch("a", 1, watch.BUY, 5)
        self.assertEqual(watch.read([*watch.written([one]), {"char": "a"}, 7, {"char": "a", "item": 1, "kind": "buy", "price": True}]), [one])
        self.assertEqual(watch.changed([one], one._replace(price=9)), [one._replace(price=9)])
        self.assertEqual(watch.changed([one], one, False), [])
        self.assertEqual(watch.read("nonsense"), [])


class SmallThings(unittest.TestCase):
    def test_slots_freed(self):
        def row(count, where="bags", bound=0):
            return {"count": count, "where": where, "bound": bound}
        self.assertEqual(freed([row(5), row(6, "bank"), row(9)], 20), 2)
        self.assertEqual(freed([row(20), row(20)], 20), 0)
        self.assertEqual(freed([row(5), row(6, "mail")], 20), 0)
        self.assertEqual(freed([row(5), row(6, bound=6)], 20), 0)
        self.assertEqual(freed([row(5), row(6)], None), 0)

    def test_days(self):
        today = dt.date(2026, 12, 24)
        self.assertEqual([altdata.day_words(today - dt.timedelta(days=n), today) for n in (0, 1, 6, 30)],
                         ["today", "yesterday", "6 days ago", "24 Nov"])
        self.assertEqual(altdata.day_words(None), "-")

    def test_wings_and_skills(self):
        self.assertEqual(wing("Scarlet Monastery: Library"), "SM: Library")
        self.assertEqual(wing("The Sunken Pantry"), "The Sunken Pantry")
        self.assertTrue(behind.unpractised(100, 180))
        self.assertFalse(behind.unpractised(155, 180))


class Notes(unittest.TestCase):
    TEXT = "# What's new\n\n## Unreleased\n\n- **New** thing\n  goes on.\n- See [the guide](docs/x.md)\n\n## 1.2.0\n\n- Old\n\n## 1.1.0\n\n- Older\n"

    def test_sections(self):
        found = whatsnew.sections(self.TEXT)
        self.assertEqual(found[0], ("Unreleased", ["- **New** thing goes on.", "- See [the guide](docs/x.md)"]))
        self.assertEqual([v for v, _lines in whatsnew.since(found, "1.1.0")], ["Unreleased", "1.2.0"])
        self.assertEqual(whatsnew.marked("- **New** thing"), [("\t•  ", ""), ("New", "sub"), (" thing\n", "")])
        self.assertEqual(whatsnew.marked("Less waiting:"), [("\nLess waiting\n", "sub")])
        self.assertEqual(whatsnew.marked("The first full release."), [("The first full release.\n", "")])
        self.assertEqual("".join(p[0] for p in whatsnew.marked("- See [the guide](docs/x.md)")), "\t•  See the guide\n")

    def test_the_real_file(self):
        versions = [v for v, _lines in whatsnew.sections(Path("CHANGELOG.md").read_text(encoding="utf-8"))]
        self.assertIn(theme.VERSION, versions)


class InTheWindow(unittest.TestCase):
    def test_the_to_do_list(self):
        with realistic.window(self) as ui:
            app = ui.app
            todo_list, text = ui.characters.todo, app.panel.drawer_text

            def page():
                return text.get("1.0", "end")
            wants = [Want("Bram", 2589, 4, "for Bandages")]
            with patch.object(type(todo_list.sending), "within", return_value=shared_out(wants, {("Ada", 2589): 9})):
                todo_list.sending.made_from = None
                ui.characters.fill_characters()
                task = next(t for t in todo_list.tasks if t.kind == todo.SEND)
                self.assertEqual((task.who, task.what, task.where), ("Ada", "Send Bram 4 Linen Cloth", "For Bandages"))
                todo_list.sending.open("Ada")
                self.assertIn("4 Linen Cloth  for Bandages", page())
                todo_list.sending.open("Bram")
                self.assertIn("Ada could send Bram", page())

            app.by_name["Ada"]["known_spells"] = {3561}
            ui.characters.fill_characters()
            self.assertTrue(any(t.kind == todo.SUPPLIES and "none left" in t.what for t in todo_list.tasks if t.who == "Ada"))

            key = app.who.char_key("Ada")
            app.who.choose_character("Ada")
            todo_list.watch.keep(Watch(key, 2589, watch.BUY, 5000))
            self.assertIn("Watching for 50s or less, to buy with Ada", page())
            self.assertTrue(any(t.kind == todo.PRICE for t in todo_list.tasks))
            todo_list.watch.keep(Watch(key, 2589, watch.BUY, 5000), False)
            self.assertFalse(any(t.kind == todo.PRICE for t in todo_list.tasks))

    def test_each_quest_is_looked_up_once_to_see_what_can_be_sent(self):
        """It used to read a whole quest log again for every item that somebody holds."""
        with realistic.window(self) as ui:
            app, sending = ui.app, ui.characters.todo.sending
            app.quest_logs.update(Ada={56, 176}, Bram={56})
            with patch("forever_app.saved.questheadway.Progress._read", autospec=True, side_effect=questheadway.Progress._read) as read:
                wants, kept = sending.for_quests("Ada")
                self.assertEqual(sorted(call.args[1] for call in read.call_args_list), [56, 176])
                read.reset_mock()
                sending.within(["Ada", "Bram"])
            self.assertEqual(sorted(call.args[1] for call in read.call_args_list), [56, 56, 176])

    def test_a_sender_keeps_what_their_own_quests_need(self):
        with realistic.window(self) as ui:
            app, sending = ui.app, ui.characters.todo.sending
            need = Need("Linen Cloth", 2589, 10, bags=6)
            quest = Headway(None, (need,), (), False, False)
            app.quest_logs.update(Ada={56}, Bram=set())
            with patch("forever_app.saved.questheadway.Progress.quest", return_value=quest):
                wants, kept = sending.for_quests("Ada")
            self.assertEqual(([(w.who, w.item, w.count) for w in wants], kept), ([("Ada", 2589, 4)], {2589: 10}))

    def test_the_new_pages(self):
        with realistic.window(self) as ui:
            app = ui.app

            def page():
                return app.panel.drawer_text.get("1.0", "end")
            cache = app.gear_tab.art["cache"]
            cache["900050"] = {"lines": ["Roomy Pantry Sack", "Item Level 9", "14 Slot Bag"]}
            app.auctions.table()[900050] = {"m": 10, "days": [], "today": None}
            ui.bags.bigger.open()
            self.assertIn("+48 slots  with 4", page())

            ui.characters.flights.open("Ada")
            self.assertIn("They have 3.", page())
            app.taxi.pop("Bram")
            ui.characters.flights.open("Bram")
            self.assertIn("Not known yet", page())

            items = ui.items
            items.whose_var.set("Ada")
            items.fill_items()
            tree = items.items_tab.tree
            self.assertEqual({tree.set(i, "Character") for i in tree.get_children()}, {"Ada"})
            items.whose_var.set("Nobody")
            items.spread_var.set(True)
            items.fill_items()
            self.assertEqual(items.whose_var.get(), "Everyone")
            cloth = next(i for i in tree.get_children() if tree.set(i, "Item") == "Linen Cloth")
            self.assertGreater(int(tree.set(cloth, "Frees")), 0)

            news = whatsnew.WhatsNew(app)
            news.before = "0.1"
            with patch.object(app.update_bar, "show") as shown:
                news.first_time()
                self.assertIn(theme.VERSION, shown.call_args[0][1])
                news.before = theme.VERSION
                shown.reset_mock()
                news.first_time()
                shown.assert_not_called()
            with patch("forever_app.program.folders.PROGRAM", "nowhere"), patch("forever_app.program.errlog.note") as noted:
                self.assertEqual(news.read(), [])
                noted.assert_not_called()
            news.open()
            self.assertIn("What's new", page())


if __name__ == "__main__":
    unittest.main()
