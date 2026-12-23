"""Windows packaging contract, including both app launchers."""
import re
import unittest
from pathlib import Path

import theme


ROOT = Path(__file__).resolve().parents[1]


def contents(relative):
    return (ROOT / relative).read_text(encoding="utf-8")


class WindowsIdentityTests(unittest.TestCase):
    def test_installer_uses_runtime_id_on_both_app_shortcuts(self):
        workflow = contents(".github/workflows/release.yml")
        self.assertIn('$appId = (python -c "import theme; print(theme.APP_USER_MODEL_ID)").Trim()', workflow)
        self.assertIn('"/DAppUserModelID=$appId"', workflow)
        script = contents(".github/installer.iss")
        self.assertIn("#ifndef AppUserModelID", script)
        section = script.split("[Icons]")[1].split("[Run]")[0]
        links = [line for line in section.splitlines() if line.startswith("Name:")]
        apps = [line for line in links if "{uninstallexe}" not in line]
        self.assertEqual(len(apps), 2)
        for place, task in (("group", "startmenuicon"), ("userdesktop", "desktopicon")):
            row, = (line for line in apps if line.startswith('Name: "{' + place + '}'))
            target = r'"{app}\Forever Alt Status.exe"'
            self.assertIn('; Filename: ' + target, row)
            self.assertIn('; IconFilename: ' + target, row)
            self.assertIn('AppUserModelID: "{#AppUserModelID}"', row)
            self.assertIn("Tasks: " + task, row)
        self.assertFalse(any("AppUserModelID:" in line for line in links if "{uninstallexe}" in line))

    def test_source_and_installed_ids_are_distinct_and_stable(self):
        self.assertEqual(theme.APP_USER_MODEL_ID, "ForeverAltStatus.Window")
        self.assertNotEqual(theme.SOURCE_APP_USER_MODEL_ID, theme.APP_USER_MODEL_ID)
        for value in (theme.APP_USER_MODEL_ID, theme.SOURCE_APP_USER_MODEL_ID):
            self.assertLessEqual(len(value), 128)
            self.assertRegex(value, r"^[A-Za-z0-9.]+$")

    def test_identity_precedes_both_tk_roots(self):
        gui, first = contents("altgui.py"), contents("accountchoice.py")
        for name, start in (("run", first.split("class FirstRun", 1)[1].split("def run(", 1)[1].split("\n    def ", 1)[0]),
                            ("launch", gui.split("def launch(", 1)[1])):
            body = start.split("\ndef ", 1)[0]
            self.assertLess(body.index("set_windows_app_id()"), body.index("tk.Tk()"))
            if name == "launch":
                call = body.index("create_window(root, sv_dir, session)")
                self.assertLess(body.index("tk.Tk()"), call)
                self.assertLess(call, body.index("root.mainloop()"))
                body = gui.split("def create_window(", 1)[1].split("\ndef ", 1)[0]
                self.assertLess(body.index("root.iconphoto("), body.index("_build_window("))
            self.assertIn("root.iconphoto(True, root.app_icon)", body)
        self.assertRegex(first, r"theme.APP_USER_MODEL_ID if getattr\(sys, .frozen., False\)"
                              r"\s+else theme.SOURCE_APP_USER_MODEL_ID")

    def test_both_binaries_use_the_generated_crest(self):
        spec = contents(".github/ForeverAltStatus.spec")
        self.assertIn('ICON = os.path.join(ROOT, "ForeverAltStatus.ico")', spec)
        self.assertEqual(len(re.findall(r"\bicon=ICON\b", spec)), 3)      # and the Mac app
        workflow = contents(".github/workflows/release.yml")
        self.assertLess(workflow.index("theme.write_ico('ForeverAltStatus.ico')"),
                        workflow.index("pyinstaller --noconfirm"))

    def test_source_launcher_uses_a_separate_link_and_local_crest(self):
        helper = contents("Install-Shortcut.ps1")
        self.assertIn('Join-Path $_ "$name (Source).lnk"', helper)
        self.assertIn("print(theme.SOURCE_APP_USER_MODEL_ID)", helper)
        self.assertIn("[ForeverShortcut]::SetAppId($link, $appId.Trim())", helper)
        self.assertIn("Join-Path $env:LOCALAPPDATA", helper)
        self.assertIn('$shortcut.IconLocation = "$icon,0"', helper)
        self.assertIn("'pyw.exe', 'pythonw.exe'", helper)
