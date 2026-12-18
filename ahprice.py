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
import datetime as dt
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from altstatus import DEFAULT_SV                # same search as Get-AltStatus
except ImportError:
    DEFAULT_SV = None
SCAN_DAY_0 = dt.date(2020, 1, 1)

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


# ---------------------------------------------------------------- CBOR

class Cbor:
    """Just enough CBOR to read Auctionator's blobs."""

    def __init__(self, data):
        self.d, self.i = data, 0

    def byte(self):
        b = self.d[self.i]
        self.i += 1
        return b

    def take(self, n):
        s = self.d[self.i:self.i + n]
        self.i += n
        return s

    def uint(self, info):
        if info < 24:
            return info
        if info == 24:
            return self.byte()
        if info in (25, 26, 27):
            n = {25: 2, 26: 4, 27: 8}[info]
            return int.from_bytes(self.take(n), "big")
        if info == 31:
            return None                      # indefinite length
        raise ValueError("bad length info %d at %d" % (info, self.i))

    def item(self):
        b = self.d[self.i]
        self.i += 1
        major, info = b >> 5, b & 0x1F
        if major == 0:
            return info if info < 24 else self.uint(info)
        if major == 1:
            return -1 - self.uint(info)
        if major in (2, 3):
            n = self.uint(info)
            if n is None:                    # indefinite: chunks until break
                parts = []
                while self.d[self.i] != 0xFF:
                    parts.append(self.item())
                self.i += 1
                return ("" if major == 3 else b"").join(parts)
            raw = self.take(n)
            return raw.decode("utf-8", "replace") if major == 3 else raw
        if major == 4:
            n = self.uint(info)
            if n is None:
                out = []
                while self.d[self.i] != 0xFF:
                    out.append(self.item())
                self.i += 1
                return out
            return [self.item() for _ in range(n)]
        if major == 5:
            n = self.uint(info)
            out = {}
            if n is None:
                while self.d[self.i] != 0xFF:
                    k = self.map_key()
                    out[k] = self.item()
                self.i += 1
                return out
            for _ in range(n):
                k = self.map_key()
                out[k] = self.item()
            return out
        if major == 6:
            self.uint(info)                  # tag: ignore, read the payload
            return self.item()
        if major == 7:
            if info == 20:
                return False
            if info == 21:
                return True
            if info in (22, 23):
                return None
            if info == 25:
                return self.float16()
            if info == 26:
                import struct
                return struct.unpack(">f", self.take(4))[0]
            if info == 27:
                import struct
                return struct.unpack(">d", self.take(8))[0]
            if info == 31:
                raise StopIteration
            return self.uint(info)
        raise ValueError("major %d" % major)

    def float16(self):
        import struct
        return struct.unpack(">e", self.take(2))[0]

    def map_key(self):
        header = self.d[self.i]
        if 0x40 <= header <= 0x57:
            self.i += 1
            return self.take(header - 0x40).decode("utf-8", "replace")
        return self.key(self.item())

    @staticmethod
    def key(k):
        return k.decode("utf-8", "replace") if isinstance(k, bytes) else k

    def all(self):
        out = {}
        while self.i < len(self.d):
            v = self.item()
            if isinstance(v, dict):
                out.update(v)
        return out


# ------------------------------------------------- saved-variable reading

LUA_ESCAPES = {"a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11,
               "\\": 92, '"': 34, "'": 39}


def unescape(text):
    """A Lua string literal's body -> bytes."""
    out = bytearray()
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c != "\\":
            # Copy the whole run up to the next escape at once.
            end = text.find("\\", i)
            if end < 0:
                end = n
            out.extend(text[i:end].encode("latin-1"))
            i = end
            continue
        i += 1
        c = text[i]
        if c.isdigit():                      # \ddd, up to three digits
            j = i
            while j < n and j - i < 3 and text[j].isdigit():
                j += 1
            out.append(int(text[i:j]) & 0xFF)
            i = j
        elif c == "x":                       # \xHH (rare, but cheap to support)
            out.append(int(text[i + 1:i + 3], 16))
            i += 3
        elif c in LUA_ESCAPES:
            out.append(LUA_ESCAPES[c])
            i += 1
        elif c == "\n":
            out.append(10)
            i += 1
        else:
            out.extend(c.encode("latin-1"))
            i += 1
    return bytes(out)


