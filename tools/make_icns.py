"""Draw the crest as a Mac icon: python tools/make_icns.py ForeverAltStatus.icns"""
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forever_app.window import theme  # noqa: E402


def crest(size=1024, edge=100):
    """The crest with the clear edge Mac icons have."""
    rows = theme.icon_rgba(size - 2 * edge, 2)
    drawn = Image.new("RGBA", (size - 2 * edge,) * 2)
    drawn.putdata([pixel for row in rows for pixel in row])
    icon = Image.new("RGBA", (size, size))
    icon.paste(drawn, (edge, edge))
    return icon


if __name__ == "__main__":
    crest().save(sys.argv[1])
