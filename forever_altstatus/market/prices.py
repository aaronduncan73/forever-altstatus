"""Keep the current ask, scan-window basis and CLI history distinct."""
from collections import Counter
import datetime as dt
from functools import lru_cache
import re

from ..saved import endings as kinds

SCAN_DAY_0 = dt.date(2020, 1, 1)
SIDES = {"Alliance": "A", "Horde": "H"}
WHOLE = 500                 # different items in a day: fewer are searches, not a scan of the whole auction house
FAIR_SHARE = 4              # and a quarter of the most in any day: one broken off early doesn't count either


@lru_cache(maxsize=4000)
def day_to_date(day):
    return SCAN_DAY_0 + dt.timedelta(days=int(day))


def select(realms, requested=None):
    realm = requested or max(realms, key=lambda key: len(realms[key]))
    return realm, realms[realm]


def side_of(realm):
    """"A", "H", or "" for an auction house that everybody shares. Auctionator names them like "PvE Alliance"."""
    return SIDES.get(realm.rpartition(" ")[2], "")


def by_side(realms):
    """{side: the realm with its prices}. The one with the most, when there are several."""
    out = {}
    for realm, db in realms.items():
        side = side_of(realm)
        if side not in out or len(db) > len(realms[out[side]]):
            out[side] = realm
    return out


def own(markets, side):
    """What is asked on this side, or where everybody trades together. Never the other side's prices."""
    return markets.get(side) or markets.get("") or {}


def own_endings(data, side):
    """What is asked for each ending there: the same auction house as in `own`."""
    house = side if (data.get("markets") or {}).get(side) else ""
    return (data.get("endings") or {}).get(house) or {}


def scan(db, varied=()):
    """Normalise price-bearing numeric IDs for desktop valuation. `varied`: the numbers, as text, that gear with several
    endings shares. What is saved under such a number is the price of the cheapest one."""
    market = {}
    for key, saved in db.items():
        try:
            item_id = int(key)
        except (TypeError, ValueError):
            continue
        record = history(saved)
        if record:
            market[item_id] = record
            if key in varied:
                record["varied"] = True
    return dated(market)


def history(saved):
    """One of Auctionator's records in the shape used here, or None without a price in it."""
    if not isinstance(saved, dict) or saved.get("m") is None:
        return None
    return {"m": saved["m"], "days": _market_days(saved)}


def of(kind, market, endings):
    """What the scans saw of it. Gear with an ending goes by the price of that ending. Without one it is the price under its
    number, which is that of the cheapest ending: `doubt` says so."""
    return endings.get(kind) or market.get(kinds.number(kind))


def last_scan(market):
    """The newest day on which the whole auction house was scanned, or None. Looking up a few items isn't a scan."""
    seen = Counter(day[0] for record in market.values() for day in record.get("days") or ())
    enough = max(WHOLE, max(seen.values(), default=0) / FAIR_SHARE)
    return max((day for day, items in seen.items() if items >= enough), default=None)


def dated(market, today=None):
    """Judge every price against the last full scan, or the newest price as long as there is none: an item last
    seen weeks before that has no usual price "now". `today`: that day, for prices that are only a part of the market."""
    newest = today or last_scan(market) or max((r["days"][-1][0] for r in market.values() if r.get("days")), default=None)
    for record in market.values():
        record["today"] = newest
    return market


def day(market):
    """The day that `dated` judged it against."""
    return next((record["today"] for record in market.values()), None)


def market(scans, today=None):
    """One side's prices from every account that scanned there. Use the item's own scan day, with file time as the
    same-day tiebreaker. `today` as in `dated`."""
    scans = [(modified, data) for modified, data in scans if data]
    if len(scans) < 2 and not today:
        return scans[0][1] if scans else {}
    result, ranks = {}, {}
    for modified, data in scans:
        for item, record in data.items():
            days = record.get("days") or []
            rank = (days[-1][0].toordinal() if days else -1, modified)
            if item not in ranks or rank > ranks[item]:
                ranks[item] = rank
                result[item] = dict(record)
    return dated(result, today)


def _market_days(record):
    """One Auctionator record's history as [(date, low, high, listed)]."""

    def as_dict(node):
        return {int(k): v for k, v in node.items()} if isinstance(node, dict) else {}
    highs, lows, listed = as_dict(record.get("h")), as_dict(record.get("l")), \
        as_dict(record.get("a"))
    return [(day_to_date(day), lows.get(day, high), high, listed.get(day))
            for day, high in sorted(highs.items())]


def newest(records):
    """The one that was listed last, of what was saved for one thing under several names. None without any."""
    return max(filter(None, records), key=lambda r: r["days"][-1][0] if r["days"] else SCAN_DAY_0, default=None)


