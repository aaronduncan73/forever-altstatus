"""Unexplored areas: joining the records to the map, and the shade."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from forever_app.legacy import legacydata
from forever_app.maps import exploration as ex, maplayers, outdoor, outdoorview, travel, zoneart
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_altstatus.maps.request import ZoneRequest
from tests.window_fixture import opened

try:
    from PIL import Image
except ImportError:
    Image = None

DUSKWOOD = 1431


class Joining(unittest.TestCase):
    def setUp(self):
        self.om = travel.OpenMap(None)
        self.areas = ex.areas(self.om)

    def test_every_area_has_its_own_criterion(self):
        places = [p for p in legacydata.catalogue()[0]["places"] if p["kind"] == "explore"]
        self.assertEqual(set(self.areas), {p["id"] for p in places})
        self.assertEqual(len(set(self.areas.values())), len(places))
        self.assertEqual(set(self.areas.values()), {(mid, name) for name, mid, _ in self.om.subzones})
        by_id = {p["id"]: p for p in places}
        two_names = {by_id[cid]["name"]: name for cid, (_, name) in self.areas.items()
                     if ex._plain(by_id[cid]["name"]) != ex._plain(name)}
        self.assertEqual(two_names, {
            "Ironforge": "Gates of Ironforge", "Terrace of Repose": "Whispering Gardens",
            "Grim Batol": "Dragonmaw Gates", "Moonglade": "Lake Elune'ara",
            "Twilight Base Camp": "Cenarion Hold"})
        for cid, (mid, _) in self.areas.items():
            self.assertEqual(by_id[cid]["zone"], mid)

    def test_records(self):
        cid = next(iter(self.areas))
        state = {"explored": {"Ada Stone": {cid: True, 5: False}, "Bram": {}, 7: {}}}
        self.assertEqual(ex.recorded(state, "Ada Stone"), {cid})
        self.assertNotIn(self.areas[cid], ex.unexplored(self.om, state, "Ada Stone"))
        self.assertEqual(ex.unexplored(self.om, state, "Bram"), frozenset(self.areas.values()))
        for damaged in (None, {}, {"explored": []}, state):
            self.assertIsNone(ex.unexplored(self.om, damaged, "Cyd"))
        both = dict(state, _local={}, _labels={"Bram": "Bram (Second)"})
        self.assertEqual(ex.recorded(both, "Bram (Second)"), set())     # two accounts in one list

    def test_summary(self):
        names = sorted(name for mid, name in self.areas.values() if mid == DUSKWOOD)
        left = frozenset({(DUSKWOOD, names[0]), (1429, "Elsewhere")})
        self.assertEqual(ex.summary(self.om, DUSKWOOD, left, "Ada"),
                         f"Ada has explored {len(names)-1} of {len(names)} areas. Left: {names[0]}.")
        self.assertTrue(ex.summary(self.om, DUSKWOOD, frozenset(), "Ada").endswith(f"{len(names)} areas."))
        self.assertNotIn("Left", ex.summary(self.om, DUSKWOOD, frozenset(self.areas.values()), "Ada"))
        self.assertIn("companion", ex.summary(self.om, DUSKWOOD, None, "Ada"))
        self.assertEqual(ex.summary(self.om, 1453, None, "Ada"), "")    # a capital has no areas


@unittest.skipUnless(Image, "Pillow")
class Shade(unittest.TestCase):
    def test_only_unexplored_ground_changes_and_the_layer_hides_it(self):
        om = travel.OpenMap(None)
        layers = frozenset({"unexplored"})
        grove = next(spot for name, mid, spot in om.subzones if (mid, name) == (DUSKWOOD, "Twilight Grove"))
        hill = next(spot for name, mid, spot in om.subzones if (mid, name) == (DUSKWOOD, "Raven Hill"))
        request = ZoneRequest(DUSKWOOD, 500, "clean", layers)
        sources = zoneart.Sources(None, om)
        plain = zoneart.draw(request, sources)
        left = frozenset({(DUSKWOOD, "Twilight Grove")})
        shaded = zoneart.draw(replace(request, unexplored=left), sources)

        def at(image, spot):
            _, south, east, north, west = image.info["bounds"]
            x, y = (west - spot[2]) / (west - east), (north - spot[1]) / (north - south)
            return image.convert("RGB").getpixel((round(x * image.width), round(y * image.height)))

        self.assertLess(sum(at(shaded, grove)), sum(at(plain, grove)) * .8)
        self.assertEqual(at(shaded, hill), at(plain, hill))
        hidden = zoneart.draw(replace(request, unexplored=left, layers=frozenset()), sources)
        self.assertEqual(hidden.tobytes(), zoneart.draw(replace(request, layers=frozenset()), sources).tobytes())

    def test_layer_can_be_switched_off(self):
        settings = {}
        self.assertIn("unexplored", maplayers.layers(settings, "outdoor"))
        maplayers.set_layer(settings, "outdoor", "unexplored", False)
        self.assertNotIn("unexplored", maplayers.layers(json.loads(json.dumps(settings)), "outdoor"))
        self.assertIn(DUSKWOOD, outdoor.ZONES)


@unittest.skipUnless(Image, "Pillow")
class Window(unittest.TestCase):
    def test_the_zone_map_says_what_is_left(self):
        opts = dict(setup_shown=True, auto_download=False, portraits=False, check_updates_on_start=False,
                    map_style="clean")
        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=tmp, SETTINGS_FILE=str(Path(tmp)/"settings.json"),
                               ROLES_FILE=str(Path(tmp)/"roles.json"), load_settings=lambda: opts), \
                patch.object(outdoorview.zoneart, "draw", wraps=zoneart.draw) as draw:
            (Path(tmp)/"DataStore_Characters.lua").write_text(
                'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092}}')
            with opened(self, tmp) as ui:
                app = ui.app
                done = {cid: True for cid, area in ex.areas(travel.OpenMap(None)).items()
                        if area != (DUSKWOOD, "Twilight Grove")}
                app.legacy_state = {"explored": {"Ada": done}}
                for layer, left in ((True, {(DUSKWOOD, "Twilight Grove")}), (False, set())):
                    maplayers.set_layer(app.settings, "outdoor", "unexplored", layer)
                    draw.reset_mock()
                    ui.zones.open_outdoor("Duskwood", who="Ada")
                    end = time.monotonic() + 10
                    while not draw.called and time.monotonic() < end:
                        app.root.update()
                        time.sleep(.01)
                    self.assertEqual(draw.call_args.args[0].unexplored, left)
                    text = app.panel.nav["stack"] and self.words(app.root)
                    self.assertEqual("Left: Twilight Grove." in text, layer)
                    app.panel.nav["stack"].pop()

    def words(self, widget):
        own = widget.get("1.0", "end") if widget.winfo_class() == "Text" else ""
        return own + "".join(map(self.words, widget.winfo_children()))


if __name__ == "__main__":
    unittest.main()
