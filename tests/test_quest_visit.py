"""Exercise the quest drawer against a controlled queue of delayed map callbacks."""
import tkinter as tk
from tkinter import ttk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import theme
import travel
from detailspanel import DetailsPanel
from mainwindow import MainWindow
from questcard import QuestCard
from questjourney import duration


class QuestVisit(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY)
        isolated.start()
        self.addCleanup(isolated.stop)
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(root.destroy)
        theme.apply(root, 10)
        split = ttk.PanedWindow(root, orient="horizontal")
        split.pack(fill="both", expand=True)
        notebook = ttk.Notebook(split)
        split.add(notebook, weight=1)
        root.geometry("1100x820")
        root.update_idletasks()
        self.queue = []
        self.log = {6609}
        self.progress = {6609: 1}
        origin = travel.OpenMap(None).find("Menethil Harbor")
        self.app = SimpleNamespace(root=root, main_split=split, planner={}, loaded={}, loaded_zone_reader=lambda: None,
                                   by_name={"Ada": dict(level=35, race="Human"), "Bram": dict(level=35)},
                                   quest_logs={"Ada": self.log, "Bram": {6607}},
                                   quest_progress={"Ada": self.progress}, quest_spots={}, positions={},
                                   snapshot=SimpleNamespace(epoch=0), map_artwork=None,
                                   zone_upgrades=lambda _: ({}, {}), hide_tip=Mock(), taxi={}, game_addons=None,
                                   traveller=lambda who, row: row, journey_position=lambda who: origin,
                                   origin_label=lambda who, default: "Last saved position", map_style=lambda: "clean",
                                   map_task=lambda work, ready: self.queue.append((work, ready)))
        panel = self.panel = DetailsPanel(self.app, notebook)
        panel._build_drawer()
        panel.atlas_links = {}
        self.addCleanup(panel.close_drawer)
        self.app.open_quest = panel.open_quest
        self.app.editing_form = panel.editing_form
        self.app.nav = panel.nav
        self.setup_records()

    def setup_records(self):
        self.people = [("npc", 12919, "Nat Pagle", "Dustwallow Marsh")]
        self.points = [(15, 58.61, 60.06)]
        self.spots = [dict(kind="do", zone=mid, x=x, y=y, label=label)
                      for mid, x, y, label in [(1435, 90.3, 73.1, "Mahi Mahi"), (1443, 40, 22, "Striker"),
                                              (1444, 63, 53, "Ahi"), (1434, 34.9, 32.6, "Sailfin")]]
        from questnotes import Book, document
        book = self.panel.quest_book = self.app.quest_book = Book.__new__(Book)
        book.personal, book.shared, book.problem = document(), document(), ""
        book.personal["notes"]["6607"] = dict(spots=self.spots, tip="", by="", checked="2026-12-21")
        db = SimpleNamespace(quest_details=self.record, npc_places=lambda *a, **kw: self.points,
                             item_sources=lambda _: {})
        plan = SimpleNamespace(db=db, zones={15: "Dustwallow Marsh"}, completed={})
        self.app.planner["obj"] = plan
        self.app.quest_planner = lambda: plan
        zx = SimpleNamespace(db=db, chain_line=lambda *a: [(6609, 1, "lead"), (6607, 1, "")],
                             other_endings=lambda *a: [], info=lambda i: self.record(i), top_zone=lambda i: i,
                             zone_name=plan.zones.get)
        self.app.quest_zone_xp = lambda: zx

    def record(self, qid, zones=None):
        return dict(name="Nat Pagle, Angler Extreme" if qid == 6607 else "I Got Nothin' Left!",
                    starts=self.people, ends=self.people, level=45, req=35, zone="", next=6607,
                    targets=[("item", i, p["label"]) for i, p in enumerate(self.spots, 1)],
                    rewards=[], rep=[], text=[])

    def open(self, who="Ada", qid=6607):
        self.panel.open_quest(qid, who=who)
        self.app.root.update_idletasks()
        return self.panel.atlas_widgets[-1]

    def finish(self):
        work, ready = self.queue.pop(0)
        ready(work())
        self.app.root.update_idletasks()

    def test_fishing_alert_and_planner(self):
        card = self.open()
        self.assertIsInstance(card, QuestCard)
        self.assertEqual(card.destination.place.point, (1445, 58.61, 60.06))
        self.assertIn("Hand in", card.destination.action)
        self.assertIsNone(card.route)
        self.finish()
        self.assertIn("boat", [leg["kind"] for leg in card.legs])
        self.assertGreater(card.route["seconds"], card.legs[-1]["seconds"])
        self.assertIn("Theramore", card.leg_box.get())
        self.finish()
        self.assertIsNotNone(card.photo)
        card.set_leg(1)
        card.planner()
        self.assertIn("Menethil Harbor", self.panel.drawer_text.get("1.0", "end"))
        self.panel.drawer_back()
        self.assertEqual(self.panel.atlas_widgets[-1].choice.leg, 1)

    def test_unknown_origin_missing_art_and_manual_start(self):
        self.app.journey_position = lambda who: None
        card = self.open()
        self.finish()
        self.assertIsNone(card.route)
        self.assertEqual(duration(None), "time unknown")
        self.finish()
        self.assertIsNotNone(card.photo)
        card.change_start("Menethil Harbor")
        self.finish()
        self.queue.pop(0)[1](None)
        self.assertIn("unavailable", card.image.cget("text"))
        self.assertTrue(card.lines)

    def test_unconfirmed_hand_in_and_missing_coordinates(self):
        self.app.loaded["quest_partial"] = {"Ada": True}
        self.points.clear()
        card = self.open()
        self.assertIn("in the log", card.destination.note)
        self.assertIsNone(card.destination.place.point)
        card.add_spot()
        self.assertEqual(card.editor.kind.get(), "start")

    def test_late_route_and_map_after_page_or_character_change(self):
        old = self.open()
        late = self.queue.pop()[1]
        current = self.open(qid=6609)
        late(Mock())
        self.assertIsNone(old.trip)
        self.finish()
        late_map = self.queue.pop()[1]
        MainWindow.follow_quest(SimpleNamespace(app=self.app), "Bram")
        late_map(Mock())
        self.assertTrue(current.cancelled.is_set())
        self.assertEqual(self.panel.nav["stack"][-1][0], ("quest", 6609, "Bram"))

    def test_choice_and_restore_use_the_same_route_as_planner(self):
        card = self.open("Bram")
        self.finish()
        best = card.destination.place
        other = next(i for i, p in enumerate(card.destination.alternatives) if p != best)
        card.choose(other)
        selected = card.destination.place
        self.assertEqual(selected.source, "Personal")
        self.assertIs(card.route, card.trip.routes[selected.point])
        card.planner()
        text = self.panel.drawer_text.get("1.0", "end")
        self.assertIn(selected.name, text)
        self.assertIn(duration(card.route["seconds"]), text)
        self.panel.drawer_back()
        restored = self.panel.atlas_widgets[-1]
        self.queue[:] = self.queue[-1:]
        self.finish()
        self.assertEqual(restored.destination.place, selected)
        restored.choose(None)
        self.assertEqual(restored.destination.place, best)
