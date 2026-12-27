"""Item details from Wowhead: kept when something else fails, and read again when old."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from forever_app.online import wowhead

PICTURE = b"\xff\xd8picture\xff\xd9"


class ItemCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.icons = self.root / "icons"
        patcher = patch.multiple(wowhead, CACHE_FILE=str(self.root / "items.json"), ICON_DIR=str(self.icons),
                                 THROTTLE=0, _get=self.answer)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.asked, self.broken, self.armour = [], {}, 10

    def answer(self, url, binary=False):
        if binary:
            return PICTURE
        item = int(url.split("/item/")[1].split("?")[0])
        self.asked.append(item)
        if item in self.broken:
            raise self.broken[item]
        return json.dumps({"name": f"Item {item}", "quality": 2, "icon": f"icon_{item}",
                           "tooltip": f"Item {item}<br>{self.armour} Armor"})

    def test_a_folder_that_refuses_icons_costs_only_the_icons(self):
        self.icons.write_text("a file where the folder should be")
        self.assertEqual(wowhead.prime([1, 2, 3]), (3, 0, 0))
        self.assertEqual(set(wowhead.load_cache()), {"1", "2", "3"})

    def test_what_was_fetched_is_kept_when_a_caller_fails(self):
        def fail(*_):
            raise RuntimeError("window closed")
        with self.assertRaises(RuntimeError):
            wowhead.prime([1, 2], on_item=fail)
        # The first failure can stop the second download before it starts.
        self.assertIn(1, self.asked)
        self.assertEqual(set(wowhead.load_cache()), {str(item) for item in self.asked})

    def test_a_picture_cut_short_is_downloaded_again(self):
        wowhead.prime([1])
        path = self.icons / "icon_1.jpg"
        path.write_bytes(PICTURE[:5])
        wowhead.prime([1])
        self.assertEqual(path.read_bytes(), PICTURE)
        self.assertEqual(self.asked, [1])
        self.assertEqual([p.name for p in self.icons.iterdir()], ["icon_1.jpg"])

    def test_old_details_are_read_again_oldest_first(self):
        day, now = 86400, 1_800_000_000
        cache = {"1": {"read": now - 40 * day}, "2": {}, "3": {"read": now - day}, "4": {},
                 "5": {"read": now - 90 * day, "tried": now - day}, "note": {}}
        self.assertEqual(wowhead.aged(cache, {4}, now), [4, 2, 1])

    def test_a_refresh_replaces_details_and_keeps_them_without_an_answer(self):
        wowhead.prime([1, 2, 3])
        self.armour = 12
        self.broken = {2: urllib.error.HTTPError("", 404, "gone", {}, None)}
        self.assertEqual(wowhead.refresh([1, 2]), (1, 1, True))
        cache = wowhead.load_cache()
        self.assertIn("12 Armor", cache["1"]["lines"])
        self.assertIn("10 Armor", cache["2"]["lines"])
        self.assertIn("tried", cache["2"])
        self.broken = {1: urllib.error.URLError("offline")}
        self.assertEqual(wowhead.refresh([1, 3]), (0, 1, False))        # stops at once
        self.assertEqual(wowhead.load_cache(), cache)

    def test_a_cache_of_the_wrong_shape_is_an_empty_one(self):
        for text, kept in (("[1, 2]", {}), ('"x"', {}), ('{"1": {"name": "Ore"}, "2": 5}', {"1": {"name": "Ore"}})):
            Path(wowhead.CACHE_FILE).write_text(text)
            self.assertEqual(wowhead.load_cache(), kept)

    def test_only_an_icon_name_becomes_a_file_name(self):
        for bad in ("../../outside", "a/b", "c:\\x", "", None, 5):
            self.assertEqual(wowhead.icon_name(bad), "")
            self.assertIsNone(wowhead.ensure_icon(bad))
        self.assertEqual(wowhead.icon_name("inv_glove_leather-1.2"), "inv_glove_leather-1.2")

    def test_an_answer_without_a_name_is_not_kept_and_still_counts_as_progress(self):
        steps = []
        with patch.object(wowhead, "_get", lambda *_a, **_k: '{"name": ""}'):
            self.assertEqual(wowhead.prime([1, 2], progress=lambda *step: steps.append(step)), (0, 2, 0))
        self.assertEqual(sorted(step[0] for step in steps), [1, 2])
        self.assertEqual(wowhead.load_cache(), {})
