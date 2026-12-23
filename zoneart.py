"""Outdoor map artwork and the painter that draws on it.

`PROVIDERS` maps a style to where its picture comes from. A provider says which
yards the picture covers, names the revision of its files and loads it. It knows
nothing about characters, layers or journeys. To add a style, add a provider here
and its label in outdoorview. `draw` falls back to Clean when a provider has no
picture, then paints the request's layers on a copy.
"""
from dataclasses import replace
from pathlib import Path
import sys
from typing import Callable, NamedTuple

import errlog
import exploration
import addonsource
import maplayers
import outdoor
import travel
import worldmap
import zoneborders
from forever_altstatus.maps import geometry, landmarks
from forever_altstatus.maps.request import Artwork, ArtworkCache

KEEP = 6                # recent backgrounds a window holds
KEEP_WIDTH = 1200       # Large map pictures are rebuilt, not held


class Sources(NamedTuple):
    """Where this window reads artwork. Game files stay optional."""
    addons: object
    om: object
    game: object = None
    cache: ArtworkCache | None = None


class View(NamedTuple):
    """The yards a request needs: the final walk, the spots to include and the bounds."""
    walk: dict | None
    spots: list
    bounds: tuple
    preview: bool


class Provider(NamedTuple):
    bounds: Callable        # (request, view) -> world bounds
    revision: Callable      # (sources) -> what changes when the files do
    load: Callable          # (sources, request, bounds) -> picture or None


def view(request):
    spots, walk = [], None
    legs = (request.journey or {}).get("legs")
    if legs:
        last = legs[-1]
        if last["kind"] == "walk" and last["end"][0] == outdoor.ZONES[request.map_id][1][0]:
            walk = last
            spots.extend((last["start"], last["end"]))
            spots += [(last["end"][0], x, y) for x, y in last.get("path", [])]
    goal = request.goal
    if goal:
        spots.append(goal)
    bounds = travel.view_bounds(request.map_id, spots)
    if goal and goal[0] == bounds[0]:
        bounds = geometry.focus(bounds, [goal] + spots)
    preview = bool(goal and request.journey and request.journey.get("preview"))
    if preview:
        bounds = geometry.leg_bounds(bounds, spots)
    return View(walk, spots, bounds, preview)


def _stamp(path):
    try:
        info = Path(path).stat()
    except OSError:
        return None
    return str(path), info.st_mtime_ns, info.st_size


def _framed(_request, seen):
    return seen.bounds


def _clean_revision(sources):
    walks = Path(sources.addons) / "ForeverDungeonJournal/Data/WalkNet.lua" if sources.addons else None
    return _stamp(sources.om.source / "Explore.lua"), walks and _stamp(walks)


def _base(sources, request, bounds):
    return travel.clean_base(sources.om, bounds, request.width, request.map_id,
                             travel.walknets(sources.addons))


def _clean(sources, request, bounds):
    return _base(sources, request, bounds) if sources.om.subzones else None


def _terrain_revision(sources):
    installed = (_stamp(Path(sources.addons) / "OpenMap/Media/Textures/Forever/MapMiniLOD")
                 if sources.addons else None)
    return installed or _stamp(outdoor.TERRAIN)


def _terrain(sources, request, bounds):
    return outdoor.render_bounds(sources.addons, bounds, request.width)


def cities(request):
    """The capitals this journey starts or ends in. A capital's own map covers the
    countryside around it, so it is only drawn when it is wanted."""
    goal = request.goal
    spots = [goal] if goal else []
    legs = (request.journey or {}).get("legs")
    if legs and legs[-1]["kind"] == "walk":
        spots += [legs[-1]["start"], legs[-1]["end"]]
    found = {request.map_id} & set(worldmap.CITIES)
    for city in worldmap.CITIES:
        c, south, east, north, west = outdoor.ZONES[city][1]
        def inside(p):
            return p[0] == c and south <= p[1] <= north and east <= p[2] <= west
        # A stop outside the walls can still be under the city's map, such as the zeppelins.
        if any(map(inside, spots)) and not (goal and inside(goal) and city != request.map_id):
            found.add(city)
    return tuple(sorted(found))


