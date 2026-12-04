#!/usr/bin/env python3
"""Item icons and tooltips for the offline tools, cached from Wowhead.

The saved-variable files give item IDs but no icon and no stat lines - those
live in the client's item database. Wowhead publishes both for Forever:

    https://nether.wowhead.com/forever/tooltip/item/273876?locale=0
    -> {"name": ..., "quality": 2, "icon": "inv_glove_leather_...",
        "tooltip": "<table>...15 Armor...+2 Spirit...</table>"}

Everything fetched is written to wowhead-cache.json beside this file, and each
icon is downloaded once into icons/. After the first run nothing is requested
again, so the window opens offline and instantly. Be a good citizen: the bulk
fetch throttles, and an item is never looked up twice.

    python wowhead.py 273876        # fetch one item and print what came back
    python wowhead.py --equipped    # fill the cache for everything worn
"""
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(HERE, "wowhead-cache.json")
ICON_DIR = os.path.join(HERE, "icons")

TOOLTIP_URL = "https://nether.wowhead.com/forever/tooltip/item/%d?locale=0"
ICON_URL = "https://wow.zamimg.com/images/wow/icons/large/%s.jpg"
HEADERS = {"User-Agent": "Mozilla/5.0 (altstatus offline tool; personal use)"}
THROTTLE = 0.4                      # seconds between requests in a bulk fetch

COMMENT = re.compile(r"<!--.*?-->", re.S)
# Opening tags break lines too: "Binds when picked up<table><tr><td>Hands"
# runs the two together if only the closing tags are treated as breaks.
BREAK = re.compile(r"<br\s*/?>|</?t[dhr]\b[^>]*>|</?table\b[^>]*>", re.I)
TAG = re.compile(r"<[^>]+>")


# --------------------------------------------------------------------------
# Cache
# --------------------------------------------------------------------------
def load_cache():
    try:
        with open(CACHE_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def save_cache(cache):
    tmp = CACHE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=1, sort_keys=True)
    os.replace(tmp, CACHE_FILE)      # atomic, so a crash can't shred the cache


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def tooltip_lines(markup):
    """Wowhead's tooltip HTML -> the plain lines a tooltip should show.

    The markup is a nested table peppered with <!-- --> markers that Wowhead's
    own script keys off. Strip the markers, turn the row and cell ends into
    line breaks, drop the remaining tags, and tidy up.
    """
    if not markup:
        return []
    text = COMMENT.sub("", markup)
    text = BREAK.sub("\n", text)
    text = TAG.sub("", text)
    lines = []
    for line in html.unescape(text).split("\n"):
        line = " ".join(line.split())
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    return lines


# --------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------
def _get(url, binary=False):
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = response.read()
    return payload if binary else payload.decode("utf-8", "replace")


def fetch(item_id):
    """One item from Wowhead. Raises on anything other than a clean answer."""
    data = json.loads(_get(TOOLTIP_URL % int(item_id)))
    return {
        "name": data.get("name") or "",
        "quality": data.get("quality"),
        "icon": data.get("icon") or "",
        "lines": tooltip_lines(data.get("tooltip") or ""),
    }


def ensure_icon(icon_name):
    """Download one icon if it isn't already on disk. -> path, or None."""
    if not icon_name:
        return None
    os.makedirs(ICON_DIR, exist_ok=True)
    path = os.path.join(ICON_DIR, icon_name + ".jpg")
    if os.path.exists(path):
        return path
    try:
        blob = _get(ICON_URL % icon_name, binary=True)
    except (urllib.error.URLError, OSError):
        return None
    with open(path, "wb") as fh:
        fh.write(blob)
    return path


def lookup(item_id, cache=None):
    """Cached item info, or None. Never touches the network."""
    cache = load_cache() if cache is None else cache
    return cache.get(str(item_id))


def icon_file(item_id, cache=None):
    """Path to an already-downloaded icon for this item, or None."""
    info = lookup(item_id, cache)
    if not info or not info.get("icon"):
        return None
    path = os.path.join(ICON_DIR, info["icon"] + ".jpg")
    return path if os.path.exists(path) else None


def prime(item_ids, progress=None, with_icons=True):
    """Fetch everything not already cached. -> (fetched, failed, skipped).

    `progress` is called as progress(done, total, item_id) if given, so a
    caller can drive a progress bar.
    """
    cache = load_cache()
    wanted = [int(i) for i in dict.fromkeys(item_ids)]
    todo = [i for i in wanted if str(i) not in cache]
    fetched = failed = 0

    for position, item_id in enumerate(todo, 1):
        if progress:
            progress(position, len(todo), item_id)
        try:
            cache[str(item_id)] = fetch(item_id)
            fetched += 1
        except Exception:                       # 404, rate limit, no network
            failed += 1
        time.sleep(THROTTLE)
        if fetched and fetched % 20 == 0:
            save_cache(cache)                   # checkpoint a long first run

    if with_icons:
        for item_id in wanted:
            info = cache.get(str(item_id))
            if info:
                ensure_icon(info.get("icon"))

    save_cache(cache)
    return fetched, failed, len(wanted) - len(todo)


# --------------------------------------------------------------------------
def _equipped_ids():
    sys.path.insert(0, HERE)
    import altgui
    import altstatus
    ids = []
    for gear in altgui.collect_equipment(altstatus.require_sv(altstatus.DEFAULT_SV)).values():
        ids += [item["item_id"] for item in gear["slots"].values()]
    return ids


if __name__ == "__main__":
    if "--equipped" in sys.argv:
        ids = _equipped_ids()
        print("%d equipped items, %d distinct" % (len(ids), len(set(ids))))

        def show(done, total, item_id):
            sys.stdout.write("\r  fetching %d/%d (item %d)   " % (done, total, item_id))
            sys.stdout.flush()

        got, bad, had = prime(ids, progress=show)
        print("\ncached %d new, %d already there, %d failed" % (got, had, bad))
        print("cache: %s" % CACHE_FILE)
        print("icons: %s" % ICON_DIR)
    else:
        one = int(sys.argv[1]) if len(sys.argv) > 1 else 273876
        info = fetch(one)
        print(json.dumps({k: v for k, v in info.items() if k != "lines"}, indent=2))
        for line in info["lines"]:
            print("   %s" % line)
        print("icon file: %s" % ensure_icon(info["icon"]))
