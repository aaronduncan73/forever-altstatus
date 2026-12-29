#!/usr/bin/env python3
"""Read Auctionator's scan history offline and report prices.

Auctionator keeps its price database in SavedVariables, but packs each realm
into CBOR blobs (Source/Variables/Main.lua uses C_EncodingUtil.SerializeCBOR),
so the file holds no item names and no readable numbers. This decodes it.

Record layout, from Auctionator's Source/Database/Mixin.lua:

    db[itemID] = {
        m = last seen minimum buyout,
        h = { [day] = highest "lowest price" seen that day },
        l = { [day] = lowest  "lowest price" seen that day },  -- only when < h
        a = { [day] = highest quantity seen that day },
    }

"day" counts from Auctionator's SCAN_DAY_0, 1 January 2020 local time
(Source/Constants/Main.lua).

    python ahprice.py                     # the watch list below
    python ahprice.py 6358 6359           # specific item IDs
    python ahprice.py snapper oil         # alias substring match
    python ahprice.py --top 25            # dearest items in the database
    python ahprice.py --days 30 6358      # longer history
    python ahprice.py --csv > prices.csv
    python ahprice.py --sv "D:\\...\\SavedVariables"

Item names never appear in Auctionator's data, so names come from the ALIASES
table below (add to it as you need more), then from wowhead-cache.json if the
Alt status window has filled it. Anything numeric is treated as an ID.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from forever_app.start.gamefolder import DEFAULT_SV               # same search as Get-AltStatus
except ImportError:
    DEFAULT_SV = None
from forever_app.program import folders
from forever_altstatus.market import auctionator, prices

# Item IDs worth watching. Add freely: the key is the ID, the value the name.
ALIASES = {
    # fishing -> alchemy, the Firefin/Fire Oil chain
    6358: "Oily Blackmouth",
    6359: "Firefin Snapper",
    6361: "Raw Rainbow Fin Albacore",
    6370: "Blackmouth Oil",
    6371: "Fire Oil",
    7068: "Elemental Fire",
    4402: "Small Flame Sac",
    13452: "Elixir of the Mongoose",
    13457: "Greater Fire Protection Potion",
    6373: "Elixir of Firepower",
    21546: "Elixir of Greater Firepower",
    21547: "Recipe: Elixir of Greater Firepower?",   # ID inferred, verify in game
    6049: "Fire Protection Potion",
    6372: "Swim Speed Potion",
    3823: "Lesser Invisibility Potion",
    # vials
    3371: "Empty Vial",
    3372: "Leaded Vial",
    8925: "Crystal Vial",
    # herbs on the alchemy stockpile list
    2447: "Peacebloom",
    765: "Silverleaf",
    2450: "Briarthorn",
    2453: "Bruiseweed",
    785: "Mageroyal",
    3820: "Stranglekelp",
    3357: "Liferoot",
    3356: "Kingsblood",
    3821: "Goldthorn",
    3355: "Wild Steelbloom",
    3358: "Khadgar's Whisker",
    8836: "Arthas' Tears",
    8838: "Sungrass",
    8839: "Blindweed",
    13464: "Golden Sansam",
    13463: "Dreamfoil",
    13465: "Mountain Silversage",
    2449: "Earthroot",
    # Waylaid crate bundle materials
    2589: "Linen Cloth",
    2592: "Wool Cloth",
    4306: "Silk Cloth",
    2318: "Light Leather",
    2319: "Medium Leather",
    2770: "Copper Ore",
    2771: "Tin Ore",
    10940: "Strange Dust",
    10939: "Greater Magic Essence",
    10998: "Lesser Astral Essence",
    11082: "Greater Astral Essence",
    10978: "Small Glimmering Shard",
    11084: "Large Glimmering Shard",
    # Waylaid crates themselves - worth more unfilled than 5 Merchant's Favor
    248682: "Waylaid Crate: Apprentice Herbs",
    248683: "Waylaid Crate: Apprentice Ore",
    248684: "Waylaid Crate: Apprentice Textiles",
    248685: "Waylaid Crate: Apprentice Curiosities",
    248688: "Waylaid Crate: Journeyman Textiles",
    248703: "Waylaid Crate: Apprentice Ingots",
    # the fishing curiosity
    34109: "Weather-Beaten Journal",
}

WATCH = [6359, 6358, 6371, 6370, 6361, 4402, 21546, 21547, 34109]


def load(sv_dir):
    """Read one scan, keeping damaged-block diagnostics on the CLI error stream."""
    return auctionator.decode(os.path.join(sv_dir, "Auctionator.lua"),
                              lambda message: print(message, file=sys.stderr))


# ------------------------------------------------------------- reporting

def money(copper):
    if copper is None:
        return "-"
    copper = int(copper)
    g, rem = divmod(copper, 10000)
    s, c = divmod(rem, 100)
    if g:
        return "%dg %02ds" % (g, s)
    if s:
        return "%ds %02dc" % (s, c)
    return "%dc" % c


_CACHE = {}


def name_for(item_id):
    """ALIASES first, then the Wowhead cache that altgui/wowhead.py fill
    (wowhead-cache.json beside this script), else "item 1234"."""
    item_id = int(item_id)
    if item_id in ALIASES:
        return ALIASES[item_id]
    if "names" not in _CACHE:
        _CACHE["names"] = {}
        path = os.path.join(folders.HERE, "wowhead-cache.json")
        try:
            with open(path, encoding="utf-8") as fh:
                entries = json.load(fh)
            for key, entry in entries.items():
                if isinstance(entry, dict) and entry.get("name"):
                    _CACHE["names"][int(key)] = entry["name"]
        except (OSError, ValueError):
            pass
    return _CACHE["names"].get(item_id) or "item %d" % item_id


def holdings(sv_dir, db, *, coverage=False):
    """Value the same bag, bank and mail quantities used by desktop Items."""
    from forever_app.saved import altdata, belongings
    from forever_altstatus.saved import people

    if people.saved_in(sv_dir) is None and not any(os.path.exists(os.path.join(sv_dir, name)) for name in (
            "Syndicator.lua", "DataStore_Containers.lua", "DataStore_Mails.lua")):
        raise SystemExit("No inventory SavedVariables found for --holdings")
    items = belongings.holdings_stock(sv_dir)
    market, endings = altdata.whole(sv_dir, db, items)
    rows, priced, stacks = prices.holdings(items, market, endings, name_for, coverage)
    if coverage:
        print(f"{priced} of {stacks} stacks priced · {stacks - priced} unpriced", file=sys.stderr)
    return rows


def print_holdings(args, realm, rows):
    if args.json:
        print(json.dumps(dict(realm=realm, items=[
            dict(id=iid, name=name, quantity=n, each_copper=unit, total_copper=value)
            for value, n, unit, iid, name in rows],
            total_copper=sum(r[0] for r in rows)), indent=2))
        return
    if args.csv:
        import csv
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(["id", "name", "quantity", "each_copper", "total_copper"])
        for value, n, unit, iid, name in rows:
            w.writerow([iid, name, n, unit, value])
        return
    print("Holdings in bags, bank and mail (soulbound included), at their usual prices")
    print()
    print("%-34s %6s %12s %14s" % ("Item", "Qty", "Each", "Total"))
    print("-" * 70)
    for value, n, unit, iid, name in rows[:40]:
        print("%-34s %6d %12s %14s" % (name[:34], n, money(unit), money(value)))
    print("-" * 70)
    print("%-34s %6s %12s %14s" % ("TOTAL across %d priced items" % len(rows), "", "",
                                   money(sum(r[0] for r in rows))))


def main():
    ap = argparse.ArgumentParser(description="Report Auctionator scan prices without logging in.")
    ap.add_argument("items", nargs="*", help="item IDs, or text matched against the alias names")
    ap.add_argument("--sv", default=DEFAULT_SV, help="SavedVariables folder")
    ap.add_argument("--realm", help="realm key (default: the one with most items)")
    ap.add_argument("--days", type=int, default=14, help="days of history to show (default 14)")
    ap.add_argument("--top", type=int, help="instead, list the N dearest items seen")
    ap.add_argument("--holdings", action="store_true",
                    help="instead, value everything in your bags, bank and mail (Altoholic or Syndicator)")
    ap.add_argument("--coverage", action="store_true",
                    help="with --holdings, report priced and unpriced stacks on stderr")
    ap.add_argument("--csv", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if not args.sv:
        raise SystemExit("Couldn't find the SavedVariables folder: pass --sv, or see the README.")

    try:
        realms = load(args.sv)
    except ValueError as problem:
        raise SystemExit(str(problem))
    if not realms and args.holdings and args.coverage:
        holdings(args.sv, {}, coverage=True)
    if not realms:
        raise SystemExit("no scan data found - run a full browse scan in game first")
    realm, db = prices.select(realms, args.realm)

    if args.holdings:
        rows = holdings(args.sv, db, coverage=args.coverage)
        return print_holdings(args, realm, rows)

    if args.top:
        ranked = sorted(((v.get("m") or 0, k) for k, v in db.items() if isinstance(v, dict)),
                        reverse=True)[:args.top]
        wanted = [k for _, k in ranked]
    elif args.items:
        wanted = []
        for term in args.items:
            if term.isdigit():
                wanted.append(int(term))
            else:
                hits = [i for i, n in ALIASES.items() if term.lower() in n.lower()]
                if not hits:
                    print("no alias matches %r - add it to ALIASES or pass the item ID" % term,
                          file=sys.stderr)
                wanted.extend(hits)
    else:
        wanted = WATCH

    rows = prices.rows_for(db, wanted, args.days, name_for)
    print_prices(args, realm, len(db), rows)


def print_prices(args, realm, count, rows):
    if args.json:
        print(json.dumps(dict(realm=realm, items=rows), indent=2))
        return
    if args.csv:
        import csv
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(["id", "name", "last_min_copper", "day_low_copper", "day_high_copper",
                    "quantity", "last_seen"])
        for r in rows:
            w.writerow([r["id"], r["name"], r.get("last_min"), r.get("day_low"),
                        r.get("day_high"), r.get("quantity"), r.get("last_date")])
        return

    print("Realm %s - %d items in the database" % (realm, count))
    print()
    print("%-34s %-8s %-12s %-12s %-6s %s" %
          ("Item", "ID", "Last min", "Day high", "Qty", "Last seen"))
    print("-" * 92)
    for r in rows:
        if not r["seen"]:
            print("%-34s %-8s %s" % (r["name"][:34], r["id"], "not in any scan"))
            continue
        print("%-34s %-8s %-12s %-12s %-6s %s" %
              (r["name"][:34], r["id"], money(r.get("last_min")), money(r.get("day_high")),
               r.get("quantity") if r.get("quantity") is not None else "-",
               r.get("last_date") or "-"))
    if len(rows) == 1 and rows[0]["seen"] and rows[0]["history"]:
        print()
        print("History (last %d days)" % args.days)
        for date, low, high, qty in rows[0]["history"]:
            print("   %s  low %-11s high %-11s qty %s" %
                  (date, money(low), money(high), qty if qty is not None else "-"))
    print()
    print("Prices are the lowest buyout seen per scan, not an average.")
    print("Names come from this script's ALIASES table; Auctionator stores IDs only.")


if __name__ == "__main__":
    main()
