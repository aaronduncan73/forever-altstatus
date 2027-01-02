"""The companion addon is also handed out by itself, so its folder carries every licence that it needs."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addon/ForeverAltStatus"
COPIES = {"LICENSE.txt": "LICENSE", "LICENSE-GPL-3.0.txt": "data/legacy/LICENSE", "LICENSE-GPL-2.0.txt": "data/atlasloot/LICENSE"}


class Licences(unittest.TestCase):
    def test_copies_are_the_same(self):
        for name, source in COPIES.items():
            self.assertEqual((ADDON / name).read_text(encoding="utf-8"), (ROOT / source).read_text(encoding="utf-8"), name)

    def test_the_notice_names_each_list_from_elsewhere(self):
        notice = (ADDON / "NOTICE.txt").read_text(encoding="utf-8")
        for path in ADDON.glob("*.lua"):
            head = "".join(path.read_text(encoding="utf-8").splitlines()[:3])
            self.assertEqual("GPL" in head, path.name in notice, path.name)
        for name in COPIES:
            self.assertIn(name, notice)


if __name__ == "__main__":
    unittest.main()
