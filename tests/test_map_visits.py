"""Map visits: late work, edits and saves always belong to the floor that was opened."""
from concurrent.futures import Future
from dataclasses import replace
from pathlib import Path
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_app.dungeons import dungeonshare, journal, strategies
from forever_app.maps import outdoor, travel, zoneart
from forever_app.program import ownfiles
from forever_app.window import theme
from forever_altstatus.maps.request import ArtworkCache, FloorRequest, Frame, ZoneRequest
from forever_ui.visits import Visit, Visits
from tests.window_fixture import opened
from forever_app.quests.zonemaps import ZoneMaps

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None

CELLAR, RAID = "Gloomy Cellar", "Barrow Deeps"
SETTINGS = dict(setup_shown=True, auto_download=False, check_updates_on_start=False, portraits=False)


class VisitTests(unittest.TestCase):
    def test_returning_to_the_same_place_is_a_new_visit(self):
        visits = Visits()
        released = Mock()
        first = visits.begin(subject="floor 1")
        first.on_end(released)
        second = visits.begin(subject="floor 1")
        self.assertIsNot(first, second)
        self.assertFalse(first.active())
        self.assertTrue(second.active())
        released.assert_called_once_with()
        first.end()
        released.assert_called_once_with()
        first.on_end(released)              # nothing can register after the end and leak
        self.assertEqual(released.call_count, 2)

    def test_refresh_makes_a_visit_inactive(self):
        epoch = [1]
        visit = Visit(lambda: epoch[0] == 1)
        self.assertTrue(visit.active())
        epoch[0] = 2
        self.assertFalse(visit.active())
        self.assertFalse(visit.ended)

    def test_ended_visits_cancel_queued_work_and_drop_late_results(self):
        jobs, timers = [], []

        def submit(run):
            jobs.append((Future(), run))
            return jobs[-1][0]

        maps = SimpleNamespace(map_worker=Mock(submit=submit),
                               app=SimpleNamespace(callbacks=Mock(after=lambda _ms, fn: timers.append(fn))))
        work, finished = Mock(return_value="picture"), Mock()
        queued, running, shown = Visit(), Visit(), Visit()
        for visit in (queued, running, shown):
            ZoneMaps.map_task(maps, work, finished, visit)
        queued.end()
        self.assertTrue(jobs[0][0].cancelled())
        self.assertIsNone(jobs[0][1]())     # already picked up by the worker, but not started
        work.assert_not_called()
        for future, run in jobs[1:]:
            future.set_running_or_notify_cancel()
            future.set_result(run())
        running.end()
        for check in timers[:]:
            check()
        finished.assert_called_once_with("picture")


class RequestTests(unittest.TestCase):
    def test_drawing_and_clicks_share_one_frame(self):
        frame = Frame.fit((800, 300), (400, 200))
        for point in ((0, 0), (.25, .75), (1, 1)):
            found = frame.locate(*frame.at(*point))
            self.assertAlmostEqual(found[0], point[0], places=2)
            self.assertAlmostEqual(found[1], point[1], places=2)
        self.assertIsNone(frame.locate(frame.left - 5, frame.top))

    def test_cache_keeps_the_latest_few(self):
        cache = ArtworkCache(2)
        cache.put("a", 1)
        cache.put("b", 2)
        self.assertEqual(cache.get("a"), 1)
        cache.put("c", 3)                   # drops b, the least recently used
        self.assertEqual([cache.get(k) for k in "abc"], [1, None, 3])
        cache.clear()
        self.assertEqual(len(cache), 0)

    def test_floor_request_knows_its_own_floor(self):
        shown = FloorRequest(CELLAR, "journal", 1, ("a",), "Left")
        self.assertTrue(shown.shows(CELLAR, "journal", 1))
        for other in ((RAID, "journal", 1), (CELLAR, "own", 1), (CELLAR, "journal", 2)):
            self.assertFalse(shown.shows(*other))
        # Routes are drawn over the picture, so they never decide which picture it is.
        self.assertEqual(shown.artwork, FloorRequest(CELLAR, "journal", 1, ("a",), "Right").artwork)


@unittest.skipUnless(Image, "needs Pillow")
class InstanceWindow(unittest.TestCase):
    """The real Dungeons and Raids tabs over a made-up journal with drawn corridors."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.sv = self.home / "game" / "WTF" / "Account" / "A" / "SavedVariables"
        self.sv.mkdir(parents=True)
        (self.sv / "DataStore_Characters.lua").write_text(
            'DataStore_Characters_Info = {{name="Ada",BaseInfo=3092,zone="Elwynn Forest"}}')
        addon = self.home / "game" / "Interface" / "AddOns" / "ForeverDungeonJournal"
        for sub in ("Data", "Core", "Media"):
            (addon / sub).mkdir(parents=True)
        (addon / "ForeverDungeonJournal.toc").write_text("## Title: Journal\n")
        (addon / "Data" / "Dungeons.lua").write_text("""local ADDON_NAME, FDJ = ...
