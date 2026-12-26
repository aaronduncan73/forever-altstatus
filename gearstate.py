"""What one window has read and worked out about gear, quests and the places near each character.

The Equipment tab owns it, and the other screens read it as `app.gear_tab.planner`. Everything here
can be worked out again. `forget` is called when new data has been read.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from gearplan import Planner
    from itemstats import ItemDB


@dataclass
class GearState:
    obj: Planner | None = None                      # the quest and loot data, once something needed it
    drops: Planner | None = None                    # loot alone, where there is no quest data to read
    catalog: Any = None                             # what professions can craft
    itemdb: ItemDB | None = None
    itemdb_tried: bool = False
    itemdb_note: str = ""
    results: dict = field(default_factory=dict)     # (who, role, levels ahead) -> (rows, places, when it was checked)
    sale: dict = field(default_factory=dict)        # the same key -> what the auction house has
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
        self.obj = self.drops = self.catalog = self.stock = self._zone_ids = None
        for found in (self.results, self.sale, self.worn):
            found.clear()
        # New ones, so that a slower answer about the old data lands in the old ones.
        self.nearby, self.rank_hints = {}, {}

    def keep_reader(self, source):
        """Loot without quest data must never pass for the quest planner."""
        if source.db is None:
            self.drops = source
        else:
            self.obj = source
