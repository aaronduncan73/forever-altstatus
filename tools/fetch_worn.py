"""Fill the item cache for everything your characters wear: python tools/fetch_worn.py"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from forever_app.saved import altdata            # noqa: E402
from forever_app.start import gamefolder         # noqa: E402
from forever_app.online import wowhead            # noqa: E402


def worn(sv_dir):
    """The item IDs in every character's equipment slots."""
    return [item["item_id"] for gear in altdata.collect_equipment(sv_dir).values()
            for item in gear["slots"].values()]


def show(done, total, item_id):
    sys.stdout.write("\r  fetching %d/%d (item %d)   " % (done, total, item_id))
    sys.stdout.flush()


def main():
    ids = worn(gamefolder.require_sv(gamefolder.DEFAULT_SV))
    print("%d equipped items, %d distinct" % (len(ids), len(set(ids))))
    got, bad, had = wowhead.prime(ids, progress=show)
    print("\ncached %d new, %d already there, %d failed" % (got, had, bad))
    print("cache: %s" % wowhead.CACHE_FILE)
    print("icons: %s" % wowhead.ICON_DIR)


if __name__ == "__main__":
    main()
