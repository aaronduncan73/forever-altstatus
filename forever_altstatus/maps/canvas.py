"""Coordinate projection, marker placement and label collision handling."""
import math

from forever_altstatus import screen
from forever_altstatus.screen import dense


def font(size, bold=False):
    from PIL import ImageFont
    names = (("segoeuib.ttf", "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf") if bold
             else ("segoeui.ttf", "arial.ttf", "Arial.ttf", "DejaVuSans.ttf"))
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def label_scale(width):
    """How much larger names are drawn: for a screen that shows everything larger, or in the wide picture of a Large map,
    which is made smaller to fit its window."""
    return max(screen.DENSITY, min(2, width / 950))


class MapCanvas:
    def __init__(self, image, bounds, style, font):
        from PIL import Image, ImageDraw
        self.bounds = bounds
        self.continent = bounds[0]
        self.width, self.height = image.size
        self.terrain = style == "terrain"
        self.game = style == "game"
        if self.terrain:
            sea = Image.new("RGBA", image.size, (8, 14, 11, 255))
            image = Image.alpha_composite(sea, image.convert("RGBA"))
            image = Image.alpha_composite(image, Image.new("RGBA", image.size, (0, 0, 0, 50)))
        self.image = image
        self.draw = ImageDraw.Draw(self.image)
        larger = label_scale(self.width)
        self.small, self.normal, self.big = (font(round(n * larger), n > 11) for n in (11, 12, 15))
        self.taken = [(self.width - dense(30), 0, self.width, dense(44))]      # the north arrow
        # Terrain: light text with a dark halo. Clean: dark ink on a light halo, as on the game's maps.
        self.halo = "#000000" if self.terrain else "#f4ecd6"
        self.ink = {"zone": "#ffe7a0", "near": "#f3c860", "place": "#ffffff", "dock": "#e8e8e8",
               "instance": "#d9b8ff", "entrance": "#ffdc52"} if self.terrain else \
              {"zone": "#3b2408", "near": "#6b4512", "place": "#2c2414", "dock": "#1d3c52",
               "instance": "#5b2a86", "entrance": "#8a5a00"}

    def px(self, X, Y):
        _, south, east, north, west = self.bounds
        return (west - Y) / (west - east) * self.width, (north - X) / (north - south) * self.height

    def inside(self, X, Y, pad=0):
        x, y = self.px(X, Y)
        return -pad <= x <= self.width + pad and -pad <= y <= self.height + pad

    def free(self, box):
        return all(box[2] < t[0] or box[0] > t[2] or box[3] < t[1] or box[1] > t[3] for t in self.taken)

    def label(self, x, y, text, font, fill, anchor="ls", force=False):
        stroke = dense(2)
        box = self.draw.textbbox((x, y), text, font=font, anchor=anchor, stroke_width=stroke)
        if box[0] < 1:
            x += 1 - box[0]
        if box[2] > self.width - 1:
            x -= box[2] - (self.width - 1)
        if box[1] < 1:
            y += 1 - box[1]
        if box[3] > self.height - 1:
            y -= box[3] - (self.height - 1)
        box = self.draw.textbbox((x, y), text, font=font, anchor=anchor, stroke_width=stroke)
        if not force and not self.free(box):
            return False
        self.taken.append(box)
        self.draw.text((x, y), text, font=font, fill=fill, anchor=anchor,
                  stroke_width=stroke, stroke_fill=self.halo)
        return True

    def beside(self, x, y, text, font, fill, gap=8, force=False):
        """A label to the right of a marker, else left, below or above."""
        for dx, dy, anchor in ((gap, 4, "ls"), (-gap, 4, "rs"), (0, gap + 10, "ms"), (0, -gap, "ms")):
            if self.label(x + dense(dx), y + dense(dy), text, font, fill, anchor):
                return True
        return force and self.label(x + dense(gap), y + dense(4), text, font, fill, force=True)

    def dot(self, x, y, r, **style):
        """A round mark of `r` ordinary pixels."""
        r = dense(r)
        self.draw.ellipse((x - r, y - r, x + r, y + r), **style)

    def walk_path(self, walk):
        if walk:
            line = walk.get("path") or [walk["start"][1:], walk["end"][1:]]
            pts = [self.px(X, Y) for X, Y in line]
            self.draw.line(pts, fill="#000000", width=dense(6), joint="curve")
            self.draw.line(pts, fill="#38e8ff", width=dense(3), joint="curve")
            self.dot(*self.px(*walk["start"][1:]), 5, fill="#38e8ff", outline="black", width=dense(2))

    def entrance_star(self, entrance, entrance_name):
        if entrance and self.inside(*entrance[1:]):
            x, y = self.px(*entrance[1:])
            star = []
            for i in range(10):
                r = dense(9 if i % 2 == 0 else 4)
                a = math.radians(i * 36)
                star.append((x + r * math.sin(a), y - r * math.cos(a)))
            self.draw.polygon(star, fill="#ffdc52", outline="#000000")
            r, beside, down = dense(9), dense(12), dense(4)
            self.taken.append((x - r, y - r, x + r, y + r))
            title = entrance_name or "Entrance"
            # Keep the title off the star when it would be clamped at the right edge.
            if self.game and x + dense(15) + self.draw.textlength(title, font=self.normal) > self.width:
                self.label(x - beside, y + down, title, self.normal, self.ink["entrance"], anchor="rs", force=True)
            else:
                self.label(x + beside, y + down, title, self.normal, self.ink["entrance"], force=True)

    def north_arrow(self):
        tips = ((18, 8), (24, 24), (18, 20), (12, 24))
        self.draw.polygon([(self.width - dense(x), dense(y)) for x, y in tips], fill="#ffffff", outline="black")
        self.draw.text((self.width - dense(18), dense(38)), "N", font=self.normal, fill="#ffffff", anchor="ms",
                       stroke_width=dense(2), stroke_fill="black")
