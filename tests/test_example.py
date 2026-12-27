"""Look around first: the made-up characters fill the window, and nothing of the real ones is touched."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from forever_app.program import folders
from forever_app.saved import altdata
from forever_app.start import example
from forever_altstatus.market import prices
from forever_app.program import ownfiles
from tests.window_fixture import opened
from forever_app.quests import voidquest

ROOT = Path(__file__).resolve().parents[1]
PEOPLE = {"Fern", "Ilse", "Maren", "Rurik", "Tobin"}


def times(node):
    """Everything that is written as a time, wherever it is."""
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        for held in node:
            yield from times(held)
    elif type(node) is int and node > 10 ** 9:
        yield node


class Example(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home, self.own = (Path(temp.name) / name for name in ("example", "own"))
        self.home.mkdir()
        self.own.mkdir()
        for patched in (patch.object(folders, "OWN", str(self.own)), patch.multiple(ownfiles, SETTINGS_FILE=str(self.home / "altstatus-settings.json"),
                                                                                    ROLES_FILE=str(self.home / "gear-roles.json"))):
            patched.start()
            self.addCleanup(patched.stop)

    def test_every_page_has_something_of_everybody(self):
        data = altdata.load_all(example.write(self.home))
        self.assertEqual({row["name"] for row in data["characters"]}, {name + " Example" for name in PEOPLE})
        self.assertEqual({row["source"] for row in data["characters"]}, {"Companion"})
        self.assertFalse(data.get("warnings"))
        for part in ("equipment", "bags", "mail", "completed", "quest_logs", "skills", "talents", "prof_rows", "recipes", "positions", "levels"):
            self.assertEqual({who for who, held in data[part].items() if held}, PEOPLE, part)
        self.assertEqual({row["character"] for row in data["items"]}, PEOPLE)
        self.assertEqual({row["where"] for row in data["items"]}, {"bags", "bank", "mail"})
        self.assertFalse([row for row in data["items"] if row["item"].startswith("item ")], "an item without a name")

    def test_its_times_are_counted_from_now(self):
        now = int(time.time())
        saved = Path(example.write(self.home, now=now))
        kept = altdata.load_companion(saved)
        self.assertTrue(all(now - 60 * 86400 < at <= now for at in times(kept)))
        self.assertGreater(max(times(kept)), now - 86400)
        market = altdata.load_all(str(saved))["markets"]
        self.assertGreaterEqual(prices.last_scan(next(m for m in market.values() if m)).toordinal(), int(now / 86400) + 719162)

    def test_its_quests_and_things_are_the_games(self):
        with example.DATA.open(encoding="utf-8") as stream:
            kept = json.load(stream)["companion"]
        quests = voidquest.load("quests")["quests"]
        for who, character in kept["chars"].items():
            self.assertTrue(who.endswith(" Example"), who)
            for quest in [*character["quests"], *map(str, character["completed"])]:
                self.assertIn(quest, quests, who)
            self.assertFalse(set(character["quests"]) & set(map(str, character["completed"])), who)
            self.assertLessEqual(set(character["objectives"]), set(character["quests"]), who)

    def test_your_own_way_of_using_it_comes_along(self):
        (self.own / "altstatus-settings.json").write_text(json.dumps(dict(text_size=12, work_offline=True, sv_path="D:/Games", setup_shown=False)))
        example.write(self.home)
        settings = ownfiles.load_settings()
        self.assertEqual((settings["text_size"], settings["work_offline"], settings["setup_shown"]), (12, True, True))
        self.assertNotIn("sv_path", settings)
        self.assertFalse(settings["check_updates_on_start"])
        example.clear(self.home)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_the_window_says_so_and_leads_back(self):
        saved = example.write(self.home)
        ownfiles.save_settings({**ownfiles.load_settings(), "work_offline": True})
        with patch.object(folders, "EXAMPLE", True), patch("tkinter.filedialog.askdirectory") as asked, opened(self, saved) as ui:
            self.assertEqual(list(ui.app.update_bar.notices), [ui.app.update_bar.EXAMPLE])
            with patch.object(example, "start") as start, patch.object(ui, "on_close") as closed:
                ui.commands.run("folder")
                ui.commands.run("migrate")
            asked.assert_not_called()
            self.assertEqual((start.call_count, closed.call_count), (2, 2))

    def test_it_runs_apart_and_leaves_nothing(self):
        """The real start: a program of its own, with its own folder."""
        def files():                # but for the error log, which other tests may be writing in
            return {path.name: path.stat().st_mtime for path in Path(folders.PROGRAM).iterdir()
                    if path.is_file() and path.suffix != ".log"}

        before = files()
        report, temp = self.home / "report.json", self.home / "temp"
        temp.mkdir()
        env = {**os.environ, "ALTSTATUS_SMOKE": str(report), "TMPDIR": str(temp), "TEMP": str(temp), "TMP": str(temp)}
        done = subprocess.run(example.command("--example"), env=env, cwd=self.home, capture_output=True, text=True, timeout=120)
        if "no display" in done.stderr or not report.exists() and sys.platform == "linux" and not os.environ.get("DISPLAY"):
            self.skipTest("Needs a Tk display")
        self.assertTrue(report.exists(), done.stderr)
        self.assertEqual(set(json.loads(report.read_text(encoding="utf-8"))["characters"]), PEOPLE)
        self.assertEqual([path.name for path in temp.rglob("*") if path.is_file()], [])
        self.assertEqual(files(), before)


if __name__ == "__main__":
    unittest.main()
