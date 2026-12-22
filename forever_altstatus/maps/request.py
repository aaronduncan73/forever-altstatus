"""The inputs of one map picture. Plain values only, safe to hand to a worker.

A request says what to show. It never carries a widget, a file path chosen by the
renderer or the visit that asked for it. Artwork is looked up by its own revision and
geometry, so layers, pins and routes can change without loading a picture again.
"""
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from typing import NamedTuple


class Frame(NamedTuple):
    """Where a picture sits on its canvas. Drawing, labels and clicks share this one projection."""
    left: float
    top: float
    width: float
    height: float

    @classmethod
    def fit(cls, canvas, image):
        """Centre a picture on the canvas at its own aspect ratio."""
        scale = min(canvas[0] / image[0], canvas[1] / image[1])
        width, height = max(1, int(image[0] * scale)), max(1, int(image[1] * scale))
        return cls((canvas[0] - width) // 2, (canvas[1] - height) // 2, width, height)

    def at(self, x, y):
        return self.left + x * self.width, self.top + y * self.height

    def locate(self, x, y):
        """The 0..1 position under a canvas point, or None outside the picture."""
        u, v = (x - self.left) / self.width, (y - self.top) / self.height
        return (u, v) if 0 <= u <= 1 and 0 <= v <= 1 else None


class Artwork(NamedTuple):
    """A provider's picture, the world bounds it covers and the style actually supplied."""
    image: object
    bounds: tuple
    style: str


@dataclass(frozen=True)
class ZoneRequest:
    map_id: int
    width: int
    style: str = "clean"
    layers: frozenset | None = None     # None keeps the default outdoor layers
    goal: tuple | None = None
    goal_name: str = ""
    goal_layer: str | None = None       # hide the goal with this layer
    journey: dict | None = None
    side: int = 3
    known: frozenset | None = None      # learned flight points, None when unrecorded
    pins: tuple = ()
    features: tuple = ()
    unexplored: frozenset = frozenset()     # (map ID, area name) to shade
    trace: bool = True                  # False when the window draws the walk itself

    def shows(self, layer):
        return layer in self.layers


@dataclass(frozen=True)
class FloorRequest:
    """One floor as selected. The route is part of the subject, never of the artwork."""
    instance: str
    source: str | None
    floor: int
    revision: object = None
    route: tuple = ()

    @property
    def artwork(self):
        return self.instance, self.source, self.floor, self.revision

    def shows(self, instance, source, floor):
        return (self.instance, self.source, self.floor) == (instance, source, floor)


class ArtworkCache:
    """A few recent pictures. The worker and the window may both use it."""

    def __init__(self, limit):
        self.limit = limit
        self._items = OrderedDict()
        self._lock = Lock()

    def __len__(self):
        return len(self._items)

    def get(self, key):
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        return None

    def put(self, key, value):
        with self._lock:
            self._items[key] = value
            self._items.move_to_end(key)
            while len(self._items) > self.limit:
                self._items.popitem(last=False)

    def clear(self):
        with self._lock:
            self._items.clear()
