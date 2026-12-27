"""Do the numbers of a release agree? Then its notes can be written from CHANGELOG.md.

    python tools/release_notes.py                     the program, its changelog and its addon
    python tools/release_notes.py v1.88.0 notes.md    and the tag that is being released, whose notes go in notes.md

The release runs this before it builds anything (.github/workflows/release.yml), and tools/check.py on every push.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ADDON = "addon/ForeverAltStatus/ForeverAltStatus.toc"
# GitHub also lists the developers' "Source code" on every release, so say which download to take first.
HEAD = """**Download ForeverAltStatus-Setup.exe** below and run it to install or update (no Python or administrator rights needed).

Prefer no installer? ForeverAltStatus-portable.zip is the same program to unzip and run.

You don't need ForeverAltStatus-Addon.zip: the program puts its addon in the game for you.

The Source code zips are the developer files.

### Updates

"""


def sections(changelog):
    """{version or "Unreleased": what is under that heading}"""
    parts = re.split(r"^## (\S+).*\n", changelog, flags=re.M)
    return {title: text.strip() for title, text in zip(parts[1::2], parts[2::2])}


def number(pattern, text):
    found = re.search(pattern, text, re.M)
    return found[1] if found else ""


def git(*words):
    """What git says, or "" where it can't tell: without the project's history, for one."""
    done = subprocess.run(["git", *words], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def addon_at(tag=None):
    return number(r"^## Version: *(\S+)", git("show", f"{tag}:{ADDON}") if tag else (ROOT/ADDON).read_text(encoding="utf-8"))


def disagreements(tag, version, notes, addon):
    """In words. `addon`: (its version, that of the last release, the last release's tag if a file of it changed since)."""
    if tag and tag != f"v{version}":
        yield f"The tag is {tag}, but the program is version {version} (about.py)."
    if not notes.get(version):
        yield f"CHANGELOG.md says nothing about {version}, the program's version."
    if tag and notes.get("Unreleased"):
        yield f"CHANGELOG.md still has notes under Unreleased. They belong under {version}."
    now, before, changed_since = addon
    if changed_since and now == before:
        yield f"The companion addon has changed since {changed_since} and is still version {now}, so nobody would be offered the new one."


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tag", nargs="?", default="", help="The release's tag, such as v1.88.0")
    parser.add_argument("notes", nargs="?", type=Path, help="Where to write its notes")
    options = parser.parse_args()
    version = number(r'^VERSION = "(.+)"', (ROOT/"forever_app/program/about.py").read_text(encoding="utf-8"))
    notes = sections((ROOT/"CHANGELOG.md").read_text(encoding="utf-8"))
    last = git("describe", "--tags", "--abbrev=0", "--match=v*", *([f"--exclude={options.tag}"] if options.tag else []))
    changed = git("diff", "--name-only", last, "--", "addon") if last else ""
    wrong = list(disagreements(options.tag, version, notes, (addon_at(), addon_at(last) if last else "", last if changed else "")))
    if wrong:
        print("\n".join(wrong))
        return 1
    print(f"Version {version}, with the companion addon {addon_at()}" + (f". The last release was {last}." if last else "."))
    if options.notes:
        options.notes.write_text(HEAD + notes[version] + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
