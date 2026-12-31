"""Worth keeping? on an item's page: who has a use for it, or what it sells for."""
import unittest
from unittest.mock import patch

from forever_altstatus import locks
from forever_altstatus.makeroom import AUCTION, NO, PERHAPS, VENDOR, YES, Around, Item, Line, Room, Use, Worth, sold
from forever_app.market import marketsalvage
from tests import realistic
from tests.test_held_gear import row
from tests.test_learnable import facts
from tests.window_fixture import until

CLOTH, BOLT, LETTER, MAIL, PATTERN = 2589, 2996, 900009, 900003, 900008
SWORD, BOX = 727, 4632


def slot(item, name, count=1, **about):
    return dict({"id": item, "name": name, "count": count, "quality": 1, "bound": False, "link": None}, **about)


class Rules(unittest.TestCase):
    """Make room's own, for one thing wherever it is."""

    def answer(self, item, **around):
        answer, line = Worth(Around("Ada", 30, asks={1: 9999}, vendor={1: 50}, **around)).answer(item)
        return answer, line.why

    def test_what_they_need(self):
        self.assertEqual(self.answer(Item(1, "Pole", 1, 1, tool="for fishing")), (YES, "for fishing"))
        self.assertEqual(self.answer(Item(1, "Iron Bar", 5, 1), kept=frozenset(["iron bar"])), (YES, "kept for a profession plan"))
        self.assertEqual(self.answer(Item(1, "Potion", 5, 1, usable=True)), (YES, "to use"))
        self.assertEqual(self.answer(Item(1, "Helm", 1, 1, gear=40, requires=35)), (YES, "for level 35"))

    def test_what_nobody_can_say(self):
        """Never "no use" for what a quest may ask for, or for an effect that no score knows."""
        self.assertEqual(self.answer(Item(1, "Letter", 1, 1, quest=True)), (PERHAPS, "a quest item that no quest in the log asks for"))
        self.assertEqual(self.answer(Item(1, "Idol", 1, 1, gear=9, unsure="it has an effect that can't be scored")),
                         (PERHAPS, "it has an effect that can't be scored"))
        self.assertEqual(self.answer(Item(1, "Mystery", 1, 1, known=False))[0], PERHAPS)
        self.assertEqual(self.answer(Item(1, "Vest", 1, 1, bound=True, gear=30, worn=27))[0], PERHAPS)
        self.assertEqual(self.answer(Item(2, "Bead", 1, 1)), (PERHAPS, "no use found, and no price known"))

    def test_what_can_go(self):
        self.assertEqual(self.answer(Item(1, "Bead", 1, 1)), (NO, ""))
        self.assertEqual(self.answer(Item(1, "Letter", 1, 1, quest=True, leftover=("A Quest, handed in",))), (NO, "A Quest, handed in"))

    def test_full_bags_and_a_full_bank_change_nothing(self):
        for around in ({}, {"bank": {}, "bank_free": 0}):
            self.assertEqual(self.answer(Item(1, "Vest", 1, 1, bound=True, gear=30, worn=27), **around)[1], "soulbound gear you may still want")

    def test_make_room_names_who_could_use_it_later(self):
        def line(use):
            return Room(Around("Ada", 30, vendor={1: 5}, uses={1: [use]})).advise([Item(1, "Silk", 5, 1)])[0]
        self.assertEqual(line(Use("Ada", "for Tailoring later", later=True))[:4:3], (VENDOR, 1))
        self.assertEqual(line(Use("Ada", "for Tailoring later", later=True)).why, "or keep it for Tailoring later")
        self.assertEqual(line(Use("Bram", "for Tailoring later", later=True)).why, "or send it to Bram, for Tailoring later")
        self.assertEqual(sold(line(Use("Ada", "for Tailoring later", later=True))), "to any vendor, or keep it for Tailoring later")
        self.assertEqual(sold(Line(AUCTION, Item(1, "Fish", 1, 1), "weak for level 30")), "at the auction house: weak for level 30")


