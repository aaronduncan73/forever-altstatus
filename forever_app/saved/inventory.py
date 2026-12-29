"""One reader for Baganator's (Syndicator's) bag, bank and mail data.

Bags, Items, Selling, the profession planner and the command line all read
inventory through this module, so they agree about what is where and what
is soulbound.

Forever's client keeps the bank in tabs: character.bankTabs[tab].slots[slot].
When tabbed banking takes over, Syndicator empties the older character.bank,
so a reader that only looks there sees an empty bank. The older layout is
still read for files written before tabs.

Binding has three states: True (soulbound), False (tradeable) and None
(not recorded). A slot can be a Stack, None (recorded empty in this
snapshot), and an absent position means it was never observed.
"""
import re
from collections import Counter, defaultdict, namedtuple

from forever_altstatus.saved import endings

Stack = namedtuple("Stack", "item_id count bound link quality name expires", defaults=(None,))     # a letter: when it runs out

UNBOUND = "Altoholic", "Alts Forever"       # these don't note what is soulbound

_NAME = re.compile(r"\|h\[([^\]]+)\]")
_ID = re.compile(r"Hitem:(\d+)")


def indexed(node):
    """luasv turns Lua arrays into {1: x, 2: y}; also accept real lists.
    -> [(index, value)] in index order, integer keys only."""
    if isinstance(node, dict):
        return sorted(((k, v) for k, v in node.items() if type(k) is int),
                      key=lambda kv: kv[0])
    if isinstance(node, list):
        return list(enumerate(node, 1))
    return []


def stack(entry):
    """One slot -> Stack, or None for a recorded empty slot (or one that
    can't be read)."""
    if not isinstance(entry, dict) or not entry:
        return None
    item_id = entry.get("itemID")
    link = entry.get("itemLink") if isinstance(entry.get("itemLink"), str) else None
    if not (type(item_id) is int and item_id > 0) and link:
        m = _ID.search(link)
        item_id = int(m.group(1)) if m else None
    count = entry.get("itemCount", 1)
    if not (type(item_id) is int and item_id > 0):
        return None
    if not (type(count) is int and count > 0):
        count = 1
    flag = entry.get("isBound")
    name = _NAME.search(link or "")
    quality, expires = entry.get("quality"), entry.get("expirationTime")
    return Stack(item_id, count, flag if type(flag) is bool else None, link,
                 quality if isinstance(quality, int) else 1,
                 name.group(1) if name else "item %d" % item_id,
                 expires if type(expires) in (int, float) else None)


def _slots(raw):
    """A container's slot table -> [Stack or None] by physical position
    (slot n at index n-1, gaps None), or None if no slot was recorded: a bare
    capacity number, or the empty table Syndicator creates for a tab before
    it fills it in (a recorded empty slot is an entry of its own)."""
    if not isinstance(raw, (dict, list)):
        return None
    pairs = indexed(raw)
    if not pairs:
        return None
    base = min(1, pairs[0][0])               # 1 for Lua arrays
    out = [None] * (pairs[-1][0] - base + 1)
    for i, v in pairs:
        out[i - base] = stack(v)
    return out


def bank_tabs(character):
    """[(tab number, [Stack or None])] from bankTabs, only tabs whose slots
    were recorded. [] when there's no tab evidence."""
    out = []
    for tab_id, tab in indexed(character.get("bankTabs")):
        slots = _slots(tab.get("slots")) if isinstance(tab, dict) else None
        if slots is not None:
            out.append((tab_id, slots))
    return out


def containers(character):
    """{"bags": [[slot]], "keyring": [slot] or None, "bank": [[slot]] or None, "mail": [slot] or None,
    "bank_layout": "tabs" | "legacy" | None}. bank None = never observed
    (no tabs with recorded slots and no populated older bank)."""
    bags = [_slots(b) or [] for _i, b in indexed(character.get("bags"))]
    tabs = bank_tabs(character)
    bank_ids = [tab_id for tab_id, _slots_in_tab in tabs]
    if tabs:
        bank, layout = [slots for _t, slots in tabs], "tabs"
    else:
        entries = indexed(character.get("bank"))
        offset = int(bool(entries) and entries[0][0] == 0)
        bank_ids = [index + offset for index, _bag in entries]
        legacy = [_slots(b) or [] for _i, b in entries]
        has_items = any(s for bag in legacy for s in bag)
        bank, layout = (legacy, "legacy") if has_items else (None, None)
    mail = None
    if "mail" in character:
        # Soulbound items can't be mailed, so mail is tradeable unless
        # Syndicator says otherwise.
        mail = [st._replace(bound=False) if st is not None and st.bound is None else st
                for st in (stack(v) for _i, v in indexed(character.get("mail")))]
    # Forever: backpack, four bags, reagent bag, keyring. Keys go straight to the last.
    return {"bags": bags, "keyring": (bags[6] or None) if len(bags) > 6 else None, "bank": bank, "mail": mail,
            "bank_layout": layout, "bank_ids": bank_ids}


def totals(slots):
    """Counter of (kind, bound) -> count over a flat or nested slot list."""
    out = Counter()
    for s in slots or ():
        if isinstance(s, list):
            out.update(totals(s))
        elif s is not None:
            out[endings.kind(s.item_id, s.link), s.bound] += s.count
    return out


def names(character, into=None):
    """{item_id: name} from every item link the character's slots carry."""
    into = {} if into is None else into
    return slot_names(containers(character), into)


def slot_names(c, into):
    for group in (c["bags"], c["bank"] or [], [c["mail"] or []]):
        for slots in group:
            for s in slots:
                if s is not None:
                    note_name(into, endings.kind(s.item_id, s.link), s.name)
    return into


def note_name(names, kind, name):
    """Gear with an ending goes under its own name. Its item number, which the other endings share, gets the rest of it."""
    item = endings.number(kind)
    unknown = None, "item %d" % item
    if names.get(kind) in unknown:
        names[kind] = name
    if names.get(item) in unknown:
        names[item] = endings.plain(name)


def stock_rows(who, bucket, counts, source, names):
    """Observed stock only. Pricing, reservations and demand belong to callers."""
    per = defaultdict(lambda: [0, 0, 0])            # count, bound, unknown
    for (kind, bound), n in counts.items():
        entry = per[kind]
        entry[0] += n
        if bound is True:
            entry[1] += n
        elif bound is None:
            entry[2] += n
    for kind, (count, bound, unknown) in per.items():
        origin = source[kind] if isinstance(source, dict) else source
        item_id = endings.number(kind)
        yield {
            "item": names.get(kind) or names.get(item_id) or "item %d" % item_id,
            "character": who, "where": bucket, "id": item_id, "kind": kind, "count": count,
            "bound": None if origin in UNBOUND else bound,
            "unknown": unknown, "source": origin,
        }


def bank_counts(entry, names):
    """Use precisely the tabs selected for Bags, including per-tab fallback."""
    counts = Counter()
    sources = defaultdict(set)
    for holder, slots in zip(entry["bank"] or (), entry["bank_slots"] or ()):
        for slot in slots:
            if slot:
                kind = endings.of(slot)
                counts[kind, slot["bound"]] += slot["count"]
                sources[kind].add(holder["source"])
                note_name(names, kind, slot["name"])
    return counts, {kind: " + ".join(sorted(src)) for kind, src in sources.items()}
