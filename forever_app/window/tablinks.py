"""Links from one tab to a dungeon, raid or zone on another: the right page, boss, quest and character, and a way back."""
from functools import partial

from forever_app.maps import outdoor
from forever_app.saved import addonsource


class TabLinks:
    """Every place that names a dungeon or zone opens it through here."""

    def __init__(self, app, notebook, details, dungeons, zones):
        self.app, self.notebook = app, notebook
        self.details, self.dungeons, self.zones = details, dungeons, zones
        self.listed = None, ()

    # ---- What a name means -------------------------------------------------------
    def entries(self):
        """Dungeons then raids, listed again only when their data changes."""
        tab = self.dungeons
        key = self.app.reference.loot, tab.book.the_journal()
        if self.listed[0] is None or any(a is not b for a, b in zip(key, self.listed[0])):
            self.listed = key, tab.index.dungeon_list() + tab.index.raid_list()
        return self.listed[1]

    def find(self, name, raid=None, boss=None):
        """The dungeon or raid a source, quest or map calls `name`, or None. A wing that has the boss comes first."""
        found = [e for e in self.entries() if addonsource.same_place(e["name"], name)
                 and (raid is None or bool(e.get("raid")) == raid)]
        exact = [e for e in found if e["name"] == name]
        has_boss = [e for e in exact + found if boss and any(b["name"] == boss for b in self.dungeons.loot.bosses_of(e))]
        return next(iter(has_boss + exact + found), None)

    # ---- Pieces of text for the details panel ------------------------------------
    def instance(self, text, name, style="", **where):
        """`text` as a link to a dungeon or raid, or plain when it isn't one the program knows."""
        if not self.find(name, boss=where.get("boss")):
            return text, style
        return text, style, ("call", partial(self.open_dungeon, name, **where))

    def place(self, text, name, style="", who=None, **where):
        """The same for a name that may be a zone instead."""
        if outdoor.zone_id(name or ""):
            return text, style, ("call", partial(self.open_zone, name, who))
        return self.instance(text, name, style, who=who, **where)

    def source(self, text, source, who, style=""):
        """Where an item comes from: the boss that drops it, the quest that gives it, or plain text."""
        if source["kind"] in ("dungeon", "raid"):
            return self.instance(text, source["name"], style, who=who, boss=source.get("boss"))
        if source["kind"] == "quest" and source.get("id"):
            return text, style, ("call", partial(self.app.panel.open_quest, source["id"], who=who))
        return text, style

    def sources(self, lines, sources, who):
        """Tooltip lines as text, with each "From" line a link."""
        links = {"  " + self.app.gear_tab.source_text(s): s for s in sources}
        parts = []
        for line in lines:
            if line in links:
                parts += [("  ", ""), self.source(line[2:], links[line], who), ("\n", "")]
            else:
                parts.append((line + "\n", "sub" if line == "From:" else ""))
        return parts

    # ---- Going there and back ----------------------------------------------------
    def open_dungeon(self, name, raid=None, *, who=None, page="overview", boss=None, quest=None):
        entry = self.find(name, raid, boss)
        if entry is None:
            self.app.say("%s isn't in the dungeon data." % name)
            return
        title, back = self.leave()
        if who in self.app.who.visible():
            self.app.who.choose_character(who, follow=False)
            self.dungeons.index.choose_person(who)
        self.dungeons.open_dungeon_named(entry["name"], bool(entry.get("raid")), page=page)
        if boss:
            self.dungeons.reveal_boss(entry, boss)
        elif quest:
            self.dungeons.reveal_quest(quest)
        self.details.tab_return(title, back)

    def open_zone(self, name, who=None):
        """The zone's row on the Zones tab, with its quests listed below it."""
        who = who if who in self.app.who.visible() else self.zones.zone_picked() or self.app.who.current_character()
        if self.app.zones_tab.in_zones() and who == self.zones.zone_picked():
            self.zones.reveal_zone(name, who)         # the list is already beside the panel
            return
        title, back = self.leave()
        self.app.zones_tab.go_zones(who)
        self.zones.visit(who)
        self.zones.reveal_zone(name, who)
        self.details.tab_return(title, back)

    def leave(self):
        """Close the panel. -> (name of what was showing, what puts it all back)."""
        nav, panel = self.app.panel.nav, self.details
        tab, who = self.notebook.select(), self.app.who.current_character()
        history = nav["stack"][:] if nav["open"] else []
        top = panel.drawer_text.yview()[0]
        earlier = nav.get("alert_tab") and (panel.alert_back.title, nav["alert_tab"][1])
        instance = self.dungeons.showing()

        def restore():
            panel.clear_alert_return()
            if who in self.app.who.visible():
                self.app.who.choose_character(who, follow=False)
            if instance:
                self.dungeons.show_again(instance)
            else:
                self.notebook.select(tab)
            panel.close_drawer()
            if history:
                nav["stack"][:] = history[:-1]
                history[-1][2]()
                panel.drawer_text.update_idletasks()
                panel.drawer_text.yview_moveto(top)
            if earlier:
                panel.tab_return(*earlier)

        panel.close_drawer()
        panel.clear_alert_return()
        return instance["name"] if instance else self.notebook.tab(tab, "text"), restore
