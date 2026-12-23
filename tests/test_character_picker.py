"""The picker at the top of the window: every tab follows it."""
import unittest

from tests import realistic


class PickerTests(unittest.TestCase):
    def on(self, ui, frame):
        ui.notebook.select(frame)
        ui.app.root.update()

    def test_the_tab_in_view_follows_at_once_and_the_rest_when_opened(self):
        with realistic.window(self) as ui:
            who, gear, zones, bags, professions = ui.who, ui.equipment, ui.zones, ui.bags, ui.professions
            self.assertEqual(who.button.cget("text"), "Bram  ·  36 Shaman")
            self.on(ui, gear.equip_frame)
            who.pick("Ada")
            self.assertEqual((gear.picked_character(), gear.doll_shown["name"]), ("Ada", "Ada"))
            self.assertEqual(who.button.cget("text"), "Ada  ·  26 Mage")
            self.on(ui, zones.zone_frame)
            self.assertEqual(zones.zone_picked(), "Ada")
            self.on(ui, bags.bag_frame)
            self.assertEqual(bags.bag_state["who"], "Ada")
            bags.show_bags("Cora")                      # a row here picks for every tab too
            self.on(ui, professions.prof_frame)
            self.assertEqual(professions.plan_who.get(), "Cora")
            self.assertEqual(who.button.cget("text"), "Cora  ·  12 Hunter")

    def test_the_list_and_the_keys_have_only_those_shown(self):
        with realistic.window(self) as ui:
            ui.who.shown["Dora"].set(False)
            ui.who.refresh()
            ui.who.list_choices()
            names = [ui.who.choices.entrycget(i, "label").split("·")[0].strip(" ✓") for i in range(3)]
            self.assertEqual((names, ui.who.choices.index("end")), (["Bram", "Ada", "Cora"], 2))
            ui.commands.run("next-character")
            self.assertEqual(ui.who.picked(), "Ada")
            ui.commands.run("previous-character")
            ui.commands.run("previous-character")
            self.assertEqual(ui.who.picked(), "Cora")
            ui.who.set_all(False)
            self.assertEqual((ui.who.picked(), ui.who.button.cget("text")), (None, "No character shown"))
            ui.commands.run("next-character")
            self.assertTrue(ui.who.button.instate(["disabled"]))

    def test_comparing_everyone_ends_when_someone_is_picked_there(self):
        with realistic.window(self) as ui:
            index, reputation = ui.dungeons.index, ui.reputation
            self.on(ui, ui.dungeons.dungeon_frame)
            index.everyone_box.invoke()
            self.assertEqual(len(index.dj_people()), 4)
            self.on(ui, reputation.rep_frame)
            self.assertIsNone(reputation.drawn)
            ui.who.pick("Ada")
            self.assertEqual((reputation.drawn, reputation.everyone.get()), ("Ada", False))
            self.on(ui, ui.dungeons.dungeon_frame)
            self.assertEqual(len(index.dj_people()), 4)         # that tab keeps its own tick
            ui.who.pick("Dora")
            self.assertEqual((index.dj_people(), index.everyone.get()), (["Dora"], False))
            index.everyone_box.invoke()
            index.everyone_box.invoke()
            self.assertEqual(index.dj_people(), ["Dora"])


if __name__ == "__main__":
    unittest.main()
