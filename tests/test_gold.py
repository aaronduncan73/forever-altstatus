"""Gold to save up for something as it is typed, and everyone's gold together from before the first record."""
import datetime as dt
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from forever_app.saved import accounts
from forever_altstatus import savings
from forever_altstatus.market import watch
from forever_altstatus.saved import golddays, progress
from forever_altstatus.saved.golddays import Days, Total
from forever_app.characters import progressui
from forever_app.program import safefile
from tests import realistic

DAY = progress.DAY
FIRST = dt.date(2026, 12, 14)
NOON = int(dt.datetime(2026, 12, 20, 12).timestamp())


class Typed(unittest.TestCase):
    def test_a_bare_number_is_gold_to_save_up_for(self):
        for said, price, what in (("90 for a mount", 900000, "a mount"), ("90g for a mount", 900000, "a mount"),
                                  ("1,000g for a castle", 10_000_000, "a castle"), ("12,500 for two castles", 125_000_000, "two castles"),
                                  ("1 000g for a castle", 10_000_000, "a castle"), ("a mount for 90", 900000, "a mount"), ("2 bags for Ada for 10g", 100000, "2 bags for Ada"),
                                  ("1g 50 for a hat", 15000, "a hat"), ("80s for  a   hat ", 8000, "a hat"),
                                  ("2.5 gold for something for Ada", 25000, "something for Ada")):
            self.assertEqual(savings.asked(said), (price, what), said)
        for said in ("", "90", "90g", "a mount", "90 for ", " for a mount", "much for a mount", "0 for a hat"):
            self.assertIsNone(savings.asked(said), said)

    def test_a_bare_number_is_silver_in_a_price_to_watch(self):
        for text, copper in (("15", 1500), ("1g 50", 15000), ("50s 1g", 15000), ("1,000g", 10_000_000), ("1 000g", 10_000_000), ("5s 20", 520)):
            self.assertEqual(watch.copper(text), copper, text)
        for text in ("1,00g", "5c 3", "1g 2g"):
            self.assertIsNone(watch.copper(text), text)

    def test_the_question_comes_back_until_it_can_be_read(self):
        with realistic.window(self) as ui:
            app, saving = ui.app, ui.characters.todo.savings
            with patch("forever_app.characters.savingup.simpledialog.askstring", side_effect=["lots for a mount", "90 for a mount"]) as asked, \
                    patch.object(app, "say") as say:
                saving.ask("Ada")
            self.assertEqual([call.kwargs["initialvalue"] for call in asked.call_args_list], ["", "lots for a mount"])
            self.assertIn("can't be read", asked.call_args.args[1])
            self.assertEqual([(g.price, g.what) for _who, g in saving.goals()], [(900000, "a mount")])
            say.assert_called_with("Ada saves 90g for a mount.")
            self.assertIn("of 90g, ", ui.details.drawer_text.get("1.0", "end"))
            with patch("forever_app.characters.savingup.simpledialog.askstring", side_effect=["lots", None]):
                saving.ask("Ada", saving.goals()[0][1])
            self.assertEqual(len(saving.goals()), 1)


def gain(then, now, since=None):
    states = [progress.State(NOON, 20, 0, gold, 1000, {}) for gold in (then, now)]
    return progress.Gain(*states, since, 20)