def price_basis(record, span=7):
    """How an item's usual price was worked out: {"price", "days" (scan days
    used), "first", "last" (their dates), "seen" (the item's last scan date),
    "ask" (Auctionator's last cheapest listing), "low" (the lowest seen that
    last day), "stale" (not seen in the last `span` days of the auction
    house's scans)}.

    The usual price is the median, over the scan days in the last `span`
    days, of the lowest "cheapest listing" Auctionator saw each day: what
    you'd have to undercut, or pay. One scan can catch an odd price (a single
    cheap or dear listing, or a partial scan), so it goes by this rather than
    the last scan alone. Not seen lately: its last day's cheapest listing."""
    days = record.get("days") or []
    if not days:
        return {"price": record.get("m"), "days": 0, "first": None, "last": None,
                "seen": None, "ask": record.get("m"), "stale": False}
    today = record.get("today") or days[-1][0]
    recent = [d for d in days if (today - d[0]).days < span]
    stale = not recent
    if stale:
        recent = days[-1:]
    lows = sorted(d[1] for d in recent)
    middle = len(lows) // 2
    price = lows[middle] if len(lows) % 2 else (lows[middle - 1] + lows[middle]) / 2
    return {"price": price, "days": len(recent), "first": recent[0][0],
            "last": recent[-1][0], "seen": days[-1][0],
            "ask": record["m"] if record.get("m") is not None else days[-1][1], "low": days[-1][1],
            "stale": stale}


WILD = 4                    # the dearest day of the week against the cheapest


def doubt(record, span=7):
    """Why the usual price may be far out, as (kind, its lowest and highest cheapest listing), or None: "old" (not listed
    this week), "varied" (it is that of the cheapest ending), "once" (seen on one scan day only) or "wild" (it moved a lot)."""
    days = record.get("days") or []
    if not days:
        return ("varied", record.get("m"), record.get("m")) if record.get("varied") else None
    today = record.get("today") or days[-1][0]
    lows = [d[1] for d in days if (today - d[0]).days < span]
    if not lows:
        return "old", days[-1][1], days[-1][1]
    if record.get("varied"):
        return "varied", min(lows), max(lows)
    if len(lows) < 2:
        return "once", lows[0], lows[0]
    return ("wild", min(lows), max(lows)) if max(lows) >= WILD * max(1, min(lows)) else None


def rank(value, doubtful):
    """A sort key that puts every gain at a doubtful price after the sound ones, and before the losses."""
    return value / 1e12 if doubtful and value > 0 else value


def usual_price(record, span=7):
    """An item's usual price (see price_basis)."""
    return price_basis(record, span)["price"]


def turnover(days, span=7):
    """A rough guess at whether an item sells, from Auctionator's daily scans
    (it records listings, never sales): ("yes" | "slowly" | "no sign" |
    None, how many scans were compared).

    "no sign": the cheapest price is exactly the same in every scan, so the
    same listing is still sitting at the front (an overpriced listing nobody
    buys looks like this). "yes": the cheapest price changes in most scans
    and the count listed drops at least once, so listings come and go.
    "slowly": in between. None with fewer than three scans in the last
    `span` days. Counts also move when a scan is partial or someone reposts,
    so this is a hint, and better with more scans."""
    if not days:
        return None, 0
    newest = days[-1][0]
    recent = [d for d in days if (newest - d[0]).days < span]
    if len(recent) < 3:
        return None, len(recent)
    steps = list(zip(recent, recent[1:]))
    changed = sum(1 for a, b in steps if b[1] != a[1])
    drops = sum(1 for a, b in steps
                if a[3] is not None and b[3] is not None and b[3] < a[3])
    if changed == 0:
        return "no sign", len(recent)
    if changed * 2 > len(steps) and drops:
        return "yes", len(recent)
    return "slowly", len(recent)


