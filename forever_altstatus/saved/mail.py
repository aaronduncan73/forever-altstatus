"""What is in a mailbox, when each letter runs out, and what it is worth."""
import re
from collections import defaultdict, deque

def mail_cells(letters, stacks):
    """One cell per letter/attachment. None means no mailbox observation.

    Syndicator owns quantities when available, including an explicit empty
    list. Pair equal stacks once each. Never guess a deadline from item ID
    alone. Cash and plain letters only exist in DataStore.
    """
    if letters is None and stacks is None:
        return None
    pending = defaultdict(deque)
    cells = []
    for letter in letters or ():
        item = letter["item_id"]
        if item and stacks is not None:
            pending[int(item), letter["count"]].append(letter)
        else:
            cells.append(dict(letter, id=item, quality=letter.get("quality", 1),
                              bound=None))
    for stack in stacks or ():
        if not stack:
            continue
        matches = pending[stack["id"], stack["count"]]
        letter = matches.popleft() if matches else {}
        cell = dict(left=None, returned=False, sender="", money=0)
        cell.update(letter)
        cell.update(stack)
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
    return sorted(cells, key=lambda s: float("inf") if s["left"] is None else s["left"])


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
    """Last auction price times quantity. Letter money is already cash."""
    return sum((prices.get(s["id"]) or 0) * s["count"]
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

MAIL_WARN_DAYS = 3
