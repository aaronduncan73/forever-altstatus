"""Pillow, if it is installed, and item icons as pictures the window can show."""
import errlog
import wowhead

try:
    from PIL import Image, ImageTk
except ImportError:
    Image = ImageTk = None


def item_icon(item_id, cache, side):
    """The saved icon of an item, `side` pixels square. None until it has been downloaded."""
    path = wowhead.icon_file(item_id, cache) if ImageTk else None
    if not path:
        return None
    try:
        with Image.open(path) as icon:
            return ImageTk.PhotoImage(icon.resize((side, side), Image.LANCZOS))
    except Exception:
        errlog.note()
        return None