def read_strings(path):
    """Every Lua string literal inside AUCTIONATOR_PRICE_DATABASE, by realm."""
    # latin-1 maps every byte to one character, so the binary blobs survive
    # the round trip; CBOR does its own UTF-8 decoding of the strings inside.
    text = open(path, encoding="latin-1").read()
    start = text.find("AUCTIONATOR_PRICE_DATABASE = {")
    if start < 0:
        raise SystemExit("no AUCTIONATOR_PRICE_DATABASE in %s" % path)
    end = text.find("\n}", start)
    block = text[start:end if end > 0 else len(text)]

    realms, current = {}, None
    for line in block.split("\n"):
        header = re.match(r'\s*\["([^"]+)"\] = \{\s*$', line)
        if header:
            name = header.group(1)
            if name != "__dbversion":
                current = name
                realms.setdefault(current, [])
            continue
        if current is None:
            continue
        literal = re.match(r'\s*"(.*)",\s*$', line)
        if literal:
            realms[current].append(unescape(literal.group(1)))
    return {k: v for k, v in realms.items() if v}


def load(sv_dir):
    path = os.path.join(sv_dir, "Auctionator.lua")
    realms = read_strings(path)
    out = {}
    for realm, parts in realms.items():
        merged = {}
        for blob in parts:
            try:
                merged.update(Cbor(blob).all())
            except Exception as exc:                      # noqa: BLE001
                print("  (skipped a damaged block in %s: %s)" % (realm, exc), file=sys.stderr)
        out[realm] = merged
    return out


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


def day_to_date(day):
    return SCAN_DAY_0 + dt.timedelta(days=int(day))


_CACHE = {}


def name_for(item_id):
    """ALIASES first, then the Wowhead cache that altgui/wowhead.py fill
    (wowhead-cache.json beside this script), else "item 1234"."""
    item_id = int(item_id)
    if item_id in ALIASES:
        return ALIASES[item_id]
    if "names" not in _CACHE:
        _CACHE["names"] = {}
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wowhead-cache.json")
        try:
            with open(path, encoding="utf-8") as fh:
                for key, entry in json.load(fh).items():
                    if isinstance(entry, dict) and entry.get("name"):
                        _CACHE["names"][int(key)] = entry["name"]
        except (OSError, ValueError):
            pass
    return _CACHE["names"].get(item_id) or "item %d" % item_id


def rows_for(db, wanted, days):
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


def holdings(sv_dir, db, *, coverage=False):
    """Value the same bag, bank and mail quantities used by desktop Items."""
    from collections import Counter
    import altdata
    import altstatus

    if not any(os.path.exists(os.path.join(sv_dir, name))
               for name in ("Syndicator.lua", "DataStore_Containers.lua", "DataStore_Mails.lua")):
        raise SystemExit("No inventory SavedVariables found for --holdings")
    data = altdata._load(sv_dir, "Syndicator.lua").get("SYNDICATOR_DATA") or {}
    names = list(data.get("Characters") or {})
    names.extend(altdata._datastore_names(sv_dir, label=str).values())
    # DataStore can contain a bare first name for a character whose
    # Syndicator entry gives the surname. Only distinct full names prove a collision.
    shared = altstatus.shared_first_names(n for n in names if " " in n.split("-")[0])
    totals, found = Counter(), {}
    stacks = priced = 0
    # Use the caller's realm price table below. The CLI needs no second price scan.
    for row in altdata.collect_items(sv_dir, prices={}, label=lambda n: altstatus.label(n, shared)):
        iid = row["id"]
        totals[iid] += row["count"]
        if coverage:
            stacks += 1
            quote = db.get(str(iid))
            if isinstance(quote, dict) and quote.get("m") is not None:
                priced += 1
        if row["item"] != "item %d" % iid:
            found[iid] = row["item"]

    rows = []
    for iid, n in totals.items():
        rec = db.get(str(iid))
        unit = rec.get("m") if isinstance(rec, dict) else None
        if unit is not None and (unit or coverage):
            rows.append((unit * n, n, unit, iid, found.get(iid) or name_for(iid)))
    if coverage:
        print(f"{priced} of {stacks} stacks priced · {stacks - priced} unpriced", file=sys.stderr)
    rows.sort(reverse=True)
    return rows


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

    realms = load(args.sv)
    if not realms and args.holdings and args.coverage:
        holdings(args.sv, {}, coverage=True)
    if not realms:
        raise SystemExit("no scan data found - run a full browse scan in game first")
    realm = args.realm or max(realms, key=lambda r: len(realms[r]))
    db = realms[realm]

    if args.holdings:
        rows = holdings(args.sv, db, coverage=args.coverage)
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
        print("Holdings in bags, bank and mail (soulbound included), at the latest "
              "scan prices")
        print()
        print("%-34s %6s %12s %14s" % ("Item", "Qty", "Each", "Total"))
        print("-" * 70)
        for value, n, unit, iid, name in rows[:40]:
            print("%-34s %6d %12s %14s" % (name[:34], n, money(unit), money(value)))
        print("-" * 70)
        print("%-34s %6s %12s %14s" % ("TOTAL across %d priced items" % len(rows), "", "",
                                       money(sum(r[0] for r in rows))))
        return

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

    rows = rows_for(db, wanted, args.days)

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

    print("Realm %s - %d items in the database" % (realm, len(db)))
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
