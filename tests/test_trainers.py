"""Offline checks for lesson selection and the planner's real drawer links."""
from pathlib import Path
from forever_altstatus.professions import trainers as ranks
from tests.window_fixture import opened
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_app.maps import services, travel
from forever_app.professions import skillup
from forever_app.program import ownfiles
from forever_app.window import theme
from tests.reference_fixture import known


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
                reach[start[0]] = [(start, 0, 0)]
            return {"seconds": 123, "legs": []}

        roster = [(1215, 1, .40), (1246, 2, .42), (1386, 1, .55), (999, 1, .43)]
        om = SimpleNamespace(travel={
            "professions": [(npc, 171) for npc, _, _ in roster],
            "services": [(npc, str(npc), "Artisan Alchemist" if npc == 1386 else "Journeyman Alchemist",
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

    def test_titles_are_one_rank_above_what_they_teach(self):
        """An Expert Alchemist can't teach Expert: Ironforge has none who can."""
        for title, name, cap in [
                ("Journeyman Alchemist", "", 0), ("Expert Alchemist", "Tally Berryfizz", 1),
                ("Artisan Alchemist", "Ainethil", 2), ("Master Alchemist", "Kylanna Windwhisper", 3),
                ("Alchemist", "Linzy Blackbolt", 2), ("Alchemist", "Nyassa Swiftdraught", 0),
                ("Master Gnome Engineer", "", 0), ("Mining Trainer", "", 3), ("Cook", "", 3)]:
            self.assertEqual(ranks.trainer_cap(title, name), cap, title)
        om = travel.OpenMap(None)
        access = services.Access(om, om.find("Ironforge"), 1, {"class": "Warrior", "level": 40})
        for rank, name in [("Expert", "Ainethil"), ("Artisan", "Kylanna Windwhisper")]:
            self.assertEqual(access.trainers("Alchemy", rank=rank)[0]["name"], name)
        for skill in ranks.TITLED:       # someone listed for each rank
            for rank in ("Journeyman", "Expert"):
                self.assertTrue(access.trainers(skill, rank=rank), (skill, rank))

    def test_a_high_trainer_turns_away_a_low_skill(self):
        """Seen in game: Georgio Bolero, Artisan Tailor, had nothing for a tailor on 107, not even silk bolts."""
        for title, skill in [("Journeyman Tailor", 0), ("Expert Tailor", 50), ("Artisan Tailor", 125),
                             ("Master Tailor", 200), ("Master Shadoweave Tailor", 0), ("Tailor", 0),
                             ("Mining Trainer", 0), ("Cook", 0)]:
            self.assertEqual(ranks.trains_from(title), skill, title)
        data = skillup.load()
        silk = skillup.teachers(data, data["recipes"]["Tailoring"]["bolt of silk cloth"])
        om = travel.OpenMap(None)
        access = services.Access(om, om.find("Stormwind City"), 1, {"class": "Mage", "level": 23})
        self.assertEqual(access.trainers("Tailoring", teachers=silk, skill=107)[0]["name"], "Sellandus")
        self.assertIn("Georgio Bolero", [p["name"] for p in access.trainers("Tailoring", teachers=silk, skill=125)])
        self.assertEqual(access.trainers("Tailoring", rank="Journeyman")[0]["name"], "Sellandus")
        self.assertEqual(access.trainers("Tailoring", rank="Expert")[0]["name"], "Georgio Bolero")

    def own_rank_first(self, ui):
        ui.app.prof_rows["Ada"]["Tailoring"] = (107, 150)
        lines = []
        ui.details.trainer_line(lines, "Ada", "Tailoring")
        self.assertEqual(lines[0][0].strip(), "Sellandus")      # nearer ones teach only up to 75
        ui.details.open_link(lines[0][2])
        self.assertNotIn("Next rank", ui.details.drawer_text.get("1.0", "end"))
        ui.details.close_drawer()
        self.one_answer(ui)

    def one_answer(self, ui):
        """Alerts, the to-do list, Errands and the plan name the same trainer."""
        ui.app.prof_rows["Ada"]["Alchemy"] = (130, 150)
        ui.app.by_name["Ada"]["level"] = 40
        place = ui.details.rank_trainer("Ada", "Alchemy", "Expert")
        alert = next(a for a in ui.characters.found_for("Ada") if a.about == "Alchemy")
        self.assertIn(services.place_words(place), alert.where)
        self.assertEqual(ui.characters.todo.task("Ada", alert).where, services.place_words(place))
        self.assertEqual(ui.details.rank_ready("Ada", "Alchemy"), "Expert")
        lines = []
        ui.details.trainer_line(lines, "Ada", "Alchemy")
        self.assertEqual(lines[0][0].strip(), place["name"])
        ui.app.prof_rows["Ada"]["Alchemy"] = (121, 150)
        self.assertIsNone(ui.details.rank_ready("Ada", "Alchemy"))
        ui.app.by_name["Ada"]["level"] = 20

    def test_drawer_links(self):
        def check(ui):
            panel = ui.details.drawer_text
            stack = ui.details.nav["stack"]

            def follow(label):
                pos = panel.search(label, "1.0")
                self.assertTrue(pos, label)
                targets = panel.rich_links.targets
                ui.details.open_link(next(targets[t] for t in panel.tag_names(pos) if t in targets))

            ui.app.recipes.setdefault("Ada", {})["Alchemy"] = {"recipes": [{"name": "Elixir of Wisdom"}]}
            ui.professions.open_plan("Ada", "Alchemy")
            follow("Learn Fire Oil")
            self.assertEqual(stack[-1][0][:3], ("trainer", "Ada", "Alchemy"))
            text = panel.get("1.0", "end")
            self.assertIn("Alchemist Mallory", text)
            self.assertIn("Fire Oil  ·  9s", text)
            self.assertIn("Elixir of Wisdom  ·  4s 50c  ·  known", text)
            ui.details.drawer_back()
            ui.app.prof_rows["Ada"]["Alchemy"] = (130, 150)
            alert = next(row for row in ui.characters.alerts_for("Ada") if row[1] == "train Alchemy")
            ui.details.follow_alert("Ada", alert[3])
            self.assertEqual(stack[-1][0][:5], ("trainer", "Ada", "Alchemy", None, "Expert"))
            self.assertIn("Ready to learn", panel.get("1.0", "end"))
            ui.details.close_drawer()
            plans = ui.professions.plan_data["data"]["plans"]
            plans.setdefault("Ada", {})["Alchemy"] = {"target": 225, "status": "confirmed"}
            ui.professions.open_plan("Ada", "Alchemy")
            db = Mock()
            db.item.return_value = {"name": "Recipe: Nature Protection Potion"}
            db.item_sources.return_value = {"vendors": [1, 2], "drops": [3], "quests": [4]}
            db.npc.side_effect = lambda n: {1: str(n)}
            db.npc_places.side_effect = lambda n, most: [(12, 42 if n == 2 else 77, 65)]
            db.npc_faction.return_value = "A"
            db.quest_details.return_value = {}
            ui.app.gear_tab.planner.nearby.clear()
            ui.app.reference = known(SimpleNamespace(db=db, zones={12: "Elwynn Forest"}, completed={}))
            follow("Learn from ")
            self.assertEqual(stack[-1][0][-1], 6057)
            text = panel.get("1.0", "end")
            self.assertIn("Vendors  ·  20s", text)
            self.assertLess(text.index("2    Map"), text.index("1    Map"))
            self.assertLess(text.index("1    Map"), text.index("Drops"))
            self.assertLess(text.index("Drops"), text.index("Quest rewards"))

        settings = dict(setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False)
        with tempfile.TemporaryDirectory() as folder, \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.object(ownfiles, "load_settings", return_value=settings), \
                patch.object(ownfiles, "save_settings"), patch.object(ownfiles, "HERE", folder):
            (Path(folder) / "DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada", BaseInfo=3092, zone="Elwynn Forest"}}')
            (Path(folder) / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Ada={level=20,pos={map=1429,x=.425,y=.65},'
                'professions={Alchemy={rank=121,max=150,line=171}}}}}')
            with opened(self, folder) as ui:
                self.own_rank_first(ui)
                check(ui)
