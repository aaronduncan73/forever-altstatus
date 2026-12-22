"""Zone extents in world yards, including the approach to a destination."""


def view_bounds(native, extra=(), margin=0.12):
    """(continent, south, east, north, west) around a zone, widened by a
    margin and to take in extra world spots on its continent."""
    c, south, east, north, west = native
    for spot in extra:
        if spot and spot[0] == c:
            south, north = min(south, spot[1]), max(north, spot[1])
            east, west = min(east, spot[2]), max(west, spot[2])
    dx, dy = (north - south) * margin, (west - east) * margin
    return c, south - dx, east - dy, north + dx, west + dy


def game_bounds(native, extra, width):
    """Preserve the full native frame for local walks. For a crossing,
    reserve 10% of the final view (at least 24 px) around the walk."""
    spots = [p for p in extra if p and p[0] == native[0]]
    c, south, east, north, west = view_bounds(native, spots, margin=0)
    if (c, south, east, north, west) == tuple(native):
        return native
    # Allow for padding at both ends, including the change of scale as
    # the view grows wider. Labels can sit on either side of their marker.
    fraction = min(0.25, max(0.10, 24 / max(1, width)))
    dx = (west - east) * fraction / (1 - 2 * fraction)
    east = min(east, min(p[2] for p in spots) - dx)
    west = max(west, max(p[2] for p in spots) + dx)
    dy = max((north - south) / 8, 24 * (west - east) / max(1, width))
    south = min(south, min(p[1] for p in spots) - dy)
    north = max(north, max(p[1] for p in spots) + dy)
    return c, south, east, north, west


def focus(bounds, spots, big=7000, span=4500, margin=0.15):
    """A big zone's view narrowed to the spots that matter (the entrance and
    the walk to it), at least span yards across, kept inside bounds."""
    c, south, east, north, west = bounds
    if max(north - south, west - east) <= big:
        return bounds
    spots = [s for s in spots if s and s[0] == c]
    lo_x, hi_x = min(s[1] for s in spots), max(s[1] for s in spots)
    lo_y, hi_y = min(s[2] for s in spots), max(s[2] for s in spots)
    out = []
    for lo, hi, low_edge, high_edge in ((lo_x, hi_x, south, north), (lo_y, hi_y, east, west)):
        size = max(span, (hi - lo) * (1 + 2 * margin))
        mid = (lo + hi) / 2
        a, b = mid - size / 2, mid + size / 2
        if a < low_edge:
            a, b = low_edge, low_edge + size
        if b > high_edge:
            a, b = high_edge - size, high_edge
        out.append((max(a, low_edge), min(b, high_edge)))
    (s2, n2), (e2, w2) = out
    return c, s2, e2, n2, w2


def around(bounds, spots, margin=0.12, least=400):
    """The spots with some room around them, kept inside bounds."""
    c, south, east, north, west = bounds
    spots = [s for s in spots if s and s[0] == c]
    out = []
    for i, low, high in ((1, south, north), (2, east, west)):
        a, b = min(s[i] for s in spots), max(s[i] for s in spots)
        room = max((b - a) * margin, (least - (b - a)) / 2)
        out.append((max(low, a - room), min(high, b + room)))
    (s, n), (e, w) = out
    return c, s, e, n, w


def leg_bounds(bounds, spots):
    """Keep the whole walk with room for pin labels in a wide, small preview."""
    c, south, east, north, west = focus(bounds, spots, big=0, span=920, margin=0.32)
    height = max(north - south, (west - east) / 1.65)
    width = height * 1.65
    x, y = (north + south) / 2, (east + west) / 2
    return c, x - height / 2, y - width / 2, x + height / 2, y + width / 2
