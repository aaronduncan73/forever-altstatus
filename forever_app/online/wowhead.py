#!/usr/bin/env python3
"""Item icons and tooltips for the offline tools, cached from Wowhead.

The saved-variable files give item IDs but no icon and no stat lines - those
live in the client's item database. Wowhead publishes both for Forever:

    https://nether.wowhead.com/forever/tooltip/item/273876?locale=0
    -> {"name": ..., "quality": 2, "icon": "inv_glove_leather_...",
        "tooltip": "<table>...15 Armor...+2 Spirit...</table>"}

Everything fetched is written to wowhead-cache.json beside this file, and each
icon is downloaded once into icons/. The window opens offline and instantly from
these. Be a good citizen: downloads are throttled, and an item is looked up again
only when its details are a month old or someone asks.

    python -m forever_app.online.wowhead 273876    # fetch one item and print what came back
    python tools/fetch_worn.py      # fill the cache for everything worn
"""
import html
import json
import os
import threading
import re
import sys
import time
import urllib.error
import urllib.request

from forever_app.program import errlog, network, safefile

from forever_app.program.folders import HERE

CACHE_FILE = os.path.join(HERE, "wowhead-cache.json")
SPELL_CACHE = os.path.join(HERE, "wowhead-spells-cache.json")
ICON_DIR = os.path.join(HERE, "icons")

TOOLTIP_URL = "https://nether.wowhead.com/forever/tooltip/item/%d?locale=0"
ICON_URL = "https://wow.zamimg.com/images/wow/icons/large/%s.jpg"
HEADERS = {"User-Agent": "Mozilla/5.0 (altstatus offline tool; personal use)"}
THROTTLE = 0.15                     # seconds between requests, per worker
KEEP_DAYS = 30                      # then an item's details are read again
WORKERS = 4                         # parallel downloads in a bulk fetch

COMMENT = re.compile(r"<!--.*?-->", re.S)
# Opening tags break lines too: "Binds when picked up<table><tr><td>Hands"
# runs the two together if only the closing tags are treated as breaks.
BREAK = re.compile(r"<br\s*/?>|</?t[dhr]\b[^>]*>|</?table\b[^>]*>", re.I)
TAG = re.compile(r"<[^>]+>")
ICON_NAME = re.compile(r"[\w-]+(?:\.[\w-]+)*")


# --------------------------------------------------------------------------
# Cache
# --------------------------------------------------------------------------
def load_cache(path=None):
    try:
        with open(path or CACHE_FILE, encoding="utf-8") as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in cache.items() if isinstance(v, dict)} if isinstance(cache, dict) else {}


def save_cache(cache, path=None):
    path = path or CACHE_FILE
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, indent=1, sort_keys=True)
    safefile.put(tmp, path)     # atomic, so a crash can't shred the cache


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
    network.check("wowhead")
    request = urllib.request.Request(url, headers=HEADERS)
    with network.watched("wowhead"), urllib.request.urlopen(request, timeout=12) as response:
        payload = response.read()
    return payload if binary else payload.decode("utf-8", "replace")


def icon_name(value):
    """The icon's name if it is one. It becomes a file name, so nothing else will do."""
    return value if isinstance(value, str) and ICON_NAME.fullmatch(value) else ""


def fetch(item_id):
    """One item from Wowhead. Raises on anything other than a clean answer."""
    data = json.loads(_get(TOOLTIP_URL % int(item_id)))
    if not isinstance(data, dict) or not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError("No item name returned")
    return {
        "name": data["name"],
        "quality": data.get("quality"),
        "icon": icon_name(data.get("icon")),
        "lines": tooltip_lines(data.get("tooltip") or ""),
        "read": int(time.time()),
    }


def fetch_spell(spell_id):
    url = TOOLTIP_URL.replace("/item/", "/spell/") % int(spell_id)
    name = json.loads(_get(url)).get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("No spell name returned")
    return {"name": name}


def ensure_icon(name):
    """Download one icon if it isn't already on disk. -> path, or None."""
    if not icon_name(name):
        return None
    path = os.path.join(ICON_DIR, name + ".jpg")
    if whole(path):
        return path
    part = "%s.%d.tmp" % (path, threading.get_ident())
    try:
        os.makedirs(ICON_DIR, exist_ok=True)
        blob = _get(ICON_URL % name, binary=True)
        with open(part, "wb") as fh:
            fh.write(blob)
        safefile.put(part, path)    # a picture is only ever there in full
    except network.Offline:
        return None
    except OSError:                 # no network, or the folder can't be written
        errlog.note()
        return None
    return path


def whole(path):
    """Is this picture on disk, and not cut short by an interrupted download?"""
    try:
        with open(path, "rb") as fh:
            return b"\xff\xd9" in fh.read()        # how every JPEG ends
    except OSError:
        return False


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


