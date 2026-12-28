"""What the companion addon saved, rule by rule: letters and their days, half-finished quests, raid resets (invented people)."""
import time
import unittest

from forever_altstatus.saved import companion, people

DAY = 86400
NOW = 1_790_000_000
NAMES = {2589: "1:Linen Cloth", 900002: "2:Iron Girdle", 4496: "1:Small Brown Pouch"}


def saved(name="Ada Lovelace", level=20, **status):
    """The companion's table with one character, seen an hour ago."""
    status = {"at": NOW - 3600, "side": 1, "race": 1, "xp": 100, "xpMax": 2000, "money": 5000, **status}
    return {"items": NAMES, "chars": {f"{name} - Realm": {"level": level, "class": "MAGE", "status": status}}}


def one(fas, af=None):
    person, = people.read(fas, af or {}, now=NOW).values()
    return person


class Letters(unittest.TestCase):
    """The mailbox of somebody who has the companion addon alone."""

    def letters(self, *letters, seen=NOW - 2 * DAY):
        return one(saved(mail=dict(enumerate(letters, 1)), mailAt=seen)).mail

    def test_the_days_go_by_after_the_mailbox_was_read(self):
        letter, = self.letters({"at": NOW - 2 * DAY, "left": 5.5, "from": "Bram", "items": "2589:20"})
        self.assertAlmostEqual(letter["left"], 3.5, 6)
        self.assertEqual({key: letter[key] for key in ("item_id", "name", "quality", "count", "money", "sender", "returned", "read", "bound", "source")},
                         {"item_id": 2589, "name": "Linen Cloth", "quality": 1, "count": 20, "money": 0, "sender": "Bram", "returned": False,
                          "read": True, "bound": False, "source": "Companion"})

    def test_a_letter_without_a_time_is_as_old_as_the_visit(self):
        self.assertAlmostEqual(self.letters({"left": 5, "items": "2589:1"})[0]["left"], 3, 6)

    def test_a_clock_that_was_set_back_adds_no_days(self):
        self.assertEqual(self.letters({"at": NOW + DAY, "left": 5, "items": "2589:1"})[0]["left"], 5)

    def test_each_attachment_is_a_line_and_so_is_the_money(self):
        found = self.letters({"left": 20, "from": "Bram", "money": 1234, "subject": "For you", "back": True, "items": "2589:20,,900002:1:1"})
        self.assertEqual([(row["item_id"], row["name"], row["quality"], row["count"], row["money"]) for row in found],
                         [(2589, "Linen Cloth", 1, 20, 0), (900002, "Iron Girdle", 2, 1, 0), (None, "For you", 1, 1, 1234)])
        self.assertEqual({row["returned"] for row in found}, {True})

    def test_a_letter_with_nothing_in_it(self):
        self.assertEqual([(row["name"], row["money"]) for row in self.letters({"left": 20, "subject": "Hello"}, {"left": 3})],
                         [("Hello", 0), ("a letter", 0)])

    def test_a_letter_seen_after_the_mailbox_was_read_is_marked(self):
        """The addon notes what came with "You have mail" too: it wasn't in the mailbox when that was read."""
        seen = NOW - 2 * DAY
        self.assertEqual([row["read"] for row in self.letters(*({"at": seen + late, "left": 9, "items": "2589:1"} for late in (0, 60, 61)), seen=seen)],
                         [True, True, False])

    def test_never_seen_is_not_empty(self):
        self.assertIsNone(one(saved()).mail)
        self.assertEqual(one(saved(mail={}, mailAt=NOW)).mail, ())


