"""Full bags: what to sell, send, bank or keep."""
import unittest

from forever_app.characters import alerts
from forever_altstatus import bagsize, locks, makeroom, stocks, todo
from forever_altstatus.makeroom import BANK, DESTROY, KEEP, SELL, SEND, STACK, Around, Item, Room, Use
from forever_app.items.roomui import TITLES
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
        self.assertEqual(about(junk, asks={2: 900}).why, "to any vendor: junk")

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

    def test_two_who_hold_it_do_not_send_it_to_each_other(self):
        """Ada carries 34 and has 20 in the bank. Bram carries 18 of his 58."""
        ada = about(Item(1, "Snapper", 34, 2, stack=20), bank={1: 20}, held={1: {"Bram": 58}}, asks={1: 100})
        bram = about(Item(1, "Snapper", 18, 1, stack=20), bank={1: 40}, held={1: {"Ada": 54}}, asks={1: 100})
        self.assertEqual((ada.action, ada.to, bram.action), (SEND, "Bram", SELL))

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

    def test_slots_in_an_ammo_pouch_are_no_room(self):
        shot = Item(1, "Shot", 500, 3, stack=200, apart=2)
        self.assertEqual(about(shot, vendor={1: 1})[:4:3], (SELL, 1))               # one of the three was in a bag
        herbs = Item(1, "Herb", 20, 1, stack=20, apart=1)
        self.assertEqual(about(herbs, uses={1: [Use("Ada", "for Alchemy")]}, bank={}, bank_free=5).action, KEEP)
        split = about(Item(1, "Shot", 300, 4, stack=200, apart=3, tool="for their gun"))
        self.assertEqual((split.action, split.frees), (STACK, 1))


class UsedUp(unittest.TestCase):
    """What a character's spells and weapon use up."""

    def test_by_the_spells_they_know(self):
        self.assertEqual(stocks.used_up([130, 3561]), {17056: "for Slow Fall", 17031: "to teleport"})
        self.assertEqual(stocks.used_up([1706, 131, 546]),
                         {17056: "for Levitate", 17057: "for Water Breathing", 17058: "for Water Walking"})
        self.assertEqual(stocks.used_up([20484, 20739]), {17035: "for Rebirth"})    # each rank has its own seed
        self.assertEqual(stocks.used_up([]), {})

    def test_what_no_vendor_sells_is_never_on_the_list_to_buy(self):
        self.assertEqual(stocks.reagents([130, 1706, 131, 546], {}), [])

    def test_what_a_weapon_fires(self):
        for name, fired in (("Crafted Light Shot", "Bullet"), ("Feathered Arrow", "Arrow"), ("Linen Cloth", ""),
                            ("Schematic: Crafted Heavy Shot", "")):
            self.assertEqual(stocks.round_of(name), fired, name)
        self.assertEqual(stocks.round_of("Smooth Pebble", ["Smooth Pebble", "Ammo", "Bullet"]), "Bullet")
        self.assertEqual(stocks.round_of("Parting Shot", ["Parting Shot", "Trinket"]), "")

    def test_bags_for_one_kind_of_thing(self):
        bags = [{"name": "Backpack", "free": 3}, {"name": "Small Ammo Pouch", "item_id": 1, "free": 2},
                {"name": "Herbs", "item_id": None, "free": 9}, {"name": None, "free": 0}]
        self.assertEqual([bag["free"] for bag in bagsize.ordinary(bags)], [3, 9, 0])        # a bank tab's name is your own
        self.assertEqual(bagsize.apart(bags), "2 in the Small Ammo Pouch")
        self.assertEqual(bagsize.apart(bags[:1]), "")


class InTheWindow(unittest.TestCase):
    def test_what_they_use_up_stays(self):
        """Feathers, runes and shot stay with whoever uses them, and the others send theirs there."""
        def slot(item, name, count):
            return {"id": item, "name": name, "count": count, "quality": 1, "bound": False, "link": None}
        with realistic.window(self) as ui:
            app, room = ui.app, ui.bags.room
            ada, cora, dora = "Ada", "Cora", "Dora"
            app.market_tab.sell_prices = lambda: {17056: 50, 17031: 500, 8067: 5, 3464: 5}
            app.by_name[ada]["known_spells"] = {130, 3561}
            for who in (ada, cora, dora):
                app.bags[who]["bag_slots"][1][4:] = [slot(17056, "Light Feather", 5), slot(8067, "Crafted Light Shot", 200),
                                                     slot(3464, "Feathered Arrow", 200), slot(17031, "Rune of Teleportation", 2)]
            pouch = app.bags[cora]["bags"][2]
            pouch.update(name="Small Ammo Pouch", item_id=2102, slots=6, free=5, kind="bag")
            app.bags[cora]["bag_slots"][2] = [slot(8067, "Crafted Light Shot", 200)] + [None] * 5
            app.equipment[cora]["slots"][18] = {"item_id": 2508}
            app.gear_tab.art["cache"].update({"2508": {"lines": ["Old Blunderbuss", "Ranged", "Gun"]},
                                              "3464": {"lines": ["Feathered Arrow", "Ammo", "Arrow", "Max Stack: 200"]}})

            def advice(who):
                return {line.item.id: line for line in room.lines(who)}
            mine = advice(ada)
            self.assertEqual([(mine[i].action, mine[i].why) for i in (17056, 17031)],
                             [(KEEP, "for Slow Fall"), (KEEP, "to teleport")])
            self.assertEqual((mine[8067].action, mine[8067].to, mine[8067].why),
                             (SEND, cora, "to Cora, for their gun"))
            hers = advice(cora)
            self.assertEqual((hers[8067].action, hers[8067].why), (KEEP, "for their gun"))
            self.assertEqual((hers[17056].action, hers[17056].to), (SEND, ada))
            self.assertEqual(hers[3464].action, SELL)                       # they carry no bow

            app.bags[cora]["bags"][0]["free"], app.bags[cora]["bags"][1]["free"] = 1, 1
            for bag in app.bags[cora]["bags"][3:]:
                bag["free"] = 0
            room.open(cora)
            text = app.panel.drawer_text.get("1.0", "end")
            self.assertRegex(text, r"2 of \d+ bag slots free, and 5 in the Small Ammo Pouch\.")
            low = [a for a in alerts.found(cora, (app.by_name[cora], [], app.bags[cora], {}), app.routes) if a.kind == todo.BAGS]
            self.assertEqual([a.amount for a in low], [2])

    def test_to_whoever_can_learn_or_open_it(self):
        with realistic.window(self) as ui:
            app, room, box = ui.app, ui.bags.room, 4632
            app.gear_tab.art["cache"][str(box)] = {"lines": ["Ornate Bronze Lockbox", "Item Level 20", "Locked", "Requires Lockpicking (1)"]}
            app.bags["Ada"]["bag_slots"][1][4] = {"id": box, "name": "Ornate Bronze Lockbox", "count": 1, "quality": 1, "bound": False, "link": None}
            app.prof_rows["Ada"].pop("Tailoring")
            app.by_name["Cora"]["known_spells"] = {locks.PICK_LOCK}
            lines = {line.item.id: line for line in room.lines("Ada")}
            self.assertEqual((lines[box].action, lines[box].why), (SEND, "to Cora, to pick its lock"))
            self.assertEqual((lines[900008].action, lines[900008].why), (SEND, "to Bram, a recipe for their Tailoring"))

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
