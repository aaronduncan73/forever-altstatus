"""One account load. Tables are borrowed by collectors and never mutated."""
import os

from . import apart


class ChangedInput(RuntimeError):
    """Retry the entire load with a fresh reader."""


def revision(path):
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size


class Manifest:
    """Retain only stamps, including missing files, across a Combined read."""

    def __init__(self):
        self.inputs = {}
        self.changed = None

    def observe(self, path):
        stamp = revision(path)
        if self.inputs.setdefault(path, stamp) != stamp:
            self.changed = path
            raise ChangedInput(f"Saved file changed during refresh: {path}")
        return stamp

    def verify(self):
        # Optional decoders can catch a failed read. A detected change still
        # invalidates this candidate even if a file was subsequently restored.
        if self.changed:
            raise ChangedInput(f"Saved file changed during refresh: {self.changed}")
        for path in self.inputs:
            self.observe(path)


class FolderReader:
    """Inject the parser at the application boundary. Cache only for this read."""

    def __init__(self, folder, parse):
        self.folder = os.fspath(folder)
        self.parse = parse
        self.manifest = Manifest()
        self.missed = []        # the parts whose contents made no sense
        self.people = []        # full names, once the characters are known
        self._tables = {}

    def __fspath__(self):
        # Specialised readers still need paths for raw links and encoded blocks.
        return self.folder

    def observe(self, filename):
        return self.manifest.observe(os.path.join(self.folder, filename))

    def table(self, filename):
        path = os.path.join(self.folder, filename)
        if self.manifest.observe(path) is None:
            return {}
        if path not in self._tables:
            try:
                with open(path, encoding="utf-8", errors="replace") as stream:
                    table = self.parse(stream.read())
            finally:
                self.manifest.observe(path)
            self._tables[path] = table
        return self._tables[path]


def values(node):
    """Lua arrays come back as dicts keyed from 1 or as lists: values in order."""
    if isinstance(node, dict):
        return [node[k] for k in sorted(node, key=lambda k: (not isinstance(k, int), k))]
    return list(node or [])


def array_values(value):
    """luasv hands Lua arrays back as dicts keyed from 1."""
    if isinstance(value, dict):
        return [value[k] for k in sorted(value) if isinstance(k, int)]
    return list(value or [])


class Unusable(ValueError):
    """Nothing can be shown from this folder. The text is for the person using the program."""


FAULTS = (OSError, ValueError, TypeError, AttributeError, LookupError, ArithmeticError, RecursionError)
OUR_TABLES = ("AltsForeverDB", "ForeverAltStatusDB", "QuestieConfig", "SkilletDB", "SkillUpForeverDB",
              "SYNDICATOR_DATA", "VendorPricesDB", "VoidGatherDB")


def damage(path, tables):
    """Why a file that could be parsed still isn't one the game wrote, or None."""
    if not os.path.getsize(path):
        return "it is empty"
    wrong = [name for name, value in tables.items() if value is not None and not isinstance(value, (dict, list))
             and (name in OUR_TABLES or name.startswith("DataStore_"))]
    return f"{wrong[0]} isn't a table" if wrong else None


class ForgivingReader(FolderReader):
    """Read past a damaged addon file: the game's own previous save, else nothing.

    A game that stops while saving can leave a file cut short, blank or full of zeros.
    Only a list of characters is needed, so only Altoholic's stops the load, and only when no other addon has one.
    """
    NEEDED = "DataStore_Characters.lua"

    def __init__(self, folder, parse, note=lambda: None):
        super().__init__(folder, parse)
        self.note = note
        self.damaged = {}       # file name -> whether its backup was read instead

    def table(self, filename):
        path = os.path.join(self.folder, filename)
        if path in self._tables or self.manifest.observe(path) is None:
            return super().table(filename)
        try:
            return self._sound(filename)
        except FAULTS as error:
            self.note()
            try:
                found = self._sound(filename + ".bak")
            except FAULTS:
                found = {}
            self.damaged[filename] = bool(found)
            self._tables[path] = found
            if not found and filename == self.NEEDED:
                raise Unusable(f"{filename} is damaged, and so is its backup. Log a character in and out "
                               "to have the game write it again.") from error
            return found

    def _sound(self, filename):
        path = os.path.join(self.folder, filename)
        found = super().table(filename)
        if path in self._tables:
            wrong = damage(path, found)
            if wrong:
                del self._tables[path]
                raise ValueError(f"{filename}: {wrong}")
        return found

    def part(self, name, empty, collect, *args, **options):
        """One part of the data, without the characters whose records aren't in a shape we know.

        `empty` when the trouble isn't in one character's record."""
        try:
            return collect(*args, **options)
        except FAULTS:
            self.note()
        try:
            found, unread = apart.read(collect, args, options, self.people, FAULTS)
        except FAULTS:
            self.missed.append(name)
            return empty
        self.missed += [f"{name} saved for {who}" for who in unread]
        return found

    def warnings(self):
        out = [f"{name} is damaged. Its previous save is shown instead." if saved else
               f"{name} is damaged and has no usable backup, so its details are missing."
               for name, saved in sorted(self.damaged.items())]
        return out + [f"The {name} couldn't be read." for name in self.missed]