def price_change(days, span=7):
    """How the price moved: the newest day's price against the median of the
    days before it within `span` days, as a fraction (0.1 = 10% dearer), or
    None without enough history."""
    if len(days) < 2:
        return None
    newest = days[-1]
    earlier = sorted(d[2] for d in days[:-1] if (newest[0] - d[0]).days <= span)
    if not earlier:
        return None
    middle = earlier[len(earlier) // 2]
    return (newest[2] - middle) / middle if middle else None


_SELL_PRICE = re.compile(r"Sell Price:\s*(\d+(?:\s+\d+)*)")


def sell_price(line):
    """(copper, the words after it) from a tooltip's "Sell Price" line, or None."""
    match = _SELL_PRICE.search(line) if isinstance(line, str) else None
    if not match:
        return None
    copper = 0
    for value in match.group(1).split()[-3:]:
        copper = copper * 100 + int(value)
    return copper, line[match.end():].strip()


def vendor_sell_prices(cache):
    """{itemID: copper} a vendor pays for one, from the "Sell Price" line of
    the Wowhead tooltips in wowhead-cache.json (Forever's own prices; only
    items whose tooltip has been fetched). The line's numbers are gold,
    silver and copper with the coin pictures left out, so "1 64" is 1s 64c."""
    out = {}
    for key, entry in (cache or {}).items():
        if not isinstance(entry, dict):
            continue
        for line in entry.get("lines") or ():
            found = sell_price(line)
            if not found:
                continue
            try:
                out[int(key)] = found[0]
            except ValueError:
                pass
            break
    return out


def below_vendor(market, sell_prices):
    """Items listed on the auction house for less than a vendor pays for them
    (buy them and sell them to any vendor): [{"item", "ah", "pays", "gain"}],
    biggest gain first. Goes by the last scan's lowest buyout, which may be a
    single listing. (Items cheaper than a vendor charges aren't listed: that
    only says the auction house is the cheaper place to buy.)"""
    out = []
    for item_id, record in market.items():
        ah, pays = record.get("m"), sell_prices.get(item_id)
        if ah is not None and pays and ah < pays:
            out.append({"item": item_id, "ah": ah, "pays": pays, "gain": pays - ah})
    out.sort(key=lambda r: -r["gain"])
    return out


def cheaper_than_vendor(market, vendor_prices):
    """Items a vendor sells that are listed on the auction house for less
    than the vendor charges (if you need one, buy it there): [{"item", "ah",
    "charges", "saving"}], biggest saving first, by the last scan's lowest
    buyout."""
    out = []
    for item_id, charges in vendor_prices.items():
        ah = (market.get(item_id) or {}).get("m")
        if ah is not None and charges and ah < charges:
            out.append({"item": item_id, "ah": ah, "charges": charges,
                        "saving": charges - ah})
    out.sort(key=lambda r: -r["saving"])
    return out


def vendor_quotes(vendor, missing, excluded, logged):
    """Start with known vendor supplies. Observed merchant prices win."""
    vendor = set(vendor)
    prices = {}
    for item_id, record in missing.items():
        try:
            item_id = int(item_id)
        except (TypeError, ValueError):
            continue
        vendor.add(item_id)
        if isinstance(record, dict) and record.get("price") and \
                not record.get("hasExtendedCost"):
            prices[item_id] = record["price"] / (record.get("stackCount") or 1)
    for item_id in excluded:
        try:
            vendor.discard(int(item_id))
        except (TypeError, ValueError):
            pass

    for item_id, record in logged.items():
        if isinstance(record, dict) and record.get("price"):
            try:
                item_id = int(item_id)
            except (TypeError, ValueError):
                continue
            vendor.add(item_id)
            prices[item_id] = record["price"] / (record.get("stack") or 1)
    return vendor, prices


def merge_vendors(current, locations, observed, seen):
    """Keep the cheapest quote and its own location. Equal prices keep input order."""
    ids, prices = current
    ids.update(observed[0])
    for item, price in observed[1].items():
        if item not in prices or price < prices[item]:
            prices[item] = price
            locations.pop(item, None)
            if item in seen:
                locations[item] = seen[item]


def rows_for(db, wanted, days, name_for):
    today = (dt.date.today() - SCAN_DAY_0).days
    rows = []
    for key in wanted:
        rec = db.get(str(key)) or db.get(key)
        name = name_for(key) if str(key).isdigit() else str(key)
        if not isinstance(rec, dict):
            rows.append(dict(id=key, name=name, seen=False))
            continue
        high = {int(d): v for d, v in (rec.get("h") or {}).items()}
        low = {int(d): v for d, v in (rec.get("l") or {}).items()}
        avail = {int(d): v for d, v in (rec.get("a") or {}).items()}
        recent = sorted(d for d in high if d > today - days)
        last = max(high) if high else None
        rows.append(dict(
            id=key, name=name, seen=True,
            last_min=rec.get("m"),
            last_day=last,
            last_date=day_to_date(last).isoformat() if last is not None else None,
            day_low=low.get(last, high.get(last)),
            day_high=high.get(last),
            quantity=avail.get(last),
            history=[(day_to_date(d).isoformat(), low.get(d, high[d]), high[d], avail.get(d))
                     for d in recent],
        ))
    return rows


def valued(rows, prices_for):
    """Set what each stack is worth: its usual price where its owner trades. `prices_for(character)` are that side's, and
    those of the endings there."""
    for row in rows:
        record = of(kinds.of(row), *prices_for(row["character"]))
        unit = row["unit"] = usual_price(record) if record else None
        row["value"] = unit * row["count"] if unit else None


def holdings(items, market, endings, name_for, coverage):
    """Count stacks before grouping, at the usual price. A price of nothing is reported only with coverage."""
    totals, found = Counter(), {}
    stacks = priced = 0
    for row in items:
        kind, iid = kinds.of(row), row["id"]
        totals[kind] += row["count"]
        if coverage:
            stacks += 1
            priced += of(kind, market, endings) is not None
        if row["item"] != "item %d" % iid:
            found[kind] = row["item"]

    rows = []
    for kind, n in totals.items():
        record, iid = of(kind, market, endings), kinds.number(kind)
        unit = usual_price(record) if record else None
        if unit is not None and (unit or coverage):
            rows.append((round(unit * n), n, round(unit), iid, found.get(kind) or name_for(iid)))
    rows.sort(reverse=True)
    return rows, priced, stacks
