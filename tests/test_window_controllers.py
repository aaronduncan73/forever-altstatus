"""Regression checks at the controller boundaries. No game files or display needed."""
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from artworkui import ArtworkLoader
from floorrender import FloorRender
from forever_ui.visits import Visits
from gearresults import GearResults
from outdoorview import OutdoorRequest, OutdoorView
from tab_dungeons import DungeonTab
from tab_market import MarketTab


def instance_tab():
    tab = MagicMock()
    tab.app.settings = {}
    tab.app.layout.px.side_effect = int
    tab.routes.map_state = {}
    tab.strategy.floor_bar.winfo_width.return_value = 800
    tab.index.picked_entry.return_value = {"name": "Example", "fdj": True}
    tab.dj_pages.select.return_value = str(tab.routes.dj_map_page)
    for canvas in (tab.routes.dj_map, tab.strategy.strategy_map):
        canvas.boss_bindings = []
        canvas.winfo_width.return_value = 400
        canvas.winfo_height.return_value = 300
        canvas.tag_bind.side_effect = lambda tag, event, action: action
    tab.book.route_entry.return_value = {}
    tab.routes.current_floor.return_value = 1
    tab.routes.default_source.get.return_value = "Journal"
    tab.routes.own_route.return_value = []
    tab.strategy.encounters.return_value = {"Boss": {"rare": False, "loot": [], "level": 20}}
    journal = tab.book.the_journal.return_value
    journal.source.return_value = "journal"
    journal.wants_game.return_value = False
    journal.floors.return_value = [{}]
    journal.floor_image.return_value = None
    journal.itinerary.return_value = [
        dict(floor=1, boss="Boss", points=[(0, 0), (.5, .5)], instruction="Turn left")]
    journal.markers.return_value = dict(
        bosses=[dict(floor=1, name="Boss", x=.5, y=.5)],
        transitions=[dict(floor=1, to=2, x=.2, y=.4)])
    return tab


@patch("floorrender.journal.own_picture", return_value=None)
class Floors(unittest.TestCase):
    def test_repaint_releases_old_callbacks_and_keeps_route(self, _picture):
        tab = instance_tab()
        with patch("floorrender.strategies.boss_order", return_value=["Boss"]):
            FloorRender(tab).draw()
            first = tab.routes.dj_map.boss_bindings
            self.assertEqual(len(first), 3)
            FloorRender(tab).draw()
        self.assertEqual(tab.routes.map_state["markers"], ["Boss"])
        self.assertEqual(tab.routes.dj_map.create_rectangle.call_count, 2)
        self.assertEqual(tab.routes.dj_map.create_line.call_count, 4)
        self.assertEqual(tab.routes.dj_map.create_line.call_args.args, (0, 0, 200, 150))
        self.assertIsNone(tab.routes.map_state["box"])
        self.assertEqual(tab.routes.dj_map.tag_unbind.call_count, 3)
        for previous in first:
            tab.routes.dj_map.tag_unbind.assert_any_call(*previous)
        handlers = {event: fn for _, event, fn in tab.routes.dj_map.boss_bindings}
        handlers["<Button-1>"](None)
        tab.strategy.pick_boss_from_map.assert_called_once_with("Boss", False)
        handlers["<Enter>"](None)
        tab.app.tooltip.show.assert_called_once_with(None, ["Boss", "Level 20"])

    def test_strategy_does_not_clear_other_canvas(self, _picture):
        tab = instance_tab()
        tab.dj_pages.select.return_value = str(tab.strategy.strategy_page)
        tab.strategy.refresh_strategy_list.return_value = {"Boss": (1, tab.strategy.encounters()["Boss"])}
        tab.app.settings = {"map_layers": {"instance": {"route": False}}}
        pins = tab.book.the_journal().markers()["bosses"]
        with patch("floorrender.strategies.map_bosses", return_value=pins):
            FloorRender(tab).draw()
        tab.strategy.strategy_map.create_line.assert_not_called()
        tab.routes.dj_map.delete.assert_not_called()
        self.assertEqual(tab.routes.map_state["markers"], ["Boss"])
        tab.strategy.strategy_map.boss_bindings[0][2](None)
        tab.strategy.pick_boss_from_map.assert_called_once_with("Boss", True)

    def test_missing_journal_clears_previous_selection(self, _picture):
        tab = instance_tab()
        tab.book.the_journal.return_value = None
        tab.routes.map_state.update(markers=["Old"], box=(1, 2, 3, 4))
        FloorRender(tab).draw()
        self.assertIsNone(tab.routes.map_state["box"])
        self.assertEqual(tab.routes.map_state["markers"], [])
        tab.routes.dj_edit.set.assert_called_with(False)
        tab.routes.route_export.state.assert_called_with(["disabled"])


