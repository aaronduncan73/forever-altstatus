"""The release tests are shared between machines: none may be left out, and each may run only once."""
from pathlib import Path
import re
import unittest

from tools import run_tests

ROOT = Path(__file__).resolve().parents[1]
NAMES = sorted(path.stem for path in (ROOT/"tests").glob("test_*.py"))


class Shares(unittest.TestCase):
    def test_every_file_is_in_one_part(self):
        for parts in (1, 2, 3, 5):
            self.assertEqual(sorted(sum(run_tests.share(NAMES, parts), [])), NAMES)

    def test_the_parts_take_about_as_long(self):
        self.assertLessEqual(set(run_tests.SECONDS), set(NAMES))
        times = [sum(run_tests.SECONDS.get(n, 1) for n in part) for part in run_tests.share(NAMES, 3)]
        self.assertLess(max(times) - min(times), 10)

    def test_the_release_runs_every_part(self):
        text = (ROOT/".github/workflows/release.yml").read_text(encoding="utf-8")
        parts = [re.findall(r"\d+/\d+", line) for line in re.findall(r"part: \[(.+)\]", text)]
        self.assertEqual(len(parts), 2)         # Windows and Mac
        for listed in parts:
            self.assertEqual(listed, [f"{n}/{len(listed)}" for n in range(1, len(listed)+1)])


if __name__ == "__main__":
    unittest.main()
