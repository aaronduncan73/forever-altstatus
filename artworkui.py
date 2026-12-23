"""Artwork downloads and completion callbacks."""
from forever_altstatus.market.profit import crafting_profit
import errlog
import itemrefresh
import network
import os
import threading
from forever_ui.jobs import Slot
import ownfiles

try:
    import armory
except ImportError:
    armory = None

try:
    import wowhead
except ImportError:
    wowhead = None

try:
    from PIL import ImageTk
except ImportError:
    ImageTk = None


class ArtworkLoader:
    """Own the controls and callbacks for one window instance."""

    def __init__(self, app, notebook):
        self.app = app
        app.downloads = self
        self.notebook = notebook

    def build(self):
        self._build_queue()
        self._build_publish()

    def _build_queue(self):
        self.arrived = {"ids": {}, "queued": False}
        self.fetch = Slot()
        self.queue = []
        self.app.snapshot.on_reset(self.invalidate_artwork)
        self.app.callbacks.on_close(self.invalidate_artwork)

    def fetch_busy(self):
        return self.fetch.owner is not None

    def invalidate_artwork(self):
        self.arrived = {"ids": {}, "queued": False}
        self.queue.clear()
        self.fetch.clear()

    def _build_publish(self):
        self.app.internet.menu()
        if wowhead:
            self.app.commands.menu(self.app.data_menu, "artwork", aliases=("wowhead",),
                          label="Fetch icons and tooltips from Wowhead",
                                  command=self.fetch_art)

            self.app.commands.menu(self.app.data_menu, "auto", kind="checkbutton",
                          label="Download icons, names and quest notes automatically",
                                      variable=self.app.internet.auto_var, command=self.toggle_auto)
        else:
            self.app.commands.menu(self.app.data_menu, "no_wowhead", label="wowhead.py not found", state="disabled")
        if armory:
            self.app.commands.menu(self.app.data_menu, "pictures", kind="checkbutton",
                          label="Show character pictures from the armory",
                                      variable=self.app.gear_tab.portrait_var, command=self.app.gear_tab.toggle_portraits)
        if not ImageTk:
            self.app.commands.menu(self.app.data_menu, "no_pillow",
                                      label="Pillow missing - run: python -m pip install pillow",
                state="disabled")

        itemrefresh.build(self.app)

    def toggle_auto(self):
        self.app.settings["auto_download"] = self.app.internet.auto_var.chosen()
        self.app.saving.persist_settings()
        self.app.say("Automatic downloads %s." % ("on" if self.app.internet.auto_var.chosen() else "off"),
            ["Saved in %s" % os.path.basename(ownfiles.SETTINGS_FILE)])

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
        cache = dict(self.app.gear_tab.art["cache"] or {})
        arrivals = self.arrived["ids"]
        cache.update((str(item), info) for item, info in arrivals.items())
        self.app.gear_tab.art["cache"] = cache
        self.app.bags_tab.refresh_icons(arrivals)
        self.app.gear_tab.refresh_icons(arrivals)
        arrivals.clear()

    def drain_fetch_queue(self):
        """Start the next fetch that was asked for while another ran."""
        if self.queue and self.fetch.owner is None:
            self.run_fetch(*self.queue.pop(0))

    def run_fetch(self, ids, with_icons, quiet, refresh=None, spells=False):
        """Fill the Wowhead cache for `ids` on a worker thread so the window
        stays responsive. Every Tk call goes back through callbacks.post, because
        Tk is not thread-safe. One fetch at a time, since both write the cache.
        `quiet` (the automatic name lookup) keeps failures out of the way: no
        network just leaves the "item 1234" fallback showing."""
        if refresh and not self.app.internet.auto_var.get():
            self.app.callbacks.post(self.drain_fetch_queue)
            return
        if not ids:
            return
        if self.fetch.owner is not None:
            self.queue.append((ids, with_icons, quiet, refresh, spells))
            return
        epoch = self.app.snapshot.epoch
        arrived = self.app.snapshot.guard(self.icon_arrived)
        say = self.app.snapshot.guard(self.app.say)
        token = object()
        self.fetch.start(token)
        self.app.professions_tab.show_recipes()                  # the hint says a lookup is running

        def say_later(text):
            self.app.callbacks.post(say, text)

        def deliver(item_id, info):
            self.app.callbacks.post(arrived, item_id, info)

        def work():
            def progress(done, total, item_id):
                say_later("Wowhead: item %d of %d..." % (done, total))
            try:
                got, bad, had = wowhead.prime(ids, progress=None if spells else progress,
                                              with_icons=with_icons, spells=spells,
                                              on_item=None if spells else deliver)
            except Exception as err:
                errlog.note()
                self.app.callbacks.post(lambda e=err: finish(None, e))
                return
            self.app.callbacks.post(lambda: finish((got, bad, had), None))

        def finish(counts, err):
            if not self.fetch.finish(token):
                return
            self.app.callbacks.post(self.drain_fetch_queue)
            if self.app.snapshot.epoch != epoch:
                return
            if spells:
                self.app.professions_tab.show_recipes()
                if refresh:
                    refresh()
                return
            if err is not None:
                self.app.say("Wowhead fetch failed (offline?).", [str(err)])
                self.app.professions_tab.show_recipes()
                return
            self.show_fetch(counts, quiet, refresh)

        threading.Thread(target=work, daemon=True).start()

    def show_fetch(self, counts, quiet, refresh):
        got, bad, had = counts
        self.app.gear_tab.art["cache"] = wowhead.load_cache()
        self.app.gear_tab.clear_icons()
        # Only fill gaps: a name already known came from the saved files.
        for key, entry in self.app.gear_tab.art["cache"].items():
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
            detail = ["Cached in %s" % wowhead.CACHE_FILE]
        self.app.say(text, detail)
        self.app.gear_tab.fill_equipment()
        self.app.professions_tab.show_recipes()
        self.app.market_tab.fill_market()
        self.app.bags_tab.redraw_bag_windows()
        self.app.dungeons_tab.loot.rename_loot_rows()
        if refresh:
            refresh()

    def fetch_art(self):
        if not network.allowed("wowhead"):
            self.app.say(network.message("wowhead"))
            return
        ids = [item["item_id"] for gear in self.app.equipment.values()
               for item in gear["slots"].values()]
        # Plus every reagent and crafted item, so the recipe list can name them.
        self.run_fetch(list(dict.fromkeys(ids + self.recipe_item_ids())), True, False)

    def fetch_missing_names(self):
        """Look up just the recipe items no saved file names - typically
        vendor reagents nobody has carried yet. Each is fetched once and then
        cached, so after the first time this finds nothing to do."""
        if not wowhead or not self.app.internet.auto_var.get():
            return
        missing = [i for i in self.recipe_item_ids() + self.market_item_ids()
                   if not self.app.item_names.get(i)]
        if missing:
            self.run_fetch(missing, False, True)


def build(app, notebook):
    return ArtworkLoader(app, notebook).build()
