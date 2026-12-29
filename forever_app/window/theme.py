"""The look of the Forever Alt Status window: one dark, WoW-style palette,
the fonts, and the ttk styles that put them on every widget.

Everything visual comes from here, so restyling the app means changing
this file, not hunting colours through the window's files.
"""
from forever_app.program.about import APP_NAME as APP_NAME, REPO as REPO, VERSION as VERSION
from forever_app.program import errlog
from forever_altstatus.wording import money as money
from forever_app.program import macos
from forever_app.window import density
from forever_altstatus import screen
from forever_altstatus.screen import dense as dense, ordinary as ordinary

APP_USER_MODEL_ID = "ForeverAltStatus.Window"  # also passed to Inno Setup at build time
SOURCE_APP_USER_MODEL_ID = APP_USER_MODEL_ID + ".Source"

# ---- palette ---------------------------------------------------------------
# Warm near-blacks like the game's own frames, with the game's gold for
# headings and accents. WoW's quality and class colours are chosen for a
# dark background, so they read well on all of these.
BG = "#15130f"            # window background
PANEL = "#1c1915"         # panels, tables, text areas
STRIPE = "#221f1a"        # every other table row
HOVER = "#2e2922"         # row under the mouse
SELECT = "#4d3c18"        # selected row
HEAD = "#26221c"          # table headings, tabs
HEAD_ACTIVE = "#332d24"
BORDER = "#3a342c"
TEXT = "#ece6d8"
DIM = "#9d958a"
FAINT = "#8f877b"          # hints: still 4.5 to 1 on every plain background
CHART_BAR = "#5e584f"     # drawn shapes behind a line, never text
GOLD = "#ffd100"          # headings, the selected tab, accents
LINK = "#6fb6ff"
GOOD = "#3fd04a"
BAD = "#ff5c5c"
CHEAP_BG = "#1f3a1f"          # a row worth buying: below what a vendor pays
WARN = "#ffb02e"
TIP_BG = "#0b0a08"        # tooltips, like the game's
ICON_BG = "#0d0c0a"       # behind item icons

# Buttons, as (background, border, text, background under the mouse). They are
# lighter than anything around them, so they stand out from the window.
BUTTON = ("#453b2b", "#a08a5c", "#fff6e0", "#5c4f39")
MAIN_BUTTON = ("#5f4808", GOLD, "#fff1b0", "#7d600e")       # the page's main action
MAP_BUTTON = ("#22405a", "#6fabd8", "#e6f3ff", "#2f5678")   # opens or enlarges a map
BUTTON_OFF = "#8a8276"    # text of a button that can't be used now
MAP_PICTURE = "altstatus-map"

# Item quality (poor .. heirloom), as the game draws item names.
QUALITY = {0: "#9d9d9d", 1: "#ffffff", 2: "#1eff00", 3: "#0070dd", 4: "#a335ee",
           5: "#ff8000", 6: "#e6cc80", 7: "#00ccff"}
# Rare blue is hard to read on near-black; the tooltip shade is used instead.
QUALITY[3] = "#3b9dff"
QUALITY[4] = "#b566f2"    # and so is epic purple

# Class colours, as in the game's raid frames and chat.
CLASS = {"Warrior": "#c69b6d", "Paladin": "#f48cba", "Hunter": "#aad372",
         "Rogue": "#fff468", "Priest": "#ffffff", "Shaman": "#0070dd",
         "Mage": "#3fc7eb", "Warlock": "#8788ee", "Druid": "#ff7c0a",
         "Death Knight": "#c41e3a", "Monk": "#00ff98", "Demon Hunter": "#a330c9",
         "Evoker": "#33937f"}
CLASS["Shaman"] = "#2f8fff"     # the game's shaman blue is too dark here

# Trade skill difficulty: orange, yellow, green, grey, as the game shows it.
DOLL_BG = PANEL            # behind the paper doll: quality colours are chosen for a dark background
DOLL_DIM = DIM
DIFFICULTY = {0: "#ff8040", 1: "#ffff00", 2: "#40bf40", 3: "#8a8a8a"}

