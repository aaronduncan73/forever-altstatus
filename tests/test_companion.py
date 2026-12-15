import os
import tempfile
import unittest
from unittest.mock import patch

import companion


def toc(folder, ver):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, companion.NAME + ".toc"), "w") as f:
        f.write("## Interface: 16001\n## Version: %s\n" % ver)
    with open(os.path.join(folder, companion.NAME + ".lua"), "w") as f:
        f.write("-- " + ver)


class CompanionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.sv = os.path.join(root, "_forever_", "WTF", "Account", "ACC", "SavedVariables")
        os.makedirs(self.sv)
        self.addons = os.path.join(root, "_forever_", "Interface", "AddOns")
        os.makedirs(self.addons)
        self.bundle = os.path.join(root, "app", "addon", companion.NAME)
        toc(self.bundle, "1.3.10")

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_then_install(self):
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "missing")
        after = companion.install(self.sv, self.bundle)
        self.assertEqual(after["state"], "same")
        self.assertEqual(after["installed"], "1.3.10")

    def test_older_compares_numbers(self):
        toc(os.path.join(self.addons, companion.NAME), "1.3.9")
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "older")
        toc(os.path.join(self.addons, companion.NAME), "1.4.0")
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "newer")

    def test_install_keeps_other_files(self):
        target = os.path.join(self.addons, companion.NAME)
        toc(target, "1.0.0")
        open(os.path.join(target, "extra.txt"), "w").close()
        companion.install(self.sv, self.bundle)
        self.assertTrue(os.path.exists(os.path.join(target, "extra.txt")))

    def test_failed_lua_copy_leaves_update_available(self):
        target = os.path.join(self.addons, companion.NAME)
        toc(target, "1.0.0")
        with open(os.path.join(self.bundle, "LegacyIDs.lua"), "w") as f:
            f.write("-- data")
        copy = companion.shutil.copy2

        def fail_last(source, destination):
            if source.endswith("LegacyIDs.lua"):
                raise PermissionError("Access denied")
            return copy(source, destination)

        with patch.object(companion.shutil, "copy2", side_effect=fail_last):
            with self.assertRaises(PermissionError):
                companion.install(self.sv, self.bundle)
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "older")
        self.assertEqual(companion.install(self.sv, self.bundle)["state"], "same")

    def test_no_game_folder(self):
        os.rmdir(self.addons)
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "no-game")
        with self.assertRaises(ValueError):
            companion.install(self.sv, self.bundle)

    @unittest.skipUnless(hasattr(os, "symlink"), "no symlinks")
    def test_linked_copy_left_alone(self):
        dev = os.path.join(self.tmp.name, "dev", companion.NAME)
        toc(dev, "0.1")
        os.symlink(dev, os.path.join(self.addons, companion.NAME))
        self.assertEqual(companion.status(self.sv, self.bundle)["state"], "linked")
        with self.assertRaises(ValueError):
            companion.install(self.sv, self.bundle)

    def test_real_bundle_has_a_version(self):
        self.assertTrue(companion.version(companion.bundled_dir()))


if __name__ == "__main__":
    unittest.main()
