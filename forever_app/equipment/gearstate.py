"""What one window has worked out about gear, and about the places near each character.

The Equipment tab owns it, and the other screens read it as `app.gear_tab.planner`. Everything here
can be worked out again. `forget` is called when new data has been read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from forever_app.equipment.itemstats import ItemDB

SOON = 6                    # levels: how far below a dungeon's own a character can be when it is first mentioned


@dataclass
class GearState:
    catalog: Any = None                             # what professions can craft
    itemdb: ItemDB | None = None
    itemdb_tried: bool = False
    itemdb_note: str = ""
    results: dict = field(default_factory=dict)     # (who, role, levels ahead) -> (rows, places, when it was checked)
    doubts: dict = field(default_factory=dict)      # the same key -> why that isn't the whole answer
    blind: set = field(default_factory=set)         # the keys of answers for which most items had no stats
    sale: dict = field(default_factory=dict)        # the same key -> what the auction house has
    soon: dict = field(default_factory=dict)        # the same key -> upgrades in the dungeons they are still too low for
    worn: dict = field(default_factory=dict)        # the same key -> the score of what they wear
    nearby: dict = field(default_factory=dict)      # who, or ("access", who) -> services and the way there
    rank_hints: dict = field(default_factory=dict)  # where the next profession rank is learned
    stock: tuple | None = None                      # everyone's items by ID and by name
    sell_prices: dict = field(default_factory=dict)
    sell_size: int | None = None                    # how many saved items sell_prices was read from
    _zone_ids: tuple | None = None

    def zone_ids(self, plan) -> dict:
        """Zone name -> the quest data's own number for it."""
        if self._zone_ids is None or self._zone_ids[0] is not plan:
            self._zone_ids = plan, {name: number for number, name in plan.zones.items()}
        return self._zone_ids[1]

    def forget(self):
        """New data was read. The item database and vendor prices stay: they don't come from the game's saves."""
        self.catalog = self.stock = self._zone_ids = None
        for found in (self.results, self.doubts, self.blind, self.sale, self.soon, self.worn):
            found.clear()
        # New ones, so that a slower answer about the old data lands in the old ones.
        self.nearby, self.rank_hints = {}, {}
