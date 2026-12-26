"""An empty page, Setup check and Legacy say which addon is missing, once, with a button that helps."""
from tkinter import ttk
import unittest
from unittest.mock import patch

import addonhelp
import capabilities
import companion
import emptypages
from forever_altstatus.wording import listed
import legacy
from tests import realistic

GONE = dict(state="missing", installed=None, bundled="1.18.0", target="there")
OLD, SAME = dict(GONE, state="older", installed="1.15.0"), dict(GONE, state="same", installed="1.18.0")
WHOLE = dict(state="installed", message="Altoholic is installed and has saved your characters.", hint="", target="there")
PART = dict(WHOLE, state="partial", message="Altoholic isn't complete: DataStore_Crafts is missing.")


def words(widget):
    """What a widget and everything on it say, and its buttons."""
    said, buttons = [], {}
    for child in [widget, *widget.winfo_children()]:
        if child is not widget:
            more, others = words(child)
            said, buttons = said + more, {**buttons, **others}
        elif isinstance(child, ttk.Button):
            buttons[str(child["text"])] = child
        elif "text" in child.keys():
            said.append(str(child["text"]))
    return said, buttons


class EmptyPages(unittest.TestCase):
    def note(self, ui, page):
        """The note over a page that has nothing to show."""
        widget = ui.characters.chars_tab.body
        ui.app.navigation.show_empty(widget, page)
        note = ui.app.navigation.notes.shown[widget]
        self.assertTrue(note.winfo_manager())
        said, buttons = words(note)
        return "\n".join(said), buttons

    def test_each_offers_what_is_missing(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=GONE), \
                patch.object(companion, "altoholic", return_value=PART), patch.object(addonhelp, "installed", return_value=False):
            for page, button in (("professions", "Get Altoholic"), ("recipes", "Install addon"), ("reputation", "Get Altoholic"),
                                 ("skills", "Install addon"), ("bags", "Get Altoholic"), ("items", "Get Altoholic"),
                                 ("market", "Get Auctionator")):
                said, buttons = self.note(ui, page)
                self.assertTrue(said.startswith("No "), said)
                self.assertEqual(list(buttons), [button, "Open Setup check"])
                self.assertIn("isn't", said)
                self.assertIn("After that, ", said)
            self.assertEqual(set(emptypages.NEEDS), {"professions", "recipes", "reputation", "skills", "bags", "items", "market"})
            with patch("webbrowser.open") as browser:
                buttons["Get Auctionator"].invoke()
            browser.assert_called_once_with(capabilities.BY_FOLDER["Auctionator"].page)

    def test_what_is_there_already_leaves_only_what_to_do_in_the_game(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=SAME), \
                patch.object(companion, "altoholic", return_value=WHOLE), patch.object(addonhelp, "installed", return_value=True):
            for page in emptypages.NEEDS:
                said, buttons = self.note(ui, page)
                self.assertEqual(list(buttons), ["Open Setup check"])
                self.assertNotIn("After that", said)
            self.assertIn("full scan", self.note(ui, "market")[0])

    def test_installing_from_the_page(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=OLD):
            ui.app.skills.clear()
            ui.app.navigation.mark_empty_tabs()
            note = ui.app.navigation.notes.shown[ui.reputation.skill_tab.body]
            said, buttons = words(note)
            self.assertIn("1.15.0", "\n".join(said))
            with patch.object(companion, "install", return_value=SAME) as install, patch.object(companion, "status", return_value=SAME):
                buttons["Update addon"].invoke()
                install.assert_called_once()
            self.assertEqual(list(words(note)[1]), ["Open Setup check"])
            ui.app.skills["Ada"] = {"Swords": (1, 5)}
            ui.app.navigation.mark_empty_tabs()
            self.assertFalse(note.winfo_manager())


