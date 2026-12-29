"""What is in a mailbox, when each letter runs out, where it went then, and what the rest is worth."""
import re
from collections import Counter, defaultdict

from . import endings

MAIL_WARN_DAYS = 3
LASTS = 30                                      # days a letter waits, and again after it went back
GONE = "gone"


def mailboxes(letters, bags, stale=()):
    """{character: [cell]} for every mailbox that was ever read, each from the addon that saw it last.

    `letters` come from DataStore. `bags` are the characters' bags with Syndicator's "mail_slots". It notes every letter
    that is taken out, so its list is the newer one, unless it was switched off since (`stale`) or never looked."""
    out = {}
    for who in {**letters, **bags}:
        entry, read = bags.get(who) or {}, letters.get(who)
        stacks = entry.get("mail_slots")
        if read and stacks is not None and (who in stale or not _looked(read, stacks, entry)):
            stacks = None
        cells = mail_cells(read, stacks)
        if cells is not None:
            out[who] = cells
    return out


def _looked(letters, stacks, entry):
    """Whether Syndicator has seen the inside of this mailbox. It starts with an empty one for everybody, so what it
    doesn't list counts as taken only if it does list another, or if some of it is in the bags or the bank."""
    read = Counter((letter["item_id"], letter["count"]) for letter in letters if letter["item_id"] and letter["read"])
    missing = read - Counter((s["id"], s["count"]) for s in stacks if s)
    held = {s["id"] for groups in (entry.get("bag_slots"), entry.get("bank_slots")) for group in groups or () for s in group if s}
    return missing != read or not read or any(item in held for item, _count in missing)


def settled(boxes, read_at, now):
    """(what is in each mailbox by now, {character: what ran out there}, each with where it "went").

    The game sends a letter that nobody took back to its sender, for as long again. One that was sent back already is
    deleted, and an auction house takes nothing back. `read_at`: when each mailbox was last opened."""
    there = {who: [c for c in cells if c["left"] is None or c["left"] > 0] for who, cells in boxes.items()}
    out = {}
    for who, cells in boxes.items():
        for cell in cells:
            if cell["left"] is None or cell["left"] > 0 or not (cell["id"] or cell["money"]):
                continue
            sender, again = cell["sender"], cell["left"] + LASTS
            went = "back to " + (sender or "its sender")
            if cell["returned"] or "Auction House" in sender or sender in there and again <= 0:
                went = GONE
            elif sender in there and read_at.get(sender, 0) < now + cell["left"] * 86400:
                there[sender].append(dict(cell, left=again, returned=True, sender=who))
            out.setdefault(who, []).append(dict(cell, went=went))
    return {who: sorted(cells, key=_deadline) for who, cells in there.items()}, out


def ran_out(cell):
    """What became of a letter in the second list of `settled`, in words."""
    return "ran out and is gone" if cell["went"] == GONE else "went " + cell["went"]


def soon(cells):
    """What runs out within days, the first of it first."""
    return [c for c in cells or () if c["left"] is not None and c["left"] <= MAIL_WARN_DAYS]


def _deadline(cell):
    return float("inf") if cell["left"] is None else cell["left"]


def _closest(letters, stack):
    """Take out the letter with the same ending whose time runs out at the same moment, or the first of equals."""
    if not letters:
        return {}
    ending, left = endings.bonuses(stack.get("link")), stack.get("left")
    return letters.pop(min(range(len(letters)), key=lambda n: (
        endings.bonuses(letters[n].get("link")) != ending, 0 if left is None else abs(letters[n]["left"] - left))))


def mail_cells(letters, stacks):
    """One cell per letter/attachment. None means no mailbox observation.

    Syndicator owns quantities when available, including an explicit empty
    list. Pair equal stacks once each. Never guess a deadline from item ID
    alone. Cash and plain letters only exist in DataStore.
    """
    if letters is None and stacks is None:
        return None
    pending = defaultdict(list)
    cells = []
    for letter in letters or ():
        item = letter["item_id"]
        if item and stacks is not None:
            pending[int(item), letter["count"]].append(letter)
        else:
            cells.append(dict(letter, id=item, quality=letter.get("quality", 1), bound=letter.get("bound")))
    for stack in stacks or ():
        if not stack:
            continue
        letter = _closest(pending[stack["id"], stack["count"]], stack)
        cell = dict(left=None, returned=False, sender="", money=0)
        cell.update(letter)
        cell.update({key: value for key, value in stack.items() if key not in ("left", "link") or value is not None})
        if letter and stack["quality"] == 1:
            cell["quality"] = letter.get("quality", 1)
        if letter and stack["name"] == "item %d" % stack["id"]:
            cell["name"] = letter["name"]
        cells.append(cell)
    # A mixed item/cash letter can outlive its attachment in the other
    # snapshot. Keep the money even when the item no longer matches.
    for remaining in pending.values():
        for letter in remaining:
            if letter["money"]:
                cells.append(dict(letter, id=None, name="Mail money", quality=1, bound=None))
    return sorted(cells, key=_deadline)


def mail_time(days):
    """Short enough for a cell. Never round an expiring letter up to a day."""
    if days is None:
        return "Unknown"
    if days <= 0:
        return "Expired?"
    hours = int(days * 24)
    if hours >= 24:
        return "%dd %dh" % divmod(hours, 24)
    return "%dh" % hours if hours else "<1h"


def slots_worth(slot_lists, prices):
    """The usual auction price times quantity. Letter money is already cash."""
    return sum((prices.get(endings.of(s)) or 0) * s["count"]
               for slots in slot_lists or () for s in slots if s and s["id"])


def inventory_worth(entry, cells, prices):
    entry = entry or {}
    return (slots_worth(entry.get("bag_slots"), prices)
            + slots_worth(entry.get("bank_slots"), prices)
            + slots_worth([cells or ()], prices))


def link_quality(link):
    # Current clients use named quality tokens, older links use ARGB.
    token = re.search(r"\|cnIQ(\d)", link)
    if token:
        return int(token.group(1))
    rgb = re.search(r"\|cff([0-9a-fA-F]{6})", link)
    if rgb:
        return {"9d9d9d": 0, "1eff00": 2, "0070dd": 3, "a335ee": 4,
                "ff8000": 5, "e6cc80": 6, "00ccff": 7}.get(rgb.group(1).lower(), 1)
    return 1
