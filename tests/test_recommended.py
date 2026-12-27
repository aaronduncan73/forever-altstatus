"""Packaged map guards and disposable personal copies, without game files."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from forever_app.dungeons import dungeonshare, recommended as rec, routeorder
from forever_app.saved import addonsource
from forever_app.dungeons.tab_dungeons import DungeonTab
from tools import make_routes


class Recommended(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.name = routeorder.SITE
        self.file = self.home / "floor.png"
        self.file.write_bytes(b"Ada")
        self.reader = Mock()
        self.reader.source.return_value = self.reader.main_source.return_value = "journal"
        self.reader.wants_game.return_value = False
        self.floor = dict(file=self.file, right=1, bottom=1, label="Bram")
        self.reader.floors.return_value = [self.floor]
        self.reader.floor_image.return_value.size = (640, 480)
        self.pin = dict(name="Ada", floor=1, x=.55, y=.361)
        self.reader.markers.return_value = {"bosses": [self.pin]}
        self.path = [[.886, .258], [.8, .31], [.555, .361], [.301, .494],
                     [.087, .415], [.326, .686], [.886, .258]]
        notes = {self.name: dict(routes={"1": self.path}, active_route="Ada", general="Bram")}
        self.doc = make_routes.export(self.reader, notes, self.name, "Ada", "Community walk")
        self.dest = self.home / (addonsource.picture_slug(self.name) + ".json")
        dungeonshare.write(self.dest, self.doc, rec.validate)
        root = patch.object(rec, "ROOT", self.home)
        root.start()
        self.addCleanup(root.stop)

    def test_signature_and_legacy_fallback(self):
        stops = [(x, y, n) for (x, y), n in zip(self.path[:1]+self.path[2:],
                                                ["Entrance", *routeorder.LOOP, "Entrance"])]
        self.assertEqual(rec.match(self.reader, self.name)[0], self.doc)
        self.assertEqual(rec.estimate(self.reader, self.name, 1, stops)[0][0][1], (.8, .31))
        self.pin["x"] += .02
        self.assertIsNone(rec.match(self.reader, self.name)[0])
        self.assertEqual(rec.estimate(self.reader, self.name, 1, stops),
                         routeorder.recorded(self.name, "journal", 1, stops))
        self.pin["x"] = .55
        self.reader.source.return_value = "atlas"
        self.assertIsNone(rec.match(self.reader, self.name)[0])
        self.reader.source.return_value = "journal"
        self.floor["label"] = "Ada"
        self.assertIsNone(rec.match(self.reader, self.name)[0])
        self.floor["label"] = "Bram"
        self.reader.floor_image.return_value.size = (641, 480)
        self.assertIsNone(rec.match(self.reader, self.name)[0])

    def test_read_only_and_copy_is_independent(self):
        tab = DungeonTab(Mock(), None)
        e = dict(name=self.name)
        tab.book.the_journal = lambda: self.reader
        tab.index.picked_entry = lambda: e
        tab.book.saved_notes = {self.name: {"general": "Ada"}}
        tab.book.flush_notes = lambda: True
        tab.routes.dj_edit = Mock()
        tab.routes.dj_edit.get.return_value = True
        tab.routes.draw_map = tab.book.store_notes = Mock()
        tab.routes.map_state = {"personal": (self.name, "journal", None)}
        self.assertFalse(tab.routes.selected_personal(e))
        tab.routes.map_undo()
        tab.routes.reset_route()
        self.assertFalse(tab.book.store_notes.called)
        tab.routes.copy_recommended()
        self.assertTrue(tab.routes.selected_personal(e))
        tab.routes.own_route(self.name, 1).pop()
        self.assertEqual(rec.match(self.reader, self.name)[0], self.doc)
        self.assertEqual(tab.book.note_entry(self.name)["general"], "Ada")

    def test_check_rejects_invalid_file(self):
        make_routes.check(self.home)
        broken = deepcopy(self.doc)
        broken["header"]["author"] = ""
        with self.assertRaises(ValueError):
            rec.validate(broken)
        self.dest.write_text("{}")
        with self.assertRaises(ValueError):
            make_routes.check(self.home)
        self.assertIsNone(rec.match(self.reader, self.name)[0])
