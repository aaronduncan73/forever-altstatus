import copy
from pathlib import Path
import tempfile
import unittest

from forever_app.quests import questnotes as q


class Documents(unittest.TestCase):
    def setUp(self):
        self.good = q.read(q.BUNDLE)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def test_seed_and_copy(self):
        clean = q.validate(self.good)
        self.assertEqual(clean, self.good)
        self.assertIsNot(clean["notes"]["97328"], self.good["notes"]["97328"])
        self.assertEqual(clean["notes"]["97328"]["spots"][0]["zone"], 1434)

    def test_rejections(self):
        for path, fields in [
                ([], dict(format="other", version=True, updated="2026-02-30", other=1, notes=[])),
                (["notes", "97328"], dict(tip="x"*301, checked="yesterday", by=4, name="Ada", spots={})),
                (["notes", "97328", "spots", 0],
                 dict(zone=2.5, kind="wrong", x=-1, y=101, owner="Ada", label="<b>"))]:
            for key, value in fields.items():
                doc = copy.deepcopy(self.good)
                target = doc
                for part in path:
                    target = target[part]
                target[key] = value
                with self.subTest(key=key), self.assertRaises(ValueError):
                    q.validate(doc)
        for key in ["x", "-1", "+1", "1.0", "001", "0", 42]:
            with self.assertRaises(ValueError):
                q.validate(q.document({key: self.good["notes"]["97328"]}))
        for value in [True, None, "1", float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                q.spot(dict(kind="do", zone=1434, x=value, y=0))

    def test_safe_text(self):
        note = self.good["notes"]["97328"]
        for tip in ["**go**", "<script>", "|Hitem:1|h", "[x](https://example.org)", "x\\ny"]:
            with self.assertRaises(ValueError):
                q.entry(dict(note, tip=tip.replace("\\n", "\n")))
        for link in ["http://example.org", "https://a@b", "file:///notes", "https://a:0",
                     "https://bad host", "https://a\\b", "https://", "https://a:99999"]:
            with self.assertRaises(ValueError):
                q.entry(dict(note, source=link))

    def test_limits_and_duplicates(self):
        for payload in [b" "*q.LIMIT + b"{}", b'{"notes":{},"notes":{}}', b"["*5000, b"xx"]:
            with self.assertRaises(ValueError):
                q.decode(payload)
        with self.assertRaisesRegex(ValueError, "512"):
            q.validate(dict(self.good, extra="x"*q.LIMIT))

    def test_newest_valid(self):
        cache = self.home / q.CACHE
        bundle = self.home / "base"
        bundle.write_bytes(q.encode(dict(self.good, version=2)))
        for version, expected in [(1, 2), (3, 3)]:
            cache.write_bytes(q.encode(dict(self.good, version=version)))
            self.assertEqual(q.load(self.home, bundle)["version"], expected)
        cache.write_bytes(b"{")
        self.assertEqual(q.load(self.home, bundle)["version"], 2)

    def test_live_priority_map_and_questie_fallback(self):
        from forever_app.equipment import gearplan
        book = q.Book(self.home)
        zone = gearplan.ZoneXP.__new__(gearplan.ZoneXP)
        zone.notes = book
        zone.zones = {33: "Stranglethorn Vale"}
        guess = {"start": (33, 11, 22, "Crate"), "do": None, "end": (33, 78, 79, "Bram")}
        zone._place_cache = {97328: guess}
        self.assertEqual(zone.quest_places(97328)["start"][:3], (33, 31.5, 12.8))
        calls = []
        parts = book.details(97328, lambda z, s: calls.append((z, s["x"])))
        next(p[2][1] for p in parts if p[0] == "Map")()
        self.assertEqual(calls, [("Stranglethorn Vale", 31.5)])
        book.personal["notes"]["97328"] = dict(self.good["notes"]["97328"], spots=[
            dict(kind="start", zone=1434, x=5, y=10), dict(kind="object", zone=1434, x=8, y=9)])
        self.assertEqual(zone.quest_places(97328), dict(guess, start=(33, 5, 10, "Crate"), do=(33, 8, 9)))
        self.assertEqual(guess["start"][1], 11)

    def test_personal_round_trip_and_failed_write(self):
        from unittest.mock import patch
        book = q.Book(self.home)
        note = dict(self.good["notes"]["97328"], tip="Upstairs")
        book.save(97328, note)
        book = q.Book(self.home)
        self.assertEqual(next(book.layers(97328)), ("Personal", note))
        book.save(97328, dict(note, tip="Downstairs"))
        with patch("os.replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                book.save(97328, None)
        self.assertEqual(book.personal, q.Book(self.home).personal)
        self.assertEqual(next(book.layers(97328))[1]["tip"], "Downstairs")
        book.save(97328, None)
        self.assertEqual(next(q.Book(self.home).layers(97328))[0], "Shared")
        # A damaged primary with no usable backup still blocks saving.
        book.path.with_name(book.path.name + ".bak").unlink()
        book.path.write_bytes(b"{")
        with self.assertRaises(ValueError):
            q.Book(self.home).save(97328, note)
        self.assertEqual(book.path.read_bytes(), b"{")

    def test_companion_requires_matching_objective_and_missing_endpoint(self):
        from forever_altstatus.saved import companion as companion_data
        from types import SimpleNamespace
        row = dict(kind="start", map=1434, x=.42, y=.55, at=100)
        rows = companion_data.quest_spots({"questSpots": {8: {
            1: row, 2: dict(row, kind="end"), 3: dict(row, kind="object", item=42),
            4: dict(row, x=float("nan")), 5: dict(row, y=True)}}})[8]
        self.assertEqual(len(rows), 3)
        book = q.Book(self.home)
        zx = SimpleNamespace(_questie_places=lambda _: {"start": (33, 22, 33, "Ada")})
        self.assertEqual([s["kind"] for s in book.suggestions(8, rows, zx)], ["end"])
        suggestions = book.suggestions(8, rows, zx, [("item", 42, "Box")])
        self.assertEqual(suggestions[1], dict(kind="object", zone=1434, x=42, y=55))
        self.assertFalse(book.personal["notes"])
        book.save(8, dict(tip="", spots=suggestions, checked="2026-12-16"))
        self.assertFalse(book.suggestions(8, rows, zx, [("item", 42, "Box")]))

    def test_only_selected_data_leaves_the_machine(self):
        from urllib.parse import parse_qs, urlsplit
        folder = self.home / "Bram" / "SavedVariables"
        folder.mkdir(parents=True)
        (folder / "DataStore.lua").write_text(
            'DataStore_CharacterIDs = { ["Set"] = { ["Default.Example Realm.Ada"] = 1, }, }')
        names = q.aliases([("Bram", str(folder))], [])
        self.assertIn("Example Realm", names)
        note = dict(tip="Ask aDa on Example Realm or Bram#1234", by="Bram",
                    spots=[dict(kind="do", zone=1434, x=10, y=5, label="Ada's spot")],
                    source="https://example.org/%41da", checked="2026-12-16")
        personal = q.document({"1": note, "2": note})
        point = dict(kind="object", zone=1434, x=10, y=10, owner="Bram", at=42)
        doc = q.export(personal, [1], [(1, point), (3, point)], names)
        self.assertEqual(set(doc["notes"]), {"1", "3"})
        self.assertEqual(len(doc["notes"]["1"]["spots"]), 2)
        text = q.encode(doc).decode()
        for term in ("ada", "bram", "example", "source", "owner", "1234", "41da"):
            self.assertNotIn(term, text.lower())
        self.assertEqual(note["by"], "Bram")
        url, attach = q.issue(text)
        self.assertFalse(attach)
        self.assertEqual(parse_qs(urlsplit(url).query)["body"], [text])
        url, attach = q.issue(" " * 2500)
        self.assertTrue(attach)
        self.assertIn("attach", url)
        self.assertLess(len(url), 2000)
        with self.assertRaises(ValueError):
            q.export(personal, [], [], names)

    def test_review_rejects_bad_files_and_preserves_conflicts(self):
        old = self.good["notes"]["97328"]
        files = []
        for i, raw in enumerate([b"{", b"x" * (q.LIMIT+1), q.encode(q.document(
                {"1": dict(old, tip="<script>")}))]):
            files.append(self.home / str(i))
            files[-1].write_bytes(raw)
        first = dict(old, tip="Upstairs")
        other = dict(old, tip="Downstairs")
        for i, doc in enumerate([{"97328": first, "4": first}, {"97328": other, "4": first}]):
            files.append(self.home / f"file{i}")
            files[-1].write_bytes(q.encode(q.document(doc, 100)))
        rows, errors = q.preview(self.good, files)
        self.assertEqual(len(errors), 3)
        self.assertEqual([r[1] for r in rows], ["Conflict", "Conflict", "New"])
        self.assertEqual(q.preview(self.good, files[3:4])[0][0][1], "Changed")
        merged = q.merge(self.good, {"97328": other})
        self.assertEqual(merged["version"], self.good["version"] + 1)
        self.assertEqual(merged["notes"], {"97328": other})
        self.assertEqual(q.read(q.BUNDLE), self.good)
        new = dict(old, tip="", spots=[dict(kind="end", zone=1434, x=50, y=40)])
        combined = q.add_spots(old, new)
        self.assertEqual(combined["tip"], old["tip"])
        self.assertEqual(len(combined["spots"]), 2)
        with self.assertRaises(ValueError):
            q.merge(self.good, {})

    def test_delivery_once_quietly_and_only_when_enabled(self):
        import hashlib
        calls = []
        current = self.good["version"]
        def fetch(name, limit):
            calls.append(name)
            return (q.encode(info) if name == "delivery.json" else raw)[:limit+1]
        def refresh():
            return q.refresh(self.home, True, fetch)
        raw = q.encode(dict(self.good, version=current + 1))
        info = dict(how="Review before submitting.", version=current + 1,
                    sha256=hashlib.sha256(raw).hexdigest())
        self.assertIsNone(q.refresh(self.home, False, fetch))
        self.assertEqual(calls, [])
        self.assertEqual(refresh()["version"], current + 1)
        info["how"] = "New instructions"
        self.assertEqual(refresh()["version"], current + 1)
        self.assertEqual(q.instructions(self.home), info["how"])
        self.assertEqual(calls, ["delivery.json", "questnotes.json", "delivery.json"])
        info["version"] = current
        self.assertIsNone(refresh())
        self.assertEqual(calls.count("questnotes.json"), 1)
        info["version"] = current + 2
        self.assertIsNone(refresh())  # payload version mismatch
        raw = q.encode(dict(self.good, version=current + 2))
        self.assertIsNone(refresh())  # checksum mismatch
        raw = b"{"
        self.assertIsNone(refresh())
        def offline(*args):
            raise TimeoutError()
        self.assertIsNone(q.refresh(self.home, True, offline))
        self.assertEqual(q.load(self.home)["version"], current + 1)
        (self.home / q.INFO_CACHE).write_bytes(b"bad")
        self.assertEqual(q.instructions(self.home), q.metadata(q.DELIVERY.read_bytes())["how"])

    def test_editor_detects_stale_personal_copy(self):
        one, two = q.Book(self.home), q.Book(self.home)
        note = self.good["notes"]["97328"]
        one.save(97328, note)
        with self.assertRaisesRegex(ValueError, "changed on disk"):
            two.save(97328, dict(note, tip="Changed"))
        self.assertEqual(one.personal, q.Book(self.home).personal)

    def test_what_is_typed_outlasts_a_closed_page(self):
        import tkinter as tk
        from forever_app.quests.questnotesui import Editor, embed
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No Tk display")
        self.addCleanup(root.destroy)
        text = tk.Text(root)
        text.pack()
        book = q.Book(self.home)

        def page():
            editor = Editor(text, book, 97328, None, lambda: None)
            embed(text, editor)
            root.update()
            return editor
        first = page()
        self.assertIsNone(first.form)
        first.edit()
        first.tip.insert("1.0", "Ask at the gate.")
        first.tip.focus_force()
        root.update()
        first.tip.event_generate("<KeyRelease>", keysym="period")
        first.destroy()                         # Escape, a link, a row in a list
        again = page()
        self.assertEqual(again.tip.get("1.0", "end-1c"), "Ask at the gate.")
        again.save()
        self.assertEqual(book.personal["notes"]["97328"]["tip"], "Ask at the gate.")
        self.assertIsNone(page().form)

    def test_drawer_selection_and_review(self):
        import tkinter as tk
        from forever_app.quests.questnotesui import Share, Review, embed
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("No Tk display")
        self.addCleanup(root.destroy)
        root.geometry("380x560")
        text = tk.Text(root)
        text.pack(fill="both", expand=True)
        book = q.Book(self.home)
        note = dict(self.good["notes"]["97328"], tip="Ask Ada.")
        book.save(97328, note)
        panel = Share(text, book, {"Ada"}, [("Personal", 97328, None)])
        embed(text, panel)
        root.update()
        self.assertFalse(panel.picked)
        panel.rows.event_generate("<Button-1>", x=8, y=8)
        root.update()
        self.assertEqual(panel.picked, {0})
        proposal = panel.export(panel.picked)
        self.assertNotIn("Ada", q.encode(proposal).decode())
        path = self.home / "sample.questnotes.json"
        path.write_bytes(q.encode(proposal))
        panel.destroy()
        sheet = Review(text, book)
        embed(text, sheet)
        sheet.review([path])
        root.update()
        self.assertLess(sheet.winfo_width(), text.winfo_width())
        self.assertFalse(sheet.accepted)
        sheet.accept()
        self.assertIn("97328", sheet.accepted)
        sheet.undo()
        self.assertFalse(sheet.accepted)
