"""What your characters could send each other: missing quest items and recipes, for the to-do list and a page of their own."""
from collections import Counter, defaultdict
from functools import partial

from forever_altstatus import todo
from forever_altstatus.parcels import Want, shared_out
from forever_app.equipment import heldgear
from forever_app.saved import inventoryfacts
from forever_app.saved.questheadway import Progress

GREY = 3                                            # a recipe that gives no more skill


class Sending:
    """Worked out again only when the characters shown, or what they have, changed."""

    def __init__(self, app):
        self.app = app
        self.made_from, self.parcels = None, []
        app.commands.add("sending", "Send items to each other", lambda: self.open(app.panel.detail_who()),
                         aliases=("mail", "quest items", "parcel"), enabled=lambda: bool(app.panel.detail_who()))

    # ---- What is wanted, and what there is ----------------------------------------------
    def for_quests(self, who):
        """(what the quests in the log still miss, where the number is known and it isn't in the mail already,
        item -> how many they keep for a quest of their own)"""
        progress, wants, kept = Progress(self.app, who), [], Counter()
        for qid in sorted(self.app.quest_logs.get(who) or ()):
            found = progress.quest(qid)
            for need in found.items:
                kept[need.item] += need.need or need.held
                if not found.hand_in and need.item and need.need and need.missing > need.mail:
                    name = (progress.db.quest_details(qid) or {}).get("name") if progress.db else None
                    wants.append(Want(who, need.item, need.missing - need.mail, "for %s" % (name or "a quest")))
        return wants, kept

    def recipe_wants(self, who, held):
        """Recipes they can learn now, that still give skill, and that somebody else holds."""
        learn = self.app.professions_tab.learn
        for profession in sorted(self.app.prof_rows.get(who) or {}):
            for lesson in learn.lessons(who, profession):
                if lesson.scroll in held and lesson.colour not in (None, GREY):
                    yield Want(who, lesson.scroll, 1, "they can learn it now")

    def spare(self, names):
        """(character, item) -> how many that aren't soulbound."""
        out = Counter()
        for who in names:
            for _where, slot in inventoryfacts.placed(self.app.bags.get(who) or {}):
                if slot["id"] and not slot.get("bound"):
                    out[who, slot["id"]] += slot.get("count") or 1
        return out

    def found(self):
        app, names = self.app, tuple(self.app.who.visible())
        inputs = app.snapshot.epoch, names
        if inputs != self.made_from:
            self.made_from, self.parcels = inputs, []
            circles = {frozenset((who, *heldgear.family(app, who))) for who in names}
            for circle in sorted(circles, key=sorted):
                self.parcels += self.within(sorted(circle))
        return self.parcels

    def within(self, names):
        """Among characters who can mail each other. A sender keeps what their own quests and professions ask for."""
        spare = self.spare(names)
        held = {item for _who, item in spare}
        quests = {who: self.for_quests(who) for who in names}
        wants = [want for who in names for want in quests[who][0]]
        for who, item in list(spare):
            spare[who, item] = max(0, spare[who, item] - quests[who][1][item])
        for want in [w for who in names for w in self.recipe_wants(who, held)]:
            if spare[want.who, want.item]:
                spare[want.who, want.item] = 0
            else:
                wants.append(want)
        return shared_out(wants, spare)

    # ---- In words -----------------------------------------------------------------------
    def tasks(self, names):
        """For the to-do list: a line for each character that somebody could help."""
        by_pair = defaultdict(list)
        for parcel in self.found():
            by_pair[parcel.sender, parcel.want.who].append(parcel.want)
        out = []
        for (sender, to), wants in by_pair.items():
            if sender not in names:
                continue
            things = ["%d %s" % (w.count, self.name(w)) if w.count > 1 else self.name(w) for w in wants]
            what = "Send %s %s" % (to, " and ".join(things) if len(things) < 3 else "%s and %d more things" % (things[0], len(things) - 1))
            why = dict.fromkeys(w.why for w in wants)
            out.append(todo.Task(todo.SEND, sender, what, ", ".join(why)[:1].upper() + ", ".join(why)[1:],
                                 ("call", partial(self.open, sender)), -len(wants), to, "gain"))
        return out

    def name(self, want):
        return self.app.panel.item_name(want.item)

    def open(self, who):
        panel = self.app.panel
        if not who:
            return
        text = panel.detail_window(("sending", who), "Send to your others", partial(self.open, who), who=who, follow=self.open)
        if text is None:
            return
        parts = [("What %s could send\n" % who, "head"),
                 ("Things your other characters need for a quest or can learn from, and "
                  "%s can spare.\n" % who, "directions")]
        mine, others = defaultdict(list), defaultdict(list)
        for parcel in self.found():
            if parcel.sender == who:
                mine[parcel.want.who].append(parcel.want)
            elif parcel.want.who == who:
                others[parcel.sender].append(parcel.want)
        for to, wants in mine.items():
            parts += [("\nTo ", "sub"), (to + "\n", "sub", ("char", to))]
            self.lines(parts, who, wants)
        if not mine:
            parts.append(("\nNothing at the moment.\n", ""))
        for sender, wants in others.items():
            parts += [("\n%s could send %s\n" % (sender, who), "sub")]
            self.lines(parts, sender, wants)
        panel.rich_text(text, parts)

    def lines(self, parts, sender, wants):
        for want in wants:
            places = dict(self.app.item_links.held(want.item)).get(sender) or {}
            where = " and ".join(place for place, _ending in places)
            parts += [("\t%d " % want.count, ""), (self.name(want), "", ("item", want.item)), ("  %s" % want.why, "dim"),
                      ("  ·  in their %s\n" % where if where else "\n", "dim")]
