"""Update notices share one frame, but never a dismissal or an install."""
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from forever_app.start import companion, companionnotice
from forever_app.window import widgets


def status(state):
    return dict(state=state, installed="1.6.0" if state == "older" else "1.7.0", bundled="1.7.0")


class AddonNoticeTests(unittest.TestCase):
    def setUp(self):
        self.bar, self.say, self.session = Mock(), Mock(), {}
        self.notice = companionnotice.CompanionNotice(self.bar, "Ada", self.say, self.session)
        check = patch.object(companion, "status", return_value=status("older"))
        install = patch.object(companion, "install", return_value=status("same"))
        self.check, self.install = check.start(), install.start()
        self.addCleanup(check.stop)
        self.addCleanup(install.stop)

    def actions(self):
        return dict(self.bar.show.call_args.args[2])

    def test_all_states_are_passive(self):
        for state in ("missing", "older", "same", "newer", "linked", "no-game", "no-bundle"):
            with self.subTest(state=state):
                self.bar.reset_mock()
                self.check.return_value = status(state)
                self.notice.refresh()
                if state in ("missing", "older"):
                    action = "Install addon" if state == "missing" else "Update addon"
                    self.assertEqual(list(self.actions()), [action, "Not now"])
                    self.assertIn("Legacy" if state == "missing" else "1.6.0", self.bar.show.call_args.args[1])
                else:
                    self.bar.show.assert_not_called()
                    self.bar.clear.assert_called_once_with(self.bar.ADDON)
                self.install.assert_not_called()

    def test_failed_copy_retry_reload_reminder_and_close(self):
        self.install.side_effect = [PermissionError("Access denied"), status("same")]
        self.notice.refresh()
        self.actions()["Update addon"]()
        self.assertIn("Access denied", self.bar.show.call_args.args[1])
        self.actions()["Retry"]()
        self.assertEqual(self.install.call_count, 2)
        self.assertIn("1.7.0 installed. Type /reload", self.bar.show.call_args.args[1])
        self.check.return_value = status("same")
        self.notice.refresh()
        self.bar.clear.assert_not_called()
        self.actions()["Close"]()
        self.bar.clear.assert_called_once_with(self.bar.ADDON)
        self.assertFalse(self.session)

    def test_dismissal_follows_session_but_data_command_still_works(self):
        self.notice.refresh()
        self.actions()["Not now"]()
        self.bar.reset_mock()
        self.notice.refresh()
        other = companionnotice.CompanionNotice(self.bar, "Bram", self.say, self.session)
        other.refresh()
        self.bar.show.assert_not_called()
        other.install(menu=True)
        self.install.assert_called_once_with("Bram")
        self.bar.show.assert_not_called()
        self.assertIn("/reload", self.say.call_args.args[0])
        companionnotice.CompanionNotice(self.bar, "Ada", self.say, {}).refresh()
        self.assertIn("Update addon", self.actions())

    def test_external_update_between_offer_and_click_is_left_alone(self):
        self.notice.refresh()
        self.check.return_value = status("newer")
        self.actions()["Update addon"]()
        self.install.assert_not_called()
        self.bar.clear.assert_called_once_with(self.bar.ADDON)

    def test_failed_verification_never_claims_success(self):
        self.check.return_value = self.install.return_value = status("missing")
        self.notice.refresh()
        self.actions()["Install addon"]()
        self.assertIn("Retry", self.actions())
        self.assertIn("verify", self.bar.show.call_args.args[1])


class UpdateBarTests(unittest.TestCase):
    def test_fixed_order_wrapping_and_independent_rows(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Needs a display")
        self.addCleanup(root.destroy)
        root.geometry("900x560")
        for style in ("TButton", "TLabel"):
            ttk.Style(root).configure(style, font=("Segoe UI", 14))
        toolbar = ttk.Frame(root)
        toolbar.pack(fill="x")
        bar = widgets.UpdateBar(root, toolbar)
        notice = companionnotice.CompanionNotice(bar, "Ada", Mock(), {})
        with patch.object(companion, "status", return_value=status("missing")):
            notice.refresh()
        addon = bar.grid_slaves(row=bar.ADDON)[0]
        bar.show(bar.APP, "Version 1.55.0 is available (you have 1.54.0).",
                 [("Update now", Mock()), ("Not now", Mock()), ("Skip this version", Mock())],
                 link=("What's new", Mock()))
        root.update()
        app = bar.grid_slaves(row=bar.APP, column=0)[0]
        self.assertFalse(addon.winfo_ismapped())       # one row until the rest is asked for
        self.assertEqual(bar.more.cget("text"), "2 notices")
        bar.toggle()
        root.update()
        self.assertEqual(bar.more.cget("text"), "Show less")
        self.assertLessEqual(app.winfo_y() + app.winfo_height(), addon.winfo_y())
        for row in (app, addon):
            label = row.grid_slaves(column=0)[0]
            controls = row.grid_slaves(column=1)[0]
            self.assertGreaterEqual(label.winfo_height(), label.winfo_reqheight())
            self.assertGreaterEqual(controls.winfo_width(), controls.winfo_reqwidth())
            self.assertLessEqual(controls.winfo_x() + controls.winfo_width(), row.winfo_width())
        bar.clear(bar.APP)
        root.update()
        self.assertTrue(addon.winfo_ismapped())
        bar.show(bar.APP, "Update available", [])
        notice.later()
        root.update()
        self.assertTrue(bar.winfo_ismapped())
        self.assertFalse(bar.grid_slaves(row=bar.ADDON))
        bar.clear(bar.APP)
        root.update()
        self.assertFalse(bar.winfo_ismapped())