class Everything(unittest.TestCase):
    """What the companion says about somebody, without another addon."""
    GIRDLE = "|cff1eff00|Hitem:900002::::::::20:::::|h[Iron Girdle]|h|r"

    def test_one_whole_record(self):
        fas = saved(level=20, side=2, race=99, rest=300, resting=True, guid="Player-1-0001", guild="The Rookery", zone="Durotar", subzone="Razor Hill",
                    bind="Orgrimmar", ilvl=17.5, ilvlAll=18, gear={6: self.GIRDLE, 7: 5}, spells="133,1459,x", reps={76: 3100, 81: "many"},
                    bags={0: {"slots": "2589:20,,900002:1:1", "links": {3: self.GIRDLE}}, 1: {"item": 4496, "slots": ",2589:0"}},
                    bank={2: {"item": 4496, "slots": ","}, 1: {"slots": "2589:7"}})
        fas["chars"]["Ada Lovelace - Realm"].update(played=7200, quests={33: 0, 34: 1})
        ada = one(fas)
        self.assertEqual((ada.race, ada.resting, ada.guild, ada.ilvl, ada.gear, ada.spells, ada.reps, ada.quests),
                         ("Horde", True, "The Rookery", (17.5, 18), {6: self.GIRDLE}, {133, 1459}, {76: 3100}, {33, 34}))
        self.assertEqual(ada.record, {"XP": 100, "maxXP": 2000, "restXP": 300, "money": 5000, "zone": "Durotar", "subZone": "Razor Hill",
                                      "bindLocation": "Orgrimmar", "played": 7200})
        self.assertEqual([slot and (slot["id"], slot["count"], slot["quality"], slot["bound"], slot["link"]) for slot in ada.bags[0].slots],
                         [(2589, 20, 1, False, None), None, (900002, 1, 2, True, self.GIRDLE)])
        self.assertEqual([slot and slot["count"] for slot in ada.bags[1].slots], [None, 1])
        self.assertEqual(people.held(ada), {(2589, False): 28, (900002, True): 1})
        self.assertEqual(people.held(ada, bank=False), {(2589, False): 21, (900002, True): 1})
        self.assertEqual(sorted(ada.links()), [self.GIRDLE] * 2)
        shown = people.bags(ada, {4496: "Small Brown Pouch"})
        self.assertEqual([(bag["name"], bag["kind"], bag["slots"], bag["free"], bag["quality"]) for bag in shown["bags"]],
                         [("Backpack", "backpack", 3, 1, None), ("Small Brown Pouch", "bag", 2, 1, 1), *[(None, "empty", 0, 0, None)] * 3])
        self.assertEqual([(tab["name"], tab["kind"], tab["free"], tab["tab_id"]) for tab in shown["bank"]],
                         [("Bank", "bank", 0, 1), ("Small Brown Pouch", "bag", 2, 2)])

    def test_nobody_without_a_level_a_class_or_a_time(self):
        for level, change in ((0, {}), (61, {}), (20, {"at": 0}), (20, {"at": "x"})):
            self.assertEqual(people.read(saved(level=level, **change), {}, now=NOW), {})

    def test_the_other_addon_must_be_ten_minutes_later_to_count(self):
        theirs = {"level": 20, "class": "MAGE", "xpMax": 2000, "money": 1}
        for later, copper in ((people.SAME, 5000), (people.SAME + 1, 1)):
            person = one(saved(), {"chars": {"Ada Lovelace-Realm": {**theirs, "updated": NOW - 3600 + later}}})
            self.assertEqual(person.record["money"], copper)

    def test_deleted_in_altoholic(self):
        """Gone, unless they played since anybody was seen there. Somebody who is online has a time in the far future."""
        there = people.read(saved(), {}, now=NOW)
        at = there["Ada Lovelace"].at
        online = {"lastLogoutTimestamp": 5_000_000_000, "lastUpdate": at - people.SAME}
        for records, stays in (([], True), ([{"lastLogoutTimestamp": at - people.SAME}], False), ([{"lastLogoutTimestamp": at - people.SAME - 1}], True),
                               ([{"lastLogoutTimestamp": 5}, {"lastLogoutTimestamp": at}], False), ([online], False)):
            with self.subTest(records):
                self.assertEqual(bool(people.still_there(there, {"Ada Lovelace"}, records)), stays)
                self.assertEqual(people.still_there(there, set(), records), there)


