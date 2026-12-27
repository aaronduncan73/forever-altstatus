"""Build offline capital streets from the owner's recordings: Polestar_Recorder.lua or ForeverAltStatus.lua."""
import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
from itertools import chain
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.maps import citystreets as streets
from forever_app.saved import luasv
from tools import companionwalks, streetfill
from tools.streetfill import SNAP, cross, project
from forever_app.maps import travel

JUMP = 12         # tenths of a second. A jump on the level takes about eight
CELL = 20


def sample(fields, trail=True):
    """(tenths, map, spot) of an on-foot position. Without `trail`, also one noted outside a trail."""
    # Schema 2: pos, tenths of seconds, uiMapID, hundredths of a percent, flags, speed.
    try:
        tick, mid, x, y, flags = map(int, fields[1:6])
    except ValueError:
        return None
    if (mid not in streets.CAPITALS or not 0 <= x <= 10000 or not 0 <= y <= 10000
            or tick < 0 or flags < 0 or trail and not flags & 64 or flags & 59):
        return None
    return tick, mid, streets.world(mid, x/10000, y/10000)


def airborne(fields):
    """An on-foot trail sample taken in mid-jump. Its position is not on a street."""
    return fields[0] == "pos" and len(fields) > 5 and fields[5].isdigit() and int(fields[5]) & 123 == 80


def continuous(previous, current, jumped=False):
    t, mid, p = previous
    now, zone, q = current
    if jumped:      # A longer fall is a drop from a ledge, which nobody can walk back up.
        return mid == zone and 0 <= now-t <= JUMP and math.dist(p, q) <= 9
    return mid == zone and 0 <= now-t <= 100 and math.dist(p, q) <= min(18, 2.5 + 1.2*(now-t))


def follows(last, header):
    """The recorder starts a new chunk every few hundred records, without a pause."""
    return bool(last) and last[0] == header[0] and header[1] == last[1] + 1


def header(chunk):
    """(session, chunk number), or None when the chunk doesn't say."""
    records = [line.split("\t") for line in chunk.splitlines()[:5]]
    number = next((r[2] for r in records if r[0] == "chunk" and len(r) > 2), "")
    session = next((r[2] for r in records if r[0] == "session" and len(r) > 2), "")
    return (session, int(number)) if session and number.isdigit() else None


def began(chunk):
    """The second a chunk was started, or 0 when it doesn't say."""
    fields = chunk.partition("\n")[0].split("\t")
    return int(fields[3]) if fields[0] == "chunk" and len(fields) > 3 and fields[3].isdigit() else 0


def records(chunks):
    """The fields of every record, in order. Chunks that carry straight on are joined
    by shifting their clock, which restarts at zero in each chunk."""
    last, clock, start, second = None, 0, 0, 0
    for chunk in chunks:
        now = header(chunk)
        joined = now and follows(last, now)
        if joined:
            start = max(clock, start + 10*(began(chunk)-second))
        else:
            start = 0
            yield ["break"]
        last, second = now, began(chunk)
        for line in chunk.splitlines():
            fields = line.split("\t")
            if joined and fields[0] in ("chunk", "session"):
                continue
            if fields[0] == "pos" and len(fields) > 1 and fields[1].isdigit():
                clock = start + int(fields[1])
                fields[1] = str(clock)
            yield fields


def trails(chunks):
    previous, path, jumped = None, [], False
    for fields in records(chunks):
        if fields[0] not in ("pos", "break", "chunk", "session", "mark", "logout"):
            continue
        if fields[0] == "mark" and "trail " not in "\t".join(fields):
            continue
        if previous and airborne(fields):
            jumped = True
            continue
        item = sample(fields) if fields[0] == "pos" else None
        joined = previous and item and continuous(previous, item, jumped)
        jumped = False
        if previous and not joined:
            yield previous[1], path
            path = []
        if item and (not path or path[-1] != item[2]):
            path.append(item[2])
        previous = item
    if previous:
        yield previous[1], path


def speed(fields):
    """Yards a second. The recorder writes tenths of that."""
    return int(fields[6])/10 if len(fields) > 6 and fields[6].isdigit() else 7


def elsewhere(fields, mid):
    """A new area on another map, or one without a map such as the tram."""
    return fields[0] == "zone" and (len(fields) < 3 or fields[2] != str(mid))


