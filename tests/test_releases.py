"""What stops a bad release: numbers that disagree, a check that fails without a word, a check that nobody runs, a file that is missing."""
import contextlib
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from forever_app.window import theme
from tools import check, release_notes, whole

ROOT = Path(__file__).resolve().parents[1]
FINE = ("1.18.0", "1.17.0", "v1.87.0")


def workflow(name):
    return (ROOT/".github/workflows"/name).read_text(encoding="utf-8")


def jobs(text):
    """{job: its text}"""
    parts = re.split(r"^  ([\w-]+):\n", text.split("\njobs:\n")[1], flags=re.M)
    return dict(zip(parts[1::2], parts[2::2]))


def quietly(work, *words):
    """(what `work` returned, what it printed) with these words on its command line."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), patch.object(sys, "argv", ["tool", *words]):
        return work(), said.getvalue()


class Numbers(unittest.TestCase):
    def wrong(self, tag="v1.88.0", version="1.88.0", notes=None, addon=FINE):
        return list(release_notes.disagreements(tag, version, {"1.88.0": "- New."} if notes is None else notes, addon))

    def test_a_release_whose_numbers_agree(self):
        self.assertEqual(self.wrong(), [])
        self.assertEqual(self.wrong(tag="", notes={"Unreleased": "- Later.", "1.88.0": "- New."}), [])     # between two releases

    def test_each_disagreement_is_named(self):
        for change, words in (({"tag": "v1.89.0"}, "tag is v1.89.0"), ({"version": "1.87.0"}, "program is version 1.87.0"),
                              ({"notes": {"1.88.0": ""}}, "says nothing about 1.88.0"), ({"notes": {}}, "says nothing about 1.88.0"),
                              ({"notes": {"Unreleased": "- Late.", "1.88.0": "- New."}}, "under Unreleased"),
                              ({"addon": ("1.18.0", "1.18.0", "v1.87.0")}, "still version 1.18.0")):
            self.assertIn(words, " ".join(self.wrong(**change)))
        self.assertEqual(self.wrong(addon=("1.18.0", "1.18.0", "")), [])            # the addon hasn't changed

    def test_the_project_as_it_is(self):
        code, said = quietly(release_notes.main)
        self.assertEqual((code, theme.VERSION in said), (0, True), said)
        code, said = quietly(release_notes.main, "v0.0.1")
        self.assertEqual((code, "tag is v0.0.1" in said), (1, True), said)

    def test_the_notes(self):
        found = release_notes.sections("# What's new\n\n## Unreleased\n\n- Later.\n\n## 1.88.0 (today)\n\n- New.\n\n- Newer.\n\n## 1.87.0\n- Old.\n")
        self.assertEqual(found, {"Unreleased": "- Later.", "1.88.0": "- New.\n\n- Newer.", "1.87.0": "- Old."})
        self.assertEqual(release_notes.HEAD.split("\n\n")[-2], "### Updates")


class Checks(unittest.TestCase):
    def outcome(self, *checks, only=(), online=""):
        with patch.object(check, "quick_checks", return_value=checks), patch.dict(check.os.environ, {"CI": online}):
            return quietly(check.main, "--quick", *only)

    def test_one_that_fails_without_a_word_still_fails(self):
        code, said = self.outcome(("Fine", [sys.executable, "-c", ""], None), ("Crash", [sys.executable, "-c", "raise SystemExit(3)"], None))
        self.assertEqual(code, 1)
        self.assertIn("ended with 3", said)
        self.assertIn("1 failed.", said)

    def test_one_that_could_not_run(self):
        checks = ("Fine", [sys.executable, "-c", ""], None), ("Companion", None, "Lua 5.1")
        self.assertEqual(self.outcome(*checks)[0], 0)
        self.assertEqual(self.outcome(*checks, online="true")[0], 1)
        self.assertEqual(self.outcome(*checks, only=("--only", "Companion"))[0], 1)
        self.assertEqual(self.outcome(*checks, only=("--only", "Fine"), online="true")[0], 0)

    def test_no_data_check_is_left_out(self):
        texts = {path.stem: path.read_text(encoding="utf-8") for path in (ROOT/"tools").glob("make_*.py")}
        needs_a_source = re.compile(r'add_argument\("source"(?!, nargs="\?")')
        self.assertEqual({name for name, text in texts.items() if '"--check"' in text and not needs_a_source.search(text)},
                         set(check.DATA))

    def test_every_push_and_every_release_runs_them(self):
        self.assertIn("tools/check.py --quick --base", workflow("maintainability.yml"))
        release = jobs(workflow("release.yml"))
        self.assertIn("tools/release_notes.py", release.pop("numbers"))
        self.assertIn('--only "Bundled data"', release["build"])
        self.assertIn('--only "Companion addon"', release["companion"])
        for name, job in release.items():
            self.assertIn("needs: [" if name == "publish" else "needs: numbers\n", job, name)
            self.assertEqual("CLICK_SEED: " in job, name.endswith("-tests"), name)
        for name, download in ("build", "ForeverAltStatus-portable.zip"), ("mac", '"dist/Forever Alt Status.app"'):
            self.assertIn("tools/whole.py", release[name])
            self.assertIn("tools/smoke_package.py " + download, release[name])          # what players get, not a part of it


    def test_every_download_is_kept_checked_and_published(self):
        release = jobs(workflow("release.yml"))
        listed = re.search(r"\$files = (.*)", release["build"])[1]
        for name in ("ForeverAltStatus-Setup.exe", "ForeverAltStatus-portable.zip", "ForeverAltStatus-Addon.zip"):
            self.assertIn(f"'{name}'", listed)
            self.assertIn(f"            {name}\n", release["build"].split("actions/upload-artifact")[1])
            self.assertIn(f"            {name}\n", release["publish"])
            self.assertIn(f"`{name}`", (ROOT/"docs/releasing.md").read_text(encoding="utf-8"))


class Whole(unittest.TestCase):
    def test_a_file_that_is_missing_or_cut_short(self):
        with tempfile.TemporaryDirectory() as folder:
            project, download = Path(folder)/"project", Path(folder)/"download"
            for root in (project, download):
                (root/"data/legacy").mkdir(parents=True)
                (root/"addon").mkdir()
                for name in ("data/legacy/LICENSE", "data/legacy/legacy.json", "addon/a.lua", "CHANGELOG.md"):
                    (root/name).write_text(name, encoding="utf-8")
            self.assertEqual(whole.missing(download, project), [])
            (download/"data/legacy/LICENSE").unlink()
            (download/"addon/a.lua").write_text("", encoding="utf-8")
            self.assertEqual(whole.missing(download, project), ["addon/a.lua", "data/legacy/LICENSE"])

    def test_what_comes_from_others_has_its_licence(self):
        ours = {"citystreets", "routes", "example"}                         # our own walks and characters
        from_openmap = {"landmask", "terrain", "zoneborders"}               # its licence is in data/openmap
        for folder in (ROOT/"data").iterdir():
            if folder.name not in ours | from_openmap:
                self.assertTrue(any(re.match("licen[cs]e", file.name, re.I) for file in folder.iterdir()), folder.name)


if __name__ == "__main__":
    unittest.main()
