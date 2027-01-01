"""One installation, independent SavedVariables readers and one display roster."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import os
import threading
import time
from typing import Any

from forever_app.equipment import gearplan
from forever_app.maps import flightlog
from forever_app.saved import altdata, charread, identity
from forever_app.start import gamefolder
from forever_altstatus.market import prices
from forever_altstatus.saved import endings
from forever_altstatus.saved.reader import ChangedInput, Unusable

COMBINED = "combined"
ALL = "Combined (all accounts)"


@dataclass(frozen=True)
class Combined:
    anchor: str


def account(path):
    return os.path.basename(os.path.dirname(os.path.normpath(path)))


def remember(settings, choice):
    if isinstance(choice, Combined):
        settings["accounts"] = COMBINED
        choice = choice.anchor
    else:
        settings.pop("accounts", None)
    settings["sv_path"] = choice
    return choice


def restored(settings, path):
    anchor = settings.get("sv_path")
    if (settings.get("accounts") == COMBINED and isinstance(anchor, str)
            and os.path.normcase(os.path.abspath(anchor)) == os.path.normcase(os.path.abspath(path))):
        return Combined(path)
    return path


def siblings(anchor):
    """Only normal account directories under this install can form a group."""
    if os.path.basename(os.path.normpath(anchor)).lower() != "savedvariables":
        return []
    parent = os.path.realpath(os.path.dirname(os.path.dirname(os.path.normpath(anchor))))
    if os.path.basename(parent).lower() != "account":
        return []
    found = []
    for name, path in gamefolder.account_folders(anchor):
        real = os.path.realpath(path)
        if (os.path.normcase(os.path.dirname(os.path.dirname(real))) == os.path.normcase(parent)
                and os.path.normcase(account(real)) == os.path.normcase(name)):
            found.append((name, path))
    return found


def folders_for(path, settings):
    available = siblings(path) if isinstance(restored(settings, path), Combined) else []
    anchors = {os.path.normcase(os.path.abspath(p)) for _, p in available}
    if len(available) > 1 and os.path.normcase(os.path.abspath(path)) in anchors:
        return available
    return [(account(path), path)]


def _lua_signature(entry):
    try:
        if entry.name.lower().endswith(".lua") and entry.is_file():
            info = entry.stat()
            return entry.name, info.st_size, info.st_mtime_ns
    except FileNotFoundError:
        return None


def folder_stamp(path):
    """Metadata only. A disappearing file is absent from this observation."""
    try:
        with os.scandir(path) as entries:
            return tuple(sorted(filter(None, map(_lua_signature, entries))))
    except OSError:
        return None


def stamp(folders):
    """Compare equality, never clock direction, across every account."""
    return tuple((name, folder_stamp(path)) for name, path in folders)


def display(row):
    return row.get("display") or charread.label(row["name"])


PERSONAL = ("ledgers", "equipment", "prof_rows", "recipes", "skills", "talents", "bags", "quest_logs", "quest_progress",
            "quest_goals", "quest_partial", "ticked", "lockouts", "levels", "positions", "taxi", "journeys", "mail", "mail_gone",
            "completed", "completion_sources")


def _names(parts):
    """Translate keys produced by each local reader to globally unique labels."""
    rows = [row for _, data in parts for row in data["characters"]]
    shared = charread.shared_first_names(r["name"] for r in rows)
    counts = Counter(charread.label(r["name"], shared) for r in rows)
    guids = Counter(r.get("guid") for r in rows if r.get("guid"))
    maps, owners, extra = {}, defaultdict(set), {}
    for name, data in parts:
        local = charread.shared_first_names(r["name"] for r in data["characters"])
        labels = maps[name] = {}
        for r in data["characters"]:
            key = charread.label(r["name"], local)
            if key in labels:
                raise ValueError("Duplicate character in one account")
            label = charread.label(r["name"], shared)
            if counts[label] > 1:
                label = f"{label} ({name})"
            labels[key] = label
            owners[label].add(name)
        # Some addons retain entries for deleted characters. Never assign
        # their bags, quests or stock to a live namesake on another account.
        others = {who for field in PERSONAL for who in data.get(field, {})}
        others.update(data["reputation"][1])
        others.update(data["prof_from_skillet"])
        others.update(item["character"] for item in data["items"])
        extra[name] = others - labels.keys()
        for who in extra[name]:
            owners[who].add(name)
    for name, others in extra.items():
        for who in others:
            maps[name][who] = f"{who} ({name})" if len(owners[who]) > 1 else who
    return maps, guids


def backups(path, rows, labels):
    from forever_altstatus.saved.roster import for_names
    local = for_names(r["name"] for r in rows)
    return {labels.get(w, w): values for w, values in altdata.legacy_backups(path, label=local).items()}


def merge(parts, mtimes):
    """Return the regular desktop shape plus the per-account Legacy snapshots."""
    labels, guids = _names(parts)
    out: dict[str, Any] = {key: {} for key in PERSONAL}
    out.update(characters=[], items=[], gold_days=[], prof_names=[], prof_from_skillet=[], item_names={},
               vendor=(set(), {}), vendor_seen={}, catalog={}, reputation=({}, {}, {}),
               quest_spots={}, legacy={}, legacies={}, labels=labels)
    out["gathering"] = {}
    out["markets"] = {side: prices.market([(mtimes[name], data["markets"].get(side)) for name, data in parts])
                      for side in dict.fromkeys(side for _name, data in parts for side in data["markets"])}
    out["endings"] = {side: prices.market([(mtimes[name], (data.get("endings") or {}).get(side)) for name, data in parts], prices.day(market))
                      for side, market in out["markets"].items()}
    for name, data in parts:
        for mid, spots in data.get("gathering", {}).items():
            out["gathering"].setdefault(mid, set()).update(spots)
        names = labels[name]
        local = charread.shared_first_names(r["name"] for r in data["characters"])
        for row in data["characters"]:
            label = names[charread.label(row["name"], local)]
            row = dict(row, display=label, account=name)
            if guids[row.get("guid")] > 1 or (not row.get("guid") and label.endswith(f" ({name})")):
                row["owner_key"] = "name:" + row["name"] + f" ({name})"
            out["characters"].append(row)
        for key in PERSONAL:
            for who, value in data.get(key, {}).items():
                target = names[who]
                if target in out[key]:
                    raise ValueError(f"Ambiguous {key} owner")
                out[key][target] = value
        for item in data["items"]:
            out["items"].append(dict(item, character=names[item["character"]]))
        out["gold_days"].extend(h._replace(people=tuple(names.get(w, w) for w in h.people)) for h in data.get("gold_days", ()))
        out["prof_names"].extend(data["prof_names"])
        out["prof_from_skillet"].extend(names[w] for w in data["prof_from_skillet"])
        out["item_names"].update(data["item_names"])
        # Recipe definitions come from the shared installation, keyed by spell ID.
        out["catalog"].update(data["catalog"])
        prices.merge_vendors(out["vendor"], out["vendor_seen"], data["vendor"], data["vendor_seen"])
        if data.get("market_warnings"):
            out.setdefault("market_warnings", []).extend(
                f"{name}: {line.strip()}" for line in data["market_warnings"])
        factions, reps, groups = data["reputation"]
        out["reputation"][0].update(factions)
        out["reputation"][1].update((names[w], v) for w, v in reps.items())
        out["reputation"][2].update(groups)
        # Quest spots are deliberately anonymous and keyed by quest ID.
        for qid, points in data.get("quest_spots", {}).items():
            merged = out["quest_spots"].setdefault(qid, [])
            merged.extend(p for p in points if p not in merged)
        state = dict(data.get("legacy") or {})
        if state:
            for key in ("allocations", "ranks"):
                state[key] = {names.get(w, w): v for w, v in state.get(key, {}).items()}
            state["_labels"] = names
            state["_local"] = local
        out["legacies"][name] = state
    out["walks"] = tuple(walk for _, data in parts for walk in data.get("walks") or ())
    out["mailboxes"] = [box for _, data in parts for box in data.get("mailboxes") or ()]
    out["diagnostics"] = [r for _, data in parts for r in data.get("diagnostics", ())]
    out["companion_warning"] = next((data["companion_warning"] for _, data in parts if data.get("companion_warning")), "")
    out["flights"] = flightlog.combine([data.get("flights") for _, data in parts])
    professions = set(out["prof_names"])
    out["prof_names"] = sorted(professions.difference(altdata.SECONDARY))
    out["prof_names"].extend(p for p in altdata.SECONDARY if p in professions)
    price(out)
    return out


def share_endings(parts, folders):
    """What somebody on one account holds can have its price in the scans of another."""
    held = {kind for _name, data in parts for kind in map(endings.of, data["items"]) if isinstance(kind, tuple)}
    for (_name, data), (_same, path) in zip(parts, folders):
        if held and data["markets"]:
            data["endings"] = altdata.collect_prices(path, held)[1]


def price(data):
    """Everybody's items at the usual prices of their own side."""
    rows = data["characters"]
    shared = charread.shared_first_names(row["name"] for row in rows)
    horde = {row.get("display") or charread.label(row["name"], shared) for row in rows
             if row.get("race") in gearplan.HORDE_RACES}
    tables = {side: (prices.own(data["markets"], side), prices.own_endings(data, side)) for side in "AH"}
    prices.valued(data["items"], lambda who: tables["H" if who in horde else "A"])


