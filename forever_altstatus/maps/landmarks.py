"""Draw one layer at a time, preserving the marker priority of the map."""
from .canvas import MapCanvas
from forever_altstatus.screen import dense


FACTION_COLOUR = {1: "#5aa0ff", 2: "#ff5a4a", 3: "#7ddc6a"}
FACTION_INK = {1: "#1d56b0", 2: "#a8221a", 3: "#2a7a1c"}       # the same on the clean map


class ZoneMap(MapCanvas):
    def __init__(self, image, bounds, style, font, walk, yards):
        super().__init__(image, bounds, style, font)
        self.walk = walk
        self.yards = yards

    def near_origin(self, spot):
        return bool(self.walk) and self.yards(spot, self.walk["start"]) < 80

    def first(self, record):
        return not self.near_origin(record[2])

    def flight_colour(self, faction, side):
        if side in (1, 2) and not faction & side:
            return "#9a9a9a" if self.terrain else "#6f6a60"
        colours = FACTION_COLOUR if self.terrain else FACTION_INK
        return colours.get(faction & 3 or 3, "#ffffff")

    def flights(self, om, side, known):
        for _nid, name, where, f in sorted(om.flight_points(), key=self.first):
            if where[0] != self.continent or not self.inside(*where[1:]):
                continue
            x, y = self.px(*where[1:])
            colour = self.flight_colour(f, side)
            if known is not None and f & side and _nid not in known:
                # Not learned yet: a hollow ring in the faction's colour.
                self.dot(x, y, 5, outline="black", width=dense(4))
                self.dot(x, y, 4, outline=colour, width=dense(2))
                self.image.info["unknown_fp"] = True
            else:
                self.dot(x, y, 4, fill=colour, outline="black", width=1)
            r = dense(4)
            self.taken.append((x - r, y - r, x + r, y + r))
            self.beside(x, y, name, self.small, colour, force=self.near_origin(where))

    def transports(self, om, outdoor, zone_at):
        shown = set()
        for kind, route, here, there in sorted(om.transports, key=self.first):
            if here[0] != self.continent or not self.inside(*here[1:]):
                continue
            key = (round(here[1], -1), round(here[2], -1))
            if key in shown:
                continue
            shown.add(key)
            x, y = self.px(*here[1:])
            r = dense(3)
            self.draw.rectangle((x - r, y - r, x + r, y + r), fill="#e8e8e8", outline="black")
            text = dock_label(om, outdoor, zone_at, kind, route, here, there)
            self.beside(x, y, text, self.small, self.ink["dock"], force=self.near_origin(here))

    def visible_instance(self, where, entrance):
        if where[0] != self.continent or not self.inside(*where[1:]):
            return False
        return not entrance or self.yards(where, entrance) >= 120

    def instances(self, om, enabled, entrance, entrance_name, place_key):
        hits = self.image.info["instances"] = []
        for name, where, raid, _low, _high in om.instances:
            if ("raids" if raid else "dungeons") not in enabled:
                continue
            if self.game and entrance and place_key(name) == place_key(entrance_name):
                continue
            if not self.visible_instance(where, entrance):
                continue
            x, y = self.px(*where[1:])
            r = dense(5)
            self.draw.polygon([(x, y - r), (x + r, y), (x, y + r), (x - r, y)], fill="#c58cff", outline="black")
            self.beside(x, y, name, self.small, self.ink["instance"])
            hits.append((x, y, name, raid))

    def zone_labels(self, om, map_id, enabled, zones, atlas):
        if self.game:
            return
        for zid in sorted(zones, key=lambda z: z != map_id):
            name, bounds = zones[zid]
            if bounds[0] != self.continent:
                continue
            caption = zone_title(name, zid, enabled, atlas)
            if not caption:
                continue
            position = self.zone_centre(om, zid, map_id, bounds, atlas.CITIES)
            if position and self.inside(*position):
                x, y = self.px(*position)
                if zid == map_id:
                    self.label(x, y, caption.upper(), self.big, self.ink["zone"], anchor="ms", force=True)
                else:
                    self.label(x, y, caption, self.normal, self.ink["near"], anchor="ms")
        if "zones" in enabled:
            self.subzones(om)

    def zone_centre(self, om, zid, map_id, bounds, cities):
        # Zone rectangles overlap. Prefer the centre of visible named places.
        spots = [where for _n, sub_map, where in om.subzones
                 if sub_map == zid and (zid == map_id or self.inside(*where[1:], -20))]
        if spots:
            return sum(w[1] for w in spots) / len(spots), sum(w[2] for w in spots) / len(spots)
        if zid == map_id or zid in cities:
            _, south, east, north, west = bounds
            return (south + north) / 2, (east + west) / 2
        return None

    def subzones(self, om):
        for name, _zid, where in om.subzones:
            if where[0] == self.continent and self.inside(*where[1:], -10):
                x, y = self.px(*where[1:])
                self.label(x, y, name, self.small, self.ink["place"], anchor="ms")


def zone_title(name, zid, enabled, atlas):
    if zid in atlas.CITIES:
        return name if "cities" in enabled else ""
    levels = atlas.OFFLINE.get(zid, (None, None))[1]
    span = atlas.span(levels) if levels and "levels" in enabled else ""
    return "  ".join(filter(None, (name if "zones" in enabled else "", span)))


def dock_label(om, outdoor, zone_at, kind, route, here, there):
    where = om.place_name(there, 600) or outdoor.ZONES.get(zone_at(*there), ("",))[0]
    if kind == "airship" and " - " in route:
        # The nearby flight master can be in an adjacent zone.
        ends = route.split(" - ", 1)
        for index, end in enumerate(ends):
            if outdoor.zone_id(end) == zone_at(*here):
                where = ends[1-index]
                break
    return "%s to %s" % (kind.capitalize(), where) if where else kind.capitalize()
