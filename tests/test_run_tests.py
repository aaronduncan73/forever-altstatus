"""The tests are shared between machines: none may be left out, and each may run only once."""
import gc
import io
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

from forever_app.program import background
from tools import run_tests

ROOT = Path(__file__).resolve().parents[1]
NAMES = sorted(path.stem for path in (ROOT/"tests").glob("test_*.py"))


class Shares(unittest.TestCase):
    def test_every_file_is_in_one_part(self):
        for parts in (1, 2, 3, 5):
            self.assertEqual(sorted(sum(run_tests.share(NAMES, parts), [])), NAMES)

    def test_the_parts_take_about_as_long(self):
        self.assertLessEqual(set(run_tests.SECONDS), set(NAMES))
        for parts in (3, 4):
            times = [sum(run_tests.SECONDS.get(n, 1) for n in part) for part in run_tests.share(NAMES, parts)]
            self.assertLess(max(times) - min(times), 10)

    def test_every_part_runs(self):
        for name, systems in (("release.yml", 2), ("maintainability.yml", 2)):      # Windows and Mac, Linux and Windows
            text = (ROOT/".github/workflows"/name).read_text(encoding="utf-8")
            parts = [re.findall(r"\d+/\d+", line) for line in re.findall(r"part: \[(.+)\]", text)]
            self.assertEqual(len(parts), systems, name)
            for listed in parts:
                self.assertEqual(listed, [f"{n}/{len(listed)}" for n in range(1, len(listed)+1)])


class Memory(unittest.TestCase):
    def test_it_is_collected_between_two_files_only(self):
        """Not in the middle of a test, where a worker's thread may be the one that clears away an earlier window."""
        seen = []

        class One(unittest.TestCase):
            def test(self):
                seen.append(gc.isenabled())

        before = gc.isenabled()
        with patch.object(gc, "collect") as collect:
            files = [unittest.defaultTestLoader.loadTestsFromTestCase(One) for _ in range(2)]
            result = run_tests.run(files, stream=io.StringIO())
        self.assertEqual((seen, result.testsRun, collect.call_count), ([False, False], 2, 2))
        self.assertEqual(gc.isenabled(), before)

    def test_a_file_that_starts_the_program_changes_nothing_for_the_next(self):
        class One(unittest.TestCase):
            def test(self):
                sys.setswitchinterval(background.TURN)

        before = sys.getswitchinterval()
        run_tests.run([unittest.defaultTestLoader.loadTestsFromTestCase(One)], stream=io.StringIO())
        self.assertEqual(sys.getswitchinterval(), before)


if __name__ == "__main__":
    unittest.main()
