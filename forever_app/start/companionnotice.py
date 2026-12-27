"""The notice that installs or updates the companion addon."""
from forever_app.start import companion, gamelist
from forever_app.window import theme


class CompanionNotice:
    """The local addon check is independent of GitHub and the app's skip setting."""

    def __init__(self, bar, sv_dir, say, session, changed=lambda: None):
        """`changed` runs after an install, so that nothing in the window still says that the addon is missing."""
        self.bar, self.sv_dir, self.say, self.session, self.changed = bar, sv_dir, say, session, changed
        self.installed = None

    def close(self):
        self.installed = None
        self.bar.clear(self.bar.ADDON)

    def later(self):
        self.session["addon_later"] = True
        self.close()

    def refresh(self):
        if self.session.get("addon_later"):
            return
        try:
            info = companion.status(self.sv_dir)
        except (OSError, ValueError):
            self.close()
            return
        state = info["state"]
        if state == "same" and self.installed and self.installed == info["installed"]:
            return  # Leave the /reload reminder until Close.
        self.installed = None
        if state == "missing":
            message = ("The companion addon isn't installed. It notes everything about your characters for this program, "
                       "with weapon skills, recipes, quest progress and Legacy.")
            action = "Install addon"
        elif state == "older":
            message = "Companion addon %s is ready (you have %s)." % (info["bundled"], info["installed"])
            if companion.older(info["installed"], gamelist.SHOWN_BY):
                message += " It also shows your to-do list in the game."
            action = "Update addon"
        else:
            self.close()
            return
        self.bar.show(self.bar.ADDON, message, [(action, self.install), ("Not now", self.later)])

    def install(self, *, menu=False):
        """Only a button or the existing Data menu command can copy files."""
        try:
            # The user might have updated the addon elsewhere since startup.
            if not menu and companion.status(self.sv_dir)["state"] not in ("older", "missing"):
                self.refresh()
                return
            done = companion.install(self.sv_dir)
            if done["state"] != "same":
                raise ValueError("Couldn't verify the installed version. Check the AddOns folder.")
        except (ValueError, OSError) as err:
            message = "Companion addon: %s" % err
            if menu:
                self.say(message)
            else:
                self.bar.show(self.bar.ADDON, message, [("Retry", self.install), ("Not now", self.later)],
                              colour=theme.WARN)
            return
        self.installed = done["installed"]
        message = "Companion addon %s installed. Type /reload in the game, or log in, to start using it. /fas then shows your " \
                  "to-do list there." % self.installed
        if menu:
            self.say(message)
            self.close()
        else:
            self.bar.show(self.bar.ADDON, message, [("Close", self.close)], colour=theme.GOOD)
        self.changed()