def background(chunks):
    """(map, step) between positions where at least one was noted without a trail."""
    previous, trail = None, False
    for fields in records(chunks):
        if fields[0] in ("break", "logout") or previous and elsewhere(fields, previous[1]):
            previous = None
        if fields[0] != "pos":
            continue
        item = sample(fields, False)
        marked = bool(item) and bool(int(fields[5]) & 64)
        found = item and previous and not (trail and marked) and streetfill.step(previous, item, speed(fields))
        if found:
            yield item[1], found
        previous, trail = item, marked


def saved(files):
    """(Polestar recordings, companion addon data) in these files."""
    both = [luasv.load(path.read_text(encoding="utf-8-sig")) for path in files]
    companion = [data["ForeverAltStatusDB"] for data in both if isinstance(data.get("ForeverAltStatusDB"), dict)]
    return [data.get("PolestarRecorderDB") for data in both if "ForeverAltStatusDB" not in data], companion


def chunks_of(databases):
    """Every chunk once, oldest first. Copies of the recorder file overlap."""
    found = {}
    for data in databases:
        if not isinstance(data, dict) or data.get("schema") != 2 or not isinstance(data.get("chunks"), dict):
            raise ValueError("Expected a schema 2 recording")
        for chunk in data["chunks"].values():
            if not isinstance(chunk, str):
                raise ValueError("Invalid recording")
            found.setdefault(chunk, (began(chunk), (header(chunk) or ("", 0))[1]))
    return sorted(found, key=found.get)


def recordings(chunks, walks=()):
    paths = defaultdict(list)
    for mid, points in chain(trails(chunks), walks):
        if sum(map(math.dist, points, points[1:])) >= 8:
            paths[mid].append(points)
    return paths


def simplify(points):
    """Bound the chord error to 0.65 yard and preserve intermediate connection points."""
    keep = {0, len(points)-1}
    todo = [(0, len(points)-1)]
    while todo:
        start, end = todo.pop()
        if end-start <= 1:
            continue
        a, b = points[start], points[end]
        if math.dist(a, b) > 18:
            split = (start+end)//2
        else:
            error, split = max((math.dist(points[i], project(points[i], a, b)), i)
                               for i in range(start+1, end))
            if error <= .65:
                continue
        keep.add(split)
        todo.extend([(start, split), (split, end)])
    return [points[i] for i in sorted(keep)]


def cells(a, b, size):
    left, right = sorted([a[0], b[0]])
    low, high = sorted([a[1], b[1]])
    for x in range(math.floor((left-SNAP)/size), math.floor((right+SNAP)/size)+1):
        for y in range(math.floor((low-SNAP)/size), math.floor((high+SNAP)/size)+1):
            yield x, y


def intersect(first, second):
    a, b = first[:2]
    c, d = second[:2]
    point = cross(a, b, c, d)
    if point:
        first.append(point)
        second.append(point)
    else:
        # A trail can stop just short of an existing street (a T junction).
        for p, segment in ((a, second), (b, second), (c, first), (d, first)):
            foot = project(p, *segment[:2])
            if math.dist(p, foot) <= SNAP:
                segment.append(foot)


def segments(paths):
    pieces, grid = [], defaultdict(list)
    for trail in paths:
        path = simplify(trail)
        for a, b in zip(path, path[1:]):
            if a == b:
                continue
            segment = [a, b]
            nearby = set()
            for cell in cells(a, b, CELL):
                nearby.update(grid[cell])
                grid[cell].append(len(pieces))
            for index in sorted(nearby):
                intersect(segment, pieces[index])
            pieces.append(segment)
    return pieces


class Graph:
    def __init__(self):
        self.points = []
        self.grid = defaultdict(list)
        self.edges = set()

    def node(self, p):
        nearby = (i for cell in cells(p, p, SNAP) for i in self.grid.get(cell, ()))
        dist, i = min(((math.dist(self.points[i], p), i) for i in nearby), default=(math.inf, None))
        if dist <= SNAP:
            return i
        i = len(self.points)
        self.points.append(p)
        self.grid[math.floor(p[0]/SNAP), math.floor(p[1]/SNAP)].append(i)
        return i

    def add(self, segment):
        ids = [self.node(p) for p in sorted(set(segment), key=lambda p: math.dist(p, segment[0]))]
        self.edges.update((min(a, b), max(a, b)) for a, b in zip(ids, ids[1:]) if a != b)

    def document(self, mid, day):
        used = sorted({i for pair in self.edges for i in pair})
        ids = {i: n for n, i in enumerate(used)}
        nodes = [[round(x, 7) for x in travel.to_zone(mid, None, *self.points[i])] for i in used]
        edges = [[ids[a], ids[b], round(math.dist(self.points[a], self.points[b]), 3)]
                 for a, b in sorted(self.edges)]
        return streets.validate(dict(version=1, map=mid, source_date=day, nodes=nodes, edges=edges), mid)


