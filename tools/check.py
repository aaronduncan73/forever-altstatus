"""Every check that GitHub runs, with one command. Run it before you push.

    python tools/check.py               everything, a few minutes
    python tools/check.py --quick       all but the tests: seconds rather than minutes
    python tools/check.py --only NAME   the checks whose name starts with NAME, such as "Bundled data"
    python tools/check.py --base REF    compare the code measurements with REF (default: origin/main)

It needs the packages in .github/requirements-quality.txt and requirements-tests.txt. A check whose
program isn't installed is named at the end, because GitHub will still run it. There, and for a check
that you name, it counts as a failure.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
DATA = ("make_citystreets", "make_flights", "make_itemquests", "make_journeys", "make_questnotes", "make_questtimes",
        "make_routes", "make_zoneborders")
PARTS = 3


def screens():
    """How to give each window test a screen of its own, or None where they must share the real one."""
    if sys.platform.startswith("linux") and shutil.which("xvfb-run"):
        return ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24"]
    return None


def lua():
    return next((path for name in ("lua5.1", "lua51", "lua") if (path := shutil.which(name))), None)


def quick_checks(base):
    """[(name, command, None or what is missing)]"""
    yield "Code measurements", [PYTHON, "tools/maintainability.py", "--base", base], None
    beside = Path(PYTHON).with_name("basedpyright")
    checker = shutil.which("basedpyright") or shutil.which(str(beside))
    yield "Types", [checker, "--pythonpath", PYTHON, "--baselinemode=discard"], None if checker else "basedpyright"
    yield "Release numbers", [PYTHON, "tools/release_notes.py"], None
    for name in DATA:
        yield f"Bundled data: {name}", [PYTHON, f"tools/{name}.py", "--check"], None
    interpreter = lua()
    for path in sorted((ROOT/"tests").glob("*.lua")):
        yield f"Companion addon: {path.stem}", [interpreter, f"tests/{path.name}"], None if interpreter else "Lua 5.1"


def test_checks():
    own = screens()
    if own is None:
        return [("Tests", [PYTHON, "tools/run_tests.py"], None)]
    return [(f"Tests, part {n} of {PARTS}", [*own, PYTHON, "tools/run_tests.py", "--part", f"{n}/{PARTS}"], None)
            for n in range(1, PARTS+1)]


def run(check):
    """-> (name, None or what it printed when it failed, what is missing)"""
    name, command, missing = check
    if missing:
        return name, None, missing
    began = time.monotonic()
    done = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    print(f"{'ok    ' if done.returncode == 0 else 'FAILED'} {name} ({time.monotonic()-began:.0f} s)", flush=True)
    if done.returncode == 0:
        return name, None, None
    return name, done.stdout.strip() or f"It printed nothing, and ended with {done.returncode}.", None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="Leave the tests out")
    parser.add_argument("--only", default="", metavar="NAME", help="Only the checks whose name starts with this")
    parser.add_argument("--base", default="origin/main", help="What to compare the code measurements with")
    options = parser.parse_args()
    checks = [check for check in [*quick_checks(options.base), *([] if options.quick else test_checks())]
              if check[0].startswith(options.only)]
    if not checks:
        parser.error(f"no check starts with {options.only}")
    with ThreadPoolExecutor(max_workers=max(2, min(4, os.cpu_count() or 2))) as pool:
        results = list(pool.map(run, sorted(checks, key=lambda check: not check[0].startswith("Tests"))))
    failed = [(name, output) for name, output, _ in results if output is not None]
    for name, output in failed:
        print(f"\n===== {name} =====\n{output[-6000:]}")
    left_out = sorted({missing for _, _, missing in results if missing})
    if left_out:
        print("\nLeft out, because it isn't installed here: " + ", ".join(left_out))
    needed = left_out and (options.only or os.environ.get("CI"))
    print(f"\n{len(failed)} failed." if failed else "\nNot everything ran." if needed else "\nAll passed.")
    return 1 if failed or needed else 0


if __name__ == "__main__":
    sys.exit(main())
