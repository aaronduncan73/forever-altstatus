"""Links from an item, recipe or character to the tab that has the rest, each with a way back."""
from collections import Counter, defaultdict
from functools import partial

from forever_app.program import errlog
from forever_app.saved import altdata
from forever_altstatus.market import profit as economics
from forever_altstatus.saved import endings


class ItemLinks:
    """Every place that names one of these goes there through here. `window` owns the tabs."""

    def __init__(self, app, window):
        self.app, self.window = app, window

    def go(self, show):
        """Leave the panel and tab as they are for Back, then show the other tab."""
        title, back = self.app.links.leave()
        show()
        self.window.details.tab_return(title, back)

    # ---- Characters --------------------------------------------------------------
    def tabs(self, who):
        """[(label, open)] for every tab about one character."""
        w, app = self.window, self.app

        def dungeons():
            w.dungeons.index.choose_person(who)
            app.navigation.go_to(w.dungeons.dungeon_frame, who)
            w.dungeons.index.fill_dungeons()

        def reputation():
            w.reputation.show_one()
            app.navigation.go_to(w.reputation.rep_frame, who)
            w.reputation.fill_reputation()

        found = (("Equipment", lambda: app.commands.run("tab:Equipment", who)), ("Zones", lambda: app.zones_tab.go_zones(who)),
                 ("Dungeons", dungeons), ("Professions", lambda: app.professions_tab.go_professions(who)),
                 ("Reputation", reputation), (app.bags_tab.bag_label, lambda: app.bags_tab.open_baganator(who)))
        return [(label, partial(self.go, show)) for label, show in found]

    def foot(self, who):
        """The same tabs as a line of links."""
        parts = [("\n", "")]
        for n, (label, show) in enumerate(self.tabs(who)):
            parts += [("   ·   " if n else "", "dim"), (label, "", ("call", show))]
        return parts

    # ---- Items -------------------------------------------------------------------
    def bags(self, who, item_id, place="bags"):
        """The character's bags, bank or mail, with the item framed."""
        self.go(partial(self.window.bags.find_item, who, item_id, place))

    def market(self, kind, view=None):
        self.go(partial(self.window.market.reveal, kind, view))

    def held(self, item_id):
        """[(character, {(place, " of the Bear" or ""): count})], for the characters shown."""
        found = defaultdict(Counter)
        for row in self.app.items:
            if row.get("id") == item_id:
                found[row["character"]][row["where"], endings.words(row)] += row["count"]
        return sorted(found.items())

    def price(self, item_id):
        """The item's usual price and the way to its Market chart. Each ending that somebody has goes first, with its own."""
        auctions, parts = self.app.auctions, []
        if auctions.usual(item_id) is None:
            return []
        own = {row["kind"]: "O" + endings.words(row)[2:] for row in self.app.items if row.get("id") == item_id and endings.words(row)
               and auctions.record(row["kind"]) is not auctions.record(item_id)}
        for kind, name in (own | {item_id: "The cheapest ending" if own else ""}).items():
            price = altdata.price_text(auctions.usual(kind)) + auctions.doubt(kind)
            parts += [(name + ": usually " if name else "Usual price ", ""), (price + "  ·  ", ""),
                      ("Show in Market", "link", ("call", partial(self.market, kind))), ("\n", "")]
        return [("\nAuction house\n", "sub"), *parts, *self.window.characters.todo.watch.parts(item_id), *self.shop(item_id)]

    def shop(self, item_id):
        """The way onto the shopping list, or how many are on it."""
        count = self.app.shopping.wanted().get(item_id)
        if count:
            return [("%d on the " % count, "gain"), ("shopping list", "link", ("call", self.app.shopping.open)), ("\n", "")]
        return [self.app.shopping.link([(item_id, 1)]), ("\n", "")]

    def makers(self, item_id):
        """Each character who can make it, linked to their recipe."""
        parts = []
        for who, prof, recipe in self.recipes(item_id):
            parts += [(", " if parts else "", ""),
                      ("%s (%s)" % (who, prof), "", ("call", partial(self.recipe, who, prof, recipe)))]
        return [("\nMade by\n", "sub"), *parts, ("\n", "")] if parts else []

    def sources(self, item_id):
        """How to get it, with each seller, quest and enemy a link."""
        parts = []
        for line in self.window.market.source_lines(item_id)[:6]:
            for words, target in line:
                link = self.source(target) if target else None
                parts.append((words, "", link) if link else (words, ""))
            parts.append(("\n", ""))
        return parts

    def source(self, target):
        """What a click on a seller, quest giver, enemy or object does, or None when its place isn't known."""
        kind, number, name = target
        if kind == "quest":
            return "quest", number
        db, zones = self.app.reference.quest_db()
        try:
            if kind == "npc":
                zone = zones.get(db.npc(number).get(9)) or ""
                if self.app.links.find(zone, boss=name):
                    return "call", partial(self.app.links.open_dungeon, zone, boss=name)
            known = db.npc_places(number) if kind == "npc" else db.object_places(number)
        except Exception:           # missing or unexpected quest data
            errlog.note()
            return None
        if not any(x is not None and y is not None for _zone, x, y in known):
            return None
        return "call", partial(self.show_place, (kind, number, name))

    def show_place(self, target):
        details = self.window.details
        if self.app.reference.plan is None:
            return
        link = details.person_link(self.app.reference.zones, target, details.detail_who(), "end")
        if link:
            link[1]()
        else:
            self.app.say("No map position is known for %s." % target[2])

    # ---- Recipes -----------------------------------------------------------------
    def recipes(self, item_id=None, spell=None):
        """[(character, profession, recipe)] among those shown who know how to make it."""
        found = []
        for who in self.app.who.visible():
            for prof, entry in self.app.recipes.get(who, {}).items():
                found += [(who, prof, r) for r in entry["recipes"]
                          if (item_id and r.get("item") == item_id) or (spell and r.get("spell") == spell)][:1]
        return found

    def recipe(self, who, prof, recipe):
        self.window.professions.show_recipe(recipe, who, prof)

    def profession(self, who, prof, item_id=None):
        """The character's recipes for one profession, with this one selected."""
        tab = self.window.professions
        before = dict(tab.picked_prof)

        def restore(back):
            tab.pick(before["who"], before["prof"])
            back()

        title, back = self.app.links.leave()
        self.app.professions_tab.go_professions(who)
        tab.pick(who, prof)
        tab.select_recipe(item_id)
        self.window.details.tab_return(title, partial(restore, back))

    def recipe_value(self, who, prof, recipe):
        """What a recipe sells for and earns, and the ways on from it."""
        parts, item_id = [("\n", "")], recipe.get("item")
        table = self.app.auctions.table(who)
        if item_id in table:
            rows = economics.crafting_profit({who: {prof: {"recipes": [recipe]}}}, table,
                                             self.app.vendor_ids, self.app.vendor_prices)
            if rows:
                profit = rows[0]["profit"]
                parts.append(("Sells for %s after the %s cut" % (
                    altdata.price_text(rows[0]["sells"]), economics.CUT_LABEL), ""))
                parts.append((", profit unknown\n", "dim") if profit is None else
                             (", profit %s%s\n" % ("-" * (profit < 0), altdata.price_text(abs(profit))),
                              "bad" if profit < 0 else "gain"))
            parts += [("Show in Market", "link", ("call", partial(self.market, item_id))), ("   ·   ", "dim")]
        return parts + [("%s's %s recipes" % (who, prof), "link",
                         ("call", partial(self.profession, who, prof, item_id))), ("\n", "")]
