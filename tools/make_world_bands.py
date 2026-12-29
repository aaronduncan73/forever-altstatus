"""Print the OFFLINE data. Run from the repository root.

python tools/make_world_bands.py <_forever_> --date YYYY-MM-DD
"""
import argparse
from datetime import date
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.equipment import gearplan
from forever_app.maps import outdoor, worldmap
from forever_app.quests.questiedb import QuestieDB


def generate(client, stamp):
    saved = str(client / "WTF/Account/Synthetic/SavedVariables")
    zx = gearplan.ZoneXP(saved, QuestieDB(saved))
    data = worldmap.profiles(zx)
    # The addon guide supplies a reference only, never a recommendation.
    data.setdefault(1430, ((55, 60), None))
    if set(data) != set(outdoor.ZONES):
        raise ValueError("Incomplete QuestieDB data. Review missing zones before replacing OFFLINE.")
    print(f"# Generated {stamp} by tools/make_world_bands.py from QuestieDB (both factions).")
    print("# (Full estimate, recommendation). Deadwind Pass uses ZoneInfoForever 1.11.3.")
    print("OFFLINE = {")
    ids = sorted(data)
    for i in range(0, len(ids), 2):
        print("    " + " ".join(f"{mid}: {data[mid]}," for mid in ids[i:i+2]))
    print("}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client", type=Path)
    parser.add_argument("--date", type=date.fromisoformat, default=date.today())
    args = parser.parse_args()
    generate(args.client, args.date)
