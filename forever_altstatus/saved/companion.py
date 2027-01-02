"""What the companion addon saves about each character, checked before use.

`fas` is its whole saved table (ForeverAltStatusDB). `label` turns a saved name into the name shown.
"""
from itertools import islice
import math
import time

from ..quests import headway


DAY = 86400


def characters(fas, *, label=str):
    """{short name: record} from the companion addon."""
    return {label(k): c for k, c in (fas.get("chars") or {}).items() if isinstance(c, dict)}


def level(c):
    """The level somebody has reached. Before 1.19.1, whoever gained one and logged out was saved with the level before it."""
    now, rows, seen = c.get("level"), c.get("levels"), c.get("seen")
    if type(now) is not int or not isinstance(rows, dict) or type(seen) not in (int, float):
        return now
    while isinstance(row := rows.get(now + 1), dict) and type(at := row.get("at")) in (int, float) and seen - DAY < at <= seen:
        now += 1            # older ones can be from a character of the same name who was deleted
    return now


def quest_progress(fas, *, label=str):
    """-> {character: {questID: 1 objectives done, 0 not yet, -1 failed}}
    from the companion addon (1.4.0 on), read whenever the quest log changes.
    Before 1.18.0 logging out turned every "done" into "not yet". The counts beside it stayed."""
    out = {}
    records = characters(fas, label=label)
    counts = headway.saved_goals(records)
    for who, c in records.items():
        if isinstance(c.get("quests"), (dict, list)):
            met = {qid for qid, goals in counts.get(who, {}).items() if all(g.met for g in goals)}
            out[who] = {qid: 1 if v == 0 and qid in met else v
                        for qid, v in headway.numbered(c["quests"]) if isinstance(v, int)}
    return out


def ticked(fas, *, label=str):
    """-> {character: {the key of a line in the to-do list: when it was ticked off in the game}}"""
    out = {}
    saved = fas.get("ticked")
    for name, lines in (saved.items() if isinstance(saved, dict) else ()):
        kept = {key: when for key, when in (lines.items() if isinstance(lines, dict) else ())
                if isinstance(key, str) and type(when) in (int, float)}
        if kept and isinstance(name, str):
            out[label(name)] = kept
    return out


def lockouts(fas, *, label=str):
    """Only recorded raid names and future reset timestamps. No raid IDs."""
    out = {}
    now = time.time()
    for who, c in characters(fas, label=label).items():
        rows = c.get("raidLockouts")
        if isinstance(rows, dict):
            current = {name: reset for name, reset in rows.items()
                       if isinstance(name, str) and type(reset) in (int, float)
                       and now < reset <= now + 31 * 86400}
            if current:
                out[who] = current
    return out


def partial_quest_logs(fas, *, label=str):
    """A clean scan clears the marker, including after same-second retries."""
    result = {}
    for who, record in characters(fas, label=label).items():
        stamp, clean = record.get("questsPartial"), record.get("questsAt")
        if type(stamp) is int and stamp > 0 and (type(clean) is not int or stamp >= clean):
            result[who] = stamp
    return result


def quest_spots(fas):
    """Return bounded outdoor observations in percent, with no owner metadata."""
    out, count = {}, 0
    groups = fas.get("questSpots")
    if not isinstance(groups, dict):
        return out
    for qid, rows in groups.items():
        if type(qid) is not int or not 0 < qid <= 2147483647:
            continue
        if isinstance(rows, dict):
            rows = [rows.get(i) for i in range(1, 21)]
        if not isinstance(rows, list):
            continue
        for row in rows[:20]:
            if not isinstance(row, dict) or row.get("kind") not in ("start", "end", "object"):
                continue
            mid, stamp, item = row.get("map"), row.get("at"), row.get("item")
            if type(mid) is not int or mid <= 0 or type(stamp) is not int or not 0 < stamp < 10**11:
                continue
            if item is not None and (type(item) is not int or item <= 0 or row["kind"] != "object"):
                continue
            if not all(type(row.get(k)) in (int, float) and 0 <= row[k] <= 1 for k in ("x", "y")):
                continue
            if not (row["x"] or row["y"]):
                continue
            s = dict(kind=row["kind"], zone=mid, x=round(row["x"] * 100, 3), y=round(row["y"] * 100, 3))
            out.setdefault(qid, []).append((s, item))
            count += 1
            if count >= 2000:
                return out
    return out


def mailboxes(fas):
    """[(map ID, x, y from 0 to 1, 1 Alliance, 2 Horde or 3 both)] of those that somebody opened, from version 1.20.0 on."""
    rows = fas.get("mailboxes")
    found = []
    for row in rows if isinstance(rows, list) else rows.values() if isinstance(rows, dict) else ():
        if isinstance(row, dict) and type(row.get("map")) is int and row.get("side") in (1, 2, 3) and all(
                type(row.get(k)) in (int, float) and 0 <= row[k] <= 1 for k in ("x", "y")):
            found.append((row["map"], row["x"], row["y"], row["side"]))
    return found


