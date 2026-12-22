"""Ground someone has walked where the walking network knows no path, and how it joins in."""
from collections import defaultdict
from dataclasses import dataclass, replace
import math

REACH = 40          # yards from an end of a track to the path it leads to
CROSS = 12          # and from a turn along it to a path that it touches
BOTH = 3            # either faction


@dataclass(frozen=True)
class Track:
    id: str
    name: str
    continent: int
    points: tuple           # world (X, Y), in the order walked
    way: int = 1            # 1 only as walked, 0 both ways
    on: bool = True
    by: str = ""
    reuse: bool = True

    @property
    def yards(self):
        return sum(map(math.dist, self.points, self.points[1:]))

    def turned(self):
        """Usable both ways, or only as it was walked."""
        return replace(self, way=1 - self.way)


def join(net, tracks):
    """(X, Y, edges) of a walking network with the tracks added. Old points keep their numbers.

    `net` is a plain walking network. A track is linked where it ends near a known path and
    where one of its turns touches one. The path is split there, so nobody walks past it."""
    xs, ys = list(net.X), list(net.Y)
    cuts, links = defaultdict(list), []
    for track in tracks:
        first = len(xs)
        xs.extend(p[0] for p in track.points)
        ys.extend(p[1] for p in track.points)
        final = first + len(track.points) - 1
        flags = BOTH | 4 | (0 if track.way else 8)
        for n in range(first, final):
            length = math.dist(track.points[n-first], track.points[n-first+1])
            links.append((n, n+1, length, length, flags))
        for n, spot in enumerate(track.points, first):
            for distance, e, t, x, y in net.joins(3, *spot, REACH if n in (first, final) else CROSS)[:1]:
                cuts[e].append((t, len(xs)))
                links.append((n, len(xs), distance, distance, BOTH | 12))
                xs.append(x)
                ys.append(y)
    edges = []
    for e, (a, b, length, cost, flags) in enumerate(zip(net.A, net.B, net.L, net.C, net.F)):
        marks = [(0, a), *sorted(cuts.get(e, ())), (1, b)]
        edges.extend((p, q, length*(t-s), cost*(t-s), flags) for (s, p), (t, q) in zip(marks, marks[1:]))
    return xs, ys, edges + links