# Stops with another floor's streets over or under them: where the stop is, and the
# street that leads to it. The recorder saves no height, so the nearest can be wrong.
DOORS = {
    1453: [([.6961, .3030], [.689, .311])],     # Deeprun Tram, overlapped by a room of the Keep
}


# Straight, open ways between recorded walks that nobody recorded: a recording started a few
# steps into a square, say. Someone who knows the place has to confirm each of them.
WALL = [.3178, .1819], [.3143, .2635], [.3158, .3135], [.3172, .3622], [.3159, .4179]
LINKS = {
    1453: [([.5407, .5328], [.5435, .5422]),    # Cathedral Square, up to the cathedral's steps
           *zip(WALL, WALL[1:])],               # Along the harbour wall, past the ways up to it
}


def links(mid, paths):
    """The LINKS whose two ends both lie on a recorded walk."""
    for ends in LINKS.get(mid, ()):
        link = [streets.world(mid, *p) for p in ends]
        if all(any(math.dist(p, project(p, a, b)) <= SNAP for path in paths for a, b in zip(path, path[1:]))
               for p in link):
            (x, y), (u, v) = link
            steps = math.ceil(math.dist(*link)/9)
            yield [(x+(u-x)*i/steps, y+(v-y)*i/steps) for i in range(steps+1)]


def build(files, day, names=()):
    polestar, companion = saved(files)
    if names and not companion:
        raise companionwalks.Choice("--walk needs a ForeverAltStatus.lua")
    result, chunks = {}, chunks_of(polestar)
    walks = recordings(chunks, companionwalks.paths(companion, names) if companion else ())
    steps = defaultdict(list)
    for mid, found in background(chunks):
        steps[mid].append(found)
    for mid in sorted({*walks, *steps}):
        graph = Graph()
        for piece in segments(walks[mid] + list(links(mid, walks[mid]))):
            graph.add(piece)
        graph.points, graph.edges = streetfill.fill(graph.points, graph.edges, steps[mid])
        if graph.edges:
            result[mid] = graph.document(mid, day)
            nodes = [streets.world(mid, *p) for p in result[mid]["nodes"]]
            doors = [[stop, way] for stop, way in DOORS.get(mid, ())
                     if any(math.dist(streets.world(mid, *way), p) <= streets.REACH for p in nodes)]
            if doors:
                result[mid]["doors"] = doors
    if not result:
        raise ValueError("No usable on-foot city walks")
    return result


def check(folder):
    files = sorted(folder.glob("*.json"))
    for path in files:
        streets.read(path)
    print(len(files), "city graph(s) checked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--walk", action="append", default=[], metavar="NAME",
                        help="A walk in ForeverAltStatus.lua to use, by its name. Repeat it for more")
    parser.add_argument("--out", type=Path, default=streets.ROOT)
    parser.add_argument("--date", type=date.fromisoformat, help="Source date, defaults to newest file date (UTC)")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        if args.check:
            check(args.out)
            return
        if not args.files:
            parser.error("Supply recorder files together to rebuild the covered cities")
        day = args.date or datetime.fromtimestamp(max(p.stat().st_mtime for p in args.files), timezone.utc).date()
        docs = build(args.files, day.isoformat(), args.walk)
        args.out.mkdir(parents=True, exist_ok=True)
        for mid, doc in docs.items():
            target = args.out / f"{mid}.json"
            tmp = target.with_suffix(".json.tmp")
            tmp.write_bytes((json.dumps(doc, separators=(",", ":"))+"\n").encode("ascii"))
            tmp.replace(target)
            print(mid, len(doc["nodes"]), "nodes,", len(doc["edges"]), "streets")
    except companionwalks.Choice as exc:
        parser.error(str(exc))
    except (OSError, ValueError, OverflowError, RecursionError, TypeError) as exc:
        # Parser errors can include snippets of private SavedVariables.
        parser.error(f"Cannot build or validate streets ({type(exc).__name__}). Check schema, walk and date.")


if __name__ == "__main__":
    main()
