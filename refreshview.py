"""Say which of the game's files were damaged."""


def damaged_files(app, warnings):
    """One line at the top of the window until it is dismissed or the files read well again."""
    bar = app.update_bar
    if not warnings or app.panel.nav.get("damage_seen") == warnings:
        bar.clear(bar.DAMAGED)
        return

    def dismiss():
        app.panel.nav["damage_seen"] = warnings
        bar.clear(bar.DAMAGED)
    more = " (and %d more)" % (len(warnings) - 1) if len(warnings) > 1 else ""
    bar.show(bar.DAMAGED, warnings[0] + more, [("Not now", dismiss)],
             hint="Everything else is shown as usual. The game writes these files again when a character logs out.")