class SetupCheck(unittest.TestCase):
    def page(self, ui):
        ui.app.open_setup_check()
        return ui.details.drawer_text.get("1.0", "end")

    def test_each_missing_addon_is_named_once(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=GONE), \
                patch("capabilities.installed", return_value=False), patch.object(addonhelp, "installed", return_value=False), \
                patch("setupcheck.installed", return_value=False), patch("setupcheck.SetupCheck.saved", return_value=[]):
            text = self.page(ui)
            do, rest = text.split("\nWhat works\n")
            named = do + rest.split("\nNot installed\n")[1].split("\nCharacters\n")[0]
            for addon in capabilities.ADDONS:
                expected = {"VendorPrices": 0, "Forever Alt Status": 0}.get(addon.name, 1)
                self.assertEqual(named.count("\n" + addon.name + "\n") + named.count("Get " + addon.name + "\n"), expected, addon.name)
            self.assertEqual(text.count("Install addon"), 1)

    def test_what_to_do_is_grouped_by_what_helps(self):
        rows = [capabilities.Row(title, state, "", hint, action, ()) for title, state, hint, action in (
            ("Professions", "Missing", "Open each profession.", "ForeverAltStatus"), ("Legacy", "Missing", "Log in.", "ForeverAltStatus"),
            ("Upgrades", "Partial", "", "AtlasLootClassic"), ("Bank", "Partial", "Open the bank.", ""), ("Gathering", "Ready", "", ""),
            ("What next", "Partial", "Log in.", ""), ("Completed quests", "Missing", "Log in.", ""))]
        self.assertEqual(capabilities.to_do(rows), ({"ForeverAltStatus": ["Professions", "Legacy"], "AtlasLootClassic": ["Upgrades"]},
                                                    {"Open the bank.": ["Bank"], "Log in.": ["What next", "Completed quests"]}))

    def test_one_download_has_both_parts_of_altoholic(self):
        rows = [capabilities.Row(title, "Missing", "", "", addon, ()) for title, addon in (
            ("Characters and gear", "Altoholic"), ("Train now", "DataStore_Spells"))]
        self.assertEqual(capabilities.to_do(rows)[0], {"Altoholic": ["Characters and gear", "Train now"]})
        self.assertEqual(capabilities.to_do(rows[1:])[0], {"DataStore_Spells": ["Train now"]})

    def test_a_long_list_of_names_is_folded(self):
        with realistic.window(self) as ui:
            ui.app.recipes.clear()
            text = self.page(ui)
            self.assertIn("Not yet for 4 characters. Show\n", text)
            ui.app.recipes.update({who: {"Cooking": {}} for who in ("Ada", "Bram")})
            self.assertIn("Not yet for Cora and Dora.\n", self.page(ui))

    def test_nothing_to_do(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=SAME), \
                patch("setupcheck.capabilities.rows", return_value=[capabilities.Row("Bank", "Ready", "Altoholic", "", "", ())]):
            text = self.page(ui)
            self.assertNotIn("To do", text)
            self.assertIn("Everything it can use is there.", text)

    def test_characters_say_what_is_missing(self):
        with realistic.window(self) as ui:
            ui.app.skills.pop("Ada", None)
            ui.app.recipes.pop("Ada", None)
            text = self.page(ui)
            line = next(line for line in text.split("\n") if line.startswith("Ada (26)"))
            self.assertIn("nothing yet for " + listed(["recipes", "weapon skills"]), line)
            self.assertIn("Bram (36)", text)


class LegacyBeforeAScan(unittest.TestCase):
    def test_folded_until_there_is_something(self):
        with realistic.window(self) as ui, patch.object(companion, "status", return_value=GONE):
            app, tab = ui.app, ui.legacy
            page = tab.legacy_page
            app.legacy_state = {}
            tab.fill_legacy()
            groups = page.tree.get_children()
            self.assertGreater(len(groups), 3)
            self.assertFalse(any(page.tree.item(g, "open") for g in groups))
            self.assertIn("isn't installed", page.info["text"])
            self.assertNotIn("1.8.0", page.info["text"])
            self.assertTrue(page.fix.winfo_manager())
            with patch.object(companion, "install", return_value=SAME), patch.object(companion, "status", return_value=SAME):
                page.fix.invoke()
            self.assertFalse(page.fix.winfo_manager())
            self.assertIn("Log a character in", page.info["text"])
            page.tree.item(groups[0], open=True)                        # their own choice stays
            tab.fill_legacy()
            self.assertEqual([bool(page.tree.item(g, "open")) for g in groups[:2]], [True, False])
            page.kind.set(groups[1])                                    # a filter doesn't unfold what it left out
            page.search.set("e")                                        # and a search only while it is on
            self.assertTrue(page.tree.item(groups[1], "open"))
            page.search.set("")
            page.kind.set("All kinds")
            self.assertEqual([bool(page.tree.item(g, "open")) for g in groups[:3]], [True, False, False])
            app.legacy_state = {"achievements": {int(next(iter(page.rows))): {"name": "Explorer", "points": 5, "done": False}}}
            tab.fill_legacy()
            self.assertTrue(all(page.tree.item(g, "open") for g in page.tree.get_children()))
            self.assertIn("Last recorded", page.info["text"])
            self.assertFalse(page.fix.winfo_manager())

    def test_one_who_was_not_seen(self):
        self.assertEqual(legacy.allocation({}, "Ada"), ["Nothing is recorded for them yet. Log in with the companion addon on, and out again."])


if __name__ == "__main__":
    unittest.main()
