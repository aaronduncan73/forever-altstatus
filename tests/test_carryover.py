import os
import tempfile
import unittest

from forever_app.start import carryover


class CarryOverTest(unittest.TestCase):
    def test_copies_only_the_users_things(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            for name, text in (("altstatus-settings.json", "{}"), ("dungeon-notes.json", "{}"),
                               ("altgui.py", "program")):
                with open(os.path.join(old, name), "w") as f:
                    f.write(text)
            os.makedirs(os.path.join(old, "dungeon-maps"))
            with open(os.path.join(old, "dungeon-maps", "onyxia-s-lair.png"), "w") as f:
                f.write("x")
            with open(os.path.join(new, "dungeon-notes.json"), "w") as f:
                f.write("new")
            self.assertEqual(carryover.found(old),
                             ["altstatus-settings.json", "dungeon-notes.json", "dungeon-maps"])
            done = carryover.carry_over(old, new)
            self.assertEqual(len(done), 3)
            self.assertFalse(os.path.exists(os.path.join(new, "altgui.py")))
            with open(os.path.join(new, "dungeon-notes.json")) as f:
                self.assertEqual(f.read(), "{}")
            self.assertTrue(os.path.isfile(os.path.join(new, "dungeon-maps", "onyxia-s-lair.png")))
            self.assertEqual(carryover.carry_over(new, new), [])


if __name__ == "__main__":
    unittest.main()
