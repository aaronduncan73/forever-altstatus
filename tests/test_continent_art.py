"""Continent frames and cache reuse without a client installation."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from forever_app.maps import gamemaps, outdoor

try:
    from PIL import Image
except ImportError:
    Image = None


@unittest.skipUnless(Image, "Pillow required for map crops")
class ContinentArt(unittest.TestCase):
    def test_native_offset_aspect_and_cache_reuse(self):
        maps = object.__new__(gamemaps.Maps)
        maps.continent_bounds = {1415: (0, 0, 0, 80, 120)}
        maps.art, maps.sizes = {1415: 77}, {77: (120, 80)}
        maps.store, maps.base, maps.layers = Mock(), {77: {}}, {77: []}
        native = Image.new("RGBA", (120, 80), "red")
        native.paste("blue", (30, 20, 90, 60))
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                gamemaps, "stitch", return_value=native) as stitch:
            maps.cache = Path(tmp)
            for width in (60, 120):
                pic = maps.continent(0, (0, 20, 30, 60, 90), width)
                self.assertEqual(pic.size, (width, 2 * width // 3))
                self.assertEqual(pic.getpixel((2, 2)), (0, 0, 255, 255))
                self.assertEqual(pic.getpixel((width - 3, pic.height - 3)), (0, 0, 255, 255))
            stitch.assert_called_once()
            self.assertTrue((maps.cache / "zone-1415.png").is_file())

    def test_both_frames_exclude_ocean_and_reject_wrong_continent(self):
        maps = object.__new__(gamemaps.Maps)
        maps.continent_bounds = {mid: (c, *box)
                                 for c, (mid, *box) in gamemaps.CONTINENTS.items()}
        maps._picture = Mock(return_value=Image.new("RGBA", (1002, 668)))
        for c, mid in ((1, 1414), (0, 1415)):
            pic = maps.continent(c, outdoor.extent(c), 384)
            maps._picture.assert_called_with(mid)
            self.assertGreater(pic.height, pic.width)
            with self.assertRaises(ValueError):
                maps.continent(c, outdoor.extent(1-c), 384)
            with self.assertRaises(ValueError):
                maps.continent(c, (c, -20000, 0, 1000, 20), 384)
        maps.continent_bounds.clear()
        with self.assertRaises(KeyError):
            maps.continent(0, outdoor.extent(0), 384)
