"""The to-do list in the game: what is written for it, where, and what comes back."""
import datetime as dt
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.start import companion
from forever_altstatus import ingame, todo
from forever_altstatus.saved import companion as saved
from forever_altstatus.todo import BAGS, MAIL, NOTE, POINTS, RESTED, SPELLS, Task
from forever_app.saved import luasv
from forever_app.start import gamelist
from tests import realistic

NOTED = dt.datetime(2026, 12, 20, 12)           # when a reminder was written
PEOPLE = [ingame.Person("Ada", "Ada Vale", "Player-1-0A", "Mage", 26, 500, "Darkshire, Duskwood"),
          ingame.Person("Bram", "Bram Stone", "", "Rogue", 9, 400), ingame.Person("Cora", "Cora Fen", "", "Druid", 3, 300)]


class Listing(unittest.TestCase):
    def test_who_comes_first_and_what_they_have_to_do(self):
        tasks = [Task(MAIL, "Bram", "Collect 1 mail item", "Parked: Goldshire", style="bad"), Task(BAGS, "Ada", "Make room", "Parked: Darkshire"),
                 Task(NOTE, "Ada", "Buy |arrows|", "Your reminder", about="Buy |arrows|"),
                 Task(POINTS, "Ada", "Spend 1 talent point", "Anywhere, once logged in"), Task(RESTED, "Cora", "Play them: rested XP is full", "Parked: Ironforge")]
        made = ingame.listing(PEOPLE, tasks, 1000)
        self.assertEqual((made["v"], made["made"], made["order"]), (1, 1000, ["Bram Stone", "Ada Vale", "Cora Fen"]))
        ada, bram, cora = (made["chars"][who] for who in ("Ada Vale", "Bram Stone", "Cora Fen"))
        self.assertEqual(ada["todo"], [
            {"key": "bags", "what": "Make room"},                       # where they are says nothing to whoever is playing them
            {"key": "note:Buy |arrows|", "what": "Buy ||arrows||", "where": "Your reminder"},
            {"key": "points", "what": "Spend 1 talent point"}])
        self.assertEqual((ada["name"], ada["class"], ada["level"], ada["guid"], ada["at"], ada["place"], ada["rested"]),
                         ("Ada", "MAGE", 26, "Player-1-0A", 500, "Darkshire, Duskwood", False))
        self.assertTrue(bram["todo"][0]["bad"])
        self.assertEqual((cora["todo"], cora["rested"]), ([], True))

    def test_two_of_one_name(self):
        twins = [PEOPLE[0]._replace(shown=f"Ada ({account})", guid=account) for account in ("ONE", "TWO")]
        made = ingame.listing(twins, [Task(SPELLS, "Ada (TWO)", "Learn")], 1000)
        self.assertEqual(made["order"], ["Ada (TWO)", "Ada (ONE)"])
        self.assertEqual([len(made["chars"][who]["todo"]) for who in made["order"]], [1, 0])


class Folder(unittest.TestCase):
    def setUp(self):
        game = Path(self.enterContext(tempfile.TemporaryDirectory())) / "_forever_"
        self.addons = game / "Interface" / "AddOns"
        self.addons.mkdir(parents=True)
        self.sv = str(game / "WTF" / "Account" / "ONE" / "SavedVariables")

    def test_in_the_game_and_out_again(self):
        self.assertFalse(gamelist.there(self.sv))
        made = ingame.listing(PEOPLE, [Task(NOTE, "Ada", 'Say "hi" \\ twice', about='Say "hi" \\ twice')], 1000)
        gamelist.put(self.sv, made)
        folder = self.addons / "ForeverAltStatus_List"
        self.assertTrue(gamelist.there(self.sv))
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["ForeverAltStatus_List.toc", "List.lua"])
        read = luasv.load((folder / "List.lua").read_text(encoding="utf-8"))["ForeverAltStatusList"]
        self.assertEqual(read["chars"]["Ada Vale"]["todo"][1], {"key": 'note:Say "hi" \\ twice', "what": 'Say "hi" \\ twice'})
        toc = (folder / "ForeverAltStatus_List.toc").read_text(encoding="utf-8")
        self.assertIn("## Interface: %s\n" % companion.version(companion.bundled_dir(), "Interface"), toc)
        self.assertIn("## Dependencies: ForeverAltStatus\n", toc)
        (folder / "mine.txt").write_text("kept", encoding="utf-8")
        gamelist.remove(self.sv)
        self.assertFalse(gamelist.there(self.sv))
        self.assertEqual([p.name for p in folder.iterdir()], ["mine.txt"])

    def test_with_the_companion_addon_comes_an_empty_one(self):
        gamelist.start(self.sv, {gamelist.SETTING: False})              # somebody took it out
        self.assertFalse(gamelist.there(self.sv))
        gamelist.start(self.sv, {})
        self.assertTrue(gamelist.there(self.sv))
        list_file = self.addons / "ForeverAltStatus_List" / "List.lua"
        list_file.write_text("mine", encoding="utf-8")
        gamelist.start(self.sv, {})                                     # the one that is there stays
        self.assertEqual(list_file.read_text(encoding="utf-8"), "mine")

    def test_never_through_a_link(self):
        elsewhere = self.addons.parent / "clone"
        elsewhere.mkdir()
        try:
            os.symlink(elsewhere, self.addons / "ForeverAltStatus_List", target_is_directory=True)
        except OSError:
            self.skipTest("this computer doesn't let us make links")
        with self.assertRaises(ValueError):
            gamelist.put(self.sv, ingame.listing((), (), 1))
        self.assertEqual(list(elsewhere.iterdir()), [])


