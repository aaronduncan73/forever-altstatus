"""Where a walk crosses water on its way into the next zone.

The road often ends or turns away there, and somebody who only knows the direction takes the wrong one. The Dungeon Journal
charges more for a path through water, and has a map of the water in squares of 33 yards. Only where both agree is it a
crossing: a slope costs more as well, and there is water under a bridge.
"""
from functools import cached_property
import math

SQUARE = 1600 / 48      # yards
DEAR = 1.5              # a path through water costs at least this many times its length
GAP = 40                # yards of other ground that don't end a crossing
LEAST = 40              # yards. Less is a stream, and nobody has to look for a way over it


class Water:
    """The water of one continent, and the paths of a network that lead through it.

    `rows` holds the squares from `corner` on, one number for each step north, whose bits go west."""

    def __init__(self, corner, rows, net, walked=0):
        self.corner, self.rows, self.net = corner, rows, net
        self.walked = walked or len(net.X)      # from this point on somebody walked here, which the addon has no price for

    def over(self, net, walked=0):
        """The same water under other paths."""
        return Water(self.corner, self.rows, net, walked)

    def wet(self, x, y):
        row, square = int((x - self.corner[0]) // SQUARE), int((y - self.corner[1]) // SQUARE)
        return 0 <= row < len(self.rows) and square >= 0 and bool(self.rows[row] >> square & 1)

    @cached_property
    def paths(self):
        """The paths through water, as pairs of spots in both directions."""
        net, found = self.net, set()
        for a, b, yards, cost in zip(net.A, net.B, net.L, net.C):
            if cost >= DEAR * yards or min(a, b) >= self.walked:
                p, q = (net.X[a], net.Y[a]), (net.X[b], net.Y[b])
                if self.wet((p[0] + q[0]) / 2, (p[1] + q[1]) / 2):
                    found |= {(p, q), (q, p)}
        return found

    def crossings(self, path, zone_of):
        """[(where the water begins, where it ends)] of a walk, for the water between two zones."""
        found = []
        for spot, following in zip(path, path[1:]):
            if (spot, following) in self.paths:
                if found and math.dist(found[-1][1], spot) <= GAP:
                    found[-1][1] = following
                else:
                    found.append([spot, following])
        return [(begin, end) for begin, end in found if math.dist(begin, end) >= LEAST and zone_of(begin) != zone_of(end)]
