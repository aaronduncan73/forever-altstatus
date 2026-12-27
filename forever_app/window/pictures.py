"""Pillow, if it is installed, and item icons as pictures the window can show."""
from forever_app.online import wowhead
from forever_app.program import errlog

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


def item_icon(item_id, cache, side):
    """The saved icon of an item, `side` pixels square. None until it has been downloaded."""
    path = wowhead.icon_file(item_id, cache)
    if not path or not Image or not ImageTk:
        return None
    try:
        with Image.open(path) as icon:
            return ImageTk.PhotoImage(icon.resize((side, side), Image.Resampling.LANCZOS))
    except (OSError, ValueError, SyntaxError):          # not a picture, or only part of one
        errlog.note()
        return None
