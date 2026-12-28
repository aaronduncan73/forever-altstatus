"""Say in the notice bar what couldn't be read: one of the game's files, one of your own, or the quest data."""


def damaged_files(bar, warnings):
    more = " (and %d more)" % (len(warnings) - 1) if len(warnings) > 1 else ""
    _tell(bar, bar.DAMAGED, warnings, lambda: warnings[0] + more,
          hint="Everything else is shown as usual. The game writes these files again when a character logs out.")


def own_files(bar, unreadable):
    """One with settings, plans or records. `unreadable`: {its name: what is used in its place}."""
    said = ["%s can't be read, so %s." % found for found in unreadable.items()]
    _tell(bar, bar.OWN, said, lambda: " ".join(said),
          hint="It is in the program's folder. The next change is saved in its place, and the damaged one is kept beside it with "
               ".damaged in its name.")


def quest_data(app):
    """Questie's quests couldn't be read. Without the program's own ones too, nothing on the quest pages is left."""
    reference, bar = app.reference, app.update_bar
    if reference.plan:
        message = "Questie's quests can't be read, so the quests shown come from this program's own data."
        hint = ("That data knows less about rewards and people. Updating Questie, or installing it again, usually helps. "
                "Help > Open the error log says what is wrong.")
    else:
        message = "The quest data can't be read, so pages about quests are empty."
        hint = "Installing this program again puts its own quest data back. Help > Open the error log says what is wrong."
    _tell(bar, bar.QUESTS, reference.failed and repr(reference.failed), lambda: message, ("Try again", app.reload), hint=hint)


def _tell(bar, slot, trouble, message, *actions, hint):
    """Until "Not now", or the trouble is over. Other trouble is said again."""
    if not trouble or bar.put_away.get(slot) == trouble:
        bar.clear(slot)
        return

    def put_away():
        bar.put_away[slot] = trouble
        bar.clear(slot)
    bar.show(slot, message(), [*actions, ("Not now", put_away)], hint=hint)
