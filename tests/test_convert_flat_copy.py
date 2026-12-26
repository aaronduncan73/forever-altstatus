"""tools/Convert-FlatCopy.ps1, run for real on a small invented project."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1]/"tools/Convert-FlatCopy.ps1"
SHELLS = [found for found in map(shutil.which, ("pwsh", "powershell")) if found]
WORKS = 'import sys\nimport helper\nprint("a table")\nsys.exit(0)\n'


def git(folder, *words):
    subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false",
                    *words], check=True, capture_output=True)


@unittest.skipUnless(SHELLS, "PowerShell isn't installed")
class ConvertFlatCopyTests(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(place.cleanup)
        self.root = Path(place.name).resolve()
        self.project, self.flat = self.root/"project", self.root/"my tools"
        self.project.mkdir()
        git(self.project, "init", "-q", "-b", "main")
        self.write(self.project, {"altstatus.py": WORKS, "altgui.py": "", "mainwindow.py": "", "helper.py": "OLD = 1\n",
                                  "gone.py": "GONE = 1\n", "mended.py": "A = 1\n", ".gitignore": "settings.json\n"})
        self.commit()
        shutil.copytree(self.project, self.flat, ignore=shutil.ignore_patterns(".git*"))
        (self.project/"gone.py").unlink()
        self.write(self.project, {"helper.py": "NEW = 1\n", "inner/moved.py": "GONE = 1\n"})
        self.commit()
        # A flat copy as people have them: Windows line endings, files of their own, an edit, a backup.
        (self.flat/"helper.py").write_bytes(b"OLD = 1\r\n")
        self.write(self.flat, {"settings.json": '{"a": 1}', "mine [1].py": "import altstatus\n", "icons/a.png": "x",
                               "mended.py": "A = 2\n", "_backup-1/helper.py": "B = 1\n", "__pycache__/x.pyc": "x"})

    def write(self, folder, files):
        for name, text in files.items():
            (folder/name).parent.mkdir(parents=True, exist_ok=True)
            (folder/name).write_text(text, encoding="utf-8", newline="\n")

    def commit(self):
        git(self.project, "add", "-A")
        git(self.project, "commit", "-q", "-m", "x")

    def convert(self, *words, shell=SHELLS[0] if SHELLS else "", **options):
        return subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Folder", str(self.flat),
                               "-From", str(self.project), *words], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120, **options)

    def everything(self, folder):
        return {str(path.relative_to(folder)): path.read_bytes() for path in folder.rglob("*") if path.is_file()}

    def test_the_clone_takes_the_place_and_keeps_what_is_yours(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                before = self.everything(self.flat)
                done = self.convert("-Yes", shell=shell, cwd=self.flat)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                kept, = self.root.glob("my tools-before-clone-*")
                self.assertEqual(self.everything(kept), before)
                self.assertEqual((self.flat/"helper.py").read_text(), "NEW = 1\n")
                self.assertEqual((self.flat/"mended.py").read_text(), "A = 1\n")
                self.assertEqual((self.flat/"settings.json").read_text(), '{"a": 1}')
                self.assertTrue((self.flat/"mine [1].py").exists() and (self.flat/"icons/a.png").exists())
                self.assertFalse((self.flat/"gone.py").exists() or (self.flat/"_backup-1").exists())
                self.assertIn("mended.py", done.stdout.split("Project files that you changed")[1])
                status = subprocess.run(["git", "-C", str(self.flat), "status", "--porcelain"], capture_output=True, text=True)
                self.assertNotIn("mine", status.stdout)
                self.assertNotIn("icons", status.stdout)
                # The next run on the same folder is an update.
                self.write(self.project, {"later.py": f"SHELL = {SHELLS.index(shell)}\n"})
                self.commit()
                again = self.convert(shell=shell)
                self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
                self.assertTrue((self.flat/"later.py").exists())
                shutil.rmtree(self.flat, onerror=lambda remove, path, _why: (os.chmod(path, 0o700), remove(path)))
                kept.rename(self.flat)

    def unchanged(self, *words, **options):
        before = self.everything(self.root)
        done = self.convert(*words, **options)
        after = self.everything(self.root)
        self.assertEqual(after, before, done.stdout + done.stderr)
        return done

    def test_a_plan_changes_nothing(self):
        done = self.unchanged("-PlanOnly")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("settings.json", done.stdout)

    def test_no_as_the_answer_changes_nothing(self):
        self.assertIn("Nothing has changed", self.unchanged(input="n\n").stdout)

    def test_a_clone_that_does_not_work_changes_nothing(self):
        self.write(self.project, {"altstatus.py": "raise SystemExit('broken')\n"})
        self.commit()
        self.assertNotEqual(self.unchanged("-Yes").returncode, 0)

    def test_another_folder_is_refused(self):
        (self.flat/"altgui.py").unlink()
        self.assertNotEqual(self.unchanged("-Yes").returncode, 0)


if __name__ == "__main__":
    unittest.main()
