"""Whose gold pays for what. The same purse was once promised on seven lines of the to-do list."""
import random
import time
import unittest
from unittest.mock import patch

from forever_altstatus import todo
from forever_altstatus.purses import Bill, Purses, Saving
from tests import realistic
from forever_app.characters import trainingcost

EVERYONE = "Ada", "Bram", "Cora", "Dora"


def purses(gold, training=(), savings=()):
    gold = {who: gold.get(who, 0) for who in EVERYONE}
    return Purses(gold, savings, dict(training), lambda who: [w for w in EVERYONE if w != who])


class EachCoinOnce(unittest.TestCase):
    def test_a_purse_is_spent_from_the_top_down(self):
        paid = purses({"Dora": 100, "Bram": 30}, {"Ada": 60, "Cora": 50, "Bram": 20})
        self.assertEqual(paid.bills["Ada"], Bill(60, 60, "Dora"))
        self.assertEqual(paid.bills["Cora"], Bill(50, 50, ""))          # forty are left, and nobody else has fifty
        self.assertEqual(paid.bills["Bram"], Bill(20, 0, ""))
        self.assertEqual((paid.left["Dora"], paid.left["Bram"]), (40, 10))

    def test_their_own_training_comes_before_a_loan(self):
        """Even when it stands further down in the list."""
        paid = purses({"Dora": 100}, {"Ada": 30, "Dora": 80})
        self.assertEqual(paid.bills, {"Ada": Bill(30, 30, ""), "Dora": Bill(80)})

    def test_what_is_put_by_stays_put_by(self):
        mount = Saving("Dora", 500)
        self.assertEqual(purses({"Dora": 100}, {"Ada": 30}, [mount]).bills["Ada"], Bill(30, 30, ""))
        self.assertEqual(purses({"Dora": 530}, {"Ada": 30}, [mount]).bills["Ada"], Bill(30, 30, "Dora"))
        own = purses({"Dora": 100}, {"Dora": 30}, [mount])
        self.assertEqual((own.bills["Dora"], own.kept["Dora"], own.towards), (Bill(30), 70, [100]))

    def test_a_saving_is_there_with_the_others(self):
        paid = purses({"Ada": 40, "Bram": 50, "Cora": 30}, {"Dora": 25}, [Saving("Ada", 100)])
        self.assertEqual((paid.there, paid.towards), ([True], [40]))
        self.assertEqual(paid.bills["Dora"], Bill(25, 25, ""))          # twenty are left with Cora
        self.assertEqual(purses({"Ada": 40, "Bram": 50}, (), [Saving("Ada", 100)]).there, [False])

    def test_two_savings_share_one_purse(self):
        paid = purses({"Ada": 60}, (), [Saving("Ada", 90), Saving("Ada", 50)])
        self.assertEqual((paid.there, paid.towards), ([False, True], [10, 50]))

    def test_put_away_asks_nobody(self):
        """It still isn't lent."""
        paid = purses({"Ada": 40, "Bram": 90}, {"Cora": 30, "Dora": 45}, [Saving("Ada", 100, shown=False)])
        self.assertEqual(paid.there, [False])
        self.assertEqual((paid.bills["Cora"].sender, paid.bills["Dora"].sender), ("Bram", "Bram"))
        self.assertEqual(paid.quote("Ada", 50), Bill(50, 10, "Bram"))   # their own savings may go to their own training
        self.assertEqual(paid.left["Bram"], 15)

    def test_nothing_is_promised_twice(self):
        pick = random.Random(8)
        for _ in range(300):
            gold = {who: pick.randrange(200) for who in EVERYONE}
            training = {who: pick.randrange(1, 150) for who in pick.sample(EVERYONE, 3)}
            savings = [Saving(pick.choice(EVERYONE), pick.randrange(1, 300), pick.random() < .8) for _ in range(pick.randrange(3))]
            paid = purses(gold, training, savings)
            self.assertGreaterEqual(min(paid.left.values()), 0)
            sent = sum(b.short for b in paid.bills.values() if b.sender)
            own = sum(b.cost - b.short for b in paid.bills.values())
            asked = sum(s.price for s, there in zip(savings, paid.there) if there)
            waiting = sum(paid.kept.values())
            self.assertLessEqual(own + sent + sum(paid.left.values()), sum(gold.values()))
            self.assertLessEqual(own + sent + asked + sum(paid.left.values()), sum(gold.values()))
            self.assertLessEqual(waiting + own + sent + sum(paid.left.values()), sum(gold.values()))


