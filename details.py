"""Details controls and actions for one Forever Alt Status window."""
from functools import partial

import errlog
import theme


class RichLinks:
    """Bind each Text link slot once. Redrawing replaces only its destination."""

    def __init__(self, widget, open_link, hide_tip, item_tip):
        self.widget = widget
        self.open_link, self.hide_tip, self.item_tip = open_link, hide_tip, item_tip
        self.bound = set()
        self.targets = {}
        # Clicks go through the widget, not the tags: a tag binding only fires
        # once Tk's "current" mark is on that tag, which can lag behind the
        # pointer (or be unset before the first Enter) on Windows.
        widget.bind("<Button-1>", self.click_at, add="+")

    def enter(self, tag, event):
        target = self.targets.get(tag)
        if target:
            self.widget.configure(cursor="hand2")
            if target[0] == "item":
                self.item_tip(event, target[1])

    def leave(self, _event):
        self.widget.configure(cursor="arrow")
        self.hide_tip()

    def click_at(self, event):
        """Open the link under the click, if any."""
        from tkinter import TclError
        try:
            here = self.widget.tag_names("@%d,%d" % (event.x, event.y))
        except TclError:                      # the text is being replaced or has gone
            return
        target = next((self.targets[t] for t in here if t in self.targets), None)
        if target:
            self.hide_tip()
            self.open_link(target)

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
                tag = "L%d" % len(self.targets)
                self.targets[tag] = part[2]
                if tag not in self.bound:
                    widget.tag_bind(tag, "<Enter>", partial(self.enter, tag))
                    widget.tag_bind(tag, "<Leave>", self.leave)
                    self.bound.add(tag)
                tags += ("link", tag)
            if len(part) > 3:
                tags += (part[3],)
            if text.strip() == "Map" and "link" in tags:
                text = self.map_picture(text, tags)
            widget.insert("end", text, tags)
        widget.tag_add("hang", "1.0", "end")
        widget.configure(state="disabled")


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
