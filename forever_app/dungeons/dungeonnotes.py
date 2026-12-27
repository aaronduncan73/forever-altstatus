"""Your notes and drawn routes, and the Dungeon Journal they belong to."""
from forever_app.dungeons import atlasloot, journal
from forever_app.program import errlog
import tkinter as tk
from forever_app.program import ownfiles


class _MapPicks:
    """Resolve saved choices lazily so a refresh sees the latest notes."""

    def __init__(self, notes):
        self.notes = notes

    def get(self, name, default=None):
        return (self.notes().get(name) or {}).get("map_source", default)


class DungeonNotes:
    """Read once, and written a moment after each change."""

    def __init__(self, tab):
        self.tab, self.app = tab, tab.app
        self.picks = _MapPicks(self.notes)
        self.saved_notes = None     # {instance: its notes}, once read
        self.blocked = ""           # why the file can't be written over
        self.saving = None          # the timer of a save that is due
        self.unsaved = False

    def the_journal(self):
        """The Dungeon Journal addon's data, with the maps chosen here. None without the addon."""
        book = self.app.reference.journal
        if book and book.chosen is not self.picks:          # just read
            book.pictures, book.chosen = ownfiles.HERE, self.picks
            self.app.zones_tab.apply_map_prefer(book)
        return book

    def notes(self):
        if self.saved_notes is None:
            try:
                self.saved_notes = journal.load_notes(ownfiles.HERE, strict=True)
            except OSError as err:
                errlog.note()
                self.saved_notes = {}
                self.blocked = str(err)
        return self.saved_notes

    def store_notes(self, data):
        if self.blocked:
            raise journal.NotSaved(self.blocked + " Reopen after repair.")
        try:
            saved = journal.save_notes(ownfiles.HERE, data)
        except OSError as err:
            raise journal.NotSaved("Could not write dungeon-notes.json (%s)." % (err.strerror or err)) from err
        if saved is False:
            raise journal.NotSaved("The notes writer did not confirm the save.")

    def note_entry(self, name):
        notes, earlier = self.notes(), atlasloot.EARLIER.get(name)
        if name not in notes and earlier in notes:              # written before the Dungeon Journal was installed
            notes[name] = notes.pop(earlier)
        return notes.setdefault(name, {})

    def map_source(self, name):
        """Which map source the Map page shows for an instance (None without one)."""
        j = self.the_journal()
        return j.source(name) if j else None

    def route_entry(self, name):
        """Where an instance's drawn routes live for the map source in use: the
        notes themselves for its main map, else notes["maps"][source], so a
        route drawn on one map never shows on another."""
        j = self.the_journal()
        entry = self.note_entry(name)
        source = j.source(name) if j else None
        if not j or not source or source == j.main_source(name):
            return entry
        return entry.setdefault("maps", {}).setdefault(source, {})

    def with_route_entry(self, name, source, routes):
        """Replace routes on the picture whose signature the import checked."""
        updated = dict(self.notes())
        j = self.the_journal()
        if not j or not source or source == j.main_source(name):
            updated[name] = routes
        else:
            entry = dict(updated.get(name) or {})
            entry["maps"] = dict(entry.get("maps") or {})
            entry["maps"][source] = routes
            updated[name] = entry
        return updated

    def save_notes_soon(self):
        if self.saving:
            self.app.callbacks.after_cancel(self.saving)
        self.saving = self.app.callbacks.after(800, self.save_notes_now)

    def save_notes_now(self):
        self.saving = None
        try:
            self.store_notes(self.notes())
        except (OSError, ValueError, TypeError, RecursionError) as err:
            # The edits stay in memory and are tried again on the next change
            # or when the window closes.
            errlog.note()
            self.unsaved = True
            self.app.saving.track_save("dungeon notes", None, lambda _: self.flush_notes(), False)
            self.tab.dungeon_note.configure(text="Could not save your notes (they're kept "
                                        "until it works): %s" % err)
            return False
        if self.unsaved:
            self.unsaved = False
            self.tab.dungeon_note.configure(text="Your notes are saved.")
            self.app.saving.track_save("dungeon notes", None, None, True)
        return True

    def flush_notes(self):
        """Save a note being typed straight away (closing, Refresh).
        -> False if it couldn't be saved (the edits are still in memory)."""
        try:
            self.tab.strategy.save_strategy()
            self.tab.strategy.run_notes.save()
        except tk.TclError:
            errlog.note()
            self.unsaved = True
            self.app.saving.track_save("dungeon notes", None, lambda _: self.flush_notes(), False)
            return False
        pending = self.saving
        if pending:
            try:
                self.app.callbacks.after_cancel(pending)
            except tk.TclError:
                pass
        if pending or self.unsaved:
            return self.save_notes_now()
        return True
