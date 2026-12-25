"""Replace the Mac app with a newer one: what the installer does on Windows.

It has the same three steps as updater.py: `download`, `finish` and `cleanup`. The new app is unpacked into a
hidden folder beside the old one, so putting it in place is only a change of name. That happens while the
window can still say what went wrong, and a small shell script opens the new app once this one has gone.
A file the app fetches itself isn't marked as coming from the internet, so macOS doesn't ask about it again.
"""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time

import updater

PREFIX = ".ForeverAltStatus-update-"
IDENTIFIER = "io.github.aaronduncan73.forever-altstatus"
REPLACED = "old.app"
REOPEN = """
turns=0
while kill -0 "$1" 2>/dev/null && [ "$turns" -lt 300 ]; do sleep 0.2; turns=$((turns + 1)); done
for pause in 1 2 4 8; do /usr/bin/open "$2" && break; sleep "$pause"; done
rm -rf "$3"
"""


def installed():
    """The app that is running: "Forever Alt Status.app"."""
    return Path(sys.executable).parents[2]


def possible(bundle=None):
    """Whether this app can replace itself. Not from the disk image, nor from the hidden read-only
    copy macOS runs when an app was never moved out of Downloads."""
    bundle = bundle or installed()
    return (bundle.suffix == ".app" and "AppTranslocation" not in bundle.parts and not bundle.is_symlink()
            and os.access(bundle.parent, os.W_OK) and os.access(bundle, os.W_OK))


def environment(bundle):
    """This process's variables, without those that point a new copy at the files of the old one."""
    inside = f"/{bundle.name}/Contents/"
    return {name: value for name, value in os.environ.items()
            if inside not in value and not name.startswith(("_PYI_", "_MEIPASS"))}


def run(command, env=None):
    done = subprocess.run([str(part) for part in command], env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
    if done.returncode:
        said = done.stderr.decode("utf-8", "replace").strip()[-500:]
        kind = PermissionError if "not permitted" in said or "ermission denied" in said else OSError
        raise kind(f"{Path(command[0]).name} failed ({done.returncode}): {said}")


def cleanup(new):
    """Remove the folder made for an update. Anything else is left alone."""
    folder = new.parent
    if folder.name.startswith(PREFIX) and not folder.is_symlink():
        shutil.rmtree(folder, ignore_errors=True)


def prune(beside):
    cutoff = time.time() - 86400
    for folder in beside.glob(PREFIX + "*"):
        try:
            if folder.is_dir() and folder.lstat().st_mtime < cutoff:
                cleanup(folder / REPLACED)
        except OSError:
            continue


def copy_out(image, new):
    """Copy the app from the disk image, which is shown nowhere meanwhile."""
    mount = Path(tempfile.mkdtemp(prefix=updater.PREFIX))
    try:
        run(["/usr/bin/hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", mount, image])
        try:
            run(["/usr/bin/ditto", mount / "Forever Alt Status.app", new])
        finally:
            run(["/usr/bin/hdiutil", "detach", "-force", mount])
    finally:
        mount.rmdir()


def check(new, version, bundle):
    """It is this program, the version that was offered, whole, and it runs on this Mac."""
    with (new / "Contents/Info.plist").open("rb") as file:
        info = plistlib.load(file)
    if info.get("CFBundleIdentifier") != IDENTIFIER or info.get("CFBundleShortVersionString") != version:
        raise ValueError("The disk image holds another program or version")
    run(["/usr/bin/codesign", "--verify", "--deep", "--strict", new])
    run([new / "Contents/MacOS/altstatus-cmdline", "--help"], environment(bundle))


def unpack(image, version, bundle):
    prune(bundle.parent)
    new = Path(tempfile.mkdtemp(prefix=PREFIX, dir=bundle.parent)) / bundle.name
    try:
        copy_out(image, new)
        check(new, version, bundle)
        return new
    except BaseException:
        cleanup(new)
        raise


def download(tag):
    """-> the new app, checked and beside the old one."""
    image = updater.download(tag)
    try:
        return unpack(image, tag[1:], installed())
    finally:
        updater.cleanup(image)


def swap(new, bundle, launch):
    """Put the new app in place and have it opened when this one has closed; or leave all as it was."""
    old = new.parent / REPLACED
    os.rename(bundle, old)
    try:
        os.rename(new, bundle)
        try:
            launch(["/bin/sh", "-c", REOPEN, "sh", str(os.getpid()), str(bundle), str(new.parent)],
                   env=environment(bundle), cwd="/", start_new_session=True, close_fds=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except BaseException:
            os.rename(bundle, new)
            raise
    except BaseException:
        os.rename(old, bundle)
        raise


def finish(new, close, launch=subprocess.Popen):
    """Run at the last reversible point of close, after the save guard."""
    started = False

    def start():
        nonlocal started
        swap(new, installed(), launch)
        started = True

    try:
        return close(before_destroy=start)
    finally:
        if not started:
            cleanup(new)
