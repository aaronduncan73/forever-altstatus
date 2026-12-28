# PyInstaller build of the downloads: two programs sharing one folder, which on a Mac
# is the inside of "Forever Alt Status.app" (names without .exe).
#   Forever Alt Status.exe  the window, no console (double-click it)
#   altstatus-cmdline.exe   the same program for a command prompt: the console
#                           table, CSV/JSON and auction prices; no options opens
#                           the window, like the other one
# Built by .github/workflows/release.yml:  pyinstaller --noconfirm .github/ForeverAltStatus.spec
import os
import sys

ROOT = os.path.abspath(os.path.join(SPECPATH, os.pardir))
ICON = os.path.join(ROOT, "ForeverAltStatus.ico")


def modules():
    """Every module of the program. Many are imported inside functions or by
    name, which PyInstaller can miss, so all of them are named here."""
    folders = [ROOT] + [folder for package in ("forever_altstatus", "forever_app", "forever_ui")
                        for folder, _inside, _files in os.walk(os.path.join(ROOT, package))]
    for folder in folders:
        package = os.path.relpath(folder, ROOT).split(os.sep) if folder != ROOT else []
        for name in os.listdir(folder):
            stem, kind = os.path.splitext(name)
            if kind == ".py":
                yield ".".join(package + [stem] * (stem != "__init__"))


HIDDEN = sorted(modules()) + ["PIL._tkinter_finder"]    # Pillow pictures in tkinter (not found by itself)


MAC = sys.platform == "darwin"
CHIPS = "universal2" if MAC else None        # Apple silicon and Intel in one
if MAC:
    ICON = os.path.join(ROOT, "ForeverAltStatus.icns")


def analyse(script):
    # Windows keeps data and addon beside the .exe. A Mac app has to carry them inside.
    packed = [(os.path.join(ROOT, name), name) for name in ("data", "addon")] if MAC else []
    packed += [(os.path.join(ROOT, "CHANGELOG.md"), ".")] * MAC     # Help > What's new
    return Analysis([os.path.join(ROOT, script)], pathex=[ROOT], datas=packed,
                    hiddenimports=HIDDEN + ["certifi"] * MAC,
                    excludes=["PIL._avif", "PIL.AvifImagePlugin"])     # 8 MB for a kind of picture nothing here uses


window = analyse("Forever Alt Status.pyw")
console = analyse("altstatus.py")

window_exe = EXE(PYZ(window.pure), window.scripts, [], exclude_binaries=True,
                 name="Forever Alt Status", icon=ICON, console=False, target_arch=CHIPS)
console_exe = EXE(PYZ(console.pure), console.scripts, [], exclude_binaries=True,
                  name="altstatus-cmdline", icon=ICON, console=True, target_arch=CHIPS)

folder = COLLECT(window_exe, window.binaries, window.datas,
                 console_exe, console.binaries, console.datas,
                 name="Forever Alt Status")

if MAC:
    sys.path.insert(0, ROOT)
    from forever_app.window import theme
    BUNDLE(folder, name="Forever Alt Status.app", icon=ICON, version=theme.VERSION,
           bundle_identifier="io.github.aaronduncan73.forever-altstatus",
           info_plist={"CFBundleExecutable": "Forever Alt Status", "CFBundleVersion": theme.VERSION,
                       "NSHighResolutionCapable": True, "NSRequiresAquaSystemAppearance": False,
                       "LSApplicationCategoryType": "public.app-category.utilities"})