def without(data, removed):
    """Leave out whom somebody took off the list: {their saved key: {"name", "at": when they were last seen then}}. Whoever
    plays again is back, and the last one always stays."""
    shared = charread.shared_first_names(row["name"] for row in data["characters"])
    names = {row.get("display") or charread.label(row["name"], shared): row for row in data["characters"]}
    gone = {who for who, row in names.items() if row["logout"] <= removed.get(identity.key(names, who), {}).get("at", -1)}
    if not gone or len(gone) == len(names):
        return data
    kept = {key: {who: value for who, value in data[key].items() if who not in gone} for key in PERSONAL if key in data}
    factions, standings, groups = data["reputation"]
    return dict(data, **kept, characters=[row for who, row in names.items() if who not in gone],
                items=[item for item in data["items"] if item["character"] not in gone],
                reputation=(factions, {who: reps for who, reps in standings.items() if who not in gone}, groups))


def load_settled(folders, tries=8, wait=0.5):
    """The first load. The game writes its files one after another when a character logs out: wait for it to finish."""
    while True:
        try:
            return load(folders, publish_roster=False)
        except ChangedInput:
            tries -= 1
            if not tries:
                raise Unusable("The game is still saving its files. Try again in a moment.") from None
            time.sleep(wait)


def load(folders, reader=altdata.load_all, *, publish_roster=True):
    """Read each folder once. Publish nothing until all reads have succeeded."""
    manifests = []
    if reader is altdata.load_all:
        from functools import partial
        reader = partial(reader, manifests=manifests, catalogues={})
    if len(folders) == 1:
        name, path = folders[0]
        with charread.local_roster():
            data = reader(path)
            for row in data["characters"]:
                row["account"] = name
            price(data)
        # Background reads publish only when Tk accepts the whole snapshot.
        if publish_roster and threading.current_thread() is threading.main_thread():
            charread.set_roster(r["name"] for r in data["characters"])
        return data
    parts, mtimes = [], {}
    for name, path in folders:
        with charread.local_roster():
            parts.append((name, reader(path)))
        try:
            mtimes[name] = os.stat(os.path.join(path, "Auctionator.lua")).st_mtime_ns
        except OSError:
            mtimes[name] = 0
    share_endings(parts, folders)
    data = merge(parts, mtimes)
    for manifest in manifests:
        manifest.verify()
    if publish_roster and threading.current_thread() is threading.main_thread():
        charread.set_roster(r["name"] for r in data["characters"])
    return data
