"""Generate the offline plan snapshot from a clean checkout of SkillUp Forever."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.professions import skillup  # noqa: E402


NOTICE = """SkillUp Forever by cjber, GPL-3.0-or-later
https://github.com/cjber/skillup-forever/tree/{commit}
Forever 1.60.1.71346, Classic Era 1.15.9.71313. Reduced and converted to JSON
for Forever Alt Status on 17 December 2026 by tools/make_skillup.py.
Generated data under GPL-3.0. See LICENSE. The application code has its own licence.

Trainer.lua and Sources.lua
CMaNGOS classic-db, GPL-3.0. Trainer sets, requirements, recipe and rank fees, loot
probabilities and vendor filtering. Fees are before personal discounts.
https://github.com/cmangos/classic-db/tree/22b51464f1625f6ef6275771de1f5466c6f5d19e

Recipes.lua, Trainer.lua and Vendor.lua
Blizzard Entertainment game data via https://wago.tools/ (builds above).
Profession and recipe names, teaching items, skill lines and unit prices.
Game content remains the property of its owners.

Vendor.lua
Reagent membership derived by SkillUp from LibPeriodicTable-3.1 (LGPL-2.1)
https://github.com/doadin/libperiodictable-3-1/tree/130c6a9f73671f4ba80d17caa95f2f4cf3dbf81c
https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html
No library code. Only products retained by SkillUp's classic-db filter.

Sources.lua is limited to ScrollDrops and WorldDrops. No gathering, node
or localisation tables, website-derived nodes, QuestieDB or Polestar data.
Corresponding generation sources and input pins are in the linked tree
(tools/gen_trainer.py, gen_vendor.py, gen_sources.py and gen_recipes.py).
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()

    def git(*command):
        return subprocess.check_output(["git", "-C", args.checkout, *command], text=True).strip()

    if git("rev-parse", "HEAD") != skillup.PIN or git("status", "--porcelain", "--", "Data", "LICENSE"):
        parser.error("Use a clean SkillUp checkout at " + skillup.PIN)
    data = skillup.convert(args.checkout / "Data")
    if tuple(data["build"]) != skillup.BUILD:
        parser.error("Review the client build and provenance before changing the pin")
    folder = skillup.BUNDLE.parent
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in (("skillup.json", json.dumps(data, sort_keys=True, indent=1) + "\n"),
                       ("LICENSE", (args.checkout / "LICENSE").read_text(encoding="utf-8")),
                       ("NOTICE", NOTICE.format(commit=skillup.PIN))):
        (folder / name).write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    main()
