"""Offline checks through the real command, drawer, role file and zone tree."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_planning_catalogue import catalogue
from tests.test_safe_saving import window
from tests.window_fixture import route_shown


class LevelWindow(unittest.TestCase):
    def test_route_and_fallback(self):
        routes = {"Orc:WARRIOR:damage": ["q|20|1", "q|20|2"],
                  "Orc:WARRIOR:tank": ["q|20|3", "q|20|1"]}
        with tempfile.TemporaryDirectory() as folder, patch(
                "forever_app.quests.voidquest.fast_paths", return_value=({}, dict(version="fixture", routes=routes))):
            window(self, Path(folder), self.check_route)

    def check_route(self, ui):
        app = ui.app
        zx = catalogue()
        app.reference.zones = zx
        app.reference.plan = SimpleNamespace(completed={"Ada": set()}, zones=zx.zones,
                                             instance_zones=set(), db=zx.db, dungeons={})
        app.routes.where_is = lambda _: (1, 10, 20)
        app.routes.quest_journey = lambda *_, **_more: None
        app.zones_tab.zone_upgrades = lambda _: ({}, "")
        app.zones_tab.zone_pace = lambda: None
        app.who.choose_character("Ada", follow=False)
        row = app.by_name["Ada"]
        row.update(race="Orc", **{"class": "Warrior"})
        app.gear_tab.write_roles({"_prefs": {"Player-1": {"example": True}}})
        ui.commands.run("levelling-route")
        text = ui.details.drawer_text

        def body():
            return text.get("1.0", "end")

        self.assertIn("Quest 1  ·  pick up", body())
        self.assertIn("needs Quest 1", body())
        self.assertIn("Westfall", body())
        self.assertIn("Travel", body())
        picker = ui.details.atlas_widgets[-1].winfo_children()[-1]
        picker.current(2)
        picker.event_generate("<<ComboboxSelected>>")
        app.root.update()
        self.assertIn("Quest 3  ·  pick up", body())
        raw = app.gear_tab.load_raw_roles()
        self.assertEqual(raw["_route_roles"], {"Player-1": "tank"})
        self.assertTrue(raw["_prefs"]["Player-1"]["example"])
        app.routes.open_levelling("Ada", True)
        self.assertIn("Jump to current", body())
        self.assertIn("Level 20 · Tank", body())
        tab = app.zones_tab.show_zones.__self__
        iid = tab.zone_tab.add(("Westfall",) + ("",) * 8, {"Zone": "westfall"})
        tab.zone_rows[iid] = ({"zone": "Westfall"}, {})
        self.assertIn("Elwynn Forest → Westfall", tab.mark_route("Ada", row))
        self.assertEqual(tab.zone_tab.tree.set(iid, "Zone"), "2 · Westfall")
        self.assertEqual(tab.zone_rows[iid][0]["zone"], "Westfall")
        app.panel.close_drawer()
        row.update(race="Human", **{"class": "Mage"})
        app.routes.open_levelling("Ada")
        self.assertIn("No levelling route for Human Mage", body())
        route_shown(ui)
        self.assertIn("Your route", body())
        self.check_button(app, tab, row)

    def check_button(self, app, tab, row):
        tab.go_zones("Ada")
        for race, level, reason in (("Human", 20, "No levelling route for Human"), ("Orc", 60, "level 60"), ("Orc", 20, "")):
            row.update(race=race, level=level, **{"class": "Warrior"})
            tab.show_zones("Ada")
            tab.more_button.choices.delete(0, "end")
            tab.fill_more(tab.more_button.choices)
            label, state = (tab.more_button.choices.entrycget(2, option) for option in ("label", "state"))
            self.assertTrue(label.startswith("Levelling route"), label)
            self.assertIn(reason.replace("No levelling route", "none"), label)
            self.assertEqual(state == "disabled", bool(reason), race)
            self.assertEqual(app.commands.actions["levelling-route"].enabled(), not reason)
        self.assertEqual((tab.more_button.cget("text"), tab.more_button.now), ("More", []))
        tab.easy_var.set(True)
        for above, words in ((0, "their own level"), (5, "5 levels above")):
            tab.above_menu.invoke(above)
            self.assertEqual((tab.more_button.cget("text"), tab.more_button.now), ("More (2 on)", ["quests up to " + words, "easy zones"]))
