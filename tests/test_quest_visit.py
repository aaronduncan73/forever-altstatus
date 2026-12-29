"""Exercise the quest drawer against a controlled queue of delayed map callbacks."""
import tkinter as tk
from tkinter import ttk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from forever_app.maps import travel
from forever_app.window import theme
from forever_app.panel.detailspanel import DetailsPanel
from forever_app.panel import panelpages
from forever_app.panel.questcard import QuestCard
from forever_app.quests.questjourney import duration
from forever_app.equipment.gearstate import GearState
from tests.reference_fixture import known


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
        self.words = []
        self.log = {6609}
        self.progress = {6609: 1}
        origin = travel.OpenMap(None).find("Menethil Harbor")
        zones = SimpleNamespace(
            zone_upgrades=lambda _: ({}, {}), artwork=None, hazards=tuple, work=SimpleNamespace(of=lambda *_: {"minutes": None}),
            journey_position=lambda who: origin, map_style=lambda: "clean",
            walking=lambda addons, row: travel.walknets(addons), map_task=lambda work, ready: self.queue.append((work, ready)))
        routes = SimpleNamespace(traveller=lambda who, row: row, origin_label=lambda who, default: "Last saved position")
        self.app = SimpleNamespace(root=root, settings={}, loaded={}, items=[], quest_spots={}, positions={}, taxi={}, game_addons=None,
                                   by_name={"Ada": dict(level=35, race="Human"), "Bram": dict(level=35)},
                                   quest_logs={"Ada": self.log, "Bram": {6607}}, quest_progress={"Ada": self.progress},
                                   snapshot=SimpleNamespace(epoch=0), tooltip=Mock(), zones_tab=zones, routes=routes,
                                   layout=SimpleNamespace(main_split=split), gear_tab=SimpleNamespace(planner=GearState()), reference=known(),
                                   who=SimpleNamespace(char_key=lambda who: who))
        panel = self.panel = DetailsPanel(self.app, notebook)
        panel._build_drawer()
        self.addCleanup(panel.close_drawer)
        self.app.panel = panel
        self.setup_records()

    def setup_records(self):
        self.people = [("npc", 12919, "Nat Pagle", "Dustwallow Marsh")]
        self.points = [(15, 58.61, 60.06)]
        self.spots = [dict(kind="do", zone=mid, x=x, y=y, label=label)
                      for mid, x, y, label in [(1435, 90.3, 73.1, "Mahi Mahi"), (1443, 40, 22, "Striker"),
                                              (1444, 63, 53, "Ahi"), (1434, 34.9, 32.6, "Sailfin")]]
        from forever_app.quests.questnotes import Book, document
        book = self.panel.quest_book = Book.__new__(Book)
        book.personal, book.shared, book.problem, book.drafts = document(), document(), "", {}
        book.personal["notes"]["6607"] = dict(spots=self.spots, tip="", by="", checked="2026-12-21")
        db = SimpleNamespace(quest_details=self.record, npc_places=lambda *a, **kw: self.points,
                             item=lambda _: {}, npc=lambda _: {}, item_sources=lambda _: {},
                             delivery=lambda _: False, scripted=lambda _: False, elites=lambda *_: [])
        plan = SimpleNamespace(db=db, zones={15: "Dustwallow Marsh"}, completed={})
        zx = SimpleNamespace(db=db, chain_line=lambda *a: [(6609, 1, "lead"), (6607, 1, "")],
                             other_endings=lambda *a: [], info=lambda i: self.record(i), top_zone=lambda i: i,
                             zone_name=plan.zones.get, instance_of=lambda _: None)
        self.app.reference = known(plan, zx)

    def record(self, qid, zones=None):
        return dict(name="Nat Pagle, Angler Extreme" if qid == 6607 else "I Got Nothin' Left!",
                    starts=self.people, ends=self.people, level=45, req=35, zone="", next=6607,
                    targets=[("item", i, p["label"]) for i, p in enumerate(self.spots, 1)],
                    rewards=[], rep=[], text=self.words)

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
        self.assertIn("Theramore", card.map.box.get())
        self.finish()
        self.assertIsNotNone(card.map.photo)
        card.map.show(1)
        card.planner()
        self.assertIn("Menethil Harbor", self.panel.drawer_text.get("1.0", "end"))
        self.panel.drawer_back()
        self.assertEqual(self.panel.atlas_widgets[-1].choice.leg, 1)

    def test_unknown_origin_missing_art_and_manual_start(self):
        self.app.zones_tab.journey_position = lambda who: None
        card = self.open()
        self.finish()
        self.assertIsNone(card.route)
        self.assertEqual(duration(None), "time unknown")
        self.finish()
        self.assertIsNotNone(card.map.photo)
        card.change_start("Menethil Harbor")
        self.finish()
        self.queue.pop(0)[1](None)
        self.assertIn("unavailable", card.map.image.cget("text"))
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
        panelpages.follow_character(self.panel, "Bram")
        late_map(Mock())
        self.assertTrue(current.cancelled.is_set())
        self.assertEqual(self.panel.nav["stack"][-1][0], ("quest", 6609, "Bram"))

    def test_choice_and_restore_use_the_same_route_as_planner(self):
        card = self.open("Bram")
        self.finish()
        best = card.destination.place
        other = next(i for i, p in enumerate(card.destination.alternatives) if p != best)
        card.choose(other)
        self.assertIsNone(card.route)
        self.latest()
        selected = card.destination.place
        self.assertEqual(selected.source, "Personal")
        self.assertIs(card.route, card.trip.trip.stops[0].route)
        card.planner()
        text = self.panel.drawer_text.get("1.0", "end")
        self.assertIn(selected.name, text)
        self.assertIn(duration(card.route["seconds"]), text)
        self.panel.drawer_back()
        restored = self.panel.atlas_widgets[-1]
        self.latest()
        self.assertEqual(restored.destination.place, selected)
        restored.choose(None)
        self.latest()
        self.assertEqual(restored.destination.place, best)

    def planner(self, card):
        card.planner()
        self.app.root.update_idletasks()
        return self.panel.drawer_text.get("1.0", "end")

    def click(self, label, nth=0):
        """Follow the nth link with this text on the page."""
        text = self.panel.drawer_text
        found = [t for t in text.rich_links.targets if text.get(*text.tag_ranges(t)) == label]
        text.rich_links.open_link(text.rich_links.targets[found[nth]])
        self.app.root.update_idletasks()
        return text.get("1.0", "end")

    def latest(self):
        while self.queue:
            self.finish()
        return self.panel.drawer_text.get("1.0", "end")

    def headings(self, text):
        return [line.split("  ·")[0].split(". ", 1)[1] for line in text.splitlines() if line[:1].isdigit()]

    def test_whole_trip_beats_every_other_order(self):
        """Nat Pagle's four fish: all 24 orders, timed leg by leg by the travel planner."""
        import itertools
        from forever_app.quests.questjourney import position
        card = self.open("Bram")
        self.finish()
        places = {o.key: o.places[0] for o in card.trip.plan.objectives}
        nat = places.pop(("end",))
        origin, om = self.app.zones_tab.journey_position("Bram"), card.trip.om

        def seconds(a, b):
            return travel.plan(om, a, b, 1, 35, card.trip.nets)["seconds"]

        orders = {}
        for order in itertools.permutations(places.values()):
            points = [origin, *(position(p.point) for p in (*order, nat))]
            orders[tuple(p.name for p in order)] = sum(map(seconds, points, points[1:]))
        trip = card.trip.trip
        self.assertEqual(len(orders), 24)
        self.assertAlmostEqual(trip.seconds, min(orders.values()))
        self.assertAlmostEqual(orders[tuple(s.name for s in trip.stops[:-1])], trip.seconds)
        self.assertTrue(trip.complete)

    def test_planner_reorders_leaves_out_and_restores(self):
        card = self.open("Bram")
        self.finish()
        before = self.headings(self.planner(card))
        self.assertEqual((len(before), before[-1]), (5, "Hand in to Nat Pagle"))
        self.assertIn("Working out", self.click("Later"))
        text = self.latest()
        self.assertEqual(self.headings(text), [before[1], before[0], *self.headings(text)[2:]])
        self.assertIn("your choice", text)
        self.click("Leave out")
        text = self.latest()
        self.assertEqual(len(self.headings(text)), 4)
        self.assertIn("Partial trip", text)
        self.assertIn("Left out: " + before[1], text)
        self.click("Put back")
        self.latest()
        # A slow answer for an order that has since been replaced is dropped.
        self.click("Later")
        slow, self.queue[:] = self.queue[:], []
        self.click("Later")
        newest = self.latest()
        for work, ready in slow:
            ready(work())
        self.assertEqual(self.panel.drawer_text.get("1.0", "end"), newest)
        # The quest page follows the same order, and so does a later visit.
        first = self.headings(newest)[0]
        self.panel.drawer_back()
        self.assertEqual(self.panel.atlas_widgets[-1].choice.who, "Bram")
        self.latest()
        self.assertEqual(self.panel.atlas_widgets[-1].destination.place.name, first)
        self.panel.close_drawer()
        again = self.open("Bram")
        self.latest()
        self.assertEqual(again.destination.place.name, first)
        self.planner(again)
        self.click("Use recommended order")
        self.assertEqual(self.headings(self.latest()), before)

    def test_caught_fish_are_ticked_and_left_out_of_the_trip(self):
        names = [p["label"] for p in self.spots]
        self.words = ["Catch these fish:", *(name + " from the Long Shore." for name in names)]
        self.app.quest_progress["Bram"] = {6607: 0}
        self.app.items = [dict(id=4, item="Sailfin", character="Bram", where="bags", count=1)]
        card = self.open("Bram")
        self.assertEqual(card.copied_rows[:2], [("Bram · 1 of 4 objectives done",), ("✓ Sailfin · 1 of 1", "")])
        self.assertEqual([row[0][0] for row in card.copied_rows[2:]], ["○"] * 4)
        self.finish()
        stops = [s.name for s in card.trip.trip.stops]
        self.assertEqual((len(stops), "Sailfin" in stops, stops[-1]), (4, False, "Nat Pagle"))
        self.assertEqual([row[0] for row in card.copied_rows[2:]],
                         [f"{n}. {name} · 0 of 1" for n, name in enumerate(stops[:-1], 1)] + ["4. Hand in to Nat Pagle"])
        self.assertIn("from the Long Shore", card.copied_rows[2][1])
        self.assertIn("Already done: Sailfin", self.planner(card))

    def hold_every_fish(self, words):
        self.words = [p["label"] + " from the Long Shore." for p in words]
        self.app.quest_progress["Bram"] = {6607: 0}
        self.app.items = [dict(id=i, item=p["label"], character="Bram", where="bags", count=1)
                          for i, p in enumerate(self.spots, 1)]
        return self.open("Bram").destination

    def test_everything_held_goes_to_the_hand_in(self):
        found = self.hold_every_fish(self.spots)
        self.assertEqual((found.role, found.place.name), ("end", "Nat Pagle"))

    def test_an_item_whose_amount_is_unknown_stays_on_the_list(self):
        found = self.hold_every_fish(self.spots[1:])
        self.assertEqual((found.role, [p.name for p in found.alternatives]), ("do", [self.spots[0]["label"]]))

    def test_choices_belong_to_one_character(self):
        card = self.open("Bram")
        self.finish()
        card.choose(1)
        self.log.add(6607)
        self.assertTrue(self.open("Ada").choice.wishes.automatic)
        self.assertFalse(self.open("Bram").choice.wishes.automatic)

    def test_a_missing_spot_makes_the_trip_partial(self):
        self.spots[0]["zone"] = None
        card = self.open("Bram")
        self.finish()
        self.assertFalse(card.trip.trip.complete)
        text = self.planner(card)
        self.assertIn("Partial trip", text)
        self.assertIn("No known place for Mahi Mahi", text)

    def test_timings_are_kept_until_the_character_changes(self):
        card = self.open("Bram")
        self.finish()
        timed = card.trip.legs
        self.panel.close_drawer()
        choice = card.choice
        self.panel.open_quest(6607, choice, "Bram")
        with patch("forever_app.maps.travel.plan", side_effect=AssertionError("already timed")):
            self.latest()
        self.assertIs(self.panel.atlas_widgets[-1].trip.legs, timed)
        self.panel.close_drawer()
        self.app.by_name["Bram"] = dict(level=60)
        self.panel.open_quest(6607, choice, "Bram")
        self.latest()
        self.assertIsNot(self.panel.atlas_widgets[-1].trip.legs, timed)

    def test_a_hearthstone_is_spent_once(self):
        self.app.by_name["Bram"].update(bags={6948: 1}, bind="Menethil Harbor")
        card = self.open("Bram")
        self.finish()
        stops = card.trip.trip.stops
        casts = [leg for s in stops for leg in s.route["legs"] if leg["kind"] == "teleport"]
        self.assertEqual(len(casts), 1)