# Coin colours for money.
# ---- pictures drawn by the window ---------------------------------------------
WHITE = "#ffffff"
BLACK = "#000000"
ROUTE = "#38e1ff"         # the walk on a dungeon floor
ROUTE_INK = "#102427"
STAIRS = "#e0b000"        # the way to another floor
ENTRANCE = "#2fbf3a"
BOSS, BOSS_RARE, BOSS_OTHER = "#c4271f", "#7a7a7a", "#5a3a30"
CAN_ENTER = "#6a5a24"     # the band from the entry level up to the recommended
DOOR_PICKED = "#4e4031"
EMPTY_SLOT, EMPTY_TEXT = "#4a4a4a", "#555555"
ENCHANTED = "#4ad24a"
# Bags: darker for small ones, brighter for big ones.
BAG_SIZES = ((4, "#4a2c2c"), (6, "#5a4523"), (8, "#3f5a23"), (10, "#235a3c"), (12, "#23505a"), (16, "#2c3a6b"))
BAG_BIGGEST = "#4b2c6b"
BAG_NONE, BAG_OTHER, BAG_PLAIN, BAG_DASH = "#1c1c1c", "#777777", "#888888", "#666666"
SLOT_BG = "#0d0d0d"
SLOT_EMPTY, SLOT_EDGE = "#1f1b18", "#2c2723"
QUEST_MARK, QUEST_RING = "#e5a71b", "#92630a"
SAFE_BG, SAFE_TEXT = "#153c28", "#bcffce"

# ---- fonts -----------------------------------------------------------------
FAMILY = "Segoe UI"       # replaced at start-up if this machine lacks it
SIZE = 9


SIZES = (8, 9, 10, 11, 12, 14)   # the text sizes View > Text size steps through
_FONTS = {}               # (size, bold, italic) -> tkinter.font.Font
_ROOT = []
_KEPT = []                # each window's Tcl. It stays to the end: a worker can be the last to let go of a closed
                          # window, and Tcl ends the whole program when another thread clears it away


def font(size=0, bold=False, italic=False):
    """A font at the app's family, size relative to the base. Once apply()
    has run this is a named Tk font, so set_size() resizes every widget and
    canvas item that uses it without redrawing anything."""
    if not _ROOT:
        return (FAMILY, SIZE + size, "bold" if bold else "normal")
    key = (size, bool(bold), bool(italic))
    if key not in _FONTS:
        import tkinter.font as tkfont
        _FONTS[key] = tkfont.Font(root=_ROOT[0], family=FAMILY, size=macos.points(max(6, SIZE + size)),
                                  weight="bold" if bold else "normal",
                                  slant="italic" if italic else "roman")
    return _FONTS[key].name


def scale():
    """How much larger a distance that goes with the text has to be than at text size 9 on an ordinary screen."""
    return SIZE / 9 * screen.DENSITY


def row_height():
    """Table row height for the current text size (24 at the default 9)."""
    return dense(SIZE * 2 + 6)


def set_size(root, size):
    """Change the base text size everywhere, at once."""
    global SIZE
    from tkinter import ttk
    SIZE = int(size)
    for (relative, _bold, _italic), f in _FONTS.items():
        f.configure(size=macos.points(max(6, SIZE + relative)))
    _name_fonts(size=macos.points(SIZE))
    ttk.Style(root).configure("Treeview", rowheight=row_height())
    find_room(ttk.Style(root))
    draw_map_picture(root)
    draw_ticks(root)


def draw_map_picture(root):
    """Draw the small folded map at the current text size. It keeps one name,
    so every button and link that shows it follows the text size."""
    import base64
    import io
    from PIL import Image, ImageDraw
    import tkinter.font as tkfont
    height = max(10, round(tkfont.nametofont("TkDefaultFont", root).metrics("ascent") * 0.95))
    picture = Image.new("RGBA", (56, 48))
    draw = ImageDraw.Draw(picture)
    colour = "#a9d8fa"
    draw.polygon([(3, 10), (20, 3), (36, 10), (53, 3), (53, 38), (36, 45), (20, 38), (3, 45)],
                 fill="#35658a", outline=colour, width=5)
    for x, top in ((20, 3), (36, 10)):
        draw.line([(x, top), (x, top + 35)], fill=colour, width=4)
    data = io.BytesIO()
    picture.resize((round(height * 7 / 6), height), Image.LANCZOS).save(data, "PNG")
    root.tk.call("image", "create", "photo", MAP_PICTURE, "-data", base64.b64encode(data.getvalue()))


