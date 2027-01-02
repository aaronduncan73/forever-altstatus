"""Bring your settings, notes and caches over from another copy of the program
(an older unzipped download, say) into this one's folder."""
from forever_app.program import safefile
import os
import shutil

# What the program keeps beside itself that's yours (files, then folders).
USER_FILES = ("altstatus-settings.json", "sv-path.txt", "gear-roles.json", "stat-weights.json",
              "quest-notes-personal.json", "dungeon-notes.json", "profession-plan.json",
              "map-journeys.json", "flight-times.json", "flight-log.json",
              "shared-flights.json", "shared-quests.json", "shared-characters.json", "progress.json",
              "wowhead-cache.json", "foreverbuilds-db.json.gz")
USER_FOLDERS = ("icons", "portraits", "dungeon-maps")


PERSONAL = {name for name in USER_FILES if name.endswith(".json") and name != "wowhead-cache.json"}


def found(source):
    """The names of USER_FILES and USER_FOLDERS that source has."""
    return [n for n in USER_FILES if os.path.isfile(os.path.join(source, n))
            or (n in PERSONAL and safefile.backup(os.path.join(source, n)).is_file())] + \
        [n for n in USER_FOLDERS if os.path.isdir(os.path.join(source, n))]


def carry_over(source, target):
    """Copy what source has into target, replacing files of the same name
    (folders are merged). Returns the names copied."""
    if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(target)):
        return []
    names = found(source)
    # Check all incoming personal documents before replacing anything.
    from forever_app.dungeons import journal
    from forever_app.maps import flightlog, flightshare, flighttimes, maprules
    from forever_app.quests import questnotes, questshare
    readers = {journal.NOTES_FILE: journal._read_notes, questnotes.PERSONAL: questnotes.read,
               maprules.book.FILE: maprules.read, flighttimes.FILE: flighttimes.valid,
               flightlog.FILE: flightlog.valid,
               **{swap.file: swap.valid for swap in (flightshare.SWAP, questshare.SWAP)}}
    documents = {}
    for name in names:
        if name in PERSONAL:
            reader = readers.get(name, safefile.read_object)
            documents[name] = safefile.read_json(os.path.join(source, name), reader), reader
    done = []
    for name in names:
        src, dst = os.path.join(source, name), os.path.join(target, name)
        if name in documents:
            data, reader = documents[name]
            safefile.replace_json(dst, data, reader)
        elif os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        done.append(name)
    return done