def levels(fas, *, label=str):
    """Keep partial level-ups, without inventing elapsed or total play time."""
    def seconds(v):
        if type(v) in (int, float) and 0 <= v < 10**10:
            return int(v)

    result = {}
    for who, c in characters(fas, label=label).items():
        saved = c.get("levels")
        if not isinstance(saved, dict):
            continue
        rows = {n: {key: seconds(row.get(key)) for key in ("at", "played", "took")}
                for n, row in saved.items() if type(n) is int and 1 <= n <= 60
                and isinstance(row, dict) and any(seconds(row.get(k)) is not None
                                                  for k in ("at", "played", "took"))}
        if rows:
            result[who] = dict(rows=rows, level=level(c), elapsed=seconds(c.get("playedLevel")))
    return result


def positions(fas, *, label=str):
    """Read independent inside/outside observations, keyed like the taxi reader."""
    def valid(pos):
        if not isinstance(pos, dict):
            return False
        stamp = pos.get("at")
        if type(stamp) not in (int, float) or not 0 < stamp < 10**11:
            return False
        if isinstance(pos.get("instance"), str) and pos["instance"].strip():
            return True
        return (not pos.get("instance") and type(pos.get("map")) is int and pos["map"] > 0
                and all(type(pos.get(k)) in (int, float) and 0 <= pos[k] <= 1
                        and math.isfinite(pos[k]) for k in ("x", "y"))
                and bool(pos["x"] or pos["y"]))

    out = {}
    for who, c in characters(fas, label=label).items():
        if valid(c.get("pos")):
            pos = dict(c["pos"])
            outside = c.get("posOutside")
            if pos.get("instance") and valid(outside) and not outside.get("instance"):
                pos["outside"] = outside
            out[who] = pos
    return out


def taxi(fas, *, label=str):
    """-> {character: ({flight point name: node ID or True}, when read)} from
    the companion addon (1.5.0 on), read when a flight master's map opens."""
    out = {}
    for who, c in characters(fas, label=label).items():
        nodes = c.get("taxi")
        if isinstance(nodes, dict) and nodes:
            # "zz..." names are retired nodes the client still lists.
            out[who] = ({str(k): v for k, v in nodes.items() if isinstance(v, (int, bool))
                         and not str(k).startswith("zz")},
                        c.get("taxiAt"))
    return out


# Layout 2. Validate each optional piece independently of older character data.
def _rows(value, limit):
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list):
        return []
    return [r for r in islice(value, limit) if isinstance(r, dict)]


def _list(value, limit):
    """A Lua list arrives as a list, or as {1: ..., 2: ...}."""
    value = list(value.values()) if isinstance(value, dict) else value
    return value[:limit] if isinstance(value, list) else []


def _number(value, minimum=0, maximum=10**14):
    return type(value) in (int, float) and minimum <= value <= maximum


def _id(value):
    return type(value) is int and 0 < value <= 2147483647


def _text(value):
    return " ".join(value[:180].split()) if isinstance(value, str) else ""


def _metrics(row, keys, signed=False):
    if not isinstance(row, dict):
        return {}
    return {k: row[k] for k in keys.split() if _number(row.get(k), -10**14 if signed else 0)}


STATES = "fight way still town dead flight away"
ORIGINS = "kill quest other rest group"


def _times(rows):
    for r in _rows(rows, 1500):
        if not _id(r.get("level")) or r["level"] > 60 or not _number(r.get("map")):
            continue
        yield dict(level=r["level"], map=r["map"], zone=_text(r.get("zone")), part=_text(r.get("part")),
                   s=_metrics(r.get("s"), STATES),
                   xp=_metrics(r.get("xp"), ORIGINS),
                   money=_metrics(r.get("money"), "loot quest vendor repair purchase training flight other mail auction", True),
                   **_metrics(r, "kills deaths grey at uncertain"))


def _handins(rows):
    for r in _rows(rows, 2000):
        if (_id(r.get("id")) and _id(r.get("level")) and r["level"] <= 60 and
                _number(r.get("seconds")) and _number(r.get("at"), 1, 4102444800)):
            yield dict(_metrics(r, "id level seconds at kills looted hits xp"), complete=r.get("complete") is True)


def _combat(rows, limit, sample=False):
    for r in _rows(rows, limit):
        if not (_id(r.get("level")) and _number(r.get("map")) and _id(r.get("n"))):
            continue
        if (sample and r["n"] > 20) or (not sample and not _id(r.get("id"))):
            continue
        out = _metrics(r, "map level n seconds wait gaps at" if sample else "map level n id xp rest group at")
        if _number(r.get("diff"), -60, 60):
            out["diff"] = r["diff"]
        yield dict(out, part=_text(r.get("part")))


