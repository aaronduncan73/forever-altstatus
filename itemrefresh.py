"""Item details from Wowhead that have been kept a while are read again, a few at each start."""
from datetime import date
from functools import partial
import threading

import errlog
import network

try:
    import wowhead
except ImportError:
    wowhead = None

AT_ONCE = 100           # items read again each time the window opens
BATCH = 5               # then another download gets its turn
WAIT = 20000            # ms after opening, once the names and icons have been asked for


class ItemRefresh:
    def __init__(self, app):
        self.app = app
        self.stopped = threading.Event()
        self.reading = set()
        app.callbacks.on_close(self.stopped.set)
        if wowhead:
            app.callbacks.after(WAIT, self.oldest)

    def oldest(self):
        """Quietly bring the oldest details up to date, what the characters wear first."""
        if not self.app.internet.auto_var.get():
            return
        worn = {i["item_id"] for gear in self.app.equipment.values() for i in gear["slots"].values()}
        ids = wowhead.aged(self.app.gear_tab.art["cache"] or {}, worn)[:AT_ONCE]

        def work():
            changed = 0
            try:
                for start in range(0, len(ids), BATCH):
                    if self.stopped.is_set():
                        break
                    found, _failed, online = wowhead.refresh(ids[start:start + BATCH])
                    changed += found
                    if not online:
                        break
            except Exception:
                errlog.note()
            if changed:
                self.app.callbacks.post(self.reload)
        if ids:
            threading.Thread(target=work, daemon=True).start()

    def reload(self):
        self.app.gear_tab.art["cache"] = wowhead.load_cache()

    def line(self, item_id):
        """When the details in an item's panel were read, and a link to read them again."""
        kept = (self.app.gear_tab.art["cache"] or {}).get(str(item_id)) if wowhead else None
        if not kept:
            return []
        when = kept.get("read")
        words = "Details read from Wowhead on %s" % date.fromtimestamp(when).strftime("%d %b %Y") if when else (
            "Details read from Wowhead some time ago")
        return [("\n" + words + "  ", "dim"), ("Read again", "", ("call", partial(self.one, item_id))), ("\n", "")]

    def one(self, item_id):
        if not network.allowed("wowhead"):
            self.app.say(network.message("wowhead"))
            return
        if item_id in self.reading:
            return
        self.reading.add(item_id)
        self.app.say("Reading %s from Wowhead..." % self.app.panel.item_name(item_id))

        def work():
            try:
                changed, failed, _online = wowhead.refresh([item_id])
            except Exception:
                errlog.note()
                changed, failed = 0, 1
            self.app.callbacks.post(self.arrived, item_id, changed, failed)
        threading.Thread(target=work, daemon=True).start()

    def arrived(self, item_id, changed, failed):
        self.reading.discard(item_id)
        self.reload()
        self.app.say("Couldn't read it from Wowhead. The details kept before are still shown." if failed else
                     "Item details updated." if changed else "Item details are the same as before.")
        stack = self.app.panel.nav["stack"]
        if self.app.panel.nav["open"] and stack and stack[-1][0] == ("item", item_id):
            stack.pop()[2]()


def build(app):
    app.item_refresh = ItemRefresh(app)
