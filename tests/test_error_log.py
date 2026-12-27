"""The error log keeps each place that fails, once per run, and says which version it was."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from forever_app.program import about, background, diagnostics, errlog


class AtOnce:
    """A thread that has done its work when it is started."""

    def __init__(self, target, daemon):
        self.start = target


def first(book):
    return book["first"]


def second(book):
    return book["second"]


def damaged(_book):
    return json.loads("{")


class Log(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for replaced in (patch.multiple(errlog, LOG_FILE=str(Path(folder.name)/"log"), _seen=set()),
                         patch.object(background, "Thread", AtOnce)):
            replaced.start()
            self.addCleanup(replaced.stop)

    def headings(self):
        return [entry.split("\n")[0].split("  ")[1:] for entry in diagnostics.recent_errors(errlog.LOG_FILE)]

    def test_each_place_that_fails_in_the_background(self):
        for work in (first, second, first, second):
            background.start(Mock(), lambda work=work: work({}), Mock(), Mock())
        lines = [work.__code__.co_firstlineno + 1 for work in (first, second)]
        self.assertEqual(self.headings(), [[about.VERSION, f"test_error_log.py:{line} {name}"]
                                           for line, name in zip(lines, ("first", "second"), strict=True)])

    def test_the_place_is_ours_and_not_in_a_library(self):
        background.start(Mock(), lambda: damaged({}), Mock())
        self.assertIn("json", Path(errlog.LOG_FILE).read_text(encoding="utf-8"))
        self.assertRegex(self.headings()[0][1], r"^test_error_log\.py:\d+ damaged$")

    def test_a_place_can_have_a_name(self):
        for work in (first, second, second):
            try:
                work({})
            except KeyError:
                errlog.note("Reading a book")
        self.assertEqual(self.headings(), [[about.VERSION, "Reading a book"]] * 2)

    def test_something_that_was_put_right_has_no_place(self):
        errlog.note()
        self.assertRegex(self.headings()[0][1], r"^test_error_log\.py:\d+ test_something")


if __name__ == "__main__":
    unittest.main()
