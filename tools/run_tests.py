"""Run the tests, or one part of them, so that several machines can share the work.

    python tools/run_tests.py               every test, like python -m unittest discover tests
    python tools/run_tests.py --part 2/3    the second of three parts

A part needs a screen of its own: the window tests press keys, and two windows on one screen take the keyboard
from each other. Every test file belongs to exactly one part (tests/test_run_tests.py checks that).
"""
import argparse
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Roughly how long the slow files take, to share them out evenly: seconds, with more for those a Mac is slow at. A file that isn't here counts as 1.
SECONDS = {"test_click_through": 33, "test_screens": 29, "test_whats_this": 32, "test_help": 38, "test_tab_links": 12,
           "test_item_links": 10, "test_commands": 11, "test_map_visits": 6, "test_character_picker": 5,
           "test_accounts": 4, "test_own_check": 4, "test_app_services": 4, "test_architecture": 4,
           "test_panel_refresh": 4, "test_safe_saving": 3, "test_preferred": 3, "test_canvas_keys": 3,
           "test_quest_visit": 3, "test_maplayers": 3, "test_network": 3}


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
    result = unittest.TextTestRunner(durations=8).run(unittest.TestSuite(found[name] for name in chosen))
    return 0 if result.wasSuccessful() and result.testsRun == count else 1


if __name__ == "__main__":
    sys.exit(main())
