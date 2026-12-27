"""Draw a zone map in one line."""
from forever_altstatus.maps.request import ZoneRequest
from forever_app.maps import zoneart


def draw_map(addons, om, map_id, width, *, game_maps=None, **wanted):
    """The picture for a ZoneRequest made from `wanted`."""
    for name in ("layers", "known"):
        if wanted.get(name) is not None:
            wanted[name] = frozenset(wanted[name])
    return zoneart.draw(ZoneRequest(map_id, width, **wanted), zoneart.Sources(addons, om, game_maps))
