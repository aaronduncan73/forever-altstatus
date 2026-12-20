"""One account load. Tables are borrowed by collectors and never mutated."""
import os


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
