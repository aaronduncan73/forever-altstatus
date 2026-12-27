"""Links between tabs: they land on the right page, keep filters and lead back."""
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from forever_app.maps import maplayers
from forever_app.window.tablinks import TabLinks
from tests.test_map_visits import CELLAR, RAID, InstanceWindow

DROP = dict(kind="dungeon", name=CELLAR, boss="Rat King", chance=20, levels=(12, 12, 18))
QUEST = dict(kind="quest", id=20, name="Blackrock Menace", level=21, zone="Redridge Mountains")


def upgrade(item, slot, slot_id, gain, source):
    info = {"random": False, "dps": 0, "speed": 0, "type": "Cloth", "stats": {"int": 9}, "req": 18}
    return dict(item=item, slot=slot, slot_id=slot_id, gain=gain, raw_gain=gain, pct=None, info=info, base=0,
                replaces_info=None, replaces_random=False, best=True, sources=[source])


class NameTests(unittest.TestCase):
    def links(self, *entries):
        tab = Mock()
        tab.index.dungeon_list.return_value = [e for e in entries if not e.get("raid")]
        tab.index.raid_list.return_value = [e for e in entries if e.get("raid")]
        tab.loot.bosses_of.side_effect = lambda e: [{"name": b} for b in e.get("bosses", ())]
        return TabLinks(Mock(), Mock(), Mock(), tab, Mock())

    def test_a_boss_picks_the_wing(self):
        links = self.links({"name": "Stone Hall: East", "bosses": ["Ann"]}, {"name": "Stone Hall: West", "bosses": ["Bo"]})
        self.assertEqual(links.find("Stone Hall", boss="Bo")["name"], "Stone Hall: West")
        self.assertEqual(links.find("Stone Hall")["name"], "Stone Hall: East")
        self.assertIsNone(links.find("Stone Hall", raid=True))
        self.assertIsNone(links.find("Elsewhere"))

    def test_only_known_names_are_links(self):
        links = self.links({"name": CELLAR})
        self.assertEqual(len(links.instance("a", CELLAR)), 3)
        self.assertEqual(links.instance("a", "Elsewhere", "dim"), ("a", "dim"))
        self.assertEqual(links.place("x", "Nowhere"), ("x", ""))
        self.assertEqual(links.place("x", "Duskwood")[2][1].func, links.open_zone)
        self.assertEqual(links.source("Crafted", {"kind": "crafted"}, "Ada"), ("Crafted", ""))

    def test_the_list_is_read_again_when_its_data_changes(self):
        links = self.links({"name": CELLAR})
        links.find(CELLAR), links.find(CELLAR)
        self.assertEqual(links.dungeons.index.dungeon_list.call_count, 1)
        links.app.reference.loot = object()
        links.find(CELLAR)
        self.assertEqual(links.dungeons.index.dungeon_list.call_count, 2)

    def test_entrance_under_the_pointer(self):
        image = SimpleNamespace(info={"instances": [(50, 50, CELLAR, False), (56, 50, RAID, True)]})
        self.assertEqual(maplayers.entrance(image, 51, 50), (CELLAR, False))
        self.assertEqual(maplayers.entrance(image, 57, 51), (RAID, True))
        self.assertIsNone(maplayers.entrance(image, 90, 50))