TICKS = {   # picture: (border, box, tick or None)
    "box": ("#a08a5c", PANEL, None),
    "box-over": (GOLD, HEAD_ACTIVE, None),
    "box-off": (BORDER, BG, None),
    "tick": ("#a08a5c", PANEL, GOLD),
    "tick-over": (GOLD, HEAD_ACTIVE, GOLD),
    "tick-off": (BORDER, BG, BUTTON_OFF),
}
SQUARE, ROUND = "altstatus-", "altstatus-round-"      # tick boxes, and the choice of one of several


def draw_ticks(root):
    """Draw the boxes and circles at the current text size, keeping their names. The built-in ones
    show a cross or a white disc, which read as the wrong way round."""
    import base64
    import io
    from itertools import product
    from PIL import Image, ImageDraw
    import tkinter.font as tkfont
    side = max(11, round(tkfont.nametofont("TkDefaultFont", root).metrics("ascent") * 1.05))
    for shape, (name, (edge, back, tick)) in product((SQUARE, ROUND), TICKS.items()):
        picture = Image.new("RGBA", (60, 48))       # the spare width is the gap before the label
        draw = ImageDraw.Draw(picture)
        (draw.rectangle if shape == SQUARE else draw.ellipse)((1, 1, 46, 46), fill=back, outline=edge, width=4)
        if tick and shape == SQUARE:
            draw.line([(11, 25), (20, 34), (37, 13)], fill=tick, width=7, joint="curve")
        elif tick:
            draw.ellipse((13, 13, 34, 34), fill=tick)
        data = io.BytesIO()
        picture.resize((round(side * 60 / 48), side), Image.LANCZOS).save(data, "PNG")
        root.tk.call("image", "create", "photo", shape + name, "-data", base64.b64encode(data.getvalue()))


def style_ticks(root, style):
    draw_ticks(root)
    for indicator, shape, kind in (("Tick.indicator", SQUARE, "Checkbutton"), ("Round.indicator", ROUND, "Radiobutton")):
        if indicator not in style.element_names():
            style.element_create(indicator, "image", shape + "box",
                                 ("disabled", "selected", "!alternate", shape + "tick-off"),
                                 ("disabled", shape + "box-off"),
                                 ("selected", "!alternate", "active", shape + "tick-over"),
                                 ("selected", "!alternate", "focus", shape + "tick-over"),
                                 ("selected", "!alternate", shape + "tick"),
                                 ("active", shape + "box-over"), ("focus", shape + "box-over"))
        style.layout("T" + kind, [(kind + ".padding", {"sticky": "nswe", "children": [
            (indicator, {"side": "left", "sticky": ""}),
            (kind + ".focus", {"side": "left", "sticky": "w", "children": [
                (kind + ".label", {"sticky": "nswe"})]})]})])
        style.configure("T" + kind, background=BG, foreground=TEXT, padding=2)
        style.map("T" + kind, background=[("active", BG)], foreground=[("disabled", BUTTON_OFF)])


def map_picture(widget):
    """The name of the map picture, drawn first if this window has none yet."""
    if MAP_PICTURE not in widget.image_names():
        draw_map_picture(widget.nametowidget("."))
    return MAP_PICTURE


def style_buttons(style):
    """Plain, main (gold) and map (blue) buttons. All go flat and grey when off."""
    for name, (back, edge, text, hover) in (
            ("TButton", BUTTON), ("TMenubutton", BUTTON), ("Accent.TButton", MAIN_BUTTON), ("Map.TButton", MAP_BUTTON)):
        style.configure(name, background=back, foreground=text, bordercolor=edge,
                        lightcolor=back, darkcolor=back, padding=(10, 3), relief="solid", borderwidth=1)
        style.map(name,
                  background=[("disabled", BG), ("pressed", SELECT), ("active", hover)],
                  lightcolor=[("disabled", BG), ("pressed", SELECT), ("active", hover)],
                  darkcolor=[("disabled", BG), ("pressed", SELECT), ("active", hover)],
                  foreground=[("disabled", BUTTON_OFF)],
                  bordercolor=[("disabled", BORDER), ("active", GOLD), ("focus", "#ffffff")])
    style.configure("TMenubutton", arrowcolor=GOLD, arrowsize=dense(5), arrowpadding=dense(3))
    # The character picker at the top. Its words take the class colour, so its background stays plain.
    style.configure("Who.TMenubutton", background=PANEL, bordercolor=BUTTON[1], lightcolor=PANEL, darkcolor=PANEL,
                    arrowcolor=GOLD, padding=(10, 3), relief="solid", borderwidth=1, font=font(1, True))
    style.map("Who.TMenubutton", background=[("disabled", BG), ("active", HOVER)],
              bordercolor=[("disabled", BORDER), ("active", GOLD), ("focus", WHITE)])