class Ticked(unittest.TestCase):
    def test_what_the_addon_saves(self):
        self.assertEqual(saved.ticked({"ticked": {"Ada Vale": {"note:Buy arrows": 900, "bags": "x", 7: 1}, "Bram Stone": [], "Cora Fen": {}}},
                                      label=lambda name: name.split()[0]), {"Ada": {"note:Buy arrows": 900}})
        self.assertEqual(saved.ticked({"ticked": "x"}), {})

    def test_the_same_words_can_be_a_new_reminder(self):
        kept = todo.remind(None, "a", "Buy arrows", NOTED)
        self.assertTrue(todo.ticked_off(kept[0], {"note:Buy arrows": NOTED.timestamp() + 500}))
        self.assertFalse(todo.ticked_off(kept[0], {"note:Buy arrows": NOTED.timestamp() - 100}))
        self.assertFalse(todo.ticked_off(kept[0], {}))
        self.assertTrue(todo.ticked_off({"char": "a", "text": "Buy arrows"}, {"note:Buy arrows": 900}))       # written by an earlier version


class InTheWindow(unittest.TestCase):
    def test_the_list_follows_the_window(self):
        with realistic.window(self) as ui, patch.object(ui.app.saving, "persist_settings"):
            tab, app = ui.characters, ui.app
            game, sv = tab.todo.game, app.sv_dir
            self.assertEqual((tab.game_link.cget("text"), game.on()), ("Show in the game", False))
            game.open()
            page = app.panel.drawer_text
            self.assertIn("Show in the game", page.get("1.0", "end"))
            self.assertTrue(game.turn(True))
            self.assertEqual(companion.status(sv)["state"], "same")     # the addon that shows it came along
            self.assertEqual(tab.game_link.cget("text"), "In the game: /fas")
            self.assertIn("Take it out of the game", page.get("1.0", "end"))

            def in_the_game():
                game.write()
                return luasv.load(Path(gamelist.folder(sv), "List.lua").read_text(encoding="utf-8"))["ForeverAltStatusList"]["chars"]
            who = app.who.picked()
            row = app.by_name[who]
            app.settings["reminders"] = todo.remind(None, app.who.char_key(who), "Buy arrows", NOTED)
            tab.fill_characters()
            mine = in_the_game()[row["name"]]
            self.assertIn({"key": "note:Buy arrows", "what": "Buy arrows"}, [{k: e[k] for k in ("key", "what")} for e in mine["todo"].values()])
            self.assertEqual((mine["guid"], mine["at"], mine["level"]), (row["guid"], row["logout"], row["level"]))

            app.loaded["ticked"] = {who: {"note:Buy arrows": NOTED.timestamp() + 500}}     # on /fas, and saved at logout
            tab.fill_characters()
            self.assertEqual(app.settings["reminders"], [])
            self.assertNotIn("note:Buy arrows", [e["key"] for e in in_the_game()[row["name"]]["todo"].values()])

            self.assertFalse(game.turn(False))
            self.assertIs(app.settings[gamelist.SETTING], False)
            game.arrived()                                              # an update of the companion addon doesn't bring it back
            self.assertFalse(game.on())


if __name__ == "__main__":
    unittest.main()