# Cache updates read, merge and rewrite the same files. A superseded UI job
# may still be completing one, including during an account switch.
_cache_writer = threading.Lock()


def prime(item_ids, progress=None, with_icons=True, on_item=None, *, spells=False):
    with _cache_writer:
        return _prime(item_ids, progress, with_icons, on_item, spells=spells)


def _save_news(cache, lock, path, counts):
    """Write the cache if something was fetched since the last time: every refresh asks for hundreds of items that are
    all here already."""
    with lock:
        snapshot, fetched = dict(cache), counts["fetched"]
    if fetched > counts["saved"]:
        save_cache(snapshot, path)
        counts["saved"] = fetched       # only now: a write that failed is tried again at the end


def _prime(item_ids, progress=None, with_icons=True, on_item=None, *, spells=False):
    """Fetch everything not already cached. -> (fetched, failed, skipped).

    A few downloads run at once, and each item's icon is fetched straight
    after its tooltip, so icons start arriving within a second or two rather
    than after every tooltip is in. `progress(done, total, item_id)` is called
    as each item finishes; `on_item(item_id, info)` once an item's icon is on disk
    (or its tooltip, without icons), so a window can show it straight away.
    Both are called from worker threads.
    """
    from concurrent.futures import ThreadPoolExecutor

    path = SPELL_CACHE if spells else CACHE_FILE
    if spells:
        with_icons = False
    cache = load_cache(path)
    wanted = [int(i) for i in dict.fromkeys(item_ids)]
    todo = [i for i in wanted if str(i) not in cache]
    # Cached tooltips whose icon file never came down still need the icon.
    icon_only = [i for i in wanted if str(i) in cache and with_icons
                 and (cache[str(i)] or {}).get("icon")
                 and not whole(os.path.join(ICON_DIR, cache[str(i)]["icon"] + ".jpg"))]
    jobs = todo + icon_only
    lock = threading.Lock()
    counts = {"fetched": 0, "failed": 0, "done": 0, "saved": 0}

    def one(item_id):
        info = cache.get(str(item_id))
        if info is None:
            try:
                info = fetch_spell(item_id) if spells else fetch(item_id)
            except Exception as err:            # 404, rate limit, no network
                with lock:
                    counts["failed"] += 1
                    counts["done"] += 1
                    done = counts["done"]
                if progress:
                    progress(done, len(jobs), item_id)
                if not isinstance(err, network.Offline):
                    time.sleep(THROTTLE)
                return
            with lock:
                cache[str(item_id)] = info
                counts["fetched"] += 1
            time.sleep(THROTTLE)
        if with_icons:
            ensure_icon(info.get("icon"))
        with lock:
            counts["done"] += 1
            done = counts["done"]
        if progress:
            progress(done, len(jobs), item_id)
        if on_item:
            on_item(item_id, info)

    try:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            for n, _ in enumerate(pool.map(one, jobs), 1):
                if n % 25 == 0:
                    _save_news(cache, lock, path, counts)       # a long first run
    finally:
        _save_news(cache, lock, path, counts)   # whatever went wrong, keep what was fetched
    return counts["fetched"], counts["failed"], len(wanted) - len(todo)


def aged(cache, first=(), now=None):
    """Item IDs whose details were read over KEEP_DAYS ago, oldest first, then those in `first`."""
    before = (now or time.time()) - KEEP_DAYS * 86400
    seen = {int(i): max(info.get("read") or 0, info.get("tried") or 0)
            for i, info in cache.items() if isinstance(info, dict) and i.isdigit()}
    return sorted((i for i, at in seen.items() if at < before), key=lambda i: (seen[i], i not in first, i))


def refresh(item_ids):
    """Read these items again. -> (changed, failed, whether Wowhead could be reached).

    What was kept before stays when there is no new answer."""
    with _cache_writer:
        cache = load_cache()
        changed = failed = 0
        online = True
        for item_id in item_ids:
            old = cache.get(str(item_id)) or {}
            try:
                new = fetch(item_id)
            except (urllib.error.HTTPError, ValueError):       # an answer, but not about this item
                failed += 1
                cache[str(item_id)] = dict(old, tried=int(time.time()))
            except OSError:
                failed += 1
                online = False
                break
            else:
                changed += any(old.get(k) != new[k] for k in ("name", "quality", "icon", "lines"))
                cache[str(item_id)] = new
                ensure_icon(new["icon"])
            time.sleep(THROTTLE)
        save_cache(cache)
        return changed, failed, online


if __name__ == "__main__":
    one = int(sys.argv[1]) if len(sys.argv) > 1 else 273876
    info = fetch(one)
    print(json.dumps({k: v for k, v in info.items() if k != "lines"}, indent=2))
    for line in info["lines"]:
        print("   %s" % line)
    print("icon file: %s" % ensure_icon(info["icon"]))
