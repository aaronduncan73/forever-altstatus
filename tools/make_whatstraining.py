"""Rebuild from a clean, pinned What's Training checkout."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.professions import whatstraining as wt  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()

    def git(*command):
        return subprocess.check_output(["git", "-C", args.checkout, *command], text=True).strip()

    if git("rev-parse", "HEAD") != wt.PIN or git("status", "--porcelain", "--", "Classes/Camelot", "LICENSE"):
        parser.error("Expected a clean What's Training checkout at " + wt.PIN)
    data = wt.convert(args.checkout / "Classes/Camelot")
    folder = wt.BUNDLE.parent
    folder.mkdir(parents=True, exist_ok=True)
    notice = f"""What's Training? by Sveng (fusionpit), MIT
https://github.com/fusionpit/WhatsTraining/tree/{wt.PIN}
12.1.0-beta1, interface 16001, Classes/Camelot only.
Converted to JSON by tools/make_whatstraining.py for Forever Alt Status.
Only class lessons, prerequisites, quest spell IDs, pet abilities, tomes
and role factions are retained. Reputation arithmetic follows Pricing.lua.
"""
    for name, text in (("whatstraining.json", json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"),
                       ("LICENSE", (args.checkout / "LICENSE").read_text(encoding="utf-8")),
                       ("NOTICE", notice)):
        (folder / name).write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    main()
