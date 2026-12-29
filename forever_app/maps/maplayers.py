"""Shared map overlays. Resolve characters on the UI thread, paint off-thread."""
from functools import lru_cache
import time
from typing import NamedTuple

from forever_app.maps import outdoor, travel
from forever_altstatus.maps import canvas
from forever_altstatus.screen import dense


class Pin(NamedTuple):
    name: str
    level: int
    spot: tuple
    at: int
    source: str = ""

    def hint(self, now=None):
        age = ""
        if self.at:
            secs = max(0, int((time.time() if now is None else now) - self.at))
            age = (f"{secs // 3600} h ago" if secs >= 3600 else
                   f"{secs // 60} min ago" if secs >= 60 else "just now")
        return " · ".join(filter(None, (self.name, f"Level {self.level}", age, self.source)))


def character(name, row, pos, entrance, estimate):
    if pos:
        inside = pos.get("instance")
        point = entrance(inside) if inside else travel.to_world(pos["map"], pos["x"], pos["y"])
        if point:
            return Pin(name, row["level"], point, pos["at"], inside + " entrance" if inside else "")
    point = estimate()
    if point:
        return Pin(name, row["level"], point, 0, "approx.")


LABELS = dict(gathering="Gathering", zones="Zone labels", levels="Level ranges", borders="Zone borders",
              unexplored="Unexplored areas", cities="Capital cities",
              flights="Flight points", boats="Boats and zeppelins", dungeons="Dungeon entrances",
              raids="Raid entrances", route="Walk or route", characters="Show my characters",
              notes="Quest notes", bosses="Bosses", doors="Entrance and floor links")
KINDS = {
    "world": ("zones", "levels", "gathering", "cities", "dungeons", "raids", "characters"),
    "outdoor": ("zones", "levels", "borders", "unexplored", "gathering", "cities", "flights", "boats", "dungeons", "raids",
                "route", "characters", "notes"),
    "instance": ("route", "doors", "bosses"),
}


def layers(settings, kind, resources=()):
    choices = settings.get("map_layers", {}).get(kind, {})
    active = {k for k in KINDS[kind] if choices.get(
        k, k != "gathering" and (kind, k) != ("outdoor", "levels"))}
    if not settings.get("map_characters", {}).get(kind, True):
        active.discard("characters")
    if "gathering" in active:
        active.update("resource:" + k for k in resources)
    return frozenset(active)


def set_layer(settings, kind, key, value):
    if key == "characters":
        settings.setdefault("map_characters", {})[kind] = value
    else:
        settings.setdefault("map_layers", {}).setdefault(kind, {})[key] = value


def floor_layers(enabled, floor, legs, bosses):
    """Filter the overlays only. Never edit saved routes or the floor artwork."""
    return (legs if "route" in enabled else (),
            (floor.get("transitions") or ()) if "doors" in enabled else (),
            floor.get("entrance") if "doors" in enabled else None,
            (bosses or ()) if "bosses" in enabled else ())


class Feature(NamedTuple):
    spot: tuple
    label: str
    colour: str
    quest: int = 0


def notes(book, mid):
    found = {}
    for doc in (book.shared, book.personal):
        for qid, note in doc["notes"].items():
            for s in note["spots"]:
                if s["zone"] == mid and mid in outdoor.ZONES:
                    point = travel.to_world(mid, s["x"]/100, s["y"]/100)
                    title = s.get("label") or "Quest " + str(qid)
                    found[qid, point] = Feature(point, title + " · " + s["kind"], "#79c6ff", int(qid))
    return tuple(found.values())


