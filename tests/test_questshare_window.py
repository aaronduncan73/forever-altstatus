"""Data > Quest times: two copies of the program swap their times through a chat, and the plans count with them (invented characters)."""
import json
import random
import unittest
from unittest.mock import patch

from forever_app.maps import flightshare
from forever_app.program import errlog
from forever_app.quests import bundledtimes, questshare
from forever_app.saved import swaps
from forever_app.window import swapui
from forever_altstatus import messages
from forever_altstatus.quests.effort import Others
from tests import realistic
from tests.realistic import lua
from tests.window_fixture import until

GARRICK, GNOLLS, WOLVES = 6, 11, 33          # quests of Elwynn Forest
YOURS = "Ada", "Lovelace", "Bram", "Stoker", "Cora", "Pearl", "Dora", "Maar", "SAMPLE", "PvE"


def played(quests, level=12):
    """Ada did these one after another, each in its seconds, and with a long break after each."""
    def change(sv):
        # This fixture specifies the entire journey. Avoid appending the demo
        # hand-ins to a deliberately Questie-only exchange.
        companion = realistic._companion()
        for char in companion["chars"].values():
            char["ledger"]["quests"] = []
        (sv / "ForeverAltStatus.lua").write_text("ForeverAltStatusDB = " + lua(companion), encoding="utf-8")
        at, journey = realistic.NOW - 5_000_000, []
        for quest, seconds in quests:
            for kind, when in ("Accept", at), ("Complete", at + seconds):
                journey.append({"Event": "Quest", "SubType": kind, "Quest": quest, "Level": level, "Timestamp": when})
            at += seconds + 7200
        (sv / "Questie.lua").write_text("\nQuestieConfig = %s\n" % lua({"char": {"Ada Lovelace - PvE": {"complete": {}, "journey": journey}}}),
                                        encoding="utf-8")
    return change


