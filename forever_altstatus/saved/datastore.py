"""Altoholic's DataStore packs a bag slot, and a bag, into one number each."""
import re

ITEM_LINK = re.compile(r"Hitem:(\d+)[^|]*\|h\[([^\]]+)\]")


def slot(bag, index):
    """One slot of a DataStore bag: None or {id, count, quality, name, bound, link}.
    Each slot packs count (bits 0-15) and item ID (bits 16+)."""
    packed = (bag.get("items") or {}).get(index)
    if not packed:
        return None
    packed = int(packed)
    link = (bag.get("links") or {}).get(index) or ""
    found = ITEM_LINK.search(link)
    quality = re.search(r"\|cnIQ(\d)", link)
    return {"id": packed >> 16, "count": packed & 0xFFFF or 1,
            "quality": int(quality.group(1)) if quality else 1,
            "name": found.group(2) if found else "item %d" % (packed >> 16),
            "bound": None, "link": link or None}        # Altoholic doesn't record whether it is bound


def bag_contents(bag, kind):
    """(bag summary, slots) for one DataStore bag. bag.info packs rarity
    (bits 0-2), size (bits 3-9) and free slots (bits 10-16)."""
    info = int(bag.get("info") or 0)
    occupied = (i for i in (bag.get("items") or {}) if type(i) is int and 1 <= i <= 127)
    size = max((info >> 3) & 127, max(occupied, default=0))
    slots = [slot(bag, i) for i in range(1, size + 1)]
    link = bag.get("link") if isinstance(bag.get("link"), str) else ""
    found = ITEM_LINK.search(link)
    summary = {"name": found.group(2) if found else None, "slots": size,
               "free": sum(1 for x in slots if x is None), "bound": None,
               "quality": info & 7 if found else None,
               "item_id": int(found.group(1)) if found else None,
               "kind": kind if found or kind in ("backpack", "bank") else "empty"}
    return summary, slots
