"""The picker at the top of the window: every tab follows it."""
import unittest
from unittest.mock import patch

from forever_app.saved import accounts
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

    def test_somebody_who_is_not_in_the_game_any_more(self):
        with realistic.window(self) as ui:
            labels = [ui.who.leaving.entrycget(i, "label") for i in range(4)]
            self.assertEqual(labels, ["Bram", "Dora", "Ada", "Cora"])
            ui.who.remove("Dora")
            self.assertEqual(ui.app.order, ["Bram", "Ada", "Cora"])
            for part in (ui.app.bags, ui.app.equipment, ui.app.reps, ui.app.mail):
                self.assertNotIn("Dora", part)
            self.assertNotIn("Dora", {row["character"] for row in ui.app.items})
            self.assertIn("Bring back Dora Maar", ui.status.cget("text"))
            removed = ui.app.settings["removed"]
            self.assertEqual([gone["name"] for gone in removed.values()], ["Dora Maar"])

            everybody = accounts.load(ui.app.folders, publish_roster=False)
            self.assertEqual(len(accounts.without(everybody, removed)["characters"]), 3)
            next(row for row in everybody["characters"] if row["name"] == "Dora Maar")["logout"] += 60          # played again
            self.assertEqual(len(accounts.without(everybody, removed)["characters"]), 4)
            with patch.object(ui.app, "reload") as read:
                ui.who.picker.invoke("end")
            read.assert_called_once_with()
            self.assertEqual(ui.app.settings["removed"], {})

    def test_the_last_one_stays(self):
        with realistic.sample() as sv:
            data = accounts.load([("SAMPLE", str(sv))], publish_roster=False)
        everyone = {row["guid"]: {"name": row["name"], "at": row["logout"]} for row in data["characters"]}
        self.assertIs(accounts.without(data, everyone), data)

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
