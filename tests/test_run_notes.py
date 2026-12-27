"""The shared Strategy page uses ordinary Tk widgets and no live account files."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from forever_app.dungeons import strategies
from forever_app.dungeons.strategyui import RunNotes, StrategyBar


class RunNotesTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("needs a display")
        self.addCleanup(self.root.destroy)
        self.root.geometry("600x360")
        self.errors = []
        self.root.report_callback_exception = lambda typ, exc, tb: self.errors.append(exc)
        self.split = ttk.Frame(self.root)
        self.changed, self.pick, self.save = Mock(), Mock(), Mock()
        self.order = Mock(return_value=["Second", "First"])
        self.page = RunNotes(self.root, self.split, self.order, self.pick, self.save, self.changed)
        self.page.pack(fill="both")
        self.data = {"general": "Meet at the entrance.", "trash": "One pack at a time."}

    def settle(self):
        self.root.update()
        if self.errors:
            raise self.errors[0]

    def load(self, name="Personal", data=None, readonly=False, instance="Barrow Deeps"):
        self.page.load((instance, name), self.data if data is None else data,
                       readonly, "Guide")
        self.settle()

    def read(self, *args, **options):
        """Open the page, then its run notes."""
        self.load(*args, **options)
        self.page.switch("read")
        self.settle()

    def bosses(self):
        """The names behind the links, in reading order, without their numbers."""
        page = self.page
        return [page.reader.get("%d.%d" % place[:2], place.end).split()[-1] for place in page.links.places()]

    def test_an_instance_opens_on_its_map_and_another_set_keeps_the_view(self):
        self.load("Default", readonly=True)
        self.assertEqual(self.page.mode, "map")
        self.page.switch("read")
        self.load("Guild", {"general": "Go left."})
        self.assertEqual(self.page.mode, "read")
        self.load("Personal", {})
        self.assertEqual(self.page.mode, "map")
        self.load("Guild", {"general": "Go left."})
        self.assertEqual(self.page.mode, "map")
        self.page.switch("read")
        self.load("Guild", {"general": "Swim."}, instance="Hall of Thanes")
        self.assertEqual(self.page.mode, "map")

    def test_empty_set_starts_with_map_and_never_saves_hints(self):
        self.data = {"trash": "  "}
        self.load()
        self.assertTrue(self.split.winfo_ismapped())
        self.assertEqual(self.page.notes_button.cget("text"), "Add run notes")
        self.assertFalse(self.page.fields)
        self.page.notes_button.invoke()
        self.settle()
        self.assertEqual(self.page.mode, "edit")
        self.assertEqual(self.page.fields["general"].get("1.0", "end-1c"), "")
        self.page.edit.invoke()
        self.settle()
        self.assertEqual(self.data, {"trash": "  "})
        self.changed.assert_not_called()

    def test_readonly_data_and_ordered_keyboard_links(self):
        self.read("Default", readonly=True)
        p = self.page
        self.assertEqual(p.mode, "read")
        self.assertEqual(str(p.reader.cget("state")), "disabled")
        self.assertIn("Source · Guide", p.reader.get("1.0", "end"))
        self.assertFalse(p.edit.winfo_ismapped())
        p.switch("edit")
        self.assertFalse(p.fields)
        self.settle()
        self.assertEqual(self.bosses(), ["Second", "First"])
        p.links.arrive()
        for key in ("Right", "Left"):
            p.links.move(Mock(keysym=key))
        p.links.press()
        self.settle()
        self.pick.assert_called_once_with("Second")
        self.assertTrue(self.split.winfo_ismapped())
        self.changed.assert_not_called()

    def test_only_notes_trigger_jump_and_resize_removes_it(self):
        self.order.return_value = ["Encounter %d" % i for i in range(80)]
        self.root.geometry("600x210")
        self.read()
        p = self.page
        self.assertLess(p.reader.yview()[1], 1)
        self.assertFalse(p.jump.winfo_ismapped())
        self.data["general"] = "Take the left path.\n" * 14
        self.load()
        self.assertTrue(p.jump.winfo_ismapped())
        p.jump.event_generate("<Button-1>", x=2, y=2)
        self.settle()
        self.assertIsNotNone(p.reader.bbox("trash"))
        self.assertGreater(p.reader.yview()[0], 0)
        self.order.reset_mock()
        self.root.geometry("600x720")
        self.settle()
        self.assertFalse(p.jump.winfo_ismapped())
        self.order.assert_not_called()

    def test_editor_keeps_draft_and_switches_owners_before_idle(self):
        self.read()
        p = self.page
        p.edit.invoke()
        self.settle()
        field = p.fields["general"]
        field.insert("end", " Ask Bram.")
        p.load(("Barrow Deeps", "Personal"), self.data, False, "Guide")
        self.assertEqual(p.mode, "edit")
        p.fields["trash"].insert("end", " Wait for Ada.")
        other = {"general": "Different plan"}
        self.load("Default", other, True)
        self.assertEqual(self.data["general"], "Meet at the entrance. Ask Bram.")
        self.assertEqual(self.data["trash"], "One pack at a time. Wait for Ada.")
        self.assertEqual(other, {"general": "Different plan"})
        self.assertNotIn("Bram", p.reader.get("1.0", "end"))
        self.assertTrue(self.changed.called)
        self.load()
        p.edit.invoke()
        self.assertIs(field, p.fields["general"])
        self.assertIn("Bram", field.get("1.0", "end"))

    def test_map_return_reuses_reader_and_follows_changed_route(self):
        self.read()
        p = self.page
        reader = p.reader
        p.switch("map")
        self.settle()
        self.order.return_value = ["First", "Second"]
        p.notes_button.invoke()
        self.settle()
        self.assertIs(reader, p.reader)
        self.assertEqual(self.bosses(), ["First", "Second"])
        self.assertFalse(self.split.winfo_ismapped())
        self.assertTrue(self.save.called)

    def test_old_idle_callback_cannot_replace_new_editor(self):
        self.read()
        self.page.schedule()
        self.page.switch("edit")
        self.settle()
        self.assertTrue(self.page.fields["general"].winfo_ismapped())
        self.assertFalse(self.page.reader.winfo_ismapped())

    def test_credit_is_short_and_retains_its_destination(self):
        bar = StrategyBar(self.root, Mock())
        bar.pack(before=self.page, fill="x")
        entry = {"strategies": {"Personal": {}}, "active_strategy": strategies.DEFAULT}
        url = "https://example.org/raid"
        default = {"source": {"label": "Long guide title " * 5, "url": url}}
        with patch("forever_app.dungeons.instanceref.default_strategy", return_value=default):
            bar.display("Barrow Deeps", entry)
        self.root.geometry("440x300")
        self.settle()
        self.assertEqual(bar.pick.get(), "Default")
        self.assertEqual(bar.credit.cget("text"), "Source")
        self.assertGreaterEqual(bar.credit.winfo_width(), bar.credit.winfo_reqwidth())
        self.assertIn("example.org", bar.attribution)
        with patch("webbrowser.open") as open_page:
            bar.open_credit(None)
            open_page.assert_called_once_with(url)

    def test_label_only_credit_stays_in_page(self):
        bar = StrategyBar(self.root, Mock())
        bar.pack(before=self.page, fill="x")
        data = {"source": {"label": "Guild guide"}}
        bar.display("Barrow Deeps", {"strategies": {"Personal": data}, "active_strategy": "Personal"})
        self.settle()
        self.assertEqual(bar.credit.cget("text"), "Credit")
        with patch("webbrowser.open") as open_page:
            bar.open_credit(None)
            self.settle()
            self.assertTrue(bar.panel.winfo_ismapped())
            open_page.assert_not_called()
