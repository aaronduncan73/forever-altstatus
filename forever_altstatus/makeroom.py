"""Full bags: what to sell, send, bank or keep, and why. Advice from what is saved. It never decides on a guess."""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
import math
from typing import NamedTuple

from .saved.endings import Kind
from .usedup import outgrown

DESTROY, VENDOR, AUCTION, SEND, BANK, STACK, KEEP = "destroy", "vendor", "auction", "send", "bank", "stack", "keep"
ORDER = DESTROY, VENDOR, AUCTION, SEND, BANK, STACK, KEEP

WHERE = {AUCTION: "at the auction house", VENDOR: "to any vendor"}
AH_KEEPS = .95                  # after the auction house's cut
TROUBLE = 50                    # copper: an auction has to beat the vendor by this and a fifth
POSTAGE = 30                    # copper, for each stack in a letter
HOARD = 20                      # so many elsewhere make another character the one to hold them

# Tools and other things that nobody wants to find gone, whatever their price.
TOOLS = {6948: "it takes you home", 4471: "for lighting campfires", 2901: "for mining", 7005: "for skinning", 5956: "for blacksmithing",
         6219: "for engineering", 9149: "for alchemy", 6218: "for enchanting", 6339: "for enchanting",
         11130: "for enchanting", 11145: "for enchanting", 16207: "for enchanting", 5060: "for opening locks",
         5175: "a shaman's totem", 5176: "a shaman's totem", 5177: "a shaman's totem", 5178: "a shaman's totem",
         10498: "for engineering", 13503: "for alchemy", 285280: "for blacksmithing", 285281: "for blacksmithing",
         260811: "it does for the tools of several professions", 6265: "a warlock's spells use them"}


@dataclass(frozen=True)
class Item:
    """One item in the bags, all its stacks together, and what is known about it."""
    id: int
    name: str
    count: int
    slots: int
    quality: int = 1
    bound: bool = False
    stack: int | None = None                # how many fit in one slot
    known: bool = True                      # its tooltip has been saved
    quest: bool = False
    leftover: Sequence[str] = ()            # why no quest can ever want it again
    usable: bool = False                    # food, potions, bandages: something to use up
    requires: int = 0
    gear: int = 0                           # its item level, for something to wear
    worn: int | None = None                 # the item level of the weakest thing worn there
    tool: str = ""                          # why they always need it: a tool, a reagent, their ammunition
    apart: int = 0                          # how many of the slots are in a quiver, herb bag or the like
    unsure: str = ""                        # why nobody can say that it is of no use
    ending: int | None = None               # "of the Bear" and the like, each of which is traded at a price of its own

    @property
    def room(self) -> int:
        """The slots that come free for anything else when it goes."""
        return self.slots - self.apart

    @property
    def kind(self) -> Kind:
        """What its price is saved under."""
        return (self.id, self.ending) if self.ending else self.id


class Use(NamedTuple):
    """Somebody who has a use for an item. Their own use comes with who == the character."""
    who: str
    why: str
    quest: bool = False
    makes: tuple[tuple[int, str], ...] = () # the recipes it goes into, with the skill for those they can't learn yet
    later: bool = False                     # only for those
    levels: bool = False                    # it takes a main profession further. Fishing, cooking and first aid are everybody's
    weak: bool = False                      # too weak for whoever has it, and right for `who`: sent if that is worth the postage


@dataclass(frozen=True)
class Around:
    """Everything outside the item itself that the advice depends on."""
    who: str
    level: int
    asks: dict = field(default_factory=dict)        # kind of item -> one at the auction house
    vendor: dict = field(default_factory=dict)      # item -> what a vendor pays for one
    uses: dict = field(default_factory=dict)        # item -> [Use]
    held: dict = field(default_factory=dict)        # item -> {other character with room: how many}
    kept: frozenset = frozenset()                   # names kept for a profession plan
    bank: dict | None = None                        # item -> how many are in the bank. None: never seen
    bank_free: int = 0