def features(image, bounds, items, enabled):
    from PIL import ImageDraw
    pen = ImageDraw.Draw(image)
    hits = []
    c, south, east, north, west = bounds
    for item in items:
        if ("notes" if item.quest else "gathering") not in enabled:
            continue
        continent, x, y = item.spot
        if continent == c and south <= x <= north and east <= y <= west:
            a = round((west-y)/(west-east)*(image.width-1))
            b = round((north-x)/(north-south)*(image.height-1))
            r = dense(4)
            box = (a-r, b-r, a+r, b+r)
            if item.quest:
                pen.rectangle(box, fill=item.colour, outline="#08121c")
            else:
                pen.ellipse(box, fill=item.colour, outline="#08121c")
            hits.append((a, b, item))
    image.info["features"] = hits


def nearby(image, x, y):
    return [entry for _, entry in sorted(
        (((a-x)**2 + (b-y)**2, item) for a, b, item in image.info.get("features", ())
         if abs(a-x) <= dense(5) and abs(b-y) <= dense(5)), key=lambda pair: pair[0])]


def entrance(image, x, y):
    """(name, is a raid) of the instance marker under the pointer, or None."""
    near = [(abs(a-x) + abs(b-y), name, raid) for a, b, name, raid in image.info.get("instances", ())
            if abs(a-x) + abs(b-y) <= dense(9)]
    return min(near)[1:] if near else None


@lru_cache(maxsize=32)
def project(bounds, size, pins, enabled):
    """Cache only the projection, including the selected layers and snapshot."""
    if "characters" not in enabled:
        return ()
    c, south, east, north, west = bounds
    width, height = size
    points = []
    for pin in pins:
        continent, x, y = pin.spot
        if continent == c and south <= x <= north and east <= y <= west:
            points.append((round((west-y)/(west-east)*(width-1)),
                           round((north-x)/(north-south)*(height-1)), pin))
    return tuple(points)


def draw(image, bounds, pins, enabled, taken):
    """Reserve non-overlapping text boxes, retaining a hit target at the actual position."""
    from PIL import ImageDraw
    pen = ImageDraw.Draw(image)
    width, height = image.size
    font_size = round(12 * canvas.label_scale(width))
    font = travel._font(font_size, True)
    line = font_size + dense(6)
    beside, mark, lead = dense(8), dense(5), dense(2)
    half = (line - 2) // 2
    hits = []
    for x, y, pin in project(tuple(bounds), image.size, tuple(pins), enabled):
        text = pin.name + (" approx." if not pin.at else "")
        length = min(width - 4, round(pen.textlength(text, font=font)) + 2 * mark)
        colour = "#69f4e1"
        box = None
        for step in range(height // line + 1):
            for dy in (step * line, -step * line):
                top = max(1, min(height-line, y-half+dy))
                for left in (x+beside, x-beside-length):
                    left = max(1, min(width-length-1, left))
                    if all(left+length < a or left > r or top+line-2 < b or top > d
                           for a, b, r, d in taken):
                        box = left, top, left+length, top+line-2
                        break
                if box:
                    break
            if box:
                break
        if box:
            taken.append(box)
            end = max(left, min(x, left+length)), top+half
            if pin.at:
                pen.line((x, y, *end), fill="#22615b", width=lead)
            else:
                # Keep the centre transparent even when drawing a leader.
                from math import hypot
                dx, dy = end[0]-x, end[1]-y
                scale = mark / max(mark, hypot(dx, dy))
                pen.line((x+dx*scale, y+dy*scale, *end), fill="#22615b", width=lead)
            pen.rounded_rectangle(box, radius=dense(4), fill="#102b32", outline=colour)
            pen.text((left+mark, top+half), text, font=font, fill="#ffffff", anchor="lm")
            hits.append((box, pin))
        pen.ellipse((x-mark, y-mark, x+mark, y+mark), fill=colour if pin.at else None, outline="#0d2530", width=lead)
        ring = (x-mark-1, y-mark-1, x+mark+1, y+mark+1)
        if not pin.at:
            pen.ellipse(ring, outline=colour)
        hits.append((ring, pin))
    image.info["pin_hits"] = hits


def hit(image, x, y):
    for (a, b, r, d), pin in image.info.get("pin_hits", ()):
        if a <= x <= r and b <= y <= d:
            return pin
