import unittest

from forever_app.dungeons import dungeonshare as share


class BossReview(unittest.TestCase):
    def setUp(self):
        self.entry = {"active_strategy": "Personal", "strategies": {"Personal": {
            "general": "Local", "bosses": {"First": {"notes": "Wait", "author": "Ada"},
                                         "Second": "Stack", "Third": "Stay"}}},
            "roster": {"Day": {"Personal": {"First": {"Tank": "Ada"}, "Second": {"Tank": "Bram"}}}}}
        self.doc = share.pack("Hall", {"bosses": {"First": "Move", "Second": {
            "notes": "Spread", "author": "Bram"}}, "general": "Guild"}, [])

    def test_selective_merge_and_credit(self):
        self.doc["source"] = {"label": "Team"}
        entry, _ = share.import_selected("Hall", self.entry, self.doc, [], "Personal", {("boss", "Second")})
        data = entry["strategies"]["Personal"]
        self.assertEqual(data["general"], "Local")
        self.assertEqual(data["bosses"]["First"]["author"], "Ada")
        self.assertEqual(data["bosses"]["Second"]["author"], "Bram")
        self.assertEqual(data["bosses"]["Second"]["source"]["label"], "Team")
        self.assertEqual(data["bosses"]["Third"], "Stay")
        self.assertEqual(list(entry["roster"]["Day"]["Personal"]), ["First"])
        self.assertEqual(len(self.entry["roster"]["Day"]["Personal"]), 2)
        self.assertEqual(share.pack("Hall", entry, [])["notes"]["bosses"], data["bosses"])

    def test_older_reader_and_invalid_author(self):
        old = share.without_authors(self.doc)
        self.assertEqual(old["notes"]["bosses"]["Second"], {"notes": "Spread"})
        for bad in ([], "a\nb", "a" * 81):
            self.doc["notes"]["bosses"]["Second"]["author"] = bad
            with self.assertRaises(ValueError):
                share.validate(self.doc)

    def test_legacy_and_same(self):
        for v in (1, 2):
            doc = share.pack("Hall", {"bosses": {"Second": "Stack"}}, [])
            if v == 2:
                doc.update(version=2, set="Team")
            result, _ = share.import_selected("Hall", self.entry, doc, [], "Personal", {("boss", "Second")})
            self.assertEqual(result, self.entry)

    def test_inline_review(self):
        import tkinter as tk
        from tkinter import ttk
        from types import SimpleNamespace
        from forever_app.dungeons import bossreview
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        root.withdraw()
        bar = SimpleNamespace(instance="Hall", entry=self.entry, begin=lambda: None,
                              row=lambda: ttk.Frame(root),
                              buttons=lambda parent, text, action: ttk.Button(parent, command=action))
        review = bossreview.Review(bar, "Personal", self.doc, [], False)
        self.assertIn("Ada", review.panes[0].get("1.0", "end"))
        review.pick.current(1)
        review.display()
        review.choice.set(True)
        review.change()
        changed, _ = review.submit(self.entry)
        self.assertEqual(changed["strategies"]["Personal"]["bosses"]["Second"]["author"], "Bram")
        self.entry["strategies"]["Personal"]["general"] = "Edited"
        with self.assertRaises(ValueError):
            review.submit(self.entry)
