from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import companion


class RequiredAddon(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.sv = Path(temp.name) / "WTF/Account/Ada/SavedVariables"
        self.sv.mkdir(parents=True)
        self.base = Path(companion.addons_dir(self.sv, existing=False))
        self.base.mkdir(parents=True)

    def check(self, state, word=""):
        with patch("socket.socket", side_effect=AssertionError("offline check")):
            result = companion.altoholic(self.sv)
        self.assertEqual(result["state"], state)
        self.assertIn("log each character in and out" if state == "empty" else str(self.base), result["hint"])
        self.assertIn(word, result["message"])

    def test_layout(self):
        self.check("missing")
        (self.base / "Altoholic-main/Altoholic").mkdir(parents=True)
        self.check("missing", "one folder too deep, in Altoholic-main")
        (self.base / "Altoholic-1.60").mkdir()
        self.check("missing", "the folder Altoholic-1.60 has to be called Altoholic")
        (self.base / "Altoholic.zip").touch()
        self.check("missing", "Altoholic.zip still has to be unzipped")
        self.assertFalse((self.base / "Altoholic").exists())

    def test_modules_and_data(self):
        for name in companion.REQUIRED:
            path = self.base / name
            path.mkdir()
            (path / (name + ".toc")).write_text("## Version: 1.60")
        self.check("empty")
        (self.sv / "DataStore_Characters.lua").touch()
        self.check("empty")
        (self.sv / "DataStore_Characters.lua").write_text("DataStore_Characters_Info = {{name='Ada'}}")
        self.check("installed")
        (self.base / "DataStore_Mails/DataStore_Mails.toc").unlink()
        self.check("partial", "DataStore_Mails is missing")
        with patch.object(companion, "version", side_effect=PermissionError):
            self.check("unreadable")
        with patch.object(companion, "_linked", side_effect=lambda p: Path(p).name == "Altoholic"):
            self.check("linked", "Its folder Altoholic is a link")