class Line(NamedTuple):
    action: str
    item: Item
    why: str
    frees: int = 0
    worth: float = 0            # copper
    to: str = ""
    trip: bool = True           # False: send it when passing, but it isn't worth a stop at a mailbox


def sale(item: Item, around: Around) -> tuple[str, float] | None:
    """(AUCTION or VENDOR, copper for all of them), whichever pays more. None when neither price is known."""
    ask = None if item.bound or not item.quality else around.asks.get(item.kind)
    vendor = around.vendor.get(item.id)
    if ask is None and vendor is None:
        return None
    auction, shop = (ask or 0) * item.count * AH_KEEPS, (vendor or 0) * item.count
    if ask is not None and auction >= shop * 1.2 + TROUBLE:
        return AUCTION, auction
    return (VENDOR, shop) if vendor is not None else None


def sold(line: Line) -> str:
    """Where to sell it and why, for a sentence that no heading does that for."""
    return WHERE[line.action] + (", " if line.why.startswith("or ") else ": " if line.why else "") + line.why


def worth_posting(item: Item, around: Around) -> bool:
    """Whether something cheap would sell for more than it costs to send. True when no price is known."""
    found = sale(item, around)
    return not found or found[1] > POSTAGE * item.slots


class Room:
    """One character's bags, item by item. The bank's free slots are handed out as the list goes on."""

    def __init__(self, around: Around):
        self.around, self.free = around, around.bank_free

    def advise(self, items: Iterable[Item]) -> list[Line]:
        """The most room first within each kind, and among equals what is worth least."""
        found = [self.line(i) for i in sorted(items, key=lambda i: (-i.room, i.name))]
        return sorted(found, key=lambda e: (ORDER.index(e.action), -e.frees, e.worth, e.item.name))

    def line(self, item: Item) -> Line:
        return self.needed(item) or self.gone(item) or self.useful(item) or self.surplus(item)

    def keep(self, item: Item, why: str) -> Line:
        """It stays, though its stacks may fit into fewer slots."""
        fewer = min(item.room, item.slots - math.ceil(item.count / item.stack)) if item.stack else 0
        if fewer > 0:
            return Line(STACK, item, "put the %d stacks together" % item.slots, fewer)
        return Line(KEEP, item, why)

    def gone(self, item: Item) -> Line | None:
        if item.leftover:
            return Line(DESTROY, item, "; ".join(item.leftover), item.room)
        if not item.quality:
            return Line(VENDOR, item, "junk", item.room, self.around.vendor.get(item.id, 0) * item.count)
        return None

    def needed(self, item: Item) -> Line | None:
        """What stays whatever the price."""
        tool = item.tool or TOOLS.get(item.id)
        if tool:
            return self.keep(item, tool)
        if item.name.lower() in self.around.kept:
            return self.keep(item, "kept for a profession plan")
        if item.leftover:
            return None
        quest = next((u for u in self.around.uses.get(item.id, ()) if u.who == self.around.who and u.quest), None)
        if quest or item.quest:
            return self.keep(item, quest.why if quest else "a quest item")
        return None

    def useful(self, item: Item) -> Line | None:
        """Wanted by somebody, or something to use or wear."""
        uses = [u for u in self.around.uses.get(item.id, ()) if not u.later]
        own = next((u for u in uses if u.who == self.around.who), None)
        if own:
            return self.bank(item, own.why)
        if not item.bound:
            other = next((u for u in uses if not u.weak or worth_posting(item, self.around)), None)
            if other:
                return self.send(item, other)
            coming = self.coming(item)
            if coming and (coming.who == self.around.who or worth_posting(item, self.around)):
                return self.bank(item, coming.why) if coming.who == self.around.who else self.send(item, coming)
            hoard = max(self.around.held.get(item.id, {}).items(), key=lambda h: h[1], default=("", 0))
            own = item.count + (self.around.bank or {}).get(item.id, 0)     # or two who hold it are told to send it to each other
            if not item.gear and hoard[1] >= HOARD and hoard[1] > own:
                return Line(SEND, item, "to %s, who has %d" % hoard, item.room, to=hoard[0], trip=worth_posting(item, self.around))
        if item.usable and not outgrown(item.requires, self.around.level):
            return self.keep(item, "to use")
        if item.gear and item.requires > self.around.level:
            return self.keep(item, "for level %d" % item.requires)
        return None

    def send(self, item: Item, use: Use) -> Line:
        """What isn't needed right away may also be worth an auction: the choice is theirs."""
        why, found = "to %s, %s" % use[:2], sale(item, self.around) if use.weak or use.later else None
        if found and found[0] == AUCTION:
            return Line(SEND, item, why + "; or sell " + WHERE[AUCTION] + ":", item.room, found[1], use.who)
        trip = use.quest or bool(item.gear) or worth_posting(item, self.around)
        return Line(SEND, item, why, item.room, to=use.who, trip=trip)

    def coming(self, item: Item) -> Use | None:
        """What takes somebody's main profession further once they have trained: their own before anyone else's."""
        found = [u for u in self.around.uses.get(item.id, ()) if u.later and u.levels]
        return min(found, key=lambda u: u.who != self.around.who, default=None)

    def surplus(self, item: Item) -> Line:
        """Nobody here needs it."""
        if item.unsure:
            return self.bank(item, item.unsure)
        found = sale(item, self.around)
        if item.gear and item.bound:
            if item.worn is None or item.gear >= item.worn or not found:
                return self.bank(item, "soulbound gear you may still want")
            return Line(VENDOR, item, "you wear better there (item level %d against %d)" % (item.worn, item.gear), item.room, found[1])
        if item.bound:
            return self.bank(item, "soulbound, so only this character can hold it")
        if not item.known:
            return self.keep(item, "its details haven't been downloaded yet")
        later = next((u for u in self.around.uses.get(item.id, ()) if u.later), None)
        if not found:
            return self.bank(item, later.why if later else "no use found, and no price known")
        action, worth = found
        why = "weak for level %d" % self.around.level if item.usable else ""
        if later:
            why += (", " if why else "") + ("or keep it " + later.why if later.who == self.around.who else "or send it to %s, %s" % later[:2])
        return Line(action, item, why, item.room, worth)

    def bank(self, item: Item, why: str) -> Line:
        """Into the bank while there is room, on a stack that is there already if it fits."""
        if not item.room:
            return self.keep(item, why)
        if self.around.bank is None:
            return self.keep(item, why + "; the bank hasn't been opened yet")
        there = self.around.bank.get(item.id, 0)
        spare = -there % item.stack if there and item.stack else 0
        need = math.ceil(max(0, item.count - spare) / item.stack) if item.stack else item.slots
        if need > self.free:
            return self.keep(item, why + "; the bank is full")
        self.free -= need
        return Line(BANK, item, why + (", onto the stack there" if not need else ""), item.room)


YES, PERHAPS, NO = "yes", "perhaps", "no"       # whether to keep something


class Worth(Room):
    """The same rules for one item nobody else has a use for, wherever it is. Room in the bags and the bank doesn't matter."""

    def keep(self, item: Item, why: str) -> Line:
        return Line(KEEP, item, why)

    def bank(self, item: Item, why: str) -> Line:
        return Line(KEEP, item, why)

    def answer(self, item: Item) -> tuple[str, Line]:
        if item.quest and not item.leftover:
            return PERHAPS, Line(KEEP, item, "a quest item that no quest in the log asks for")
        line = self.line(item)
        if line.action in (VENDOR, AUCTION, DESTROY):
            return NO, line
        return YES if self.needed(item) or self.useful(item) else PERHAPS, line
