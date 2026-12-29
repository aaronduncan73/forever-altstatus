"""Run the tests, or one part of them, so that several machines can share the work.

    python tools/run_tests.py               every test, like python -m unittest discover tests
    python tools/run_tests.py --part 2/3    the second of three parts

A part needs a screen of its own: the window tests press keys, and two windows on one screen take the keyboard
from each other. Every test file belongs to exactly one part (tests/test_run_tests.py checks that).
"""
import argparse
import gc
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Roughly how long the slow files take, to share them out evenly: seconds, with more for those a Mac is slow at. A file that isn't here counts as 1.
SECONDS = {f"test_{name}": seconds for seconds, names in {
    36: "help",
    33: "click_through",
    30: "whats_this",
    29: "screens",
    18: "keyboard",
    16: "find_boxes",
    12: "addon_help item_links tab_links",
    11: "panel_refresh",
    9: "safe_saving unreadable_quests",
    8: "small_comforts",
    7: "commands lines_agree map_visits ten_again worth_keeping",
    6: "network",
    5: "character_picker one_price own_check rank_quests refresh_in_steps ten_more todo_lines upgrade_list",
    4: "accounts architecture doll_fit doubtful_prices held_gear makeroom next_steps "
       "poor_connection preferred search_page talents whoserves",
    3: "app_services canvas_keys gold maplayers quest_visit sitting todo"}.items() for name in names.split()}


def discover():
    """{file name: its tests}, found the way unittest finds them."""
    found = {}
    for suite in unittest.TestLoader().discover(str(ROOT/"tests")):
        for test in each(suite):
            name = type(test).__module__.rpartition(".")[2]
            # A file that can't be read is one failing test named after the file.
            name = test.id().rpartition(".")[2] if name == "loader" else name
            found[name] = suite
            break
    return found


def each(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from each(test)
        else:
            yield test


def share(names, parts):
    """The names in that many lists that take about as long as each other."""
    lists = [[] for _ in range(parts)]
    for name in sorted(names, key=lambda n: (-SECONDS.get(n, 1), n)):
        min(lists, key=lambda part: sum(SECONDS.get(n, 1) for n in part)).append(name)
    return [sorted(part) for part in lists]


class File(unittest.TestSuite):
    """One file's tests. Memory is collected after them, and never during a test: when a worker's thread clears away
    the closed window of an earlier test, Tcl ends the whole run. And a file that starts the program itself doesn't leave the
    others with its way to share the time between threads, which takes the window tests on Windows ten times as long."""

    def run(self, result, debug=False):
        turn = sys.getswitchinterval()
        super().run(result, debug)
        sys.setswitchinterval(turn)
        gc.collect()
        return result


def run(suites, stream=None):
    automatic = gc.isenabled()
    gc.disable()
    try:
        return unittest.TextTestRunner(stream, durations=8).run(unittest.TestSuite(File(suite) for suite in suites))
    finally:
        if automatic:
            gc.enable()


def part(text):
    number, _, parts = text.partition("/")
    if not (number.isdigit() and parts.isdigit() and 1 <= int(number) <= int(parts)):
        raise argparse.ArgumentTypeError("write it as 1/3")
    return int(number), int(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--part", type=part, default=(1, 1), help="Which part, such as 2/3")
    number, parts = parser.parse_args().part
    sys.path.insert(0, str(ROOT))
    found = discover()
    chosen = share(found, parts)[number-1]
    count = sum(found[name].countTestCases() for name in chosen)
    total = sum(suite.countTestCases() for suite in found.values())
    print(f"Part {number} of {parts}: {count} of {total} tests, {len(chosen)} of {len(found)} files", flush=True)
    result = run([found[name] for name in chosen])
    skipped = "".join(f"Skipped: {test.id()}: {why}\n" for test, why in result.skipped)
    print(skipped, end="")
    if target := os.environ.get("GITHUB_STEP_SUMMARY"):         # the first page of a run on GitHub
        with open(target, "a", encoding="utf-8") as page:
            page.write(f"Part {number} of {parts}: {result.testsRun} tests\n\n{skipped}")
    return 0 if result.wasSuccessful() and result.testsRun == count else 1


if __name__ == "__main__":
    sys.exit(main())
