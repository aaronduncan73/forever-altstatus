"""The window is there at once, and says that it is reading the characters."""
import gc
from pathlib import Path
import subprocess
import sys
from threading import Event, get_ident
import tkinter as tk
import unittest
import weakref
from unittest.mock import patch

import altgui
from forever_app.start import loadingview
from forever_app.window import theme
from forever_altstatus.saved.reader import Unusable
from forever_app.start.loadingview import LoadingView
from tests import realistic


def words(widget):
    yield from [widget.cget("text")] if widget.winfo_class() == "TLabel" else []
    for child in widget.winfo_children():
        yield from words(child)


class Loading(unittest.TestCase):
    def setUp(self):
        fonts = patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY)
        fonts.start()
        self.addCleanup(fonts.stop)
        self.gate = Event()
        self.addCleanup(self.gate.set)

    def view(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a Tk display")
        self.addCleanup(self.close)
        altgui.dress(self.root, {})
        return LoadingView(self.root)

    def close(self):
        try:
            self.root.destroy()
        except tk.TclError:                 # the test has closed it
            pass
        del self.root
        gc.collect()                        # here, and not on the next test's thread

    def test_it_speaks_while_another_thread_reads(self):
        view, seen, reader = self.view(), [], []

        def look():
            seen.append((view.winfo_width() == self.root.winfo_width(), *words(view)))
            self.gate.set()

        def read():
            reader.append(get_ident())
            return self.gate.wait(10) and "everything"
        self.root.after(50, look)
        with patch.object(loadingview, "SLOW", 1):
            self.assertEqual(view.wait(read), "everything")
        self.assertEqual(seen, [(True, "Reading your characters…", "The game may still be saving them. This goes on by itself.")])
        self.assertNotEqual(reader, [get_ident()])

    def test_what_goes_wrong_comes_back(self):
        def read():
            raise Unusable("The game's file is damaged.")
        with patch("forever_app.program.errlog.note"), self.assertRaises(Unusable):
            self.view().wait(read)

    def test_it_can_be_closed_meanwhile(self):
        view = self.view()
        self.root.after(20, self.root.destroy)
        self.assertIsNone(view.wait(lambda: self.gate.wait(10)))
        self.assertFalse(self.gate.is_set())            # nobody waited for the reader

    def test_the_program_ends_when_it_was_closed_or_nothing_can_be_read(self):
        self.view()                                     # skips the test without a screen
        with patch.object(LoadingView, "wait", return_value=None), patch.object(altgui, "create_window") as create:
            self.assertIsNone(altgui.launch("somewhere"))
        with patch.object(altgui, "read", side_effect=Unusable("damaged")), patch("forever_app.program.errlog.note"), \
                self.assertRaisesRegex(SystemExit, "damaged"):
            altgui.launch("somewhere")
        create.assert_not_called()

    def test_the_last_window_is_gone_before_the_next_one_reads(self):
        """Tcl ends the whole program when a window's last bit is thrown away on another thread."""
        self.view()
        opened, left = [], []

        def read(*_):
            left.append([ref for ref in opened if ref() is not None])
            raise Unusable("enough")
        dress = altgui.dress

        def remember(root, settings):
            opened.append(weakref.ref(root))
            dress(root, settings)
        with patch.object(altgui, "dress", remember), patch.object(altgui, "read", read), patch("forever_app.program.errlog.note"):
            for _window in range(3):
                with self.assertRaises(SystemExit):
                    altgui.launch("somewhere")
        self.assertEqual([len(still) for still in left], [1, 1, 1])     # only its own

    def test_a_closed_window_gives_its_memory_back(self):
        """Choosing another account opens a new one in the same program."""
        self.view()
        self.root.destroy()                             # the program has one window at a time
        create, opened, left = altgui.create_window, [], []

        def remember(*found):
            left.extend(app() for app in opened)
            window, close = create(*found)
            opened.append(weakref.ref(window.app))
            return window, close
        with realistic.sample() as sv, patch.object(altgui, "create_window", remember), patch.object(tk.Misc, "mainloop"):
            for _account in range(2):
                altgui.launch(str(sv))
        self.assertEqual(left, [None])

    def test_a_worker_can_be_the_last_to_let_go_of_a_window(self):
        """A download, say, that goes on after another account was chosen."""
        self.view()
        program = """if True:
            import gc, threading, tkinter
            from forever_app.window import theme
            held = [tkinter.Tk()]
            theme.dress(held[0], None)
            held[0].destroy()
            del held[0].app_icon
            theme._ROOT.clear(), theme._FONTS.clear()
            worker = threading.Thread(target=lambda: (held.clear(), gc.collect()))
            worker.start(), worker.join()
            print("still here")"""
        done = subprocess.run([sys.executable, "-c", program], cwd=Path(__file__).resolve().parents[1],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "still here"), done.stderr)


if __name__ == "__main__":
    unittest.main()
