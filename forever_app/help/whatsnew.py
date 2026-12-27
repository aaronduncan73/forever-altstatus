"""What's new: the change notes inside the program, and a notice the first time a new version opens."""
import os
import re
from functools import partial

from forever_app.program import errlog, folders
from forever_app.window import theme

SEEN = "seen_version"                               # setting
LATEST = 3                                          # versions on the page when nothing says which one was left
_VERSION = re.compile(r"## (\S.*)")
_BOLD = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\([^)]*\)|`([^`]+)`")


def number(version):
    return tuple(int(n) for n in re.findall(r"\d+", version or "")[:3])


def sections(text):
    """[(version, its lines)] from CHANGELOG.md. A line that was wrapped in the file is one line again."""
    out = []
    for raw in text.splitlines():
        heading = _VERSION.match(raw)
        if heading:
            out.append((heading[1].strip(), []))
        elif out and raw.strip():
            lines = out[-1][1]
            if raw.startswith(" ") and not raw.lstrip().startswith("- ") and lines:
                lines[-1] += " " + raw.strip()
            else:
                lines.append(raw.rstrip())
    return [(version, lines) for version, lines in out if lines]


def since(found, version):
    """The sections newer than `version`. What isn't released yet counts as newer than anything."""
    return [(v, lines) for v, lines in found if not number(v) or number(v) > number(version)]


def marked(line):
    """A line of the notes as parts of a page: headings, bullets, and bold words."""
    bullet = line.lstrip().startswith("- ")
    if not bullet and line.endswith(":"):
        return [("\n" + line.removesuffix(":") + "\n", "sub")]
    words, parts, at = line.lstrip().removeprefix("- "), [("\t•  " if bullet else "", "")], 0
    for found in _BOLD.finditer(words):
        parts += [(words[at:found.start()], ""), (found[1] or found[2] or found[3], "sub" if found[1] else "")]
        at = found.end()
    return [*(p for p in parts if p[0]), (words[at:] + "\n", "")]


class WhatsNew:
    """The page, and the notice that offers it."""

    def __init__(self, app):
        self.app = app
        self.before = app.settings.get(SEEN)

    def read(self):
        try:
            with open(os.path.join(folders.PROGRAM, "CHANGELOG.md"), encoding="utf-8") as notes:
                return sections(notes.read())
        except FileNotFoundError:               # only the program files were copied: the page says so
            return []
        except (OSError, UnicodeDecodeError):
            errlog.note()
            return []

    def first_time(self):
        """Called once the window is open. Somebody who has just installed the program isn't told what changed."""
        if self.before == theme.VERSION:
            return
        used_before = self.before or self.app.settings.get("setup_shown")
        self.app.settings[SEEN] = theme.VERSION
        self.app.saving.persist_settings()
        if used_before and number(self.before) < number(theme.VERSION) and self.read():
            bar = self.app.update_bar
            bar.show(bar.NEWS, "This is version %s." % theme.VERSION,
                     [("What's new", partial(self.shown, bar)), ("Close", partial(bar.clear, bar.NEWS))])

    def shown(self, bar):
        bar.clear(bar.NEWS)
        self.open(self.before)

    def open(self, before=None):
        """`before`: the version they had, when the page is about an update."""
        text = self.app.panel.detail_window(("whats-new",), "What's new", partial(self.open, before))
        if text is None:
            return
        found = self.read()
        news = since(found, before) if before else found[:LATEST]
        parts = [("What's new\n", "head")]
        if not news:
            parts.append(("The change notes couldn't be found beside the program.\n" if not found else
                          "Nothing since version %s.\n" % before, "dim"))
        for version, lines in news:
            parts.append(("\n" + ("Version " + version if number(version) else "Coming in the next version") + "\n", "head"))
            for line in lines:
                parts += marked(line)
        self.app.panel.rich_text(text, parts)
