"""Where the program is, and where it keeps your files. Imports nothing of ours.

Both are the top folder of the project, or the folder of the .exe when built
with PyInstaller. A Mac app may not change once it is signed, and an update
replaces it whole, so there the data that comes with the program is inside the
app and your settings, notes and caches are in
~/Library/Application Support/Forever Alt Status.

With --example the program shows made-up characters (example.py). Everything it
keeps meanwhile is in a temporary folder, so your own files stay as they are.
"""
import os
import sys
import tempfile

FROZEN = bool(getattr(sys, "frozen", False))
MAC_APP = FROZEN and sys.platform == "darwin"
EXAMPLE = "--example" in sys.argv[1:]


def installed():
    """Whether the Windows installer put this copy here. It isn't the portable one, or the scripts."""
    return FROZEN and not MAC_APP and os.path.exists(os.path.join(HERE, "unins000.exe"))


def personal(program, home):
    """The folder for settings, notes, caches and the error log. `home` is None except for a Mac app."""
    if home is None:
        return program
    folder = os.path.join(home, "Library", "Application Support", "Forever Alt Status")
    os.makedirs(folder, exist_ok=True)
    return folder


def show(path):
    """Open a file or folder with whatever this computer uses for it."""
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        import subprocess
        subprocess.Popen(["open", path])
    else:
        import webbrowser
        webbrowser.open("file://" + path)


def downloads():
    """Where this computer puts downloads, or None when that folder isn't there."""
    path = os.path.join(os.path.expanduser("~"), "Downloads")
    if sys.platform == "win32":                 # it may have been moved to another drive
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                path = os.path.expandvars(winreg.QueryValueEx(key, "{374DE290-123F-4565-9164-39C4925E467B}")[0])
        except OSError:
            pass                                # never moved
    return path if os.path.isdir(path) else None


def reveal(path):
    """Open the folder of a file, with the file selected where this computer can do that."""
    import subprocess
    if sys.platform == "win32":
        subprocess.Popen('explorer /select,"%s"' % os.path.normpath(path))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        show(os.path.dirname(path))


def trust_store():
    """A Mac app has no certificates for https of its own: use the ones packed with it."""
    if MAC_APP and not os.environ.get("SSL_CERT_FILE"):
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()


PROGRAM = (sys._MEIPASS if MAC_APP                  # inside the app
           else os.path.dirname(os.path.abspath(sys.executable)) if FROZEN
           else os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir)))
OWN = personal(PROGRAM, os.path.expanduser("~") if MAC_APP else None)
HERE = os.path.join(tempfile.gettempdir(), "Forever Alt Status example") if EXAMPLE else OWN
if EXAMPLE:
    os.makedirs(HERE, exist_ok=True)
trust_store()