class Page(unittest.TestCase):
    def worth(self, ui, item):
        """What the item's page says, by line, once nothing is being worked out."""
        ui.details.open_item(item)
        until(ui, lambda: not ui.app.held.looking())
        ui.details.worth.came(item)
        text = ui.details.drawer_text.get("1.0", "end")
        found = text.partition("Worth keeping?")[2].split("\n\n")[0]
        return [" ".join(line.split()) for line in found.splitlines()]

    @staticmethod
    def give(ui, who, *slots):
        """Into the empty places of their second bag."""
        ui.app.bags[who]["bag_slots"][1][4:4 + len(slots)] = slots
        for held in slots:
            ui.app.item_names[held["id"]] = held["name"]

    def test_who_wants_it_and_for_which_recipe(self):
        with realistic.window(self) as ui:
            self.assertEqual(self.worth(ui, BOLT), ["Yes", "For Tailoring: Bram, Dora, Ada and Cora (Brown Linen Vest and Linen Cloak)"])
            self.assertEqual(self.worth(ui, PATTERN), ["Yes", "A recipe for their Tailoring: Bram, Dora, Ada and Cora"])
            self.assertEqual(self.worth(ui, LETTER), ["Up to you", "A quest item that no quest in the log asks for"])
            ui.details.worth.uses.asked["Dora"] = [(LETTER, "A Full Larder", False)]
            self.assertEqual(self.worth(ui, LETTER), ["Yes", "For the quest A Full Larder: Dora"])
            who = next(part for part in ui.details.worth.parts(BOLT) if part[0] == "Dora")
            self.assertEqual(who[2], ("char", "Dora"))
            self.assertEqual(ui.details.worth.parts(404), [])                   # nobody has one

    def test_what_it_sells_for(self):
        with realistic.window(self) as ui:
            answer, sale, old = self.worth(ui, CLOTH)
            self.assertEqual((answer, sale), ("No use found", "All 136 sell for 54s 26c at the auction house"))
            self.assertEqual(old, "Used in recipes that give no more skill: Bram, Dora, Ada and Cora (Bolt of Linen Cloth)")
            ui.app.catalog[3839] = facts(4305, 125, levels=(125, 135, 140, 145), reagents=[(CLOTH, 4)])
            ui.app.item_names[4305] = "Bolt of Silk Cloth"
            ui.details.worth.uses.reset()                                       # as after a refresh
            self.assertEqual(self.worth(ui, CLOTH), [
                "For later", "For Tailoring later: Bram, Dora, Ada and Cora (Bolt of Silk Cloth at 125)", sale, old][:3])

    def test_who_would_wear_it(self):
        with realistic.window(self) as ui:
            held, better = ui.app.held, row(MAIL, 5, 2.8)
            until(ui, lambda: not held.looking())
            with patch.object(held, "look") as look, patch.object(held, "compare") as compare:
                held.found, held.shared = {"Bram": [better]}, {"Bram": [better]}
                self.assertEqual(self.worth(ui, MAIL), ["Yes", "Better than what they wear: Bram +2.8"])
                gain = next(part for part in ui.details.worth.parts(MAIL) if part[0] == "+2.8")
                gain[2][1]()
                compare.assert_called_once_with("Bram", better)

                held.found, held.shared = {}, {}
                with patch.object(held, "looking", return_value=True):
                    ui.details.worth.came(MAIL)
                    self.assertIn("Working out who would wear it", ui.details.drawer_text.get("1.0", "end"))
                look.call_args.args[0]()                                        # it has been worked out
                self.assertIn("All 4 sell for", ui.details.drawer_text.get("1.0", "end"))
                ui.details.open_item(CLOTH)
                look.call_args_list[-2].args[0]()                               # another page is open by now
                self.assertIn("Linen Cloth", ui.details.drawer_text.get("1.0", "1.end"))

    def test_locked_boxes(self):
        with realistic.window(self) as ui:
            self.give(ui, "Ada", slot(BOX, "Ornate Bronze Lockbox"))
            ui.app.gear_tab.art["cache"][str(BOX)] = {"lines": ["Ornate Bronze Lockbox", "Item Level 20", "Locked", "Requires Lockpicking (1)"]}
            self.assertEqual(self.worth(ui, BOX), ["Up to you", "A locked box that nobody here can open yet"])
            ui.app.by_name["Bram"]["known_spells"] = {locks.PICK_LOCK}
            self.assertEqual(self.worth(ui, BOX), ["Yes", "To pick its lock: Bram"])

    def test_disenchanting_brings_more(self):
        with realistic.window(self) as ui:
            app = ui.app
            self.give(ui, "Ada", slot(SWORD, "Notched Shortsword", quality=2))
            app.gear_tab.art["cache"][str(SWORD)] = {"lines": ["Notched Shortsword", "Item Level 13", "One-Hand", "Sword", "Requires Level 8", "Sell Price: 1"]}
            app.item_names.update({10938: "Lesser Magic Essence", 10940: "Strange Dust", 10978: "Small Glimmering Shard"})
            app.market_tab.sell_prices = lambda: {SWORD: 100}
            app.auctions.table().update({item: {"m": 5000, "h": {}} for item in (10938, 10940, 10978)})
            self.assertEqual(self.worth(ui, SWORD), ["No use found", "Sells for 1s 00c to any vendor"])
            app.prof_rows["Bram"]["Enchanting"] = 50, 75
            answer, _sale, better = self.worth(ui, SWORD)
            self.assertEqual(answer, "No use found")
            self.assertRegex(better, r"^Disenchanting brings more: about [\ds c]+ on average, by Bram$")
            link = next(part for part in ui.details.worth.parts(SWORD) if part[0] == "Disenchanting")
            link[2][1]()
            app.root.update()
            self.assertEqual(ui.market.market_view.get(), marketsalvage.VIEW)
            self.assertEqual(ui.notebook.select(), str(ui.market.market_frame))


if __name__ == "__main__":
    unittest.main()