def _items(zones):
    if not isinstance(zones, dict):
        return
    for zone, z in islice(zones.items(), 512):
        if not _id(zone) or not isinstance(z, dict) or not isinstance(z.get("items"), dict):
            continue
        for item, record in islice(z["items"].items(), 300):
            if not _id(item) or not isinstance(record, dict) or not isinstance(record.get("parts"), dict):
                continue
            for part, counts in islice(record["parts"].items(), 64):
                amounts = _metrics(counts, "kill skin mine herb fish other")
                if amounts:
                    yield dict(map=zone, id=item, part=_text(part), amounts=amounts)


def _part(row):
    """One part of a dungeon run: the character's level and the party stayed the same."""
    levels = [n if type(n) is int and 0 <= n <= 63 else 0 for n in _list(row.get("party"), 4)]
    mobs = row.get("mobs") if isinstance(row.get("mobs"), dict) else {}
    return dict(level=row["level"], party=levels, s=_metrics(row.get("s"), STATES), xp=_metrics(row.get("xp"), ORIGINS),
                mobs={level: _metrics(mob, "n xp") for level, mob in islice(mobs.items(), 80) if type(level) is int and 0 <= level <= 63},
                **_metrics(row, "kills deaths"))


def _moment(run, parts):
    """1.23.0 and 1.24.0 began a run twice, as the game names the difficulty a second late. The first has next to nothing in it."""
    seconds = _metrics(parts[0].get("s"), "fight way still town flight dead away")
    return not run.get("difficulty") and len(parts) == 1 and not parts[0].get("xp") and sum(seconds.values()) < 10


def _runs(rows):
    for r in _rows(rows, 100):
        parts = [p for p in _rows(r.get("parts"), 20) if _id(p.get("level")) and p["level"] <= 60]
        if _id(r.get("map")) and _number(r.get("start"), 1, 4102444800) and parts and not _moment(r, parts):
            yield dict(name=_text(r.get("name")), partial=bool(r.get("partial")), bosses=[b for b in _list(r.get("bosses"), 50) if _id(b)],
                       won=[name for e in _rows(r.get("encounters"), 50) if (name := _text(e.get("name")))],
                       parts=[_part(p) for p in parts], **_metrics(r, "map difficulty start at outside"))


def _session(row):
    row = row if isinstance(row, dict) else {}
    return dict(rows=list(_times(row.get("rows"))), **_metrics(row, "start at ms calls killMs killCalls"))


def _ledger(data):
    """`session` is the last one worth showing. From 1.22.0 the addon keeps it beside a short visit, which is then `visit`."""
    last, kept = _session(data.get("session")), _session(data.get("kept"))
    return dict(session=kept if kept["rows"] else last, visit=last if kept["rows"] else _session(None),
                rows=list(_times(data.get("rows"))), areas=list(_times(data.get("areas"))),
                mobs=list(_combat(data.get("mobs"), 3000)), samples=list(_combat(data.get("samples"), 1500, True)),
                quests=list(_handins(data.get("quests"))), items=list(_items(data.get("zones"))),
                runs=list(_runs(data.get("runs"))),
                **_metrics(data, "hearthReady"))


# The switches of the addon's own options, from 1.24.0 on, by the names they have there (Options.lua).
SWITCHES = {"play": "Where your play goes", "items": "Bags, bank and mail", "shops": "Vendors and trainers",
            "flights": "Flight times", "spots": "Places of quests", "boxes": "Mailboxes"}


def switched_off(fas):
    """The names of what somebody doesn't want recorded."""
    off, flights = ({} if not isinstance(fas.get(key), dict) else fas[key] for key in ("off", "flights"))
    return [name for key, name in SWITCHES.items() if (flights.get("off") if key == "flights" else off.get(key)) is True]


def recordings(fas, *, label=str):
    v = fas.get("v")
    warning = f"Companion save layout {v} is newer than supported (2). Update Forever Alt Status." if _id(v) and v > 2 else ""
    errors = [dict(job=_text(e.get("job")), message=_text(e.get("message")), addon=_text(e.get("addon")),
                   **_metrics(e, "at last count"))
              for e in _rows(fas.get("errors"), 50) if _text(e.get("job")) and _id(e.get("count"))]
    report = dict(addon=_text(fas.get("addon")), game=_text(fas.get("game")), errors=errors, off=switched_off(fas))
    ledgers = {who: _ledger(c["ledger"]) for who, c in characters(fas, label=label).items()
               if isinstance(c.get("ledger"), dict)}
    return dict(ledgers=ledgers, diagnostics=[report] if errors or report["addon"] else [], companion_warning=warning)
