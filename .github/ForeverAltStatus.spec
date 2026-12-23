# PyInstaller build of the Windows download: two programs sharing one folder.
#   Forever Alt Status.exe  the window, no console (double-click it)
#   altstatus-cmdline.exe   the same program for a command prompt: the console
#                           table, CSV/JSON and auction prices; no options opens
#                           the window, like the other one
# Built by .github/workflows/release.yml:  pyinstaller --noconfirm .github/ForeverAltStatus.spec
import os

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
ICON = os.path.join(ROOT, "ForeverAltStatus.ico")


def modules():
    """Every module of the program. Many are imported inside functions or by
    name, which PyInstaller can miss, so all of them are named here."""
    folders = [ROOT] + [folder for package in ("forever_altstatus", "forever_ui")
                        for folder, _inside, _files in os.walk(os.path.join(ROOT, package))]
    for folder in folders:
        package = os.path.relpath(folder, ROOT).split(os.sep) if folder != ROOT else []
        for name in os.listdir(folder):
            stem, kind = os.path.splitext(name)
            if kind == ".py":
                yield ".".join(package + [stem] * (stem != "__init__"))


HIDDEN = sorted(modules()) + ["PIL._tkinter_finder"]    # Pillow pictures in tkinter (not found by itself)


def analyse(script):
    return Analysis([os.path.join(ROOT, script)], pathex=[ROOT], hiddenimports=HIDDEN)


window = analyse("Forever Alt Status.pyw")
console = analyse("altstatus.py")

window_exe = EXE(PYZ(window.pure), window.scripts, [], exclude_binaries=True,
                 name="Forever Alt Status", icon=ICON, console=False)
console_exe = EXE(PYZ(console.pure), console.scripts, [], exclude_binaries=True,
                  name="altstatus-cmdline", icon=ICON, console=True)

COLLECT(window_exe, window.binaries, window.datas,
        console_exe, console.binaries, console.datas,
        name="Forever Alt Status")
