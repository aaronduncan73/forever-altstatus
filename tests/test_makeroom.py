"""Full bags: what to sell, send, bank or keep."""
import unittest

from forever_app.characters import alerts
from forever_altstatus import bagsize, locks, makeroom, stocks, todo, usedup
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


class Campfires(unittest.TestCase):
    def test_flint_and_wood_stay(self):
        simple, star = 4470, 11291
        self.assertEqual(about(Item(4471, "Flint and Tinder", 1, 1), vendor={4471: 33}).action, KEEP)
        with realistic.window(self) as ui:
            app, uses = ui.app, ui.bags.room.uses

            def why(item, count=20):
                return uses.item("Ada", [{"id": item, "name": "Wood", "count": count, "quality": 1, "bound": False, "link": None}]).tool
            app.prof_rows["Ada"]["Cooking"] = 100, 150
            app.recipes.setdefault("Ada", {})["Cooking"] = {"skill": 100, "recipes": []}
            self.assertEqual((why(simple), why(simple, 21), why(star)), ("for campfires", "", ""))
            app.recipes["Ada"]["Cooking"]["recipes"] = [{"name": "Journeyman Campfire", "reagents": [(star, 1, 0)]}]
            self.assertEqual(why(star), "for campfires")
            app.prof_rows["Ada"].pop("Cooking")
            self.assertEqual(why(simple), "")


class Levelling(unittest.TestCase):
    """What takes a main profession further isn't sold, although nobody can make anything of it yet."""
    ROOT = Item(1, "Liferoot", 35, 2, stack=20)

    def line(self, *uses, item=ROOT, **around):
        return about(item, uses={1: list(uses)}, **{"asks": {1: 300}, "vendor": {1: 50}, **around})

    def test_a_later_recipe_of_a_main_profession(self):
        cooking, alchemy = Use("Cora", "for Cooking later", later=True), Use("Bram", "for Alchemy later", later=True, levels=True)
        self.assertEqual(self.line(cooking).action, SELL)
        line = self.line(cooking, alchemy)
        self.assertEqual((line.action, line.to, line.why), (SEND, "Bram", "to Bram, for Alchemy later; or sell at the auction house:"))
        cheap = self.line(alchemy, asks={}, vendor={1: 1})
        self.assertEqual((cheap.action, cheap.why), (SELL, "to any vendor, or send it to Bram, for Alchemy later"))

    def test_their_own_comes_first(self):
        mine, other = (Use(who, "for Alchemy later", later=True, levels=True) for who in ("Ada", "Bram"))
        self.assertEqual(self.line(other, mine, bank={}, bank_free=5).action, BANK)
        self.assertEqual(self.line(other, mine).action, KEEP)

    def test_the_route_of_an_alt(self):
        """Snowbank was told to sell Liferoot, or send it to a cook with room, not to the alchemist whose bags were full."""
        root = 3357
        with realistic.window(self) as ui:
            app, room = ui.app, ui.bags.room
            app.market_tab.sell_prices = lambda: {root: 50}
            app.bags["Ada"]["bag_slots"][1][4] = {"id": root, "name": "Liferoot", "count": 35, "quality": 1, "bound": False, "link": None}
            app.item_names[root] = "Liferoot"
            app.gear_tab.art["cache"][str(root)] = {"lines": ["Liferoot", "Max Stack: 20"]}
            for who in app.prof_rows:
                app.prof_rows[who].pop("Alchemy", None)

            def line():
                room.uses.reset()
                return next(found for found in room.lines("Ada") if found.item.id == root)
            self.assertEqual(line().action, SELL)
            app.prof_rows["Cora"]["Alchemy"] = 150, 150
            for bag in app.bags["Cora"]["bags"]:
                bag["free"] = 0
            self.assertEqual((line().action, line().to), (SEND, "Cora"))
            self.assertIn("to Cora, to level Alchemy; their bags are full", line().why)
            use = next(u for u in room.uses.uses(("Ada",), ["Cora"], {root: "Liferoot"})[root] if u.levels)
            self.assertEqual(use.makes, ((195, "Nature Protection Potion"),))
            app.prof_rows["Cora"]["Alchemy"] = 60, 75                           # not before 195
            self.assertEqual(line().action, SELL)
            app.prof_rows["Cora"]["Alchemy"] = 240, 300                         # past it
            self.assertEqual(line().action, SELL)


