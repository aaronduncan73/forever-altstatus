"""Bring your settings, notes and caches over from another copy of the program
(an older unzipped download, say) into this one's folder."""
import os
import shutil

# What the program keeps beside itself that's yours (files, then folders).
USER_FILES = ("altstatus-settings.json", "sv-path.txt", "gear-roles.json", "stat-weights.json",
              "quest-notes-personal.json", "dungeon-notes.json", "profession-plan.json", "wowhead-cache.json",
              "foreverbuilds-db.json.gz")
USER_FOLDERS = ("icons", "portraits", "dungeon-maps")


def found(source):
    """The names of USER_FILES and USER_FOLDERS that source has."""
    return [n for n in USER_FILES if os.path.isfile(os.path.join(source, n))] + \
        [n for n in USER_FOLDERS if os.path.isdir(os.path.join(source, n))]


def carry_over(source, target):
    """Copy what source has into target, replacing files of the same name
    (folders are merged). Returns the names copied."""
    if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(target)):
        return []
    done = []
    for name in found(source):
        src, dst = os.path.join(source, name), os.path.join(target, name)
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy2(src, dst)
        done.append(name)
    return done
