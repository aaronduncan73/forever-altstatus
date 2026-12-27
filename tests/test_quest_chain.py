"""Regression coverage for quest details and same-named chain steps."""
import unittest
from unittest.mock import Mock

from forever_app.panel import details
from forever_altstatus.saved import cbor
from forever_app.quests import questiedb


class Reputation(unittest.TestCase):
    def test_binary16_does_not_change_unsigned_integers_or_nulls(self):
        # CBOR array with fractional gains, a loss, unsigned 4096 and null.
        self.assertEqual(cbor.loads(bytes.fromhex("85 f94cb0 f950b0 f9ca40 191000 f6")),
                         [18.75, 37.5, -12.5, 4096, None])

    def test_reputation_keeps_fractions_and_ignores_bad_pairs(self):
        db = questiedb.QuestieDB.__new__(questiedb.QuestieDB)
        values = [[47, 37.5], [69, 150], [72, -12.5], [54, None], [1, float("nan")],
                  [2, float("inf")], [None, 10], [3, True], [4], ["id", 5]]
        db._safe = Mock(side_effect={"Quest-1046-S": {1: "Raene's Cleansing"},
                                     "Quest-1046-26": values}.get)
        db._rewards = {}
        self.assertEqual(db.quest_details(1046)["rep"], [(47, 37.5), (69, 150), (72, -12.5)])


class PartialDetails(unittest.TestCase):
    def test_missing_details_keep_zone_and_reward_index(self):
        plan, zx = Mock(), Mock()
        plan.db.quest_details.return_value = None
        plan.db.rewards_of.return_value = [5815, 17046]
        zx.info.return_value = dict(name="Raene's Cleansing", zone=331, level=30, req=18)
        zx.zone_name.return_value = "Ashenvale"
        q = details.quest_record(1046, plan, zx)
        self.assertTrue(q["partial"])
        self.assertEqual((q["name"], q["zone"], q["level"], q["req"]),
                         ("Raene's Cleansing", "Ashenvale", 30, 18))
        self.assertEqual(q["rewards"], [5815, 17046])
        self.assertFalse(q["targets"])

    def test_no_planner_or_index_still_identifies_the_quest(self):
        self.assertEqual(details.quest_record(1046, None, None)["name"], "Quest 1046")


class ChainRewards(unittest.TestCase):
    def setUp(self):
        self.steps = [(991, 1), (1023, 2), (1046, 3)]
        self.states = {991: "open", 1023: "locked", 1046: "locked"}
        self.upgrades = {"Ashenvale": {"quests": {
            991: [(1, 0, {}), (2, -2, {})],
            1023: [(1116, 3, {})],
            1046: [(5815, 4, {}), (17046, 7.6, {}), (5815, 14.3, {}), (3, 1, {}), (4, 2, {})],
            9999: [(5, 30, {})]}}}

    def rewards(self, step):
        names = {5815: "Glacial Stone", 17046: "Gutterblade"}
        return details.chain_rewards(self.upgrades, self.steps, self.states, step,
                                    lambda i: names.get(i, str(i)))

    def test_sorted_unique_links_and_payoff(self):
        rows, best = self.rewards(1)
        self.assertNotIn(991, rows)
        self.assertNotIn(9999, rows)
        self.assertEqual([part[2] for part in rows[1046] if len(part) == 3],
                         [("item", 5815), ("item", 17046), ("item", 4)])
        self.assertEqual("".join(part[0] for part in rows[1046]).strip(),
                         "Glacial Stone (+14.3), Gutterblade (+7.6), 4 (+2.0)")
        self.assertEqual("".join(part[0] for part in best).strip(),
                         "Best reward: step 3, Glacial Stone (+14.3).")
        self.assertEqual(best[1][2], ("item", 5815))

    def test_only_future_payoff_and_no_gear_results(self):
        self.assertFalse(self.rewards(3)[1])
        self.states[1046] = "skipped"
        self.assertFalse(self.rewards(2)[1])
        self.upgrades = None
        self.assertEqual(self.rewards(1), ({}, []))


class DrawerLinks(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(self.root.destroy)
        self.text = tk.Text(self.root, width=55, height=18)
        self.text.pack()
        self.open_quest = Mock()
        self.item_tip = Mock(return_value=(["Reward"], "white"))
        self.links = details.RichLinks(self.text, self.open_link, Mock(), self.item_tip)
        self.errors = []
        self.root.report_callback_exception = lambda _, err, tb: self.errors.append(err)

    def open_link(self, link):
        if link[0] == "quest":
            self.open_quest(link[1])

    def point(self, index, click=True):
        events = ["<Motion>"]
        if click:
            events += ["<Button-1>", "<ButtonRelease-1>"]
        for event in events:
            # Measure again before every event: hovering can restyle a link,
            # and on Windows that can move the lines below it.
            self.text.see(index)
            self.root.update()
            x, y, w, h = self.text.bbox(index)
            x, y = x + w // 2, y + h // 2
            self.assertEqual(self.text.index(f"@{x},{y}").split(".")[0], index.split(".")[0])
            self.text.event_generate(event, x=x, y=y)
            self.root.update()
        self.assertFalse(self.errors)

    def test_same_named_steps_after_other_links(self):
        ids = [991, 1023, 1024, 1026, 1027, 1028, 1055, 1029, 1030, 1045, 1046]
        for repeat in range(2):
            if repeat:
                self.links.fill([("Previous item\n", "", ("item", 1116))] * len(ids))
                self.point("1.1", click=False)
                self.item_tip.assert_called_once()
                self.item_tip.reset_mock()
            self.open_quest.reset_mock()
            parts = []
            for step, qid in enumerate(ids, 1):
                parts.extend([(f"{step}. ", "dim"), ("Raene's Cleansing",
                              "sub" if step == 10 else "", ("quest", qid)), ("\n", "")])
            self.links.fill(parts)
            for step, qid in enumerate(ids, 1):
                self.point(f"{step}.6")
                self.open_quest.assert_called_with(qid)
            self.assertEqual(self.open_quest.call_count, len(ids))
            self.item_tip.assert_not_called()
            self.assertEqual(len(self.links.links.actions), len(ids))

    def test_reused_reward_link_shows_the_current_item(self):
        for item in (5815, 17046):
            self.links.fill([("Reward", "", ("item", item)), ("\nOther", "")])
            self.point("2.1", click=False)
            self.point("1.1", click=False)
            self.item_tip.assert_called_with(item)