class Rows(unittest.TestCase):
    """One row for everybody, from whoever saw them last."""

    @staticmethod
    def altoholic(**more):
        return {"name": "Ada Lovelace", "guid": None, "zone_at": NOW - 5000, "race": "Gnome", "played": 900, "known_spells": {133}, "copper": 1, **more}

    def joined(self, rows, fas, af=None):
        rows, known = people.joined(rows, people.read(fas, af or {}, now=NOW), now=NOW, with_spells=True)
        return rows, known

    def test_the_later_one_counts(self):
        """Every addon saves at the same logout, some seconds apart: the companion must be ten minutes later to count."""
        seen = NOW - 3600
        for at, source in ((seen - people.SAME - 1, "Companion"), (seen - people.SAME, "Altoholic"), (seen + 1, "Altoholic"), (None, "Companion")):
            with self.subTest(at and at - seen):
                (row,), known = self.joined([self.altoholic(zone_at=at)], saved())
                self.assertEqual((row["source"], row["copper"]), (source, 5000 if source == "Companion" else 1))
                self.assertEqual(known["Ada Lovelace"].newest, source == "Companion")

    def test_the_longest_time_played_stays(self):
        for played, longest in ((500, 900), (1500, 1500)):
            fas = saved()
            fas["chars"]["Ada Lovelace - Realm"]["played"] = played
            (row,), _known = self.joined([self.altoholic()], fas)
            self.assertEqual(row["played"], longest)

    def test_a_first_name_is_enough_when_only_one_has_it(self):
        fas = saved()
        (row,), known = self.joined([self.altoholic(name="Ada")], fas)
        self.assertEqual((row["name"], row["copper"], list(known)), ("Ada", 5000, ["Ada"]))
        fas["chars"].update(saved("Ada Byron")["chars"])
        rows, _known = self.joined([self.altoholic(name="Ada")], fas)
        self.assertEqual(sorted(row["name"] for row in rows), ["Ada", "Ada Byron", "Ada Lovelace"])

    def test_somebody_who_was_renamed_keeps_their_row(self):
        (row,), _known = self.joined([self.altoholic(name="Ada Byron", guid="Player-1-0001")], saved(guid="Player-1-0001"))
        self.assertEqual((row["name"], row["copper"], row["guid"]), ("Ada Byron", 5000, "Player-1-0001"))

    def test_alts_forever_only_knows_their_side(self):
        theirs = {"chars": {"Ada Lovelace-Realm": {"level": 21, "class": "MAGE", "updated": NOW, "xpMax": 2100, "faction": "Alliance"}}}
        (row,), _known = self.joined([self.altoholic()], {}, theirs)
        self.assertEqual((row["source"], row["level"], row["race"]), ("Alts Forever", 21, "Gnome"))

    def test_the_bank_of_alts_forever_begins_after_the_bags(self):
        layout = {0: {1: 2589020}, 5: {1: 2589005}, 6: {0: 4496, 1: 2589003, 3: 900002001}, 7: {1: 2589001}, -1: {1: 2589002}}
        person = one({}, {"chars": {"Ada": {"level": 21, "class": "MAGE", "updated": NOW, "xpMax": 2100, "bankAt": NOW, "layout": layout}}})
        self.assertEqual(sorted(person.bags), [0, 5, people.KEYRING])
        self.assertEqual(sorted(person.bank), [1, 2])
        self.assertEqual([slot and (slot["id"], slot["count"]) for slot in person.bank[1].slots], [(2589, 3), None, (900002, 1)])
        self.assertEqual(person.bank[1].item, 4496)


