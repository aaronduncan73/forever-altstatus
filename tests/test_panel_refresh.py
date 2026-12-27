"""An open side panel shows the new data after a refresh, or says that it doesn't."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from forever_app.panel import panelpages
from forever_app.program import ownfiles
from forever_app.saved import accounts, charread
from forever_app.window import theme
from tests.window_fixture import opened
from tools.smoke_package import sample


class PanelRefreshTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(charread.set_roster, [])
        self.sv = sample(Path(tmp.name))

        settings = dict(ownfiles.DEFAULT_SETTINGS, auto_download=False, setup_shown=True)
        patcher = patch.object(ownfiles, "load_settings", lambda: dict(settings))
        patcher.start()
        self.addCleanup(patcher.stop)

    def read(self):
        return accounts.load([("MAIN", str(self.sv))], publish_roster=False)

    def text(self, window):
        return window.details.drawer_text.get("1.0", "end")

    def test_an_item_follows_and_keeps_its_place(self):
        with opened(self, self.sv) as window:
            app, seen = window.app, ["old"]
            with patch.object(window.details, "item_research", lambda _id: [("line\n" * 300 + seen[0], "")]):
                app.panel.open_item(2589)
                app.root.update()
                window.details.drawer_text.yview_moveto(.5)
                place = window.details.drawer_text.yview()[0]
                seen[0] = "new"
                window.apply(self.read())
            self.assertIn("new", self.text(window))
            self.assertAlmostEqual(window.details.drawer_text.yview()[0], place, delta=.02)
            self.assertEqual([key for key, *_ in app.panel.nav["stack"]], [("item", 2589)])

    def test_the_page_behind_it_keeps_its_place_too(self):
        with opened(self, self.sv) as window:
            app, text = window.app, window.details.drawer_text
            with patch.object(window.details, "item_research", lambda _id: [("line\n" * 300, "")]):
                app.panel.open_item(2589)
                app.root.update()
                text.yview("150.0")
                app.root.update()
                app.panel.open_item(2996)
                app.root.update()
                text.yview("20.0")
                window.apply(self.read())
                app.panel.drawer_back()
                app.root.update()
            self.assertEqual((app.panel.showing(), text.index("@0,0")), (("item", 2589), "150.0"))

    def test_a_picture_that_arrives_draws_the_page_again(self):
        with opened(self, self.sv) as window:
            app, later = window.app, []
            app.panel.open_item(2996)
            app.internet.auto_var.set(True)
            with patch.object(app.downloads, "fetch_busy", lambda: False), \
                    patch.object(app.downloads, "run_fetch"), patch.object(app.callbacks, "after", lambda _ms, act: later.append(act)):
                app.panel.open_item(2589)
            window.details.big_photos[2589] = theme.map_picture(app.root)
            later[0]()
            self.assertEqual([page.key for page in app.panel.nav["stack"]], [("item", 2996), ("item", 2589)])
            self.assertTrue(window.details.drawer_text.window_names())

    def test_an_earlier_check_says_it_is_old_once(self):
        with opened(self, self.sv) as window:
            app = window.app
            place = {"label": "Westfall", "kind": "zone", "name": "Westfall"}
            with patch.object(window.equipment, "place_parts", lambda *_: [("Two upgrades", "")]):
                window.equipment.show_place_details(place, "Ada")
                for _ in range(2):
                    window.apply(self.read())
            self.assertEqual(self.text(window).count(panelpages.BEFORE), 1)
            self.assertIn("Two upgrades", self.text(window))
            self.assertEqual(len(app.panel.nav["stack"]), 1)

    def test_a_panel_with_nothing_left_to_open_stays_and_says_so(self):
        with opened(self, self.sv) as window:
            shown = [True]

            def show():
                if shown[0]:
                    text = window.app.panel.detail_window(("gone", "Ada"), "Gone", show)
                    window.app.panel.rich_text(text, [("Kept", "")])
            show()
            shown[0] = False
            window.apply(self.read())
            self.assertIn("Kept", self.text(window))
            self.assertIn(panelpages.BEFORE, self.text(window))
            self.assertEqual(window.app.panel.nav["stack"][-1][0], ("gone", "Ada"))

    def test_a_character_who_has_gone_closes_the_panel(self):
        with opened(self, self.sv) as window:
            window.reputation.open_weapon_skills("Bram")
            self.assertTrue(window.app.panel.nav["open"])
            path = self.sv / "DataStore_Characters.lua"
            path.write_text('DataStore_Characters_Info = {{name="Ada",BaseInfo=3117}}')
            window.apply(self.read())
            self.assertFalse(window.app.panel.nav["open"])

    def test_a_search_stays_open(self):
        with opened(self, self.sv) as window:
            window.search.open_search("linen")
            window.apply(self.read())
            self.assertTrue(window.app.panel.nav["open"])
            self.assertEqual(window.app.panel.nav["stack"][-1].key, ("search", "linen"))

    def test_reputation_keeps_its_sideways_bar_when_short(self):
        with opened(self, self.sv) as window:
            box = window.reputation.rep_canvas.master.master
            order = [w for w in box.pack_slaves()]
            bar = next(w for w in order if w.winfo_class() == "TScrollbar")
            self.assertLess(order.index(bar), order.index(window.reputation.rep_canvas.master))