def class_colour(cls):
    return CLASS.get(cls, TEXT)


def _start(root):
    """Fonts belong to one window. The window opened next, for another account say, makes its own."""
    if _ROOT != [root]:
        _FONTS.clear()
        _ROOT[:] = [root]


NAMED_FONTS = ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
               "TkCaptionFont", "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont")


def _name_fonts(**options):
    """Give Tk's own named fonts these options."""
    import tkinter.font as tkfont
    from tkinter import TclError
    for named in NAMED_FONTS:
        try:
            tkfont.nametofont(named).configure(**options)
        except TclError:
            pass                              # this system has no such font


def apply(root, size=None):
    """Put the theme on the whole application. Call once, right after Tk()."""
    global FAMILY, SIZE
    import tkinter.font as tkfont
    from tkinter import ttk
    if size in SIZES:
        SIZE = size
    screen.DENSITY = density.of(root)
    if screen.DENSITY != 1:
        density.grow_gaps(root, screen.DENSITY)
    families = set(tkfont.families(root))
    FAMILY = next((name for name in ("Segoe UI", "Helvetica Neue", "Liberation Sans", "Noto Sans", "DejaVu Sans",
                                     "Helvetica") if name in families), FAMILY)
    _name_fonts(family=FAMILY, size=macos.points(SIZE))
    _start(root)
    style_plain_widgets(root)
    style = ttk.Style(root)
    style.theme_use("clam")          # the only built-in theme that takes colours
    style_base(style)
    style_buttons(style)
    draw_map_picture(root)
    style_fields(style)
    style_ticks(root, style)
    style_tabs(style)
    style_tables(style)
    style_bars(style)
    return style


def style_plain_widgets(root):
    """Plain Tk widgets: lists, text areas, menus, canvases, windows."""
    root.configure(bg=BG)
    root.bind_class("Text", "<Tab>", lambda _event: None)       # on to the next box, instead of a tab in the note
    for pattern, value in (
            ("*Background", BG), ("*Foreground", TEXT),
            ("*Listbox.background", PANEL), ("*Listbox.foreground", TEXT),
            ("*Listbox.selectBackground", SELECT), ("*Listbox.selectForeground", "#ffffff"),
            ("*Listbox.highlightThickness", 0), ("*Listbox.borderWidth", 0),
            ("*Listbox.activeStyle", "none"), ("*Listbox.font", font(1)),
            ("*Text.background", PANEL), ("*Text.foreground", TEXT),
            ("*Text.insertBackground", TEXT), ("*Text.highlightThickness", 0),
            ("*Text.borderWidth", 0), ("*Text.selectBackground", SELECT),
            ("*Canvas.background", BG), ("*Canvas.highlightThickness", 0),
            ("*Menu.background", PANEL), ("*Menu.foreground", TEXT),
            ("*Menu.activeBackground", SELECT), ("*Menu.activeForeground", "#ffffff"),
            ("*Menu.selectColor", GOLD), ("*Menu.borderWidth", 0),
            ("*Entry.background", PANEL), ("*Entry.foreground", TEXT),
            ("*Entry.insertBackground", TEXT),
            ("*Toplevel.background", BG),
            # The drop-down list of a combobox.
            ("*TCombobox*Listbox.background", PANEL), ("*TCombobox*Listbox.foreground", TEXT),
            ("*TCombobox*Listbox.selectBackground", SELECT),
            ("*TCombobox*Listbox.selectForeground", "#ffffff")):
        root.option_add(pattern, value)


def style_base(style):
    """What every ttk widget starts from, and the labels."""
    style.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL,
                    bordercolor=BORDER, darkcolor=BG, lightcolor=BG, troughcolor=BG,
                    selectbackground=SELECT, selectforeground="#ffffff",
                    insertcolor=TEXT, focuscolor=BG, font=font())
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Dim.TLabel", foreground=DIM)
    style.configure("Small.TLabel", foreground=DIM, font=font(-1))
    style.configure("Aged.TLabel", foreground=WARN, font=font(-1))
    style.configure("Title.TLabel", foreground=GOLD, font=font(4, True))
    style.configure("Panel.TLabel", background=PANEL)


