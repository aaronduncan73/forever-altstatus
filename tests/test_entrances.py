import unittest

from forever_app.maps import outdoor


class EntrancesTest(unittest.TestCase):
    def test_barrow_deeps_winterspring(self):
        found = outdoor.entrances(None, None, "Barrow Deeps")
        self.assertIn(1452, [m for m, _s, _src in found])

    def test_unknown_instance(self):
        self.assertEqual(outdoor.entrances(None, None, "Nowhere Keep"), [])


if __name__ == "__main__":
    unittest.main()
