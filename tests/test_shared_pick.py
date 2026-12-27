"""Character focus is a stable identity. Local filters never choose an owner."""
import unittest

from forever_app.saved import identity


class SharedPick(unittest.TestCase):
    def setUp(self):
        self.roster = {"Ada": {"name": "Ada Lovelace", "guid": "Player-1"},
                       "Bram": {"name": "Bram", "guid": "Player-2"}}

    def pick(self, key, current=None, everyone=None, shown=None):
        return identity.shared_pick(self.roster, key, self.roster if shown is None else shown,
                                    current, everyone)

    def test_current_key_follows_renamed_display_label(self):
        key = identity.key(self.roster, "Ada")
        self.roster["Ada Lovelace"] = self.roster.pop("Ada")
        self.roster["Ada"] = {"name": "Ada", "guid": "Player-3"}
        self.assertEqual(self.pick(key, "Bram"), "Ada Lovelace")
        self.assertIsNone(self.pick(key, "Bram", shown=["Ada", "Bram"]))

    def test_everyone_is_local(self):
        key = identity.key(self.roster, "Bram")
        for group in ("Everyone", "Everyone shown"):
            self.assertIsNone(self.pick(key, group, group))
            self.assertEqual(self.pick(key, "Ada", group), "Bram")
        self.assertEqual(self.pick(key), "Bram")

    def test_filtered_missing_and_empty_rosters_do_not_replace_choice(self):
        self.assertIsNone(self.pick("Player-1", "Bram", shown=["Bram"]))
        self.assertIsNone(self.pick("Player-1", shown=[]))
        self.assertIsNone(self.pick("Player-9"))
        self.assertIsNone(self.pick(None))
        self.assertEqual(self.pick("Player-1"), "Ada")

    def test_provisional_key_resolves_after_first_guid(self):
        self.roster["Ada"]["guid"] = None
        key = identity.key(self.roster, "Ada")
        self.roster["Ada"]["guid"] = "Player-1"
        self.assertEqual(identity.key(self.roster, self.pick(key)), "Player-1")