def style_fields(style):
    """Boxes to type in or pick from."""
    for widget, arrow in (("TCombobox", 14), ("TSpinbox", 10), ("TEntry", 0)):
        style.configure(widget, fieldbackground=PANEL, background=HEAD, foreground=TEXT,
                        arrowcolor=GOLD, bordercolor=BORDER, lightcolor=PANEL,
                        darkcolor=PANEL, padding=(6, 3), insertcolor=TEXT, arrowsize=dense(arrow))
        style.map(widget, fieldbackground=[("readonly", PANEL), ("disabled", BG)],
                  foreground=[("disabled", FAINT)],
                  selectbackground=[("readonly", PANEL)],
                  selectforeground=[("readonly", TEXT)],
                  bordercolor=[("focus", GOLD), ("hover", HEAD_ACTIVE)],
                  background=[("active", HEAD_ACTIVE)])
    style_find(style)


def find_room(style):
    """Keep the end of a Find box free for how much is left and the cross, so what is typed never runs under them."""
    import tkinter.font as tkfont
    count, cross = (tkfont.Font(root=style.master, font=f).measure(words) for f, words in ((font(-1), "8888 of 8888"), (font(4), "×")))
    style.configure("Find.TEntry", padding=(6, 3, float(count + cross + dense(14)), 3))


def style_find(style):
    """What is inside a Find box."""
    find_room(style)
    style.configure("Find.TLabel", background=PANEL, foreground=DIM, font=font(-1))
    style.layout("Find.TButton", [("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]})])
    style.configure("Find.TButton", background=PANEL, foreground=DIM, padding=(4, 0), font=font(4), anchor="center")
    style.map("Find.TButton", background=[("active", PANEL), ("pressed", PANEL)], foreground=[("active", GOLD)])


def style_tabs(style):
    """The tabs of a notebook."""
    style.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(8, 6, 8, 0))
    style.configure("TNotebook.Tab", background=HEAD, foreground=DIM, padding=(16, 6),
                    bordercolor=BORDER, lightcolor=HEAD, darkcolor=HEAD, focuscolor=LINK, font=font(0, True))
    style.map("TNotebook.Tab",
              background=[("selected", PANEL), ("active", HEAD_ACTIVE)],
              foreground=[("selected", GOLD), ("active", TEXT)],
              lightcolor=[("selected", GOLD)],
              padding=[],                         # the theme's own makes the chosen one smaller, and moves those after it
              expand=[("selected", (0, dense(2), 0, 0))])


def style_tables(style):
    """Tables and their headings."""
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                    rowheight=row_height(), borderwidth=0, relief="flat", font=font(), indent=dense(20))
    style.configure("Treeview.Item", indicatorsize=dense(12))
    style.map("Treeview", background=[("selected", SELECT)],
              foreground=[("selected", "#ffffff")])
    style.configure("Treeview.Heading", background=HEAD, foreground=GOLD, relief="flat",
                    bordercolor=BORDER, lightcolor=HEAD, darkcolor=HEAD,
                    padding=(6, 5), font=font(0, True))
    style.map("Treeview.Heading", background=[("active", HEAD_ACTIVE)],
              foreground=[("active", GOLD)])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])   # no border


def style_bars(style):
    """Scrollbars, dividers and progress bars."""
    for orient in ("Vertical", "Horizontal"):
        style.configure("%s.TScrollbar" % orient, background=HEAD, troughcolor=BG,
                        bordercolor=BG, lightcolor=HEAD, darkcolor=HEAD, arrowcolor=DIM,
                        gripcount=0, arrowsize=dense(12), sliderlength=dense(30))
        style.map("%s.TScrollbar" % orient, background=[("active", HEAD_ACTIVE)],
                  arrowcolor=[("active", GOLD)])

    style.configure("TScale", arrowsize=dense(14), sliderlength=dense(30))
    style.configure("TPanedwindow", background=BG)
    style.configure("Sash", sashthickness=dense(6), gripcount=0, background=BORDER)
    style.configure("TSeparator", background=BORDER)
    style.configure("Horizontal.TProgressbar", background=GOLD, troughcolor=PANEL,
                    bordercolor=BORDER, lightcolor=GOLD, darkcolor=GOLD)