class InWords(unittest.TestCase):
    def test_the_first_line_has_the_total(self):
        costs = {("Ada", "rank:Cooking"): 500, ("Ada", todo.SPELLS): 2000, ("Bram", todo.SPELLS): 1000}
        budget = trainingcost.Budget(purses({"Ada": 207, "Dora": 9000}, {"Ada": 2500, "Bram": 1000}), costs,
                                     {"Ada": "rank:Cooking", "Bram": todo.SPELLS})

        def words(kind, who, about=""):
            return budget.words(todo.Task(kind, who, "", about=about))
        self.assertEqual(words(todo.RANK, "Ada", "Cooking"), ": 5s  ·  25s in all, 22s 93c short, Dora can send it")
        self.assertEqual(words(todo.SPELLS, "Ada"), ": 20s")
        self.assertEqual(words(todo.SPELLS, "Bram"), ": 10s, 10s short, Dora can send it")
        self.assertEqual(words(todo.RANK, "Ada", "Fishing"), "")        # a quest has no fee
        self.assertEqual(budget.total("Ada"), "25s, 22s 93c short, Dora can send it")
        self.assertEqual(budget.total("Dora"), "")
        self.assertEqual(budget.spells("Ada", 2000), ("", "With their profession ranks: 25s, 22s 93c short, Dora can send it\n"))
        self.assertEqual(budget.spells("Bram", 1000), (", 10s short, Dora can send it", ""))
        self.assertEqual(budget.spells("Cora", 70), (", 70c short, Dora can send it", ""))


class InTheWindow(unittest.TestCase):
    def test_every_page_says_the_same(self):
        groups = {"now": [(1, 10, 0)], "later": [], "lessons": {1: {"cost": 5000, "level": 10}}, "blocked": [],
                  "conditional": [], "pet": [], "extra": [], "tomes": [], "known": []}
        with patch("forever_app.quests.voidquest.training", return_value=groups), realistic.window(self) as ui:
            app, box = ui.app, ui.characters.todo
            app.prof_rows = {who: {} for who in app.prof_rows}
            for who, copper in zip(EVERYONE, (100, 200, 300, 15500)):
                app.by_name[who].update(copper=copper, known_spells={5})
            ui.characters.fill_characters()
            lines = {t.who: t.what for t in box.tasks if t.kind == todo.SPELLS}
            self.assertEqual([lines[w].rpartition(", ")[2] for w in EVERYONE],
                             ["Dora can send it", "Dora can send it", "47s short", "Learn 1 new spell: 50s"], lines)
            app.panel.open_training("Ada")
            self.assertIn("Total 50s, 49s short, Dora can send it", app.panel.drawer_text.get("1.0", "end"))
            app.routes.errands.open("Bram")
            end = time.monotonic() + 20
            while "Bram" not in app.routes.errands.trips and time.monotonic() < end:
                app.root.update()
                time.sleep(.01)
            self.assertIn("The training costs 50s, 48s short, Dora can send it.", app.panel.drawer_text.get("1.0", "end"))
            app.settings["todo_hidden"] = todo.put_away([], app.who.char_key("Ada"), todo.SPELLS)
            ui.characters.fill_characters()
            self.assertIn("Dora can send it", next(t.what for t in box.tasks if t.kind == todo.SPELLS and t.who == "Cora"))
            self.assertEqual([e.what for found in app.routes.errands.gather("Ada") for e in found if "spell" in e.what], [])


if __name__ == "__main__":
    unittest.main()
