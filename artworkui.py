"""Artwork downloads and completion callbacks."""
from forever_altstatus.market.profit import crafting_profit
import errlog
import os
import threading
import altgui


class ArtworkLoader:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        self.notebook = notebook

    def build(self):
        self._build_queue()
        self._build_publish()

    def _build_queue(self):
        self.arrived = {"ids": {}, "queued": False}
        self.app.snapshot.on_reset(self.invalidate_artwork)

    def invalidate_artwork(self):
        self.arrived = {"ids": {}, "queued": False}
        self.app.fetching.pop("queue", None)

    def _build_publish(self):
        if altgui.wowhead:
            self.app.commands.menu(self.app.data_menu, "artwork", aliases=("wowhead",),
                          label="Fetch icons and tooltips from Wowhead",
                                  command=self.fetch_art)

            self.app.commands.menu(self.app.data_menu, "auto", kind="checkbutton",
                          label="Download icons, names and quest notes automatically",
                                      variable=self.app.auto_var, command=self.toggle_auto)
        else:
            self.app.commands.menu(self.app.data_menu, "no_wowhead", label="wowhead.py not found", state="disabled")
        if altgui.armory:
            self.app.commands.menu(self.app.data_menu, "pictures", kind="checkbutton",
                          label="Show character pictures from the armory",
                                      variable=self.app.portrait_var, command=self.app.toggle_portraits)
        if not altgui.ImageTk:
            self.app.commands.menu(self.app.data_menu, "no_pillow",
                                      label="Pillow missing - run: python -m pip install pillow",
                state="disabled")

        # Interfaces used by the other pages.
        self.app.drain_fetch_queue = self.drain_fetch_queue
        self.app.fetch_missing_names = self.fetch_missing_names
        self.app.run_fetch = self.run_fetch
        self.app.toggle_auto = self.toggle_auto

    def toggle_auto(self):
        self.app.settings["auto_download"] = bool(self.app.auto_var.get())
        self.app.persist_settings()
        self.app.say("Automatic downloads %s." % ("on" if self.app.auto_var.get() else "off"),
            ["Saved in %s" % os.path.basename(altgui.SETTINGS_FILE)])

    def recipe_item_ids(self):
        """Every reagent and crafted item in the recipe lists."""
        ids = []
        for professions in self.app.recipes.values():
            for entry in professions.values():
                for r in entry["recipes"]:
                    ids.extend(item_id for item_id, _, _ in r["reagents"])
                    if r["item"]:
                        ids.append(r["item"])
        return list(dict.fromkeys(ids))

    def market_item_ids(self):
        """Items the Market tab lists (crafts your characters know or could
        learn, their reagents and recipe items), so they can be named."""
        ids = []
        for row in crafting_profit(self.app.recipes, self.app.market, self.app.vendor_ids, self.app.vendor_prices,
                                           self.app.catalog, self.app.prof_rows):
            ids.append(row["item"])
            ids.extend(i for i, _, _, _ in row["reagents"])
            if row.get("recipe_item"):
                ids.append(row["recipe_item"])
        return list(dict.fromkeys(ids))

    def icon_arrived(self, item_id, info):
        """Batch arrivals on the Tk thread and
        redraw the open bag windows at most a few times a second."""
        self.arrived["ids"][item_id] = info
        if not self.arrived["queued"]:
            self.arrived["queued"] = True
            self.app.callbacks.after(300, self.app.snapshot.guard(self.show_arrived))

    def show_arrived(self):
        self.arrived["queued"] = False
        # The cache file is only written every so often, so take the new
        # entries straight from the fetch rather than re-reading it.
        cache = dict(self.app.art["cache"] or {})
        doll_stale = False
        for item_id, info in list(self.arrived["ids"].items()):
            cache[str(item_id)] = info
            if self.app.bag_photos.get(item_id) is None:
                self.app.bag_photos.pop(item_id, None)       # try the icon file again
            if item_id in self.app.photos and self.app.photos[item_id] is None:
                self.app.photos.pop(item_id)
                doll_stale = True
            elif item_id not in self.app.photos:
                doll_stale = doll_stale or False
        self.arrived["ids"].clear()
        self.app.art["cache"] = cache
        self.app.draw_inventory()
        for win in list(self.app.compare_windows):
            if win.winfo_exists():
                win.draw()
            else:
                self.app.compare_windows.remove(win)
        # The paper doll too, if it is showing an item that just arrived.
        if doll_stale and self.app.doll_shown["name"]:
            self.app.draw_doll(self.app.doll_shown["name"])

    def drain_fetch_queue(self):
        """Start the next fetch that was asked for while another ran."""
        if self.app.fetching.get("queue") and not self.app.fetching["busy"]:
            self.run_fetch(*self.app.fetching["queue"].pop(0))

    def run_fetch(self, ids, with_icons, quiet, refresh=None, spells=False):
        """Fill the Wowhead cache for `ids` on a worker thread so the window
        stays responsive. Every Tk call goes back through callbacks.after, because
        Tk is not thread-safe. One fetch at a time, since both write the cache.
        `quiet` (the automatic name lookup) keeps failures out of the way: no
        network just leaves the "item 1234" fallback showing."""
        if refresh and not self.app.auto_var.get():
            self.app.callbacks.after(0, self.drain_fetch_queue)
            return
        if not ids:
            return
        if self.app.fetching["busy"]:
            self.app.fetching.setdefault("queue", []).append((ids, with_icons, quiet, refresh, spells))
            return
        epoch = self.app.snapshot.epoch
        arrived = self.app.snapshot.guard(self.icon_arrived)
        say = self.app.snapshot.guard(self.app.say)
        self.app.fetching["busy"] = True
        self.app.show_recipes()                  # the hint says a lookup is running

        def say_later(text):
            self.app.callbacks.after(0, say, text)

        def deliver(item_id, info):
            self.app.callbacks.after(0, arrived, item_id, info)

        def work():
            def progress(done, total, item_id):
                say_later("Wowhead: item %d of %d..." % (done, total))
            try:
                got, bad, had = altgui.wowhead.prime(ids, progress=None if spells else progress,
                                              with_icons=with_icons, spells=spells,
                                              on_item=None if spells else deliver)
            except Exception as err:
                errlog.note()
                self.app.callbacks.after(0, lambda e=err: finish(None, e))
                return
            self.app.callbacks.after(0, lambda: finish((got, bad, had), None))

        def finish(counts, err):
            self.app.fetching["busy"] = False
            self.app.callbacks.after(0, self.drain_fetch_queue)
            if self.app.snapshot.epoch != epoch:
                return
            if spells:
                self.app.show_recipes()
                if refresh:
                    refresh()
                return
            if err is not None:
                self.app.say("Wowhead fetch failed (offline?).", [str(err)])
                self.app.show_recipes()
                return
            self.show_fetch(counts, quiet, refresh)

        threading.Thread(target=work, daemon=True).start()

    def show_fetch(self, counts, quiet, refresh):
        got, bad, had = counts
        self.app.art["cache"] = altgui.wowhead.load_cache()
        self.app.photos.clear()
        # Only fill gaps: a name already known came from the saved files.
        for key, entry in self.app.art["cache"].items():
            if isinstance(entry, dict) and entry.get("name"):
                if not self.app.item_names.get(int(key)):
                    self.app.item_names[int(key)] = entry["name"]
        detail = None
        if quiet:
            text = "Named %d item%s from Wowhead." % (got, "" if got == 1 else "s")
            if bad:
                text += " %d failed (offline?)." % bad
                detail = ["Data > Fetch icons and tooltips from Wowhead tries again."]
        else:
            text = "Wowhead: %d new, %d cached, %d failed." % (got, had, bad)
            detail = ["Cached in %s" % altgui.wowhead.CACHE_FILE]
        self.app.say(text, detail)
        self.app.fill_equipment()
        self.app.show_recipes()
        self.app.fill_market()
        self.app.redraw_bag_windows()
        self.app.rename_loot_rows()
        if refresh:
            refresh()

    def fetch_art(self):
        ids = [item["item_id"] for gear in self.app.equipment.values()
               for item in gear["slots"].values()]
        # Plus every reagent and crafted item, so the recipe list can name them.
        self.run_fetch(list(dict.fromkeys(ids + self.recipe_item_ids())), True, False)

    def fetch_missing_names(self):
        """Look up just the recipe items no saved file names - typically
        vendor reagents nobody has carried yet. Each is fetched once and then
        cached, so after the first time this finds nothing to do."""
        if not altgui.wowhead or not self.app.auto_var.get():
            return
        missing = [i for i in self.recipe_item_ids() + self.market_item_ids()
                   if not self.app.item_names.get(i)]
        if missing:
            self.run_fetch(missing, False, True)


def build(app, notebook):
    return ArtworkLoader(app, notebook).build()
