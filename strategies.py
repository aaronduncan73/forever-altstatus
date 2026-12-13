"""Named note sets. Routes and map choices always belong to the instance."""
from copy import deepcopy
from urllib.parse import urlsplit

import instanceref


DEFAULT = "Default"
PERSONAL = "Personal"
ACTIONS = ("New set…", "Rename…", "Delete…")
FIELDS = ("general", "trash", "bosses", "source")


def prepare(instance, entry, prefer_default=False):
    """Materialise old notes lazily. Keep original fields until atomic save succeeds."""
    sets = entry.get("strategies")
    if sets is None:
        old = {k: deepcopy(entry[k]) for k in FIELDS if entry.get(k)}
        sets = entry["strategies"] = {PERSONAL: old}
        if prefer_default and not old and instanceref.default_strategy(instance):
            entry["active_strategy"] = DEFAULT
    if not sets:
        sets[PERSONAL] = {}
    key = entry.get("active_strategy")
    if key not in sets and not (key == DEFAULT and instanceref.default_strategy(instance)):
        entry["active_strategy"] = PERSONAL if PERSONAL in sets else min(sets, key=str.casefold)
    return entry["active_strategy"]


def active(instance, entry):
    key = prepare(instance, entry)
    if key == DEFAULT:
        return instanceref.default_strategy(instance)
    return entry["strategies"][key]


def select(instance, entry, key):
    if key == DEFAULT:
        if not instanceref.default_strategy(instance):
            raise ValueError("No default strategy for this instance.")
    elif key not in entry["strategies"]:
        raise ValueError("That set no longer exists.")
    entry["active_strategy"] = key


def valid_name(value, allow_default=False):
    if (not isinstance(value, str) or not value.strip() or len(value.strip()) > 64
            or not value.isprintable()):
        raise ValueError("Use 1 to 64 printable characters for the set name.")
    value = value.strip()
    if value == DEFAULT and allow_default:
        return value
    if (value.casefold() in {k.casefold() for k in (DEFAULT, *ACTIONS)}
            or value.casefold().startswith("default (")):
        raise ValueError("That name is reserved. Choose another name.")
    return value


def source_credit(label, url):
    if any(not isinstance(s, str) or not s.isprintable() for s in (label, url)):
        raise ValueError("Use a single line for each source field.")
    label, url = label.strip(), url.strip()
    if len(label) > 100 or len(url) > 2048:
        raise ValueError("Use up to 100 characters for the label and 2048 for the link.")
    if url:
        parts = urlsplit(url)
        if (parts.scheme not in ("https", "http") or not parts.hostname
                or parts.username is not None or "\\" in url or any(c.isspace() for c in url)):
            raise ValueError("Enter a web link starting with https:// or http://.")
        if parts.port == 0:
            raise ValueError("Invalid web port.")
    return {k: v for k, v in (("label", label), ("url", url)) if v}


def available(entry, base):
    used = {k.casefold() for k in entry["strategies"]}
    name, number = base, 2
    while name.casefold() in used:
        suffix = f" ({number})"
        name = base[:64-len(suffix)] + suffix
        number += 1
    return name


def create(entry, name, data=None):
    name = valid_name(name)
    if available(entry, name) != name:
        raise ValueError("That set already exists. Choose another name.")
    entry["strategies"][name] = deepcopy(data or {})
    entry["active_strategy"] = name


def editable(entry):
    key = entry["active_strategy"]
    if key == DEFAULT:
        raise ValueError("Copy the default into your own sets before editing.")
    return entry["strategies"][key]


def rename(entry, name):
    data = editable(entry)
    old = entry["active_strategy"]
    name = valid_name(name)
    if name.casefold() != old.casefold() and available(entry, name) != name:
        raise ValueError("That set already exists. Choose another name.")
    del entry["strategies"][old]
    entry["strategies"][name] = data
    entry["active_strategy"] = name


def delete(entry):
    editable(entry)
    sets = entry["strategies"]
    del sets[entry["active_strategy"]]
    if not sets:
        sets[PERSONAL] = {}
    entry["active_strategy"] = PERSONAL if PERSONAL in sets else min(sets, key=str.casefold)


def also_has(instance, entry, boss):
    choices = dict(entry["strategies"])
    choices[DEFAULT] = instanceref.default_strategy(instance) or {}
    return [k for k, data in choices.items() if k != entry["active_strategy"]
            and data.get("bosses", {}).get(boss)]


def tidy(sets):
    """Empty named sets are intentional. Only prune empty fields inside each set."""
    result = {}
    for name, data in sets.items():
        clean = {}
        for k, value in data.items():
            if isinstance(value, dict):
                value = {key: text for key, text in value.items() if text}
            if value:
                clean[k] = value
        result[name] = clean
    return result
