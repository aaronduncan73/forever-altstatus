"""The last saved session, with AFK and transfers kept outside play rates."""
from collections import Counter
import datetime as dt
from functools import partial

from forever_app.window import theme


def duration(seconds):
    minutes, secs = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes:02}m" if hours else f"{minutes}m {secs:02}s"


def coin(amount):
    return ("−" if amount < 0 else "") + (theme.money(abs(int(amount))) if amount else "0c")


def _activity(key, label, seconds, active):
    share = seconds / active
    percent = "<1%" if share < 0.01 else f"{share:.0%}"
    elapsed = f" ({duration(seconds)})" if key in ("flight", "dead") else ""
    return f"{percent} {label}{elapsed}"


def _when(session):
    at = session.get("start", 0)
    return f"{dt.datetime.fromtimestamp(at):%d %B %Y, %H:%M}".lstrip("0") if at else ""


def _active(rows):
    return sum(sum(row["s"].values()) - row["s"].get("away", 0) for row in rows)


def details(session, visit=None):
    """What to say about `session`. `visit` is a shorter one that came after it."""
    rows = session["rows"]
    if when := _when(session):
        yield when + "\n", "dim"
    if visit and visit["rows"]:
        later = f" on {_when(visit)}" if _when(visit) else ""
        yield f"A short visit since then{later} isn't counted here · {duration(_active(visit['rows']))} active\n", "dim"
    states, xp, money = Counter(), Counter(), Counter()
    for row in rows:
        states.update(row["s"])
        xp.update(row["xp"])
        money.update(row["money"])
    away = states.pop("away", 0)
    active = sum(states.values())
    yield f"{duration(active + away)} online · {duration(active)} active · {duration(away)} away\n", "sub"
    labels = dict(fight="fighting", way="travelling", still="standing", town="at services",
                  flight="flying", dead="dead")
    if active:
        yield " · ".join(_activity(k, v, states[k], active) for k, v in labels.items() if states[k]) + "\n", ""
    total = xp["kill"] + xp["quest"] + xp["other"]
    kills = sum(r.get("kills", 0) for r in rows)
    deaths = sum(r.get("deaths", 0) for r in rows)
    counts = f"{kills} {'kill' if kills == 1 else 'kills'} · {deaths} {'death' if deaths == 1 else 'deaths'}"
    yield f"\n{total:,} XP · {counts}\n", "sub"
    yield f"Quests {xp['quest']:,} · Kills {xp['kill']:,} · Other {xp['other']:,}\n", ""
    yield f"Included in kills · Rested {xp['rest']:,} · Group {xp['group']:,}\n", "dim"
    transfers = money.pop("mail", 0) + money.pop("auction", 0)
    yield f"\nWallet change {coin(sum(money.values()) + transfers)}\n", "sub"
    yield " · ".join(f"{k.title()} {coin(v)}" for k, v in sorted(money.items()) if v) + "\n", ""
    yield f"Mail and auctions {coin(transfers)} · excluded from play\n", "dim"
    yield "\nZones and levels\n", "head"
    for row in sorted(rows, key=lambda r: (r["level"], r["zone"])):
        seconds = _active([row])
        value = sum(row["xp"].get(k, 0) for k in ("kill", "quest", "other"))
        yield f"{row['zone'] or 'Unknown'} · Level {row['level']} · {duration(seconds)} active · {value:,} XP\n", ""


def show(app, who):
    text = app.panel.detail_window(("session", who), "Last session · " + who, partial(show, app, who), who=who)
    if text is not None:
        ledger = app.loaded.get("ledgers", {}).get(who, {})
        last = ledger.get("session", {"rows": []})
        app.panel.rich_text(text, list(details(last, ledger.get("visit"))) if last["rows"] else [("No session recorded.", "dim")])


def link(app, who):
    if app.loaded.get("ledgers", {}).get(who, {}).get("session", {}).get("rows"):
        return [("Last session\n", "link", ("call", partial(show, app, who)))]
    return []
