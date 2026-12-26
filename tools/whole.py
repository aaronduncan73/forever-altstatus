"""Is everything in a download that the program needs beside it? Compares it with the project, file by file.

    python tools/whole.py release
    python tools/whole.py "dist/Forever Alt Status.app/Contents/Resources"
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
CARRIED = ("data", "addon", "CHANGELOG.md")


def files(root):
    """{path below `root`: its size}, of everything that a download carries."""
    found = {}
    for name in CARRIED:
        path = root/name
        for file in path.rglob("*") if path.is_dir() else [path]:
            if file.is_file():
                found[file.relative_to(root).as_posix()] = file.stat().st_size
    return found


def missing(download, project=ROOT):
    """What isn't in the download, or isn't the same size there."""
    theirs = files(Path(download))
    return sorted(name for name, size in files(project).items() if theirs.get(name) != size)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    gone = missing(sys.argv[1])
    print("Missing or cut short: " + ", ".join(gone[:20]) if gone else f"All {len(files(ROOT))} files are there.")
    return 1 if gone else 0


if __name__ == "__main__":
    sys.exit(main())
