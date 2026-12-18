"""Artworkui controls and actions for one Forever Alt Status window."""


def build(app, notebook):
    import altdata
    import errlog
    import os
    import threading
    from altgui import ImageTk, SETTINGS_FILE, armory, wowhead

    def recipe_item_ids():
        """Every reagent and crafted item in the recipe lists."""
        ids = []
        for professions in app.recipes.values():
            for entry in professions.values():
                for r in entry["recipes"]:
                    ids.extend(item_id for item_id, _, _ in r["reagents"])
                    if r["item"]:
                        ids.append(r["item"])
        return list(dict.fromkeys(ids))

    def market_item_ids():
        """Items the Market tab lists (crafts your characters know or could
        learn, their reagents and recipe items), so they can be named."""
        ids = []
        for row in altdata.crafting_profit(app.recipes, app.market, app.vendor_ids, app.vendor_prices,
                                           app.catalog, app.prof_rows):
            ids.append(row["item"])
            ids.extend(i for i, _, _, _ in row["reagents"])
            if row.get("recipe_item"):
                ids.append(row["recipe_item"])
        return list(dict.fromkeys(ids))

    arrived = {"ids": {}, "queued": False}

    def icon_arrived(item_id, info):
        """Called on a worker thread as each item lands: batch them and
        redraw the open bag windows at most a few times a second."""
        arrived["ids"][item_id] = info
        if not arrived["queued"]:
            arrived["queued"] = True
            app.callbacks.after(300, show_arrived)

    def show_arrived():
        arrived["queued"] = False
        # The cache file is only written every so often, so take the new
        # entries straight from the fetch rather than re-reading it.
        cache = dict(app.art["cache"] or {})
        doll_stale = False
        for item_id, info in list(arrived["ids"].items()):
            cache[str(item_id)] = info
            if app.bag_photos.get(item_id) is None:
                app.bag_photos.pop(item_id, None)       # try the icon file again
            if item_id in app.photos and app.photos[item_id] is None:
                app.photos.pop(item_id)
                doll_stale = True
            elif item_id not in app.photos:
                doll_stale = doll_stale or False
        arrived["ids"].clear()
        app.art["cache"] = cache
        app.draw_inventory()
        for win in list(app.compare_windows):
            if win.winfo_exists():
                win.draw()
            else:
                app.compare_windows.remove(win)
        # The paper doll too, if it is showing an item that just arrived.
        if doll_stale and app.doll_shown["name"]:
            app.draw_doll(app.doll_shown["name"])

    def drain_fetch_queue():
        """Start the next fetch that was asked for while another ran."""
        if app.fetching.get("queue") and not app.fetching["busy"]:
            run_fetch(*app.fetching["queue"].pop(0))

    def run_fetch(ids, with_icons, quiet, refresh=None, spells=False):
        """Fill the Wowhead cache for `ids` on a worker thread so the window
        stays responsive. Every Tk call goes back through callbacks.after, because
        Tk is not thread-safe. One fetch at a time, since both write the cache.
        `quiet` (the automatic name lookup) keeps failures out of the way: no
        network just leaves the "item 1234" fallback showing."""
        if refresh and not app.auto_var.get():
            app.callbacks.after(0, drain_fetch_queue)
            return
        if not ids:
            return
        if app.fetching["busy"]:
            app.fetching.setdefault("queue", []).append((ids, with_icons, quiet, refresh, spells))
            return
        app.fetching["busy"] = True
        app.show_recipes()                  # the hint says a lookup is running

        def say_later(text):
            app.callbacks.after(0, lambda: app.say(text))

        def work():
            def progress(done, total, item_id):
                say_later("Wowhead: item %d of %d..." % (done, total))
            try:
                got, bad, had = wowhead.prime(ids, progress=None if spells else progress,
                                              with_icons=with_icons, spells=spells,
                                              on_item=None if spells else icon_arrived)
            except Exception as err:
                errlog.note()
                app.callbacks.after(0, lambda e=err: finish(None, e))
                return
            app.callbacks.after(0, lambda: finish((got, bad, had), None))

        def finish(counts, err):
            app.fetching["busy"] = False
            app.callbacks.after(0, drain_fetch_queue)
            if spells:
                app.show_recipes()
                if refresh:
                    refresh()
                return
            if err is not None:
                app.say("Wowhead fetch failed (offline?).", [str(err)])
                app.show_recipes()
                return
            got, bad, had = counts
            app.art["cache"] = wowhead.load_cache()
            app.photos.clear()
            # Only fill gaps: a name already known came from the saved files.
            for key, entry in app.art["cache"].items():
                if isinstance(entry, dict) and entry.get("name"):
                    if not app.item_names.get(int(key)):
                        app.item_names[int(key)] = entry["name"]
            detail = None
            if quiet:
                text = "Named %d item%s from Wowhead." % (got, "" if got == 1 else "s")
                if bad:
                    text += " %d failed (offline?)." % bad
                    detail = ["Data > Fetch icons and tooltips from Wowhead tries again."]
            else:
                text = "Wowhead: %d new, %d cached, %d failed." % (got, had, bad)
                detail = ["Cached in %s" % wowhead.CACHE_FILE]
            app.say(text, detail)
            app.fill_equipment()
            app.show_recipes()
            app.fill_market()
            app.redraw_bag_windows()
            app.rename_loot_rows()
            if refresh:
                refresh()

        threading.Thread(target=work, daemon=True).start()

    def fetch_art():
        ids = [item["item_id"] for gear in app.equipment.values()
               for item in gear["slots"].values()]
        # Plus every reagent and crafted item, so the recipe list can name them.
        run_fetch(list(dict.fromkeys(ids + recipe_item_ids())), True, False)

    def fetch_missing_names():
        """Look up just the recipe items no saved file names - typically
        vendor reagents nobody has carried yet. Each is fetched once and then
        cached, so after the first time this finds nothing to do."""
        if not wowhead or not app.auto_var.get():
            return
        missing = [i for i in recipe_item_ids() + market_item_ids()
                   if not app.item_names.get(i)]
        if missing:
            run_fetch(missing, False, True)

    if wowhead:
        app.commands.menu(app.data_menu, "artwork", aliases=("wowhead",),
                      label="Fetch icons and tooltips from Wowhead",
                              command=fetch_art)

        def toggle_auto():
            app.settings["auto_download"] = bool(app.auto_var.get())
            app.persist_settings()
            app.say("Automatic downloads %s." % ("on" if app.auto_var.get() else "off"),
                ["Saved in %s" % os.path.basename(SETTINGS_FILE)])
        app.commands.menu(app.data_menu, "auto", kind="checkbutton",
                      label="Download icons, names and quest notes automatically",
                                  variable=app.auto_var, command=toggle_auto)
    else:
        app.commands.menu(app.data_menu, "no_wowhead", label="wowhead.py not found", state="disabled")
    if armory:
        app.commands.menu(app.data_menu, "pictures", kind="checkbutton",
                      label="Show character pictures from the armory",
                                  variable=app.portrait_var, command=app.toggle_portraits)
    if not ImageTk:
        app.commands.menu(app.data_menu, "no_pillow",
                                  label="Pillow missing - run: python -m pip install pillow",
            state="disabled")

    # Interfaces used by the other pages.
    app.drain_fetch_queue = drain_fetch_queue
    app.fetch_missing_names = fetch_missing_names
    app.run_fetch = run_fetch
    app.toggle_auto = toggle_auto