class JournalSelection(unittest.TestCase):
    def test_source_tracks_notes_after_account_refresh(self):
        tab = DungeonTab(MagicMock(), None)
        tab.book.saved_notes = {"Example": {"map_source": "game"}}
        with patch("journal.find", return_value="folder"), patch("journal.Journal") as reader:
            journal = tab.book.the_journal()
            self.assertEqual(journal.chosen.get("Example"), "game")
            tab.book.saved_notes = {"Example": {"map_source": "own"}}
            self.assertEqual(tab.book.the_journal().chosen.get("Example"), "own")
            reader.assert_called_once_with("folder")
            tab.app.zones_tab.apply_map_prefer.assert_called_once_with(journal)


class Market(unittest.TestCase):
    def test_selling_row_excludes_uncertain_stock_from_value(self):
        tab = MarketTab(SimpleNamespace(market={10: {"m": 50}}), None)
        tab.market_tab = MagicMock()
        tab.market_tab.add.return_value = "row"
        tab.market_rows = {}
        holding = dict(name="Silk", who={"Ada": 6}, count=4, unknown=2)
        with patch("forever_altstatus.market.prices.usual_price", return_value=50), \
                patch.object(tab, "sell_prices", return_value={}):
            total = tab._holding_row(10, holding)
        cells, sort = tab.market_tab.add.call_args.args
        self.assertEqual(cells[1], "4 +2?")
        self.assertEqual((sort["Count"], sort["Total"], total), (4, 200, 200))
        self.assertEqual(tab.market_rows["row"], (10, None))

    def test_craft_filter_and_profit_sign(self):
        tab = MarketTab(None, None)
        tab.market_profitable = MagicMock()
        tab.market_profitable.get.return_value = True
        row = dict(item=1, recipe="Elixir", profit=-25)
        with patch.object(tab, "market_name", return_value="item 1"):
            self.assertIsNone(tab._matching_craft(row, ""))
            tab.market_profitable.get.return_value = False
            self.assertEqual(tab._matching_craft(row, ""), "Elixir")
        self.assertEqual(tab._profit_text(-25), "-" + tab._profit_text(25))
        self.assertEqual(tab._profit_text(None), "?")

    def test_views_choose_columns_and_sort_order_together(self):
        tab = MarketTab(MagicMock(), None)
        tab._build_columns()
        expected = ("Profit", "Total", "Gain each", "Saving each", "Profit each")
        views = ("Crafting profit", "Selling", "Below sell-to-vendor price",
                 "Below buy-from-vendor price", "Above vendor price")
        for view, key in zip(views, expected):
            with self.subTest(view=view):
                columns, sort = tab._view_layout(view)
                self.assertEqual(key, sort)
                self.assertIn(sort, columns[0])

    def test_only_known_unbound_copies_have_a_sale_value(self):
        item = dict(id=12, character="Ada", item="Cloth", count=6, bound=2, unknown=1)
        app = SimpleNamespace(market={12: {}}, items=[
            item, dict(item, id=13), dict(item, character="Ben")])
        tab = MarketTab(app, None)
        held, bound, unknown, unpriced = tab._sellable({"Ada"}, "")
        self.assertEqual((bound, unknown, unpriced), (4, 2, 1))
        self.assertEqual(held[12]["count"], 3)
        self.assertEqual(held[12]["unknown"], 1)
        self.assertEqual(held[12]["who"], {"Ada": 4})


class WindowIsolation(unittest.TestCase):
    def test_missing_wowhead_still_builds_data_menu(self):
        app = MagicMock()
        with patch("artworkui.wowhead", None):
            ArtworkLoader(app, None).build()
        self.assertTrue(callable(app.downloads.toggle_auto))
        names = [call.args[1] for call in app.commands.menu.call_args_list]
        self.assertIn("no_wowhead", names)
        self.assertNotIn("auto", names)

    def test_old_outdoor_result_cannot_repaint_a_new_visit(self):
        tab = MagicMock()
        request = OutdoorRequest(tab)
        pages = Visits()
        request.visit = pages.begin()
        request.text = MagicMock()
        request.addons = request.who = request.instance = request.follow = request.stop = None
        request.zone, request.width = "Example", 600
        view = OutdoorView(request, False)
        self.assertTrue(view.active())
        pages.begin()
        self.assertFalse(view.active())
        view.show(None, False)
        tab.app.panel.rich_text.assert_not_called()

    def test_second_role_keeps_first_role_results_unchanged(self):
        first = [dict(item=1, slot_id=7, gain=4)]
        extra = dict(item=2, slot_id=7, gain=3)
        second = ([dict(first[0], gain=6), extra], [], "now")
        tab = GearResults()
        tab.planner = {"results": {("Ada", "Tank", 2): second}}
        _, scores, rows = tab._second_role("Ada", "Tank", 2, first)
        self.assertEqual(len(first), 1)
        self.assertEqual(rows[1], dict(extra, second_only=True))
        self.assertNotIn("second_only", extra)
        self.assertEqual(scores[(1, 7)], 6)
