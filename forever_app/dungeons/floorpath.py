"""Floor polylines. Work in display pixels after identifying stops on the floor."""
from math import dist

from forever_app.window import theme


def arrivals(stops, bosses):
    """Use the same .045 reach as Strategy. Prefer the closest stop in a cluster."""
    ends = {len(stops) - 1}
    for pin in bosses:
        target = pin["x"], pin["y"]
        distance, i = min((dist(p, target), i) for i, p in enumerate(stops))
        if distance <= .045 and i:
            ends.add(i)
    return ends


def tangent(a, b, c):
    # Limit the handle on unevenly spaced stops so tight turns stay local.
    scale = min(dist(a, b), dist(b, c)) / max(dist(a, c), 1e-9) / 3
    return tuple((z-x)*scale for x, z in zip(a, c))


def spline(points, smooth):
    """Yield (pixel, original stop index or None) including every original knot."""
    yield points[0], 0
    for i, (a, b) in enumerate(zip(points, points[1:]), 1):
        if smooth and len(points) > 2 and dist(a, b) > 1:
            left = tangent(points[max(0, i-2)], a, b)
            right = tangent(a, b, points[min(i+1, len(points)-1)])
            for k in range(1, 8):
                t, u = k/8, 1-k/8
                yield tuple(x*u**3 + 3*u*t*((x+h)*u + (y-j)*t) + y*t**3
                            for x, y, h, j in zip(a, b, left, right)), None
        yield b, i


def decorations(path, ends, scale):
    """Place arrival arrows just before the pins and small chevrons between."""
    since = 0
    for i, ((a, _), (b, index)) in enumerate(zip(path, path[1:])):
        length = dist(a, b)
        since += length
        while length and since >= 125*scale:
            since -= 125*scale
            p = tuple(y - (y-x)*since/length for x, y in zip(a, b))
            yield "direction", p, a if p != a else tuple(2*x-y for x, y in zip(a, b))
        if index in ends:
            since = 0
            # Walk back along the stroke, even if the last segment was tiny.
            anchor = b
            for j in range(i, -1, -1):
                prev, knot = path[j]
                if dist(prev, b) >= 16*scale or knot in ends or not j:
                    anchor = prev
                    break
            d = dist(anchor, b)
            if d:
                yield "arrival", tuple(y - (y-x)*min(.45, 13*scale/d) for x, y in zip(anchor, b)), anchor


def draw(canvas, path, ends, scale):
    canvas.create_line(*(v for point, _ in path for v in point), fill=theme.ROUTE, width=3*scale,
                       joinstyle="round", capstyle="round", tags="floor-path")
    for kind, tip, origin in decorations(path, ends, scale):
        length = dist(tip, origin)
        if not length:
            continue
        size = (6 if kind == "arrival" else 4)*scale
        dx, dy = ((y-x)*size/length for x, y in zip(origin, tip))
        x, y = tip
        canvas.create_polygon(x, y, x-2*dx+dy, y-2*dy-dx, x-dx*1.5, y-dy*1.5,
                              x-2*dx-dy, y-2*dy+dx, fill=theme.ROUTE if kind == "arrival" else "white",
                              outline=theme.ROUTE_INK, tags=kind)
