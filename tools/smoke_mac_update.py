"""Update a copy of the built Mac app from the built disk image, as "Update now" does. Run from the repository
root on a Mac, after the image is made. Everything happens in a temporary folder.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import macupdate
import smoke_package
import theme


def update(image, app):
    """What the closing app does. It must end for the new one to open."""
    macupdate.installed = lambda: app
    if not macupdate.possible():
        raise RuntimeError("This copy could not update itself")
    new = macupdate.unpack(image, theme.VERSION, app)
    macupdate.finish(new, lambda before_destroy: before_destroy() or True)


def check(root, image):
    saved = smoke_package.sample(root)
    settings, _cli, gui, home = smoke_package.install(root, Path("dist/Forever Alt Status").resolve())
    options = dict(auto_download=False, portraits=False, setup_shown=True, check_updates_on_start=False, auto_refresh=False)
    (settings / "altstatus-settings.json").write_text(json.dumps(options), encoding="utf-8")
    app, marker = gui.parents[2], root / "started.json"
    (app / "old").touch()                       # only the copy that is replaced has this
    subprocess.run([sys.executable, __file__, image, app], check=True, timeout=300,
                   env=dict(os.environ, ALTSTATUS_SV=str(saved), ALTSTATUS_SMOKE=str(marker), **home))
    for _ in range(120):
        if marker.exists() and not list(root.glob(macupdate.PREFIX + "*")):
            break
        time.sleep(1)
    left = sorted(path.name for path in root.iterdir())
    if (app / "old").exists() or not marker.exists() or any(name.startswith(macupdate.PREFIX) for name in left):
        raise RuntimeError(f"The new app did not take over: {left}")
    print("Updated, opened and tidied up:", left)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        update(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as folder:
            check(Path(folder).resolve(), Path("ForeverAltStatus-Mac.dmg").resolve())
