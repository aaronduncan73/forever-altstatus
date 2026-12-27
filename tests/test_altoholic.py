from pathlib import Path
import tempfile
import unittest

from forever_app.start import companion


class Altoholic(unittest.TestCase):
    def test_only_with_all_its_parts(self):
        with tempfile.TemporaryDirectory() as folder:
            sv = Path(folder) / "WTF/Account/Ada/SavedVariables"
            self.assertFalse(companion.altoholic(sv))
            for name in companion.ALTOHOLIC:
                self.assertFalse(companion.altoholic(sv))
                addon = Path(folder) / "Interface/AddOns" / name
                addon.mkdir(parents=True)
                (addon / (name + ".toc")).write_text("## Version: 1.60")
            self.assertTrue(companion.altoholic(sv))


if __name__ == "__main__":
    unittest.main()