FDJ.DB = { ["Gloomy Cellar"] = { level = "12-18", location = "", description = "", quests = {},
    bosses = { { name = "Big Rat", npcID = 1, loot = {} }, { name = "Rat King", npcID = 2, loot = {} } } } }
FDJ.ORDER = { "Gloomy Cellar" }
""")
        maps = []
        for name in (CELLAR, RAID):
            floors = []
            for n in (1, 2):
                picture = Image.new("RGB", (200, 200), (40, 30, 20 + n))
                ImageDraw.Draw(picture).rectangle((10, 90, 190, 110), fill=(220, 200, 160))
                stem = name.split()[1] + str(n)
                picture.save(addon / "Media" / (stem + ".tga"))
                floors.append('{ texture = "Interface\\\\AddOns\\\\ForeverDungeonJournal\\\\Media\\\\%s" }' % stem)
            first, second = ("Big Rat", "Rat King") if name == CELLAR else ("Chillhowl", "Khalith")
            maps.append('["%s"] = { floors = { %s }, entrance = { floor = 1, x = 0.1, y = 0.5, angle = 0 }, '
                        'bosses = { { name = "%s", x = 0.9, y = 0.5 }, { name = "%s", floor = 2, x = 0.8, y = 0.5 } } }'
                        % (name, ", ".join(floors), first, second))
        (addon / "Core" / "Journal.lua").write_text("FDJ.DUNGEON_MAPS = {\n%s,\n}\n" % ",\n".join(maps))

    def window(self, check):
        with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.multiple(ownfiles, HERE=str(self.home), ROLES_FILE=str(self.home / "roles.json"),
                               SETTINGS_FILE=str(self.home / "settings.json"),
                               load_settings=lambda: dict(SETTINGS)), \
                patch("forever_app.program.errlog.note"), opened(self, self.sv) as ui:
            ui.app.root.geometry("1300x850+0+0")
            tab = ui.dungeons
            self.queue = []
            # Hold traced routes until the test delivers them, as a slow computer would.
            tab.app.zones_tab.map_task = lambda work, done, visit=None: self.queue.append((work, done, visit))
            tab.app.zones_tab.request_map = lambda *_args, **_options: None
            check(ui, tab)

    def open(self, ui, tab, name, floor=1, raid=False):
        tab.open_dungeon_named(name, raid)
        ui.app.root.update()
        tab.dj_pages.select(tab.routes.dj_map_page)
        ui.app.root.update()
        self.floor(ui, tab, floor)

    def floor(self, ui, tab, number):
        tab.routes.dj_floor_pick.current(number - 1)
        tab.routes.draw_map()
        ui.app.root.update()

    def variant(self, tab, label):
        tab.routes.variant_pick.set(label)
        tab.routes.choose_variant()

    def new_route(self, tab, name):
        with patch("tkinter.simpledialog.askstring", return_value=name):
            tab.routes.choose_variant(True)

    def click(self, tab, x, y):
        left, top = tab.routes.map_state["box"].at(x, y)
        tab.routes.dj_edit.set(True)
        tab.routes.map_click(SimpleNamespace(x=round(left), y=round(top)))

    def deliver(self, item):
        work, done, visit = item
        result = work()
        if visit is None or visit.active():
            done(result)
        return result

    def test_floors_routes_and_late_results(self):
        def check(ui, tab):
            self.open(ui, tab, CELLAR)
            j = tab.book.the_journal()
            late = self.queue[-1]
            self.floor(ui, tab, 2)
            self.assertFalse(late[2].active())
            self.assertIsNone(self.deliver(late))       # the trace itself stops
            self.floor(ui, tab, 1)                      # back to the same floor: a new visit
            fresh = self.queue[-1]
            self.assertIsNot(fresh[2], late[2])
            self.assertNotIn((CELLAR, 1, "journal"), j._routes)
            self.deliver(fresh)
            self.assertTrue(j._routes[CELLAR, 1, "journal"])

            self.new_route(tab, "Left")
            self.click(tab, .25, .5)
            self.floor(ui, tab, 2)
            self.click(tab, .75, .5)
            self.new_route(tab, "Right")
            self.floor(ui, tab, 1)
            self.click(tab, .5, .5)
            routes = dungeonshare.variants(tab.book.note_entry(CELLAR))
            self.assertEqual({k: sorted(v) for k, v in routes.items()}, {"Left": ["1", "2"], "Right": ["1"]})
            self.assertIn("Personal: Left", tab.routes.variant_pick.cget("values"))

            # The picker already says floor 2 while floor 1 is still drawn.
            tab.routes.dj_floor_pick.current(1)
            self.click(tab, .9, .5)
            tab.routes.map_undo()
            self.assertEqual(dungeonshare.variants(tab.book.note_entry(CELLAR)), routes)
            tab.routes.draw_map()

            suggested = next(v for v in tab.routes.variant_pick.cget("values") if not v.startswith("Personal: "))
            self.variant(tab, suggested)
            self.assertIsNone(tab.routes.map_state["personal"])
            self.variant(tab, "Personal: Left")
            self.assertEqual(sorted(tab.book.note_entry(CELLAR)["routes"]), ["1", "2"])
            self.assertTrue(tab.book.flush_notes())

        self.window(check)
        saved = journal.load_notes(self.home, strict=True)[CELLAR]
        self.assertEqual(sorted(dungeonshare.variants(saved)), ["Left", "Right"])

    def test_dungeon_and_raid_keep_their_own_sets(self):
        def make(tab, name, title, text):
            def change(entry):
                strategies.create(entry, title)
                strategies.editable(entry).update(
                    general=text, bosses={"Chillhowl": {"summary": "Spread", "slots": {"Tank 1": "Face away"}}})
            tab.strategy.apply_strategy(name, tab.book.note_entry(name)["active_strategy"], change)

        def check(ui, tab):
            self.open(ui, tab, CELLAR)
            make(tab, CELLAR, "Careful", "Slow pulls")
            make(tab, CELLAR, "Fast", "Skip the rats")
            left = self.queue[-1]
            self.open(ui, tab, RAID, raid=True)
            self.assertFalse(left[2].active())
            make(tab, RAID, "Raid night", "Meet early")
            entry = tab.book.note_entry(RAID)
            strategies.assign(entry, "2026-12-22", "Raid night", "Chillhowl", "Tank 1", "Ada")
            tab.book.save_notes_soon()
            self.open(ui, tab, CELLAR)
            self.assertEqual(tab.book.note_entry(CELLAR)["active_strategy"], "Fast")
            self.assertEqual(strategies.active(CELLAR, tab.book.note_entry(CELLAR))["general"], "Skip the rats")
            self.open(ui, tab, RAID, raid=True)
            self.assertEqual(strategies.active(RAID, tab.book.note_entry(RAID))["general"], "Meet early")
            self.assertTrue(tab.book.flush_notes())

        self.window(check)
        saved = journal.load_notes(self.home, strict=True)
        self.assertLessEqual({"Careful", "Fast"}, set(saved[CELLAR]["strategies"]))
        self.assertIn("Ada", json.dumps(saved[RAID]))

    def test_the_picked_strategy_follows_to_the_next_dungeon(self):
        default = {"general": "Go in.", "bosses": {"Rat": "Hit it."}}

        def check(ui, tab):
            bar = tab.strategy.strategy_bar

            def pick(name):
                bar.pick.current(bar.keys.index(name))
                bar.choose()

            ui.app.settings.pop("first_strategy", None)
            tab.book.note_entry(CELLAR).update(strategies={"Personal": {}}, active_strategy="Personal")
            self.open(ui, tab, CELLAR)
            self.assertEqual(bar.key, "Default")
            self.assertEqual(tab.strategy.run_notes.mode, "map")
            pick("Personal")            # to write the first notes, so a redraw must not take it away
            tab.strategy.load_notes_for(tab.index.picked_entry())
            self.assertEqual(bar.key, "Personal")
            self.open(ui, tab, RAID, raid=True)
            self.assertEqual(bar.key, "Default")
            self.open(ui, tab, CELLAR)
            self.assertEqual(bar.key, "Default")
            tab.book.note_entry(RAID)["strategies"]["Personal"]["general"] = "Meet early"
            self.open(ui, tab, RAID, raid=True)
            self.assertEqual(bar.key, "Personal")
            pick("Default")
            self.assertEqual(ui.app.settings["first_strategy"], "Default")
            self.open(ui, tab, CELLAR)
            self.open(ui, tab, RAID, raid=True)
            self.assertEqual(bar.key, "Default")

        with patch("forever_app.dungeons.instanceref.default_strategy", side_effect=lambda _name: json.loads(json.dumps(default))):
            self.window(check)

    def test_route_import_can_be_retried_after_a_failed_write(self):
        def check(ui, tab):
            self.open(ui, tab, CELLAR)
            self.new_route(tab, "Mine")
            self.click(tab, .3, .5)
            self.assertTrue(tab.book.flush_notes())
            floors = tab.book.the_journal().floors(CELLAR)
            file = self.home / "friend.route.json"
            dungeonshare.write(file, dungeonshare.pack_route(
                CELLAR, {"active_route": "Friend", "routes": {"1": [[.2, .5], [.6, .5]]}}, floors),
                dungeonshare.validate_route)
            notes = self.home / journal.NOTES_FILE
            before, memory = notes.read_bytes(), json.dumps(tab.book.notes(), sort_keys=True)
            real, results = journal.save_notes, [OSError("locked"), None]

            def save_second_time(folder, data):
                error = results.pop(0)
                if error:
                    raise error
                return real(folder, data)

            with patch("forever_app.dungeons.dungeonroutes.filedialog.askopenfilename", return_value=str(file)), \
                    patch("forever_app.dungeons.dungeonroutes.messagebox") as ask:
                ask.askokcancel.return_value = True
                ask.askretrycancel.return_value = False
                with patch("forever_app.program.safefile.os.replace", side_effect=OSError(28, "No space left on device")):
                    tab.routes.exchange_route(False)
                self.assertIn("No space left", ask.askretrycancel.call_args.args[1])
                ask.showerror.assert_not_called()
                self.assertEqual(notes.read_bytes(), before)
                self.assertEqual(json.dumps(tab.book.notes(), sort_keys=True), memory)

                ask.askretrycancel.return_value = True
                with patch("forever_app.dungeons.journal.save_notes", side_effect=save_second_time):
                    tab.routes.exchange_route(False)
                self.assertFalse(results)
                saved = journal.load_notes(self.home, strict=True)[CELLAR]
                self.assertEqual(sorted(dungeonshare.variants(saved)), ["Friend", "Mine"])

                # An invalid file is a different problem, and retrying cannot help.
                file.write_text("{}")
                ask.reset_mock()
                tab.routes.exchange_route(False)
                ask.askretrycancel.assert_not_called()
                ask.showerror.assert_called_once()

        self.window(check)

    def test_strategy_preview_survives_a_failed_write(self):
        def check(ui, tab):
            self.open(ui, tab, CELLAR)
            tab.dj_pages.select(tab.strategy.strategy_page)
            ui.app.root.update()
            bar = tab.strategy.strategy_bar
            doc = dungeonshare.validate({
                "format": dungeonshare.FORMAT, "version": 2, "dungeon": CELLAR, "set": "Guild",
                "notes": {"general": "Mind the cheese"}, "routes": {}})
            bar.preview(doc, tab.routes.strategy_floors(tab.index.picked_entry()))
            accept = next(b for row in bar.panel.winfo_children() for b in row.winfo_children()
                          if b.winfo_class() == "TButton" and b.cget("text") == "Import")
            with patch("forever_app.dungeons.journal.save_notes", side_effect=OSError(28, "No space left on device")):
                accept.invoke()
            self.assertNotIn("Guild", tab.book.note_entry(CELLAR)["strategies"])
            self.assertIn("Nothing was changed", bar.error.cget("text"))
            self.assertTrue(accept.winfo_exists())
            accept.invoke()
            self.assertEqual(tab.book.note_entry(CELLAR)["active_strategy"], "Guild")
            self.assertFalse(bar.panel.winfo_children())

        self.window(check)


@unittest.skipUnless(Image, "needs Pillow")
class Providers(unittest.TestCase):
    def setUp(self):
        self.sources = zoneart.Sources(None, travel.OpenMap(None), None, ArtworkCache(4))
        self.request = ZoneRequest(outdoor.zone_id("Elwynn Forest"), 200, "drawn", frozenset())

    def provider(self, load, revision=lambda _sources: 1):
        added = zoneart.Provider(lambda _request, seen: seen.bounds, revision, load)
        return patch.dict(zoneart.PROVIDERS, drawn=added)

    def test_a_new_style_is_one_entry_and_layers_reuse_its_picture(self):
        revision = [1]
        load = Mock(side_effect=lambda _sources, request, _bounds: Image.new("RGB", (request.width, 150), "navy"))
        with self.provider(load, lambda _sources: revision[0]):
            plain = zoneart.draw(self.request, self.sources)
            layered = zoneart.draw(replace(self.request, layers=frozenset({"flights", "zones"})), self.sources)
            again = zoneart.draw(self.request, self.sources)
            self.assertEqual(plain.info["map_style"], "drawn")
            self.assertNotEqual(plain.tobytes(), layered.tobytes())
            self.assertEqual(plain.tobytes(), again.tobytes())      # overlays never touch the kept picture
            load.assert_called_once()
            revision[0] = 2                                         # the files changed
            zoneart.draw(self.request, self.sources)
            self.assertEqual(load.call_count, 2)

    def test_missing_or_broken_artwork_falls_back_to_clean(self):
        for load in (Mock(return_value=None), Mock(side_effect=ValueError)):
            with self.provider(load), patch("forever_app.program.errlog.note"):
                self.assertEqual(zoneart.draw(self.request, self.sources).info["map_style"], "clean")


if __name__ == "__main__":
    unittest.main()