class Outgrown(unittest.TestCase):
    """Food, potions and scrolls that are too weak for whoever has them, but right for somebody else."""
    USE = Use("Bram", "who can use it now", weak=True)

    def fish(self, count, slots=1, vendor=4, **around):
        item = Item(1, "Catfish", count, slots, usable=True, requires=15, stack=20)
        return about(item, level=36, uses={1: [self.USE]}, vendor={1: vendor}, **around)

    def test_sent_when_it_is_worth_the_postage(self):
        self.assertEqual(self.fish(1)[:3:2], (SELL, "to any vendor: weak for level 36"))
        self.assertEqual(self.fish(7).action, SELL)                         # 28 copper, and a letter costs 30
        line = self.fish(8)
        self.assertEqual((line.action, line.why, line.to, line.worth), (SEND, "to Bram, who can use it now", "Bram", 0))
        self.assertEqual(self.fish(8, slots=2).action, SELL)                # each stack costs postage
        self.assertEqual(self.fish(1, vendor=None).action, SEND)            # nobody knows its price

    def test_an_auction_is_named_as_well(self):
        line = self.fish(10, asks={1: 100})
        self.assertEqual((line.action, line.why, line.worth), (SEND, "to Bram, who can use it now; or sell at the auction house:", 950))

    def test_what_is_worth_a_stop_at_a_mailbox(self):
        def trip(item, use, **around):
            return about(item, uses={1: [use]}, vendor={1: 1}, **around).trip
        water, cooking = Item(1, "Water", 2, 1), Use("Bram", "for Cooking")
        self.assertFalse(trip(water, cooking))
        self.assertTrue(trip(water, cooking, asks={1: 90}))
        self.assertTrue(trip(water, Use("Bram", "for a quest in the log", True)))
        self.assertTrue(trip(Item(1, "Vest", 1, 1, gear=9), Use("Bram", "better than what they wear")))
        fish = Item(1, "Snapper", 2, 1)
        self.assertEqual([about(fish, held={1: {"Bram": 58}}, vendor={1: price}).trip for price in (1, 90)], [False, True])

    def test_any_other_use_comes_first(self):
        item = Item(1, "Catfish", 10, 1, usable=True, requires=15)
        line = about(item, level=36, uses={1: [self.USE, Use("Cora", "for Cooking")]}, vendor={1: 1})
        self.assertEqual(line.to, "Cora")                                   # not worth the postage for Bram alone

    def test_when_it_is_outgrown(self):
        self.assertEqual([usedup.outgrown(15, level) for level in (29, 30)], [False, True])
        self.assertFalse(usedup.outgrown(0, 60))

    def test_who_gets_anything_out_of_it(self):
        def suits(cls, *lines, **skills):
            return usedup.suits(lines, cls, skills)
        meal = "Use: Restores 295 health over 21 sec. If you spend at least 10 sec eating, you will gain 3 Intellect for 15 min."
        self.assertTrue(suits("Warrior", meal))
        water, strong = "Use: Restores 1046 mana over 24 sec.", "Use: Increases the target's Strength by 5 for 30 min."
        self.assertEqual([suits(cls, water) for cls in ("Rogue", "Mage")], [False, True])
        self.assertEqual([suits(cls, strong) for cls in ("Rogue", "Mage")], [True, False])
        self.assertTrue(suits("Mage", "Use: Allows the Imbiber to breathe water for 30 min."))
        only = "Item Level 25Classes: Mage, Warlock"
        self.assertEqual([suits(cls, only, water) for cls in ("Priest", "Warlock")], [False, True])
        kit = "Requires First Aid (75)", "Use: Heals 378 damage over 7 sec."
        self.assertEqual([suits("Mage", *kit, **{"First Aid": (n, 150)}) for n in (74, 75)], [False, True])
        self.assertFalse(suits("Mage", *kit))
        self.assertFalse(suits("Mage", "Conjured Item", water))             # can't be sent
        self.assertFalse(suits("Mage", "Use: Fill the crate with any bundle from the following list:"))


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

    def test_outgrown_food_goes_to_the_right_level(self):
        fish, prices = 4593, {4593: 4}
        with realistic.window(self) as ui:
            app, room = ui.app, ui.bags.room
            app.market_tab.sell_prices = lambda: prices
            app.gear_tab.art["cache"][str(fish)] = {"lines": ["Bristle Whisker Catfish", "Requires Level 15",
                                                              "Use: Restores 665 health over 24 sec.", "Max Stack: 20"]}
            app.item_names[fish] = "Bristle Whisker Catfish"
            held = {"id": fish, "name": "Bristle Whisker Catfish", "count": 15, "quality": 1, "bound": False, "link": None}
            app.bags["Ada"]["bag_slots"][1][4] = held
            for who, level in (("Ada", 36), ("Bram", 14), ("Cora", 22), ("Dora", 18)):
                app.by_name[who]["level"] = level

            def advice():
                return next(line for line in room.lines("Ada") if line.item.id == fish)

            def page():
                return "".join(part[0] for part in ui.details.worth.parts(fish))
            self.assertEqual((advice().action, advice().to), (SEND, "Dora"))    # Bram is too low, and Cora outgrows it sooner
            self.assertIn("Who can use it now: Dora and Cora", page())
            room.open("Ada")
            self.assertIn("to Dora, who can use it now", app.panel.drawer_text.get("1.0", "end"))
            held["count"] = 1
            self.assertEqual(advice().action, SELL)
            self.assertIn("No use found", page())
            held["count"], app.by_name["Ada"]["level"] = 15, 29
            self.assertEqual((advice().action, advice().why), (KEEP, "to use"))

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
