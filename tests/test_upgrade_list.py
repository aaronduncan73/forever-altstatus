"""What is above the upgrades on Equipment: one row of controls with the rest under More, and one line that fits."""
from tkinter import font
import unittest
from unittest.mock import patch

from forever_altstatus.equipment import places
from forever_app.help import buttontips
from tests import realistic
from tests.test_held_gear import row
from tests.window_fixture import until
from forever_app.window import theme
from forever_app.equipment.upgradenote import SO_FAR, Doubt

NOTHING = "No matching main hand upgrades (Two-hand). Switch to Prefer to see alternatives."


def upgrade(item, slot="Head", slot_id=1, price=0):
    source = {"kind": "auction", "price": price, "name": "Auction house"} if price else {"kind": "quest", "name": "A Full Larder", "level": 22}
    return dict(row(item, slot_id, 3.0), slot=slot, info={"slot": "head", "req": 20, "random": False, "type": "Cloth"},
                sources=[source], pct=None, replaces_random=False)


class AboveTheList(unittest.TestCase):
    def shown(self, ui, rows, sale=(), doubts=(), role="Frost", checked="11:02"):
        """Ada's list, as if these had been found. -> the tab"""
        gear, key = ui.app.gear_tab, ("Ada", role, 5)
        ui.notebook.select(gear.equip_frame)
        ui.who.choose_character("Ada")
        gear.planner.results[key], gear.planner.sale[key], gear.planner.doubts[key] = (rows, [], checked), list(sale), list(doubts)
        gear.show_upgrades("Ada")
        ui.app.root.update()
        return gear

    def line(self, gear, room=2000):
        gear.upgrade_note.fit(room)
        return gear.upgrade_note.words.cget("text")

    def setUp(self):
        off = patch("forever_app.equipment.gearresults.GearResults.checks_itself", return_value=False)
        off.start()
        self.addCleanup(off.stop)

    def test_one_line_that_fits(self):
        with realistic.window(self) as ui:
            gear = self.shown(ui, [upgrade(n) for n in range(900100, 900107)], [upgrade(900003, "Chest", 5, 1234)])
            measure = font.Font(font=theme.font(0)).measure
            self.assertEqual(self.line(gear), "7 upgrades up to level 31, the best 5 per slot  ·  checked 11:02  ·  1 more for sale")
            for words in ("7 upgrades up to level 31  ·  checked 11:02  ·  1 more for sale", "7 upgrades up to level 31  ·  1 more for sale"):
                self.assertEqual(self.line(gear, measure(words) + 12), words)
            self.assertEqual(self.line(gear, 100), "7 upgrades up to level 31")
            gear.pick_slot("Head")
            self.assertEqual(self.line(gear), "7 upgrades for Head up to level 31, replacing Worn Reading Cap  ·  checked 11:02")
            gear.pick_slot("Neck")
            self.assertEqual(self.line(gear), "Nothing for Neck up to level 31 beats what Ada wears  ·  checked 11:02")
            gear = self.shown(ui, [upgrade(900100, "Neck", 2)])
            self.assertEqual(self.line(gear), "1 upgrade for the empty Neck slot up to level 31  ·  checked 11:02")

    def test_the_end_of_a_long_chain_comes_last(self):
        with realistic.window(self) as ui:
            rows = [upgrade(900100 + n) for n in range(3)]
            for found, gain, after in zip(rows, (9.0, 5.0, 2.0), (5, 4, None)):
                found["gain"], found["sources"][0]["after"] = gain, after
            gear = self.shown(ui, rows)
            table = gear._upgrade_table

            def gains():
                return [gear.upgrade_details[iid][0]["gain"] for iid in table.tree.get_children("")]
            self.assertEqual(gains(), [5.0, 2.0, 9.0])
            gear.upgrade_note.open()
            self.assertIn("5 or more quests before them come last", ui.details.drawer_text.get("1.0", "end"))
            table.sort_by_hand("Gain")
            self.assertEqual(gains(), [9.0, 5.0, 2.0])
            gear.show_upgrades("Ada")                           # their own order stays
            self.assertEqual(gains(), [9.0, 5.0, 2.0])
            rows[0]["sources"].append({"kind": "held", "name": "Bags"})
            self.assertFalse(places.far_off(rows[0]["sources"]))

    def test_nothing_is_claimed_without_the_stats(self):
        with realistic.window(self) as ui:
            gear = self.shown(ui, [])
            self.assertEqual(self.line(gear), "Nothing up to level 31 beats what Ada wears  ·  checked 11:02")
            gear.planner.blind.add(("Ada", "Frost", 5))
            self.assertEqual(self.line(gear), "The items' stats couldn't be downloaded, so better gear for Ada can't be looked for yet  "
                                              "·  checked 11:02")
            advice = ui.dungeons.advice
            entry = next(e for e in ui.dungeons.index.dungeon_list() if e["al"])
            self.assertIsNone(advice.prizes(entry, "Ada", {}))          # not "nothing in there beats what they wear"

    def test_gear_that_was_never_recorded(self):
        with realistic.window(self) as ui:
            ui.app.equipment["Ada"] = {"slots": {}, "ail": 12.5, "guild": None, "full": "Ada Lovelace"}
            gear = ui.app.gear_tab
            ui.notebook.select(gear.equip_frame)
            ui.who.choose_character("Ada")
            gear.show_character("Ada")
            ui.app.root.update()
            self.assertIn("No gear yet", self.over(ui, gear.gear_area))
            self.assertEqual(gear.upgrade_note.words.cget("text"), "What Ada wears isn't recorded yet, so better gear can't be looked for.")
            self.assertIsNone(gear.find_upgrades("Ada"))                # an empty slot would make everything an upgrade
            self.assertIn("rewards can't be compared", self.zones(ui))
            gear.show_character("Bram")
            ui.app.root.update()
            self.assertEqual(self.over(ui, gear.gear_area), "")

    @staticmethod
    def over(ui, widget):
        """The note that lies over it."""
        note = ui.app.navigation.notes.shown.get(widget)
        return " ".join(str(w["text"]) for w in note.winfo_children() if "text" in w.keys()) if note and note.winfo_manager() else ""

    @staticmethod
    def zones(ui):
        ui.zones.show_zones("Ada")
        return ui.zones.zone_note.cget("text")

    def test_a_search_that_goes_on_is_said_in_a_small_window_too(self):
        with realistic.window(self) as ui:
            gear = self.shown(ui, [upgrade(900100)], doubts=[Doubt("no dungeon drops without AtlasLoot", "")], checked="11:02" + SO_FAR)
            self.assertTrue(self.line(gear).endswith("checked 11:02 from saved details, still looking for more  ·  "
                                                     "no dungeon drops without AtlasLoot"))
            self.assertEqual(self.line(gear, 100), "1 upgrade up to level 31  ·  still looking for more")

    def test_what_matters_stays_when_there_is_no_room(self):
        with realistic.window(self) as ui:
            rows, left_out = [upgrade(900100)], Doubt("no dungeon drops without AtlasLoot", "Dungeon drops, because AtlasLoot wasn't found.")
            gear = self.shown(ui, rows, doubts=[Doubt("", "3 items whose stats nobody has."), left_out])
            self.assertEqual(self.line(gear, 210), "1 upgrade up to level 31  ·  no dungeon drops without AtlasLoot")
            gear.upgrade_note.open()
            page = ui.details.drawer_text.get("1.0", "end")
            for words in ("Checked 11:02\nRole: Frost, from their talents: 17 Frost.", "3 items whose stats nobody has.", left_out.full, "Where it comes from"):
                self.assertIn(words, page)
            gear.save_role("Ada", "Fire", second=True)
            self.assertIn("  ·  press Find upgrades to score them as Fire too", self.line(self.shown(ui, rows)))
            gear.save_preferences("Ada", {"main": {"hand": "two", "mode": "strict"}})
            self.assertTrue(self.line(self.shown(ui, rows)).endswith(NOTHING))

    def test_the_page_leads_to_what_is_for_sale(self):
        with realistic.window(self) as ui:
            gear = self.shown(ui, [upgrade(900100)], [upgrade(900003, "Chest", 5, 1234), upgrade(900004, price=5)])
            gear.upgrade_note.open()
            self.assertIn("2 more are for sale within", ui.details.drawer_text.get("1.0", "end"))
            link = next(part for part in gear.upgrade_note.parts() if part[0] == "Show those")
            link[2][1]()
            self.assertEqual(gear.source_var.get(), "Auction house")
            self.assertTrue(self.line(gear).startswith("2 upgrades for sale up to level 31  ·  "))
            self.assertIn("They were listed in this week's Auctionator scans", ui.details.drawer_text.get("1.0", "end"))
            ui.app.by_name.pop("Ada")
            ui.details.close_drawer()
            gear.upgrade_note.open()                                        # the list was somebody's who has gone
            self.assertFalse(ui.details.nav["open"])

    def test_more_says_what_is_on(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            gear = self.shown(ui, [upgrade(900100)])
            options, menu = gear.options, gear.options.choices

            def labels():
                menu.tk.call(menu.cget("postcommand"))
                return [menu.entrycget(n, "label") for n in range(menu.index("end") + 1) if menu.type(n) != "separator"]
            self.assertEqual((options.cget("text"), options.now), ("More", []))
            self.assertEqual(labels()[:5], ["Second role: none", "Levels ahead: 5", "Where to go, by zone",
                                            "Compare with what is worn (select upgrades first)", "Gear sets"])
            self.assertEqual([options.roles.entrycget(n, "label") for n in range(options.roles.index("end") + 1)], ["(none)", "Fire", "Arcane"])
            options.roles.invoke(1)
            options.levels.invoke(8)
            menu.invoke(2)
            gear.save_preferences("Ada", {"armour": {"hand": "heaviest", "mode": "prefer"}})
            gear.custom_weights["saved"] = {"Mage": {"Frost": {"int": 2}}}
            gear.show_upgrades("Ada")
            self.assertEqual(options.now, ["second role Fire", "8 levels ahead", "quests one by one", "preferences", "your own stat weights"])
            self.assertEqual(options.cget("text"), "More (5 on)")
            self.assertEqual(buttontips.lines(options)[-1], "Now: second role Fire, 8 levels ahead, quests one by one, preferences, your own stat weights.")
            self.assertEqual((labels()[0], labels()[-2:]), ("Second role: Fire", ["Preferences... (on)", "Stat weights... (on)"]))
            self.assertEqual((gear.role2_for("Ada", "Mage"), gear.levels_ahead()), ("Fire", 8))
            ui.who.pick("Bram")                                             # the number of levels is for everyone
            until(ui, lambda: gear.person == "Bram")
            self.assertEqual(options.now, ["8 levels ahead", "quests one by one"])

    def test_a_small_window_has_room_for_the_list(self):
        with realistic.window(self) as ui:
            gear = self.shown(ui, [upgrade(900100)])
            ui.app.root.geometry("1280x680")
            ui.app.root.update()
            above = gear.upgrade_split.winfo_y()
            self.assertLess(above, 100)                                     # two rows of controls and a line
            self.assertEqual(gear.upgrade_note.words.winfo_reqheight(), gear.upgrade_note.link.winfo_reqheight() + 8)


if __name__ == "__main__":
    unittest.main()