class LinkWindow(InstanceWindow):
    """The real window with one dungeon, one raid and two upgrades."""

    def setUp(self):
        super().setUp()
        (self.sv / "ForeverAltStatus.lua").write_text(
            "ForeverAltStatusDB = {chars={Ada={level=24,completed={[1]=true},quests={[20]=0}}}}")

    def linked(self, check):
        def run(ui, tab):
            app = ui.app
            app.by_name["Ada"].update(level=24, race="Human", **{"class": "Mage"})
            rows = [upgrade(2042, "Head", 1, 12.0, DROP), upgrade(1998, "Back", 15, 5.0, QUEST)]
            app.gear_tab.planner.results["Ada", app.gear_tab.role_for("Ada", "Mage"), app.gear_tab.levels_ahead()] = rows, [], "now"
            ui.notebook.select(ui.zones.zone_frame)
            with patch("forever_app.program.background.Thread", InlineThread):
                ui.zones.show_zones("Ada")
            app.root.update()
            app.commands.run("tab:Equipment", "Ada")
            app.root.update()
            check(ui, tab)
        self.window(run)

    def tab(self, ui):
        ui.app.root.update()
        return ui.notebook.tab(ui.notebook.select(), "text")

    def follow(self, ui, text):
        """Click a link in the details panel by its words."""
        panel = ui.details.drawer_text
        for tag, target in panel.rich_links.targets.items():
            if text in panel.get(*panel.tag_ranges(tag)[:2]):
                ui.app.panel.open_link(target)
                ui.app.root.update()
                return
        self.fail("no link says " + text)

    def back(self, ui):
        self.assertTrue(ui.details.alert_back.winfo_manager())
        ui.details.alert_back.invoke()
        ui.app.root.update()

    def test_upgrade_opens_the_boss_and_back_restores_the_panel(self):
        def check(ui, tab):
            tab.index.dungeon_only.set(True)
            tab.index.dj_search.set("nothing like it")
            iid = next(i for i, d in ui.equipment.upgrade_details.items() if d[0]["item"] == 2042)
            ui.equipment.open_upgrade(iid)
            before = ui.details.drawer_text.get("1.0", "end")
            self.follow(ui, "Rat King")
            self.assertEqual(self.tab(ui), "Dungeons")
            self.assertEqual((tab.dungeon_state["picked"], tab.dungeon_state["boss"]), (CELLAR, "Rat King"))
            self.assertEqual(tab.dj_pages.select(), str(tab.loot.dj_boss_page))
            self.assertEqual(tab.index.dj_who.get(), "Ada")
            self.assertFalse(ui.app.panel.nav["open"])
            self.assertEqual((tab.index.dj_search.get(), tab.index.dungeon_only.get()), ("nothing like it", True))
            self.assertEqual(ui.details.alert_back.cget("text"), "‹  Back to Equipment")
            self.back(ui)
            self.assertEqual(self.tab(ui), "Equipment")
            self.assertEqual(ui.details.drawer_text.get("1.0", "end"), before)
            self.assertFalse(ui.details.alert_back.winfo_manager())
            tab.index.dj_search.set("still nothing")          # a filter you change applies to the linked dungeon too
            self.assertFalse(tab.index.dungeon_rows)
        self.linked(check)

    def test_where_to_go(self):
        def check(ui, tab):
            places = {p["name"]: iid for iid, p in ui.equipment.place_rows.items()}
            ui.equipment.open_place_row(places[CELLAR])
            self.assertEqual(self.tab(ui), "Equipment")     # one click keeps the list
            self.follow(ui, CELLAR)
            self.assertEqual((self.tab(ui), tab.dj_pages.select()), ("Dungeons", str(tab.loot.dj_up.frame)))
            self.back(ui)
            self.double_click(ui, places[CELLAR])
            self.assertEqual(self.tab(ui), "Dungeons")
            self.assertFalse(ui.app.panel.nav["open"])
            self.back(ui)
            zone = next(iid for iid, p in ui.equipment.place_rows.items() if p["kind"] == "zone")
            self.double_click(ui, zone)
            self.assertEqual(self.tab(ui), "Zones")
            self.assertEqual(ui.zones.selected_zone_row()[0]["zone"], "Redridge Mountains")
            ui.zones.show_zones("Ada")                      # the upgrade check fills the table again
            self.assertEqual(ui.zones.selected_zone_row()[0]["zone"], "Redridge Mountains")
            self.assertEqual([m[0] for m in ui.equipment.place_menu(places[CELLAR])], ["Details", "Open " + CELLAR])
        self.linked(check)

    def double_click(self, ui, iid):
        tree = ui.equipment.places_tab.tree
        tree.see(iid)
        ui.app.root.update()
        x, y, _, height = tree.bbox(iid)
        # Well after the last one: in a low window both rows can scroll to the same spot, and quick clicks there add up.
        self.clock = getattr(self, "clock", 0) + 5000
        for at in (self.clock, self.clock + 100):
            for event in ("<ButtonPress-1>", "<ButtonRelease-1>"):
                tree.event_generate(event, x=x + 5, y=y + height // 2, time=at)
        ui.app.root.update()

    def test_links_inside_the_dungeons_tab_lead_back_in_turn(self):
        def check(ui, tab):
            links = ui.app.links
            links.open_dungeon(CELLAR, who="Ada", boss="Rat King")
            links.open_dungeon(RAID)
            self.assertEqual((self.tab(ui), tab.dungeon_state["picked"]), ("Raids", RAID))
            self.assertEqual(ui.details.alert_back.cget("text"), "‹  Back to " + CELLAR)
            self.back(ui)
            self.assertEqual((self.tab(ui), tab.dungeon_state["picked"], tab.dungeon_state["boss"]),
                             ("Dungeons", CELLAR, "Rat King"))
            self.assertEqual(tab.dj_pages.select(), str(tab.loot.dj_boss_page))
            self.back(ui)
            self.assertEqual(self.tab(ui), "Equipment")
        self.linked(check)

    def test_quest_and_missing_zone(self):
        def check(ui, _tab):
            ui.app.panel.open_quest(20, who="Ada")
            self.follow(ui, "Redridge Mountains")
            self.assertEqual(ui.zones.selected_zone_row()[0]["zone"], "Redridge Mountains")
            self.back(ui)
            self.assertEqual(ui.app.panel.nav["stack"][-1][0][:2], ("quest", 20))
            ui.app.links.open_zone("Moonglade", "Ada")
            self.assertIn("no quests left in Moonglade", ui.status.cget("text"))
            ui.app.links.open_dungeon("Elsewhere")
            self.assertIn("Elsewhere", ui.status.cget("text"))
        self.linked(check)


    def test_entrance_and_quests_on_a_zone_map(self):
        def check(ui, tab):
            app = ui.app
            ui.notebook.select(ui.zones.zone_frame)
            app.root.update()
            del app.zones_tab.map_task, app.zones_tab.request_map          # the real ones: this map is drawn
            app.zones_tab.open_outdoor(zone="Dustwallow Marsh", who="Ada")
            canvas = self.map_shown(ui)
            app.fills.again(tab.dungeon_frame)
            with patch.object(tab.index, "raid_list", return_value=[{**self.raid(tab), "name": "Onyxia's Lair"}]):
                x, y = next((a, b) for a, b, name, _ in self.image["instances"] if name == "Onyxia's Lair")
                canvas.event_generate("<Button-1>", x=x, y=y)
                app.root.update()
                self.assertEqual((self.tab(ui), tab.dungeon_state["picked"]), ("Raids", "Onyxia's Lair"))
                self.back(ui)
            self.assertEqual(self.tab(ui), "Zones")
            app.zones_tab.open_outdoor(zone="Redridge Mountains", who="Ada")
            self.map_shown(ui)
            self.follow(ui, "Quests in this zone")
            self.assertTrue(app.panel.nav["open"])                # the list is beside the map
            self.assertEqual(ui.zones.selected_zone_row()[0]["zone"], "Redridge Mountains")

        from forever_app.maps import zoneart
        paint = zoneart.paint

        def painted(*args):
            image = paint(*args)
            self.image = image.info
            return image
        with patch.object(zoneart, "paint", painted):
            self.linked(check)

    def raid(self, tab):
        return next(e for e in tab.index.raid_list() if e["name"] == RAID)

    def map_shown(self, ui):
        """Wait for the zone's data and its picture."""
        limit = time.monotonic() + 20
        while time.monotonic() < limit:
            ui.app.root.update()
            found = self.canvases(ui.details.drawer_text)
            if found:
                return found[0]
            time.sleep(.01)
        self.fail("no map")

    def canvases(self, widget):
        found = [widget] if widget.winfo_class() == "Canvas" else []
        return found + [c for child in widget.winfo_children() for c in self.canvases(child)]


class UpgradeClickTests(LinkWindow):
    """Dungeons > Upgrades, with items whose Wowhead tooltips have been fetched."""

    def click(self, ui, table, row):
        tree = table.tree
        tree.see(row)
        ui.app.root.update()
        x, y, _w, _h = tree.bbox(row)
        for event in ("<Button-1>", "<ButtonRelease-1>"):
            tree.event_generate(event, x=x + 20, y=y + 5)
        ui.app.root.update()

    def test_a_click_opens_the_item_beside_what_is_worn(self):
        def check(ui, tab):
            app, d = ui.app, ui.dungeons
            app.equipment["Ada"] = {"slots": {1: dict(item_id=5002, name="Cap", quality=1, enchant=None)}}
            app.links.open_dungeon(CELLAR, who="Ada", page="upgrades")
            end = time.monotonic() + 20
            while d.loot.checking(CELLAR) and time.monotonic() < end:      # its own answer: nothing here
                app.root.update()
            d.loot.dj_scored[CELLAR] = {"Ada": {5001: {1: upgrade(5001, "Head", 1, 12.0, DROP)}}}
            d.loot.dj_fits[CELLAR] = {"Ada": {5001: 12.0}}
            d.index.fill_dungeons(requested=CELLAR)
            app.root.update()
            app.panel.close_drawer()
            app.gear_tab.art["cache"] = {
                "5001": {"name": "Hood", "quality": 2, "lines": ["Hood", "Head", "Durability 30 / 30Sell Price: 1 64"]},
                "5002": {"name": "Cap", "quality": 1, "lines": ["Cap", "Sell Price: 2 3 4Dropped by a rat"]}}
            self.click(ui, d.loot.dj_up, d.loot.dj_up.tree.get_children()[0])
            self.assertTrue(app.panel.nav["open"])
            shown = ui.details.drawer_text.get("1.0", "end")
            for words in ("Sell price: 1s 64c", "Worn now", "Dropped by a rat", "Comparison"):
                self.assertIn(words, shown)
        self.linked(check)


class InlineThread:
    def __init__(self, target, args=(), kwargs=None, **_options):
        self.start = lambda: target(*args, **(kwargs or {}))


# Only the new checks: the base class runs its own in test_map_visits.
for name in [n for n in dir(InstanceWindow) if n.startswith("test_")]:
    setattr(LinkWindow, name, None)
for name in [n for n in vars(LinkWindow) if n.startswith("test_") and getattr(LinkWindow, n)]:
    setattr(UpgradeClickTests, name, None)
del InstanceWindow


if __name__ == "__main__":
    unittest.main()
