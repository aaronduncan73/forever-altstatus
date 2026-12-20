"""Presentation of full character names in one known roster."""


def shared_first_names(full_names):
    """First names shared by more than one distinct character name."""
    seen = {}
    for name in full_names:
        base = str(name).split("-")[0].strip()
        seen.setdefault(base.split(" ")[0], set()).add(base)
    return {first for first, fulls in seen.items() if len(fulls) > 1}


def label(name, shared):
    base = str(name).split("-")[0].strip()
    first = base.split(" ")[0]
    return base if first in shared and " " in base else first


def for_names(names):
    """Capture one folder's labels independently of any published window."""
    from functools import partial
    return partial(label, shared=frozenset(shared_first_names(names)))
