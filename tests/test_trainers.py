"""Offline checks for lesson selection and the planner's real drawer links."""
from pathlib import Path
import sys
import tempfile
import tkinter as tk
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import altgui
import services
import skillup
import theme
import travel


class Trainers(unittest.TestCase):
    def test_fire_oil_and_known_recipes(self):
        data = skillup.load()
        taught = skillup.teachers(data, data["recipes"]["Alchemy"]["fire oil"])
        self.assertIn(1215, taught)
        lessons = skillup.syllabus(data, "Alchemy", 1215, ["FIRE OIL"])
        self.assertIn((130, "Fire Oil", 900, 0, True), lessons)
        self.assertNotIn("Nature Protection Potion", [r[1] for r in lessons])
        self.assertFalse(skillup.syllabus(data, "Alchemy", -1, []))

    def test_nearest_eligible_instructor(self):
        def point(x):
            return travel.to_world(1429, x, .48)

        def plan(om, start, dest, reach=None, **kw):
            if reach is not None:
                reach[start[0]] = [(start, 0)]
            return {"seconds": 123, "legs": []}

        roster = [(1215, 1, .40), (1246, 2, .42), (1386, 1, .55), (999, 1, .43)]
        om = SimpleNamespace(travel={
            "professions": [(npc, 171) for npc, _, _ in roster],
            "services": [(npc, str(npc), "Expert Alchemist" if npc == 1386 else "Journeyman Alchemist",
                          side, point(x), 0, []) for npc, side, x in roster]})
        data = skillup.load()
        teachers = skillup.teachers(data, data["recipes"]["Alchemy"]["fire oil"])
        with patch.object(travel, "plan", side_effect=plan), patch.object(travel, "ground_speed", return_value=7):
            access = services.Access(om, point(.43), 1, {"level": 20})
            places = access.trainers("Alchemy", teachers=teachers)
            self.assertEqual([p["npc"] for p in places], [1215, 1386])
            self.assertEqual(access.trainers("Alchemy", rank="Expert")[0]["npc"], 1386)
            self.assertFalse(access.trainers("Mining"))
            db = Mock()
            db.npc_faction.return_value = "A"
            db.npc_places.return_value = [(12, 43, 48)]
            # Even if a second source claims otherwise, do not reinstate the Horde trainer.
            self.assertFalse(access.trainers("Alchemy", db, {12: "Elwynn Forest"}, teachers=[1246]))
            db.npc_faction.return_value = "H"
            self.assertFalse(access.trainers("Alchemy", db, {12: "Elwynn Forest"}, teachers=[1215]))
            self.assertFalse(access.trainers("Alchemy", rank="Artisan"))

    def test_drawer_links(self):
        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs a display")

        def check(root):
            # Intercept launch at mainloop and follow the exact link targets inserted by RichLinks.
            app = sys._getframe(1).f_locals
            panel = app["drawer_text"]
            stack = app["nav"]["stack"]

            def follow(label):
                pos = panel.search(label, "1.0")
                self.assertTrue(pos, label)
                targets = panel.rich_links.targets
                tag = next(t for t in panel.tag_names(pos) if t in targets)
                app["open_link"](targets[tag])

            try:
                app["recipes"].setdefault("Ada", {})["Alchemy"] = {"recipes": [{"name": "Elixir of Wisdom"}]}
                app["open_plan"]("Ada", "Alchemy")
                follow("Learn Fire Oil")
                self.assertEqual(stack[-1][0][:3], ("trainer", "Ada", "Alchemy"))
                text = panel.get("1.0", "end")
                self.assertIn("Alchemist Mallory", text)
                self.assertIn("Fire Oil  ·  9s", text)
                self.assertIn("Elixir of Wisdom  ·  4s 50c  ·  known", text)
                app["drawer_back"]()
                app["prof_rows"]["Ada"]["Alchemy"] = (130, 150)
                alert = next(row for row in app["alerts_for"]("Ada") if row[1] == "train Alchemy")
                app["follow_alert"]("Ada", alert[3])
                self.assertEqual(stack[-1][0][:5], ("trainer", "Ada", "Alchemy", None, "Expert"))
                self.assertIn("Ready to learn", panel.get("1.0", "end"))
                app["close_drawer"]()
                plans = app["plan_data"]["data"]["plans"]
                plans.setdefault("Ada", {})["Alchemy"] = {"target": 225, "status": "confirmed"}
                app["open_plan"]("Ada", "Alchemy")
                db = Mock()
                db.item.return_value = {"name": "Recipe: Nature Protection Potion"}
                db.item_sources.return_value = {"vendors": [1, 2], "drops": [3], "quests": [4]}
                db.npc.side_effect = lambda n: {1: str(n)}
                db.npc_places.side_effect = lambda n, most: [(12, 42 if n == 2 else 77, 65)]
                db.npc_faction.return_value = "A"
                db.quest_details.return_value = {}
                app["recipe_places"].update(tried=True, db=db, zones={12: "Elwynn Forest"})
                follow("Learn from ")
                self.assertEqual(stack[-1][0][-1], 6057)
                text = panel.get("1.0", "end")
                self.assertIn("Vendors  ·  20s", text)
                self.assertLess(text.index("2   Map"), text.index("1   Map"))
                self.assertLess(text.index("1   Map"), text.index("Drops"))
                self.assertLess(text.index("Drops"), text.index("Quest rewards"))
            finally:
                for event in root.tk.call("after", "info"):
                    root.tk.call("after", "cancel", event)
                root.destroy()

        settings = dict(setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False)
        with tempfile.TemporaryDirectory() as folder, patch.object(tk.Tk, "mainloop", check), \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.object(altgui, "load_settings", return_value=settings), \
                patch.object(altgui, "save_settings"), patch.object(altgui, "HERE", folder):
            (Path(folder) / "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada", BaseInfo=3092, zone="Elwynn Forest"}}')
            (Path(folder) / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Ada={level=20,pos={map=1429,x=.425,y=.65},'
                'professions={Alchemy={rank=121,max=150,line=171}}}}}')
            altgui.launch(folder)