def _colorref(colour):
    """'#rrggbb' as the 0x00bbggrr number Windows wants."""
    r, g, b = int(colour[1:3], 16), int(colour[3:5], 16), int(colour[5:7], 16)
    return r | (g << 8) | (b << 16)


def window_chrome(window):
    """Dark title bar on Windows, coloured like the window itself, so a
    window and its title bar read as one dark frame (Windows 10 takes the
    dark mode, Windows 11 the exact colours). A Mac has a dark one of its own."""
    import sys
    macos.dark(window)
    if sys.platform != "win32":
        return
    import ctypes
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id()) or window.winfo_id()
        dwm = ctypes.windll.dwmapi

        def put(attribute, value):
            value = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                             ctypes.sizeof(value)) == 0
        put(20, 1) or put(19, 1)              # immersive dark mode (new id, old id)
        put(35, _colorref(BG))                # caption colour (Windows 11)
        put(34, _colorref(BORDER))            # border colour (Windows 11)
        put(36, _colorref(TEXT))              # caption text colour (Windows 11)
    except (AttributeError, OSError, ctypes.ArgumentError):
        errlog.note()


def _icon_colour(x, y):
    """The crest at a point in the unit square: a gold ring on a dark
    shield with a gold cross, like a guild emblem. None outside it."""
    d = ((x - 0.5) ** 2 + (y - 0.5) ** 2) ** 0.5 * 2
    if d > 1.0:
        return None
    if d > 0.82:
        return GOLD
    if d > 0.70:
        return "#3a2a08"
    if abs(x - 0.5) < 0.09 or abs(y - 0.45) < 0.07:
        return GOLD
    return "#241a08"


def icon_rgba(size, samples=4):
    """The crest as rows of (r, g, b, a), smoothed by sampling each pixel
    samples x samples times, so small sizes keep a clean edge."""
    rows = []
    n = samples * samples
    for py in range(size):
        row = []
        for px in range(size):
            r = g = b = a = 0
            for sy in range(samples):
                for sx in range(samples):
                    colour = _icon_colour((px + (sx + 0.5) / samples) / size,
                                          (py + (sy + 0.5) / samples) / size)
                    if colour:
                        r += int(colour[1:3], 16)
                        g += int(colour[3:5], 16)
                        b += int(colour[5:7], 16)
                        a += 1
            row.append((r // a, g // a, b // a, 255 * a // n) if a else (0, 0, 0, 0))
        rows.append(row)
    return rows


def write_ico(path, sizes=(16, 24, 32, 48, 64, 256)):
    """Save the crest as a Windows .ico (for the desktop shortcut), with no
    image library: each size is a 32-bit BMP with its alpha channel."""
    import struct
    images = []
    for size in sizes:
        rows = icon_rgba(size)
        pixels = bytearray()
        for row in reversed(rows):                 # BMP rows go bottom up
            for r, g, b, a in row:
                pixels += bytes((b, g, r, a))
        mask_row = ((size + 31) // 32) * 4        # AND mask, unused with alpha
        header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                             len(pixels), 0, 0, 0, 0)
        images.append((size, header + bytes(pixels) + bytes(mask_row * size)))
    out = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    for size, data in images:
        out += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                           len(data), offset)
        offset += len(data)
    with open(path, "wb") as fh:
        fh.write(out + b"".join(data for _size, data in images))


def icon_image(root, size=32):
    """The window icon, drawn here so no image file is needed."""
    import tkinter as tk
    img = tk.PhotoImage(master=root, width=size, height=size)
    for y, row in enumerate(icon_rgba(size, 2)):
        for x, (r, g, b, a) in enumerate(row):
            if a > 110:
                img.put("#%02x%02x%02x" % (r, g, b), (x, y))
    return img


def dress(root, text_size):
    """What every window that starts the program has: its name, its look and its icon."""
    from tkinter import TclError
    _KEPT.append(root.tk)
    root.title(APP_NAME)
    macos.prepare(root)
    apply(root, text_size)
    try:
        root.app_icon = icon_image(root)
        root.iconphoto(True, root.app_icon)
    except TclError:                          # it opens without one
        pass