class Quests(unittest.TestCase):
    def progress(self, *counts, state=0):
        goals = {n: {"kind": "monster", "text": f"Wolf {n} slain: {have}/{need}", "have": have, "need": need} for n, (have, need) in enumerate(counts, 1)}
        return companion.quest_progress({"chars": {"Ada": {"quests": {50: state}, "objectives": {50: goals}}}})["Ada"][50]

    def test_a_quest_is_done_when_all_of_it_is(self):
        """Before 1.18.0 logging out turned "done" into "not yet", so the counts decide."""
        self.assertEqual(self.progress((8, 8), (3, 10)), 0)
        self.assertEqual(self.progress((8, 8), (10, 10)), 1)
        self.assertEqual(self.progress((8, 8), state=-1), -1)

    def test_raid_resets(self):
        now = time.time()
        rows = {"Molten Core": now + 3 * DAY, "Onyxia's Lair": now - 5, "Far off": now + 32 * DAY, "Zul'Gurub": "soon", 5: now + DAY}
        self.assertEqual(companion.lockouts({"chars": {"Ada": {"raidLockouts": rows}}}), {"Ada": {"Molten Core": now + 3 * DAY}})

    def test_the_level_after_a_logout_with_a_new_one(self):
        """Before 1.19.1 it was saved with the level before it. A level of long ago belongs to a namesake who was deleted."""
        for levels, level in (({21: {"at": NOW}}, 21), ({21: {"at": NOW - 100}, 22: {"at": NOW}}, 22), ({21: {"at": NOW - DAY}}, 20),
                              ({21: {"at": NOW + 1}}, 20), ({22: {"at": NOW}}, 20), ([], 20)):
            with self.subTest(levels):
                self.assertEqual(companion.level({"level": 20, "levels": levels, "seen": NOW}), level)

    def test_where_somebody_was(self):
        spot = {"map": 1429, "x": .25, "y": .5, "at": 1_790_000_000}
        inside = {"instance": "The Deadmines", "at": 1_790_000_000}

        def read(pos, outside=None):
            return companion.positions({"chars": {"Ada": {"pos": pos, "posOutside": outside}}}).get("Ada")
        for good in spot, {**spot, "x": 0}, {**spot, "x": 1, "y": 1}, {**spot, "instance": ""}:
            self.assertEqual(read(good), good)
        for bad in ({**spot, "map": 0}, {**spot, "map": "1429"}, {**spot, "x": 0, "y": 0}, {**spot, "x": 1.2}, {**spot, "y": None},
                    {**spot, "at": 0}, {**spot, "at": 10**11}, {**spot, "at": "x"}, {**spot, "instance": " "}):
            with self.subTest(bad):
                self.assertIsNone(read(bad))
        self.assertEqual(read(inside, spot), {**inside, "outside": spot})
        for outside in (None, {**spot, "map": 0}, {**spot, "instance": "The Stockade"}):
            self.assertEqual(read(inside, outside), inside)
        self.assertEqual(read(spot, spot), spot)

    def test_a_half_read_log_until_a_whole_one_follows(self):
        for partial, clean, marked in ((50, None, True), (50, 49, True), (50, 50, True), (50, 51, False), (0, None, False), (None, 40, False)):
            with self.subTest(partial=partial, clean=clean):
                self.assertEqual(companion.partial_quest_logs({"chars": {"Ada": {"questsPartial": partial, "questsAt": clean}}}),
                                 {"Ada": partial} if marked else {})


class Spots(unittest.TestCase):
    ROW = {"kind": "object", "map": 1429, "at": 1_790_000_000, "item": 2589, "x": .25, "y": .5}

    def spots(self, qid=33, **change):
        return companion.quest_spots({"questSpots": {qid: {1: {**self.ROW, **change}}}})

    def test_a_place_is_kept_in_percent(self):
        self.assertEqual(self.spots(), {33: [({"kind": "object", "zone": 1429, "x": 25.0, "y": 50.0}, 2589)]})
        self.assertEqual(self.spots(kind="start", item=None, x=1)[33][0][0]["x"], 100)
        self.assertTrue(self.spots(x=0))

    def test_what_cannot_be_a_place(self):
        for change in (dict(kind="other"), dict(map=0), dict(map="1429"), dict(at=0), dict(at=10**11), dict(item=0), dict(item="2589"),
                       dict(kind="start"), dict(x=1.01), dict(y=-.1), dict(x=None), dict(x=0, y=0), dict(qid=0), dict(qid="33")):
            with self.subTest(change):
                self.assertEqual(self.spots(**change), {})


if __name__ == "__main__":
    unittest.main()
