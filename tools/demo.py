"""Open the window on invented characters. It needs no game, no addons and no internet.

    python tools/demo.py

Click on anything: what you change is kept in a temporary folder and thrown away when the window
closes. The characters, items and the dungeon come from tests/realistic.py. Add to that file when
the page you work on is empty here.
"""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    import altgui
    from forever_app.program import network
    from tests import realistic

    realistic.NOW = int(time.time()) - 3600         # logged out an hour ago, whatever today is
    with realistic.sample() as sv:
        network.configure({"work_offline": True})
        sv_dir, session = str(sv), {}
        while sv_dir:                   # a changed text size opens the window again
            sv_dir = altgui.launch(sv_dir, session)


if __name__ == "__main__":
    main()