class Swap(unittest.TestCase):
    def window(self, *quests):
        return realistic.window(self, played(quests))

    def quest_times(self, ui):
        until(ui, lambda: ui.app.reference.zones is not None)
        return ui.quest_times()

    def rows(self, ticks):
        """[(name, the last column)]"""
        return [(ticks.list.item(row, "text"), ticks.list.item(row, "values")[-1]) for row in ticks.list.get_children()]

    def sent(self):
        """What Ada copies: Garrick in 5 minutes, and the gnolls in 4."""
        with self.window((GARRICK, 300), (GNOLLS, 240)) as ui:
            share = self.quest_times(ui).share()
            self.assertEqual([share.ticks.cells(record)[1:] for record in share.ticks.chosen],
                             [("Elwynn Forest", "12", "5 min", 1, "2026-10"), ("Elwynn Forest", "12", "4 min", 1, "2026-10")])
            share.reuse.set(True)
            share.copy()
            self.assertIn("Copied. Paste it into Discord.", share.note.cget("text"))
            return ui.app.root.clipboard_get()

    def test_two_players_swap_through_a_chat(self):
        text = self.sent()
        (doc,), wrong = messages.Inbox("a text").take(text)
        self.assertEqual((wrong, [row["quest"] for row in doc["quests"]]), ([], [GARRICK, GNOLLS]))
        for name in YOURS:
            self.assertNotIn(name, text + json.dumps(doc))
        with self.window((WOLVES, 200)) as ui:
            app, page = ui.app, self.quest_times(ui)
            before = ui.zones.work.of("Ada", GARRICK, "Elwynn Forest")
            bring = page.bring()
            app.root.clipboard_clear()
            app.root.clipboard_append(f"Ada — Today at 19:04\n{text}\nthat's mine")
            bring.paste()
            self.assertEqual(([state for _, state in self.rows(bring.ticks)], questshare.SWAP.path.exists()), ([swaps.NEW] * 2, False))
            bring.accept()
            self.assertIn("Added 2.", bring.note.cget("text"))
            after = ui.zones.work.of("Ada", GARRICK, "Elwynn Forest")
            self.assertEqual((before["how"], after["how"]), ("counted", "players"))
            self.assertAlmostEqual(after["minutes"], (5 + 2 * before["minutes"]) / 3)
            app.panel.open_quest(GARRICK, who="Cora")
            self.assertIn("minutes: another player timed it.", app.panel.drawer_text.get("1.0", "end"))
            bring.paste()                                               # the same text once more
            self.assertEqual((self.rows(bring.ticks)[0][1], bring.ticks.chosen, bring.note.cget("text")),
                             (swaps.SAME, [], "There is nothing new in it."))
            self.assertTrue(bring.buttons["Import"].instate(["disabled"]))
            player, = page.list.get_children()
            self.assertEqual(page.list.item(player, "text"), "Another player  ·  2 quests")
            page.list.selection_set(player)
            page.remove()
            self.assertEqual((page.list.get_children(), questshare.SWAP.load()[1]), ((), ()))
            self.assertEqual(ui.zones.work.of("Ada", GARRICK, "Elwynn Forest"), before)
            self.assertIn("counted from what it asks for", app.panel.drawer_text.get("1.0", "end"))       # the open page follows

    def test_many_quests_go_in_parts(self):
        chance = random.Random(5)
        with self.window(*((quest, chance.randrange(60, 1200)) for quest in range(1, 1300))) as ui:
            page = self.quest_times(ui)
            share, bring, parts = page.share(), page.bring(), []
            self.assertGreater(len(share.ticks.chosen), 400)
            share.copy()
            every = len(share.parts)
            self.assertGreater(every, 2)
            self.assertIn(f"Copied part 1 of {every}.", share.note.cget("text"))
            self.assertEqual(share.buttons["Copy text"].cget("text"), f"Copy part 2 of {every}")
            for _ in range(every):
                parts.append(ui.app.root.clipboard_get())
                share.copy()
            self.assertEqual(parts, share.parts)                        # after the last one it starts again
            bring.paste()
            self.assertIn("still missing", bring.note.cget("text"))
            bring.take("\n".join(parts[1:]).encode())
            self.assertEqual(bring.note.cget("text"), "You made this yourself, so there is nothing new in it. Nothing was changed.")
            share.ticks.toggle()
            share.ticks.list.selection_set("0")
            share.ticks.toggle()
            self.assertEqual(share.buttons["Copy text"].cget("text"), "Copy text")         # something else is ticked: from the start

    def test_a_credit_never_names_a_character_a_guild_or_the_account(self):
        with self.window((GARRICK, 300)) as ui:
            share = self.quest_times(ui).share()
            ui.app.equipment["Ada"] = {**ui.app.equipment.get("Ada", {}), "guild": "Pantry Watch"}
            for name in "Ada Lovelace", "the Pantry Watch", "SAMPLE":
                share.credit.set(name)
                with self.subTest(name=name), patch.object(swapui.filedialog, "asksaveasfilename") as asked:
                    share.save()
                    share.copy()
                    asked.assert_not_called()
                    self.assertEqual((share.note.cget("text"), share.parts), (swapui.NAMED, []))
            share.credit.set("Fisher")
            share.copy()
            self.assertEqual(ui.app.settings["share_credit"], "Fisher")

    def test_what_cannot_be_used_changes_nothing(self):
        flight = flightshare.Record(1, 5, 3276, (132,), "2026-12", "1.60.1.1", "a" * 32, "", True)
        flights, = messages.write(flightshare.SWAP.pack([flight], "a" * 32, "", True), "x")
        with self.window((GARRICK, 300)) as ui:
            bring = self.quest_times(ui).bring()
            for text, words in (("Anyone for Deadmines?", "There is no text of quest times on the clipboard."), (flights, "This isn't a file of quest times."),
                                (flights[:120], "cut off"), ("{", "This isn't a file of quest times. Nothing was changed.")):
                ui.app.root.clipboard_clear()
                ui.app.root.clipboard_append(text)
                with self.subTest(words=words):
                    bring.paste()
                    self.assertIn(words, bring.note.cget("text"))
                    self.assertEqual((self.rows(bring.ticks), questshare.SWAP.path.exists()), ([], False))

    def test_what_comes_with_the_program_and_a_file_that_is_damaged(self):
        with self.window((GARRICK, 300)) as ui, \
                patch.object(bundledtimes, "load", return_value=bundledtimes.Bundled({GARRICK: Others(260, 4)}, ("Bram", "Cora"))):
            page = self.quest_times(ui)
            self.assertIn("Thanks to Bram and Cora for times that come with the program.", page.note.cget("text"))
            shipped, = page.list.get_children()
            quest, = page.list.get_children(shipped)
            self.assertEqual((page.list.item(shipped, "text"), page.list.item(quest, "values")[2:4]),
                             ("Comes with the program  ·  1 quest", ("4 min, 4 players", "5 min")))
            page.list.selection_set(shipped)
            page.sync()
            self.assertTrue(page.buttons["Remove"].instate(["disabled"]))
            questshare.SWAP.path.write_text("{")
            with patch.object(errlog, "note"):
                page.read()
            self.assertIn("could not be read", page.note.cget("text"))
            self.assertTrue(all(button.instate(["disabled"]) for button in page.buttons.values()))
            self.assertEqual(questshare.SWAP.path.read_text(), "{")

    def test_made_up_characters_have_nothing_to_share(self):
        with self.window((GARRICK, 300)) as ui, patch.object(swapui.folders, "EXAMPLE", True):
            share = self.quest_times(ui).share()
            self.assertEqual((share.ticks.rows, share.note.cget("text")), ([], "These characters are made up, so there is nothing to share."))
            self.assertTrue(share.buttons["Copy text"].instate(["disabled"]))


if __name__ == "__main__":
    unittest.main()
