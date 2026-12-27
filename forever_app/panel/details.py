"""Text, links and pictures for the pages of the details panel."""
from functools import partial
import re

from forever_app.program import errlog
from forever_app.window import theme
from forever_ui import textlinks


NOT_COPIED = "not_copied"       # words that only make sense on screen


def plain_text(widget):
    """What a page says, for the clipboard: links as their words, and tables with a tab between the columns."""
    out, skip = [], False
    for kind, value, _index in widget.dump("1.0", "end-1c", text=True, window=True, tag=True):
        if value == NOT_COPIED:
            skip = kind == "tagon"
        elif kind == "text" and not skip:
            out.append(re.sub(r"(?<=[^\n\t])\t+", "  ", value).replace("\t", "    "))
        elif kind == "window" and value:
            rows = getattr(widget.nametowidget(value), "copied_rows", ())
            out += ["\t".join(row) + "\n" for row in rows]
    lines = [line.rstrip() for line in "".join(out).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


class RichLinks:
    """Fill a text with (words, style[, link[, tag]]) parts."""

    def __init__(self, widget, open_link, tooltip, item_tip):
        """`item_tip(ID)` gives the lines and the colour of an item's tooltip."""
        self.widget, self.open_link, self.item_tip = widget, open_link, item_tip
        self.links = textlinks.of(widget, tooltip)
        self.targets = {}               # tag -> what the link is for

    def map_picture(self, text, tags):
        """Links that open a map carry the same picture as the map buttons."""
        words = text.lstrip()
        self.widget.insert("end", text[:len(text) - len(words)])
        self.widget.image_create("end", image=theme.map_picture(self.widget), align="center")
        for tag in tags:
            self.widget.tag_add(tag, "end-2c")
        return " " + words

    def fill(self, parts, note_writer=None):
        widget = self.widget
        widget.configure(state="normal", cursor="arrow")
        widget.delete("1.0", "end")
        self.links.clear()
        self.targets.clear()
        writer = None
        for part in parts:
            text, style = part[:2]
            if style in ("note", "note_head"):
                if writer is None:
                    writer = note_writer(widget)
                writer.insert(text, head=style == "note_head")
                continue
            tags = (style,) if style else ()
            if len(part) > 2 and part[2]:
                tags += ("link", self.link(part[2]))
            if len(part) > 3:
                tags += (part[3],)
            if text.strip() == "Map" and "link" in tags:
                tags += (NOT_COPIED,)
                text = self.map_picture(text, tags)
            words = text.strip()
            if "link" in tags and NOT_COPIED not in tags and words not in ("", text):       # the line under a link stops at its words
                before, after = text.split(words, 1)
                plain = tuple(t for t in tags if t != "link" and t not in self.targets)
                widget.insert("end", before, plain, words, tags, after, plain)
            else:
                widget.insert("end", text, tags)
        self.hang()
        widget.configure(state="disabled")

    def link(self, target):
        """-> the tag for words that lead there."""
        tip = partial(self.item_tip, target[1]) if target[0] == "item" else None
        tag = self.links.add(partial(self.open_link, target), tip)
        self.targets[tag] = target
        return tag

    def hang(self):
        """Wrapped lines go on below the words they belong to: the last tab stop the line uses, or the edge."""
        for n, line in enumerate(self.widget.get("1.0", "end-1c").split("\n"), 1):
            tabs = line.count("\t")
            if tabs or line.startswith("  "):
                first = tabs <= 1 and line[0] in "\t "
                self.widget.tag_add("hang_first" if first else "hang", "%d.0" % n, "%d.0" % (n + 1))


def chain_rewards(upgrades, steps, states, current_step, item_name):
    """Use the same character/role results as Zones. Never rescore items on a click."""
    gains = {qid: {} for qid, _ in steps}
    for zone in (upgrades or {}).values():
        for qid, rows in zone["quests"].items():
            if qid in gains:
                for item, gain, _source in rows:
                    if gain > gains[qid].get(item, 0):
                        gains[qid][item] = gain

    inline, best = {}, None
    for qid, step in steps:
        if not gains[qid]:
            continue
        parts = [("      ", "")]
        for index, (item, gain) in enumerate(sorted(gains[qid].items(), key=lambda pair: -pair[1])[:3]):
            if index:
                parts.append((", ", "dim"))
            link = ("%s (+%.1f)" % (item_name(item), gain), "", ("item", item))
            parts.append(link)
            if states[qid] not in ("done", "skipped") and (best is None or gain > best[0]):
                best = gain, step, link
        parts.append(("\n", ""))
        inline[qid] = parts
    if best and current_step and best[1] > current_step:
        return inline, [("\nBest reward: step %d, " % best[1], "gain"), best[2], (".\n", "")]
    return inline, []


def quest_record(quest_id, plan, zx):
    """Full details or a short record using the independently indexed chain and rewards."""
    if plan:
        try:
            details = plan.db.quest_details(quest_id, plan.zones)
            if details:
                return details
        except Exception:
            errlog.note()
    info, zone, rewards = {}, "", []
    if zx:
        try:
            info = zx.info(quest_id) or {}
            if (info.get("zone") or 0) > 0:
                zone = zx.zone_name(info["zone"])
        except Exception:
            errlog.note()
    db = plan.db if plan else getattr(zx, "db", None)
    if db:
        try:
            rewards = db.rewards_of(quest_id)
        except Exception:
            errlog.note()
    return dict(name=info.get("name") or "Quest %d" % quest_id, level=info.get("level") or 0,
                req=info.get("req") or 0, zone=zone, rewards=rewards, partial=True,
                starts=[], ends=[], text=[], targets=[], rep=[], pre=[], next=[])
