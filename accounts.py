"""One installation, independent SavedVariables readers and one display roster."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import os
import threading

import altdata
import altstatus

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
    for name, path in altstatus.account_folders(anchor):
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


def stamp(folders):
    """Compare each folder separately, even when one PC clock has moved backwards."""
    result = []
    for name, path in folders:
        try:
            with os.scandir(path) as entries:
                newest = max((e.stat().st_mtime_ns for e in entries if e.name.endswith(".lua")), default=0)
        except OSError:
            newest = 0
        result.append((name, newest))
    return tuple(result)


def display(row):
    return row.get("display") or altstatus.label(row["name"])


def market(scans):
    """Use the item's own scan day, with file time as the same-day tiebreaker."""
    result, ranks = {}, {}
    for modified, data in scans:
        for item, record in data.items():
            days = record.get("days") or []
            rank = (days[-1][0].toordinal() if days else -1, modified)
            if item not in ranks or rank > ranks[item]:
                ranks[item] = rank
                result[item] = dict(record)
    today = max((r["days"][-1][0] for r in result.values() if r.get("days")), default=None)
    for record in result.values():
        record["today"] = today
    return result


PERSONAL = ("equipment", "prof_rows", "recipes", "skills", "bags", "quest_logs", "quest_progress",
            "quest_partial", "lockouts", "levels", "positions", "taxi", "journeys", "mail", "completed",
            "completion_sources")


def _names(parts):
    """Translate keys produced by each local reader to globally unique labels."""
    rows = [row for _, data in parts for row in data["characters"]]
    shared = altstatus.shared_first_names(r["name"] for r in rows)
    counts = Counter(altstatus.label(r["name"], shared) for r in rows)
    guids = Counter(r.get("guid") for r in rows if r.get("guid"))
    maps, owners, extra = {}, defaultdict(set), {}
    for name, data in parts:
        local = altstatus.shared_first_names(r["name"] for r in data["characters"])
        labels = maps[name] = {}
        for r in data["characters"]:
            key = altstatus.label(r["name"], local)
            if key in labels:
                raise ValueError("Duplicate character in one account")
            label = altstatus.label(r["name"], shared)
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
    out = {key: {} for key in PERSONAL}
    out.update(characters=[], items=[], prof_names=[], prof_from_skillet=[], item_names={},
               vendor=(set(), {}), vendor_seen={}, catalog={}, reputation=({}, {}, {}),
               quest_spots={}, legacy={}, legacies={}, labels=labels)
    out["gathering"] = {}
    out["market"] = market((mtimes[name], data["market"]) for name, data in parts)
    for name, data in parts:
        for mid, spots in data.get("gathering", {}).items():
            out["gathering"].setdefault(mid, set()).update(spots)
        names = labels[name]
        local = altstatus.shared_first_names(r["name"] for r in data["characters"])
        for row in data["characters"]:
            label = names[altstatus.label(row["name"], local)]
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
            unit = out["market"].get(item["id"], {}).get("m")
            out["items"].append(dict(item, character=names[item["character"]], unit=unit,
                                     value=unit * item["count"] if unit else None))
        out["prof_names"].extend(data["prof_names"])
        out["prof_from_skillet"].extend(names[w] for w in data["prof_from_skillet"])
        out["item_names"].update(data["item_names"])
        # Recipe definitions come from the shared installation, keyed by spell ID.
        out["catalog"].update(data["catalog"])
        ids, prices = out["vendor"]
        ids.update(data["vendor"][0])
        for item, price in data["vendor"][1].items():
            if item not in prices or price < prices[item]:
                prices[item] = price
                out["vendor_seen"].pop(item, None)
                if item in data["vendor_seen"]:
                    out["vendor_seen"][item] = data["vendor_seen"][item]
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
    professions = set(out["prof_names"])
    out["prof_names"] = sorted(professions.difference(altdata.SECONDARY))
    out["prof_names"].extend(p for p in altdata.SECONDARY if p in professions)
    return out


def load(folders, reader=altdata.load_all, *, publish_roster=True):
    """Read each folder once. Publish nothing until all reads have succeeded."""
    manifests = []
    if reader is altdata.load_all:
        from functools import partial
        reader = partial(reader, manifests=manifests)
    if len(folders) == 1:
        name, path = folders[0]
        with altstatus.local_roster():
            data = reader(path)
            for row in data["characters"]:
                row["account"] = name
        # Background reads publish only when Tk accepts the whole snapshot.
        if publish_roster and threading.current_thread() is threading.main_thread():
            altstatus.set_roster(r["name"] for r in data["characters"])
        return data
    parts, mtimes = [], {}
    for name, path in folders:
        with altstatus.local_roster():
            parts.append((name, reader(path)))
        try:
            mtimes[name] = os.stat(os.path.join(path, "Auctionator.lua")).st_mtime_ns
        except OSError:
            mtimes[name] = 0
    data = merge(parts, mtimes)
    for manifest in manifests:
        manifest.verify()
    if publish_roster and threading.current_thread() is threading.main_thread():
        altstatus.set_roster(r["name"] for r in data["characters"])
    return data
