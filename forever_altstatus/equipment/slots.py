"""Equipment positions, unknown slots and valid weapon swaps."""

# Equipment slot IDs (DataStore) for each tooltip slot
SLOT_IDS = {"head": [1], "neck": [2], "shoulder": [3], "chest": [5], "waist": [6],
            "legs": [7], "feet": [8], "wrist": [9], "hands": [10], "finger": [11, 12],
            "trinket": [13, 14], "back": [15], "ranged": [18]}
SLOT_LABEL = {1: "Head", 2: "Neck", 3: "Shoulder", 5: "Chest", 6: "Waist", 7: "Legs",
              8: "Feet", 9: "Wrist", 10: "Hands", 11: "Finger", 12: "Finger",
              13: "Trinket", 14: "Trinket", 15: "Back", 16: "Main Hand",
              17: "Off Hand", 18: "Ranged"}


def fits_hand(info, sid):
    """Can this weapon go in that hand (16 main, 17 off)? Dual wielding
    is assumed; shields and held-in-off-hand items only go in the off hand."""
    if not info:
        return False
    slot = info.get("slot")
    if sid == 16:
        return slot in ("mainhand", "onehand")
    return slot in ("offhand", "holdable", "onehand")


def hand_scenarios(new, cur, current, sc):
    """Ways a new one-handed weapon could be worn by someone who dual wields,
    with both hands' points: [{key, text, main, off, total, gain}], best
    first. new/cur: item infos (cur = {slotID: info}); current = {slotID:
    points}; sc(info, "main"|"off") scores. Moving the worn weapon to the
    other hand is how a new weapon can replace the stronger one and still
    push out the weaker. None when only one way is possible."""
    if not new or new.get("slot") not in ("mainhand", "onehand", "offhand"):
        return None
    mh, oh = cur.get(16), cur.get(17)
    now = current.get(16, 0) + current.get(17, 0)
    out = []

    def add(key, text, main, off):
        out.append({"key": key, "text": text, "main": main, "off": off,
                    "total": main + off, "gain": main + off - now})

    if fits_hand(new, 16):
        add("main", "In the main hand, off hand kept", sc(new, "main"),
            current.get(17, 0))
        if mh and fits_hand(mh, 17):
            add("main+move", "In the main hand, worn main hand moved to the off hand",
                sc(new, "main"), sc(mh, "off"))
    if fits_hand(new, 17):
        add("off", "In the off hand, main hand kept", current.get(16, 0),
            sc(new, "off"))
        if oh and fits_hand(oh, 16):
            add("off+move", "In the off hand, worn off hand moved to the main hand",
                sc(oh, "main"), sc(new, "off"))
    if len(out) < 2:
        return None
    out.sort(key=lambda o: -o["total"])
    return out


def score_key(sid):
    return {17: "off", 18: "ranged"}.get(sid, "main")


class Worn:
    """The comparison baseline. Unknown gear is different from an empty slot."""

    def __init__(self, items, lookup, score, dual):
        self.items = items
        self.score = score
        self.dual = dual
        self.info = {sid: lookup(item, sid) for sid, item in items.items()}
        self.unknown = {sid for sid, info in self.info.items() if info is None}
        self.current = {sid: score(info, score_key(sid)) for sid, info in self.info.items()
                        if sid not in self.unknown}
        self.two_hand = bool(self.info.get(16) and self.info[16]["slot"] == "twohand")
        self.positions = {}
        for sid, item in items.items():
            self.positions.setdefault(item, set()).add(sid)

    def direct(self, info, sid):
        base = self.current.get(sid, 0)
        return sid, self.score(info, score_key(sid)) - base, base

    def options(self, info):
        slot = info["slot"]
        if slot in SLOT_IDS:
            known = [sid for sid in SLOT_IDS[slot] if sid not in self.unknown]
            if not known:
                return []
            worst = min(known, key=lambda sid: self.current.get(sid, 0))
            return [self.direct(info, worst)]
        # An unidentified main hand could be two-handed, ruling out either comparison.
        if 16 in self.unknown:
            return []
        if slot == "twohand":
            if 17 in self.unknown and not self.two_hand:
                return []
            base = self.current.get(16, 0) + (0 if self.two_hand else self.current.get(17, 0))
            return [(16, self.score(info, "main") - base, base)]
        return self.single_hand(info)

    def single_hand(self, info):
        slot = info["slot"]
        options = []
        if slot in ("mainhand", "onehand"):
            options.append(self.direct(info, 16))
        if 17 in self.unknown:
            return options
        if slot == "onehand" and self.dual and not self.two_hand:
            options.append(self.direct(info, 17))
        if slot in ("offhand", "holdable"):
            if info["type"] == "Shield" or slot == "holdable" or self.dual:
                if self.two_hand:
                    options.append((17, -1, self.current.get(17, 0)))
                else:
                    options.append(self.direct(info, 17))
        return options

    def swaps(self, info, already_worn):
        if already_worn or not self.dual or self.two_hand or {16, 17} & self.unknown:
            return ()
        return hand_scenarios(info, self.info, self.current, self.score) or ()
