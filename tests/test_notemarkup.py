"""Strategy notes stay plain on disk, styled on screen and byte-safe in chat."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from forever_app.dungeons import dungeonshare
from forever_app.dungeons.notemarkup import parse, strip
from forever_app.dungeons import strategies
from forever_app.dungeons.strategyui import BossCard, RunNotes, StrategyPage, note_writer


URL = "https://example.org/plan_(raid)?a=1&b=two_words#phase-2"


def address(text):
    """What the first words of this text open."""
    with patch("webbrowser.open") as opened:
        text.links.follow(next(t for t in text.tag_names("1.0") if t in text.links.actions))
    return opened.call_args.args[0]


class MarkupTests(unittest.TestCase):
    def test_plain_text_is_unchanged(self):
        text = "  Meet Ada at 7.5%.\n\nBram_1_2  2 * 3  # no heading\n"
        self.assertEqual(parse(text), [(text, (), None)])
        self.assertEqual(parse(""), [])
        self.assertEqual(strip(text), text)

    def test_nested_styles_and_touching_closers(self):
        self.assertEqual(parse("**Stay *together***"), [
            ("Stay ", ("bold",), None), ("together", ("bold", "italic"), None)])
        self.assertEqual(parse("***both***"), [("both", ("bold", "italic"), None)])
        self.assertEqual(parse("__~_Ada_~__"), [("Ada", ("underline", "small", "italic"), None)])

    def test_unpaired_markers_and_odd_runs_stay_literal(self):
        for text in ("**wait\nthen**", "no __end", "*a**", "a~", "****", "~~~~",
                     "___", "***odd*", "** **", "**a*", "__b_", "# ", "- ", "[plan](https://)"):
            with self.subTest(text=text):
                self.assertEqual(strip(text), text)
        self.assertEqual(strip("**open *closed*"), "**open closed")

    def test_headings_bullets_and_line_boundaries(self):
        text = "# **Ready**\n- ~Wait~\n  - Later\n#no\n-yes"
        self.assertEqual(strip(text), "Ready\n• Wait\n  - Later\n#no\n-yes")
        self.assertIn(("Ready", ("heading", "bold"), None), parse(text))
        self.assertIn(("Wait", ("bullet", "small"), None), parse(text))

    def test_labelled_link_preserves_nested_styles_and_destination(self):
        text = f"**[__Ada__ *Bram*]({URL})**"
        self.assertEqual(parse(text), [
            ("Ada", ("bold", "underline"), URL), (" ", ("bold",), URL),
            ("Bram", ("bold", "italic"), URL)])
        self.assertEqual(strip(text), "Ada Bram")
        self.assertEqual(strip(text, chat_bytes=254), f"Ada Bram ({URL})")

    def test_bare_links_and_punctuation(self):
        text = f"({URL}). HTTP://example.org/a%20b!"
        self.assertEqual([u for _, _, u in parse(text) if u], [URL, "HTTP://example.org/a%20b"])
        self.assertEqual(strip(text, chat_bytes=254), text)
        self.assertEqual(parse(f"**_{URL}_**"), [(URL, ("bold", "italic"), URL)])

    def test_other_schemes_and_bad_web_addresses_are_literal(self):
        for url in ("javascript:alert(1)", "mailto:ada@example.org", "ftp://example.org/_plan_",
                    "file:///notes", "https://[", "http://", "https://example.org:bad",
                    "https://ada@example.org", "https://example.org\\x"):
            for text in (url, f"[plan]({url})"):
                with self.subTest(text=text):
                    self.assertEqual(parse(text), [(text, (), None)])

    def test_labels_and_storage_have_different_jobs(self):
        raw = "# **Start** [here](https://example.org)"
        self.assertEqual(strategies.preview(raw), "Start here")
        self.assertEqual(strategies.summary({"summary": raw}), "Start here")
        self.assertEqual(strategies.summary(raw), "")
        self.assertEqual(strategies.compact_card({"notes": raw}), raw)

    def test_unchanged_v3_round_trip(self):
        notes = {"general": "# Plan", "trash": "- **Wait**",
                 "bosses": {"First": {k: f"[__Ada__]({URL})" for k in strategies.SECTIONS},
                            "Second": "*Bram*"}}
        doc = dungeonshare.pack("Hall", notes, [])
        self.assertEqual(doc["version"], 3)
        self.assertEqual(doc["notes"], notes)
        entry, _ = dungeonshare.import_set("Hall", {}, doc, [], "Team")
        self.assertEqual(entry["strategies"]["Team"], notes)

    def test_measure_after_stripping_and_include_prefix(self):
        prefix = "[First] "
        suffix = f" ({URL})"
        left = 255 - len((prefix + suffix).encode())
        label = "é" * (left // 2) + "x" * (left % 2)
        for extra in ("", "x"):
            text = f"**[{label}{extra}]({URL})**"
            lines = [strategies.brief_line(text, prefix)]
            self.assertEqual(lines, [prefix + label + extra + ("" if extra else suffix)])
        self.assertEqual(len((prefix + label + suffix).encode()), 255)

    def test_long_utf8_words_split_without_losing_characters(self):
        word = "界é" * 150
        full = strategies.brief_line(f"__{word}__")
        lines = [piece for *_, piece in strategies.chat_pieces(full)]
        self.assertEqual("".join(lines), word)
        self.assertTrue(all(0 < len(line.encode()) <= 255 for line in lines))

    def test_brief_preserves_boss_and_slot_names_and_avoids_double_bullets(self):
        card = {"summary": "**Stack**", "abilities": f"- *Wait*\n- [Plan]({URL})",
                "slots": {"A_B_C": "~Watch~ __Bram__"}}
        brief = strategies.brief({}, "2026-12-15", "Team", ["First"], {"First": card})
        self.assertEqual(brief.splitlines(), ["[First] Stack", "• Wait", f"• Plan ({URL})",
                                              "A_B_C — Unassigned — Watch Bram"])


class ChatPieces(unittest.TestCase):
    def pieces(self, text):
        chunks = [piece for *_, piece in strategies.chat_pieces(text)]
        self.assertTrue(all(0 < len(piece.encode()) <= 255 for piece in chunks))
        return chunks

    def test_exact_boundary_and_independent_lines(self):
        line = "[É] " + "é" * 125
        self.assertEqual(len(line.encode()), 255)
        self.assertEqual(self.pieces(line + "\n\nWait"), [line, "Wait"])
        self.assertEqual(self.pieces(line + " go"), [line, "[É] go"])
        self.assertEqual(self.pieces(""), [])

    def test_breaks_before_words_and_repeats_full_boss(self):
        first = "[Ada Bram] " + "go " * 79 + "wait"
        self.assertEqual(self.pieces(first + " away now"), [first, "[Ada Bram] away now"])
        self.assertEqual(self.pieces("[" + "x" * 260 + "] go")[0], "[" + "x" * 254)

    def test_hard_split_preserves_every_unicode_character(self):
        word = "🌊界é" * 200
        pieces = self.pieces("[Ada] " + word)
        self.assertTrue(all(part.startswith("[Ada] ") for part in pieces))
        self.assertEqual("".join(part[6:] for part in pieces), word)


class ReaderTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.root.destroy)
        self.root.geometry("660x390")
        self.errors = []
        self.root.report_callback_exception = lambda typ, exc, tb: self.errors.append(exc)
        self.pick, self.changed = Mock(), Mock()

    def settle(self):
        self.root.update()
        if self.errors:
            raise self.errors[0]

    def test_copy_chat_cycle_highlight_reset_and_empty(self):
        data = {"bosses": {"Ada": {"summary": "🌊" * 62 + " wait"}, "Bram": {"summary": "Go"}}}
        card = BossCard(self.root, Mock(), Mock(), Mock(), Mock(), lambda: list(data["bosses"]))
        card.pack(fill="both", expand=True)
        card.view.set("Brief")

        def show(name):
            card.show(("Hall", "Personal", name), {}, data, True, "tank", "", ("", ""))
            self.settle()

        def control(label):
            bar = card.tools.winfo_children()[0]
            return next(w for w in bar.winfo_children() if "text" in w.keys() and w.cget("text") == label)

        def selected():
            text = next(w for w in card.body.winfo_children() if isinstance(w, tk.Text))
            return text.get("sel.first", "sel.last")

        with patch.object(card, "clipboard_clear"), patch.object(card, "clipboard_append") as copy:
            show("Ada")
            first = "[Ada] " + "🌊" * 62
            copy.side_effect = tk.TclError("busy")
            control("Copy line 1 of 2").invoke()
            self.assertIn("Try again", card.tools.winfo_children()[1].cget("text"))
            copy.side_effect = None
            control("Copy line 1 of 2").invoke()
            copy.assert_called_with(first)
            self.assertEqual(selected(), first)
            control("Copy line 2 of 2").invoke()
            copy.assert_called_with("[Ada] wait")
            self.assertEqual(selected(), "wait")
            self.assertTrue("Copied line 2 of 2" in card.tools.winfo_children()[1].cget("text"))
            control("Copy line 1 of 2").invoke()
            control("Copy").invoke()
            copy.assert_called_with(first + " wait")
            control("Select All").invoke()
            self.assertEqual(selected(), first + " wait")
            control("Whole instance").invoke()
            control("Copy line 1 of 3").invoke()
            show("Bram")
            control("Copy line 1 of 1").invoke()
            copy.assert_called_with("[Bram] Go")
            show("Empty")
            for label in ("Copy", "Select All", "Copy line"):
                self.assertTrue(control(label).instate(["disabled"]))

    def run_page(self, data, readonly=True):
        page = RunNotes(self.root, ttk.Frame(self.root), lambda: ["First", "Second"],
                        self.pick, Mock(), self.changed)
        page.pack(fill="both")
        page.load(("Hall", "Default" if readonly else "Personal"), data, readonly, "")
        page.show("read")
        self.settle()
        return page

    def test_short_page_scrolls_for_editing_but_keeps_real_reader_height(self):
        self.root.geometry("600x150")
        viewport = StrategyPage(self.root)
        viewport.pack(fill="both", expand=True)
        split = ttk.Frame(viewport.content)
        page = RunNotes(viewport.content, split, lambda: [], self.pick, Mock(), self.changed)
        page.pack(fill="both")
        viewport.track(page)
        page.load(("Hall", "Personal"), {"general": "# Ready\n" * 24, "trash": "Go"}, False, "")
        page.switch("read")
        self.settle()
        self.assertTrue(page.jump.winfo_ismapped())
        self.assertFalse(viewport.scroll.winfo_ismapped())
        page.switch("edit")
        self.settle()
        self.assertTrue(viewport.scroll.winfo_ismapped())
        self.assertTrue(all(w.winfo_height() > 10 for w in page.fields.values()))
        viewport.canvas.yview_moveto(1)
        self.settle()
        self.assertGreater(viewport.canvas.yview()[0], 0)
        page.switch("map")
        self.settle()
        self.assertTrue(viewport.scroll.winfo_ismapped())
        self.assertEqual(viewport.canvas.yview()[0], 0)
        page.switch("read")
        self.settle()
        self.assertFalse(viewport.scroll.winfo_ismapped())
        self.assertTrue(page.jump.winfo_ismapped())

    def test_default_run_tags_and_keyboard_order(self):
        page = self.run_page({"general": f"# **Ready**\n- __[~*Plan*~]({URL})__"})
        text = page.reader
        self.assertTrue(text.tag_ranges("note_heading"))
        self.assertTrue(text.tag_ranges("note_bold"))
        index = text.tag_ranges("note_web")[0]
        tags = text.tag_names(index)
        for tag in ("note_underline", "note_bullet", "note_small", "note_italic"):
            self.assertIn(tag, tags)
        self.assertTrue(text.tag_cget("note_bullet", "lmargin2"))
        with patch("webbrowser.open") as opened:
            page.links.arrive()
            page.links.press()
            opened.assert_called_once_with(URL)
            self.assertEqual(page.mode, "read")
            for _ in range(2):
                page.links.move(Mock(keysym="Right"))
            page.links.press()
            self.pick.assert_called_once_with("Second")
        self.changed.assert_not_called()

    def test_jump_tracks_formatted_height_and_redraw_discards_old_targets(self):
        page = self.run_page({"general": "# Heading\n" * 32 + URL, "trash": "- **Wait**"})
        self.assertTrue(page.jump.winfo_ismapped())
        page.jump_to_trash(None)
        self.settle()
        self.assertIsNotNone(page.reader.bbox("trash"))
        self.assertTrue(page.reader.compare("trash", "<", "notes_end"))
        page.load(("Hall", "Team"), {"general": "Ready", "trash": "Go"}, False, "")
        self.settle()
        self.assertFalse(page.jump.winfo_ismapped())
        self.assertEqual(len(page.links.actions), 2)            # the bosses
        self.assertFalse(page.reader.tag_ranges("note_web"))

    def test_toolbar_shortcuts_undo_and_immediate_save(self):
        data = {"general": "Ada\nBram"}
        page = self.run_page(data, False)
        page.switch("edit")
        field = page.fields["general"]
        field.focus_force()
        self.settle()
        for key, marker in (("b", "**"), ("i", "*"), ("u", "__")):
            field.tag_add("sel", "1.0", "end-1c")
            field.event_generate(f"<Control-{key}>")
            self.settle()
            self.assertEqual(data["general"], f"{marker}Ada{marker}\n{marker}Bram{marker}")
            field.edit_undo()
            self.settle()
            self.assertEqual(data["general"], "Ada\nBram")
        self.changed.assert_called()

    def test_toolbar_inserts_editable_templates_and_preserves_selection_space(self):
        data = {"general": "Ada "}
        page = self.run_page(data, False)
        page.switch("edit")
        self.settle()
        field = page.fields["general"]
        header = page.editor.grid_slaves(row=0)[0]
        bar = next(w for w in header.winfo_children() if isinstance(w, ttk.Frame))
        buttons = {b.cget("text"): b for b in bar.winfo_children()}
        field.tag_add("sel", "1.0", "end-1c")
        buttons["Link"].invoke()
        self.assertEqual(data["general"], "[Ada](https://) ")
        self.assertEqual(field.get("insert", "insert+1c"), ")")
        field.insert("insert", "example.org")
        field.mark_set("insert", "end-1c")
        buttons["B"].invoke()
        field.insert("insert", "Bram")
        buttons["Heading"].invoke()
        self.settle()
        self.assertEqual(data["general"], "# [Ada](https://example.org) **Bram**")

    def test_card_editor_and_lead(self):
        card = BossCard(self.root, self.changed, Mock(), Mock(), Mock(), Mock())
        card.pack(fill="both", expand=True)
        data = {"bosses": {"First": {"summary": "Ready", "tank": f"**[Plan]({URL})**"}}}
        card.show(("Hall", "Personal", "First"), {}, data, False, "tank", "", ("", ""))
        card.edit()
        self.settle()
        field = card.fields["summary"]
        field.focus_force()
        self.settle()
        field.selection_range(0, "end")
        field.event_generate("<Control-u>")
        self.settle()
        self.assertEqual(data["bosses"]["First"]["summary"], "__Ready__")
        self.assertEqual(set(card.fields), set(strategies.SECTIONS))
        card.view.set("Lead")
        card.finish()
        self.settle()
        form = card.canvas.winfo_children()[0]
        role = next(w for w in form.winfo_children() if isinstance(w, tk.Text))
        self.assertTrue(role.tag_ranges("note_bold"))
        self.assertEqual(address(role), URL)
        self.assertEqual(role.get("1.0", "end-1c"), "Plan")

    def test_summary_writer_keeps_heading_and_url_tags_separate_from_credit(self):
        text = tk.Text(self.root)
        text.tag_configure("head")
        note_writer(text).insert(f"[**Go**]({URL})", head=True)
        self.assertIn("head", text.tag_names("1.0"))
        self.assertIn("note_bold", text.tag_names("1.0"))
        self.assertEqual(address(text), URL)
        self.assertNotIn("link", text.tag_names("1.0"))