def _game_bounds(request, seen):
    if seen.preview:
        return seen.bounds
    return travel.game_bounds(request.map_id, seen.spots, request.width)


def _game_revision(sources):
    return str(getattr(sources.game, "cache", "")), _clean_revision(sources)


def _game(sources, request, bounds):
    maps = sources.game
    if maps is None:
        import gamemaps
        home = Path(sys.executable if getattr(sys, "frozen", False) else __file__).parent
        maps = gamemaps.local(sources.addons, home)
    art = maps.render_bounds(request.map_id, bounds, request.width, cities(request))
    if art.getextrema()[3][0] < 255:
        from PIL import Image
        art = Image.alpha_composite(_base(sources, request, bounds).convert("RGBA"), art)
    return art


PROVIDERS = {
    "clean": Provider(_framed, _clean_revision, _clean),
    "terrain": Provider(_framed, _terrain_revision, _terrain),
    "game": Provider(_game_bounds, _game_revision, _game),
}


def supplied(sources, request, seen, style):
    """One provider's artwork, from the window's recent pictures when nothing changed."""
    provider = PROVIDERS[style]
    bounds = provider.bounds(request, seen)
    cache = sources.cache if request.width <= KEEP_WIDTH else None
    key = cache is not None and (
        style, provider.revision(sources), request.map_id, bounds, request.width,
        cities(request) if style == "game" else ())
    image = cache.get(key) if cache is not None else None
    if image is None:
        image = provider.load(sources, request, bounds)
        if image is not None and cache is not None:
            cache.put(key, image)
    return Artwork(image, bounds, style)


def artwork(sources, request, seen):
    """The chosen style, else Clean. The result names the style actually shown."""
    if request.style in PROVIDERS and request.style != "clean":
        try:
            art = supplied(sources, request, seen, request.style)
            if art.image is not None:
                return art
        except Exception:
            errlog.note()
    return supplied(sources, request, seen, "clean")


def draw(request, sources):
    """The finished picture, or None when there is nothing to draw it from."""
    seen = view(request)
    art = artwork(sources, request, seen)
    if art.image is None:
        return None
    if request.layers is None:
        request = replace(request, layers=maplayers.layers({}, "outdoor"))
    return paint(request, sources.om, art._replace(image=art.image.copy()), seen.walk)


def paint(request, om, art, walk):
    """Draw every overlay in the artwork's own frame. Never loads a picture."""
    goal = None if request.goal_layer and not request.shows(request.goal_layer) else request.goal
    canvas = landmarks.ZoneMap(art.image, art.bounds, art.style, travel._font,
                               walk if request.shows("route") else None, travel.yards)
    if request.unexplored and request.shows("unexplored"):
        exploration.shade(canvas.image, art.bounds, om, request.unexplored)
    if request.shows("borders"):
        zoneborders.draw(canvas.image, art.bounds)
    if request.trace:
        canvas.walk_path(canvas.walk)
    canvas.entrance_star(goal, request.goal_name)
    if request.shows("flights"):
        canvas.flights(om, request.side, request.known)
    if request.shows("boats"):
        canvas.transports(om, outdoor, travel.zone_at)
    canvas.instances(om, request.layers, goal, request.goal_name, addonsource.place_key)
    canvas.zone_labels(om, request.map_id, request.layers, outdoor.ZONES, worldmap)
    canvas.north_arrow()
    image = canvas.image
    maplayers.features(image, art.bounds, request.features, request.layers)
    maplayers.draw(image, art.bounds, request.pins, request.layers, canvas.taken)
    image.info.update(bounds=art.bounds, map_style=art.style)
    if canvas.walk:
        image.info["route"] = geometry.around(art.bounds, view(request).spots)
    return image