class Together(unittest.TestCase):
    ALL = Days(("Ada", "Bram"), {dt.date(2026, 12, 3): 100, dt.date(2026, 12, 13): 150, dt.date(2026, 12, 20): 900})

    def test_it_stands_in_for_records_that_start_too_late(self):
        late = {"Ada": gain(390, 400, NOON), "Bram": gain(500, 500, NOON)}
        self.assertEqual(golddays.total(late, [self.ALL], FIRST), Total(750, None, True))
        self.assertEqual(golddays.total(late, [self.ALL], dt.date(2026, 11, 20)), Total(800, dt.date(2026, 12, 3), True))
        self.assertEqual(golddays.total(late, [], FIRST), Total(10, None, False))

    def test_the_characters_own_records_come_first(self):
        self.assertEqual(golddays.total({"Ada": gain(100, 400), "Bram": gain(300, 500)}, [self.ALL], FIRST), Total(500, None, False))

    def test_it_only_counts_those_on_show(self):
        cora = {"Cora": gain(0, 7)}
        self.assertEqual(golddays.total({"Ada": gain(390, 400, NOON), **cora}, [self.ALL], FIRST), Total(17, None, False))
        both = {"Ada": gain(390, 400, NOON), "Bram": gain(500, 500, NOON), **cora}
        self.assertEqual(golddays.total(both, [self.ALL], FIRST), Total(757, None, True))

    def test_records_that_reach_further_back_than_it_does(self):
        early = int(dt.datetime(2026, 12, 2, 12).timestamp())
        self.assertEqual(golddays.total({"Ada": gain(0, 400, early), "Bram": gain(0, 500, early)}, [self.ALL], dt.date(2026, 11, 20)),
                         Total(900, None, False))


class Saved(unittest.TestCase):
    PEOPLE = {"Ada - PvE": {"money": 400, "faction": "Alliance", "realm": "PvE"}, "Bram - PvE": {"money": 500, "faction": "Alliance", "realm": "PvE"},
              "Cora - PvP": {"money": 70, "faction": "Alliance", "realm": "PvP"}, "Dora - PvE": {"money": 8, "faction": "Horde", "realm": "PvE"}}
    DAYS = {20790: 150, 20807: 900}

    @staticmethod
    def label(name):
        return name.split(" - ")[0]

    def test_each_total_belongs_to_whoever_it_adds_up_to(self):
        af = {"chars": self.PEOPLE, "goldGroup": "normal|Alliance", "goldDays": self.DAYS,
              "goldDaysBy": {"pvp|Alliance": {20807: 70}, "normal|Horde": {20807: 9}}}
        self.assertEqual(golddays.collect(af, label=self.label),
                         [Days(("Ada", "Bram"), {dt.date(2026, 12, 3): 150, dt.date(2026, 12, 20): 900}), Days(("Cora",), {dt.date(2026, 12, 20): 70})])

    def test_from_before_it_told_factions_apart(self):
        found = golddays.collect({"chars": self.PEOPLE, "goldDays": {20807: 978}}, label=self.label)
        self.assertEqual([d.people for d in found], [("Ada", "Bram", "Cora", "Dora")])

    def test_damaged_numbers(self):
        for days in (None, [], {}, {"x": 900}, {20807: "900"}, {20807: -900}, {10**9: 900}):
            self.assertEqual(golddays.collect({"chars": self.PEOPLE, "goldDays": days}, label=self.label), [], days)


class Page(unittest.TestCase):
    def test_everyone_together_from_before_the_first_record(self):
        with realistic.window(self) as ui:
            app, page = ui.app, ui.characters.progress
            now = sum(row["copper"] for row in app.by_name.values())
            history, = app.loaded["gold_days"]
            self.assertEqual((set(history.people), history.gold[max(history.gold)]), (set(app.by_name), now))
            today = dt.date.today()
            app.loaded["gold_days"] = [history._replace(gold={today - dt.timedelta(days=40): now - 10000, today: now})]
            for row in app.by_name.values():
                row["offline_seconds"] = 0
            safefile.write_json(Path(progressui.path()), progress.document({}))         # the records start today
            page.read = None
            page.show(30)
            text = ui.details.drawer_text.get("1.0", "end")
            self.assertIn("Gold\t+1g 00s 00c  ·", text)
            self.assertIn("Alts Forever", text)
            hidden = app.order[0]
            app.who.shown[hidden].set(False)
            app.who.refresh()
            page.show(30)
            self.assertIn("Gold\tno change  ·", ui.details.drawer_text.get("1.0", "end"))

    def test_accounts_side_by_side(self):
        with realistic.window(self) as ui:
            data = ui.app.loaded
            stamp = time.time()
            both = accounts.merge([("ONE", data), ("TWO", data)], {"ONE": stamp, "TWO": stamp})
            self.assertEqual([sorted(h.people)[0] for h in both["gold_days"]], ["Ada (ONE)", "Ada (TWO)"])


if __name__ == "__main__":
    unittest.main()
