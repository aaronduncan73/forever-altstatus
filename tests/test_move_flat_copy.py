"""tools/Move-FlatCopy.ps1, run for real on a small invented project."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1]/"tools/Move-FlatCopy.ps1"
SHELLS = [found for found in map(shutil.which, ("pwsh", "powershell")) if found]
WORKS = 'import sys\nimport helper\nprint("a table")\nsys.exit(0)\n'


def git(folder, *words):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false",
                    *words], check=True, capture_output=True)


@unittest.skipUnless(SHELLS, "PowerShell isn't installed")
class MoveFlatCopyTests(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.root = Path(place.name).resolve()
        self.project, self.flat = self.root/"my clone", self.root/"my tools"
        self.project.mkdir()
        git(self.project, "init", "-q", "-b", "main")
        self.write(self.project, {"altstatus.py": WORKS, "altgui.py": "", "mainwindow.py": "", "helper.py": "OLD = 1\n",
                                  "gone.py": "GONE = 1\n", "mended.py": "A = 1\n", ".gitignore": "settings.json\ngear-roles.json\n*.bak\n__pycache__/\n",
                                  "safefile.py": (SCRIPT.parents[1]/"safefile.py").read_text(encoding="utf-8"), "errlog.py": ""})
        self.commit()
        shutil.copytree(self.project, self.flat, ignore=shutil.ignore_patterns(".git*"))
        (self.project/"gone.py").unlink()
        self.write(self.project, {"helper.py": "NEW = 1\n", "inner/moved.py": "GONE = 1\n"})
        self.commit()
        # A flat copy as people have them: Windows line endings, files of their own, an edit, a backup.
        (self.flat/"helper.py").write_bytes(b"OLD = 1\r\n")
        self.write(self.flat, {"settings.json": '{"a": 1}', "mine [1].py": "import altstatus\n", "icons/a.png": "x",
                               "mended.py": "A = 2\n", "_backup-1/helper.py": "B = 1\n", "__pycache__/x.pyc": "x",
                               "icons/both.png": "old", "gear-roles.json": '{"Ann": "old", "Bob": "tank"}'})
        self.write(self.project, {"icons/both.png": "new", "gear-roles.json": '{"Ann": "new"}', "loose.txt": "x"})

    def write(self, folder, files):
        for name, text in files.items():
            (folder/name).parent.mkdir(parents=True, exist_ok=True)
            (folder/name).write_text(text, encoding="utf-8", newline="\n")

    def commit(self):
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "x")

    def move(self, *words, shell=SHELLS[0] if SHELLS else "", into=True, **options):
        return subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Folder", str(self.flat),
                               *(["-Into", str(self.project)] if into else []), *words], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120, **options)

    def everything(self, folder):
        return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}

    def check(self, shell):
        before, commit = self.everything(self.flat), self.git_says("rev-parse", "HEAD")
        done = self.move("-Yes", shell=shell, cwd=self.flat)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        aside, = self.root.glob("my tools-set-aside-*")
        self.assertEqual(self.everything(aside), before)
        self.assertFalse(self.flat.exists())
        read = {name: (self.project/name).read_text() for name in ("helper.py", "mended.py", "icons/both.png", "settings.json")}
        self.assertEqual(read, {"helper.py": "NEW = 1\n", "mended.py": "A = 1\n", "icons/both.png": "new", "settings.json": '{"a": 1}'})
        self.assertEqual(json.loads((self.project/"gear-roles.json").read_text()), {"Ann": "new", "Bob": "tank"})
        self.assertTrue((self.project/"mine [1].py").exists() and (self.project/"icons/a.png").exists())
        self.assertFalse((self.project/"gone.py").exists() or (self.project/"_backup-1").exists())
        self.assertIn("mended.py", done.stdout.split("Project files that you changed")[1])
        self.assertIn("icons/both.png", done.stdout.split("In both, but different")[1])
        # What was brought is quiet. What was there before is still reported.
        self.assertEqual(self.git_says("status", "--porcelain", "-uall").split("\n"), ["?? icons/both.png", "?? loose.txt"])
        self.assertEqual(self.git_says("rev-parse", "HEAD"), commit)

    def git_says(self, *words):
        return subprocess.run(["git", "-C", str(self.project), *words], capture_output=True, text=True, check=True).stdout.strip()

    def test_what_is_yours_goes_into_the_clone_and_the_folder_steps_aside(self):
        self.check(SHELLS[0])

    @unittest.skipUnless(len(SHELLS) > 1, "Only one PowerShell is installed")
    def test_the_same_in_the_other_powershell(self):
        self.check(SHELLS[1])

    def unchanged(self, *words, **options):
        before = self.everything(self.root)
        done = self.move(*words, **options)
        after = self.everything(self.root)
        self.assertEqual(after, before, done.stdout + done.stderr)
        return done

    def test_a_plan_changes_nothing(self):
        done = self.unchanged("-PlanOnly")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("settings.json", done.stdout)

    def test_no_as_the_answer_changes_nothing(self):
        self.assertIn("Nothing has changed", self.unchanged(input="n\n").stdout)

    def test_a_clone_that_does_not_work_keeps_the_folder_and_a_second_run_finishes(self):
        self.write(self.project, {"altstatus.py": "raise SystemExit('broken')\n"})
        before = self.everything(self.flat)
        self.assertNotEqual(self.move("-Yes").returncode, 0)
        self.assertEqual(self.everything(self.flat), before)
        self.write(self.project, {"altstatus.py": WORKS})
        again = self.move("-Yes")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertFalse(self.flat.exists())

    def test_a_folder_that_is_no_clone_is_refused(self):
        shutil.copytree(self.flat, self.root/"other")
        done = self.unchanged("-Yes", "-Into", str(self.root/"other"), into=False)
        self.assertNotEqual(done.returncode, 0)

    def test_another_folder_is_refused(self):
        (self.flat/"altgui.py").unlink()
        self.assertNotEqual(self.unchanged("-Yes").returncode, 0)


if __name__ == "__main__":
    unittest.main()
