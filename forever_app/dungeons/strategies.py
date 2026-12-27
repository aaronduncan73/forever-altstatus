"""Named note sets. Routes and map choices always belong to the instance."""
from copy import deepcopy
from urllib.parse import urlsplit

from forever_app.dungeons import instanceref, notemarkup, routeorder


DEFAULT = "Default"
PERSONAL = "Personal"
ACTIONS = ("New set…", "Rename…", "Delete…")
FIELDS = ("general", "trash", "bosses", "source")


def prepare(instance, entry):
    """Materialise old notes lazily. Keep original fields until atomic save succeeds."""
    sets = entry.get("strategies")
    if sets is None:
        old = {k: deepcopy(entry[k]) for k in FIELDS if entry.get(k)}
        sets = entry["strategies"] = {PERSONAL: old}
    if not sets:
        sets[PERSONAL] = {}
    key = entry.get("active_strategy")
    if key not in sets and not (key == DEFAULT and instanceref.default_strategy(instance)):
        entry["active_strategy"] = PERSONAL if PERSONAL in sets else min(sets, key=str.casefold)
    return entry["active_strategy"]


def written(data):
    """Whether a set has anything to read. A source alone doesn't count."""
    data = data or {}
    texts = [data.get("general", ""), data.get("trash", "")]
    return any(t.strip() for t in texts) or any(map(compact_card, data.get("bosses", {}).values()))


def carry(instance, entry, chosen):
    """Open an instance on the set last chosen in any instance, never on an empty one while there is another."""
    current = prepare(instance, entry)
    sets = entry["strategies"]
    default = instanceref.default_strategy(instance)
    if chosen == DEFAULT and default:
        key = DEFAULT
    else:
        own = (chosen, current, PERSONAL, *sorted(sets, key=str.casefold))
        key = next((k for k in own if written(sets.get(k))), DEFAULT if default else current)
    entry["active_strategy"] = key
    return key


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


def author(value):
    if not isinstance(value, str) or len(value) > 80 or not value.isprintable():
        raise ValueError("Use up to 80 characters on one line for the author.")
    return value.strip()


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
    roster_set(entry, old, name)
    del entry["strategies"][old]
    entry["strategies"][name] = data
    entry["active_strategy"] = name


def delete(entry):
    editable(entry)
    sets = entry["strategies"]
    roster_set(entry, entry["active_strategy"])
    del sets[entry["active_strategy"]]
    if not sets:
        sets[PERSONAL] = {}
    entry["active_strategy"] = PERSONAL if PERSONAL in sets else min(sets, key=str.casefold)


def also_has(instance, entry, boss):
    choices = dict(entry["strategies"])
    choices[DEFAULT] = instanceref.default_strategy(instance) or {}
    return [k for k, data in choices.items() if k != entry["active_strategy"]
            and data.get("bosses", {}).get(boss)]



def map_bosses(journal, name, floor):
    """Clickable bosses on this floor, including the numbered Atlas legend."""
    info = journal.floors(name)[floor - 1]
    if info.get("atlas"):
        # Atlas also numbers objects and appends location hints. When a
        # Journal index exists, attach only matched pins to canonical cards.
        known = {b["name"] for b in journal.maps.get(name, {}).get("bosses", ()) if b.get("name")}
        known.update(b["name"] for b in getattr(journal, "dungeons", {}).get(name, {}).get("bosses", ()))
        pins = []
        for row in info.get("legend", ()):
            boss = row.get("name")
            if row.get("kind") != "b" or not boss:
                continue
            if known and boss not in known:
                boss = boss.partition(" (")[0]
                if boss not in known:
                    continue
            pins.extend(dict(name=boss, x=x, y=y, floor=floor) for x, y in row.get("spots", ()))
        return pins
    return [pin for pin in journal.markers(name, floor).get("bosses", ())
            if pin.get("floor") == floor and pin.get("name")]


def boss_order(journal, name, listed, routes=None, estimated=False):
    """Visit order, followed by unvisited Journal, map-only and saved bosses.

    None means the suggested route. A personal route stores only coordinates,
    so recognise a visit only near a known pin on that same floor.
    """
    if not journal:
        return list(dict.fromkeys(listed))
    mapped = [b["name"] for b in journal.maps.get(name, {}).get("bosses", ()) if b.get("name")]
    steps = (journal.itinerary(name) if routes is None and not estimated
             and journal.source(name) == "journal" else [])
    visits = [s["boss"] for s in steps if s.get("boss")]
    for floor in range(1, len(journal.floors(name)) + 1):
        pins = map_bosses(journal, name, floor)
        mapped.extend(pin["name"] for pin in pins)
        if routes is None:
            if not any(s["floor"] == floor for s in steps):
                key = routeorder.floor_key(journal.source(name), floor, journal.floors(name)[floor - 1])
                visits.extend(routeorder.arrange(name, key, [p["name"] for p in pins], str))
            continue
        for x, y in routes.get(str(floor), ()):
            distance, boss = min((((x - pin["x"])**2 + (y - pin["y"])**2, pin["name"])
                                  for pin in pins), default=(1, None))
            if distance <= 0.045**2:
                visits.append(boss)
    return list(dict.fromkeys([*visits, *listed, *mapped]))


SECTIONS = {
    "summary": "One line", "abilities": "Abilities to watch",
    "tank": "Tank", "melee": "Melee", "ranged": "Ranged", "healer": "Healer",
    "phases": "Phases", "positioning": "Positioning", "notes": "Other notes",
}
ROLES = ("tank", "melee", "ranged", "healer")


def as_card(value):
    """Always return an independent view, including for the read-only Default."""
    if isinstance(value, str):
        return {"notes": value} if value else {}
    return deepcopy(value or {})


def compact_card(value):
    """Keep old notes readable by older clients until structure is needed."""
    card = as_card(value)
    if "slots" in card:
        card["slots"] = {slot: task for slot, task in card["slots"].items() if slot and task}
    if "source" in card:
        card["source"] = {k: v for k, v in card["source"].items() if v}
    card = {k: v for k, v in card.items() if v and (not isinstance(v, str) or v.strip())}
    return card if set(card) - {"notes"} else card.get("notes", "")


def preview(value):
    card = as_card(value)
    return notemarkup.strip(next((card[k] for k in SECTIONS if card.get(k)), ""))


def summary(value):
    """The boss list shows only the One line field, never other card details."""
    return notemarkup.strip(value.get("summary", "")) if isinstance(value, dict) else ""


def validate_slots(slots):
    if not isinstance(slots, dict) or len(slots) > 64:
        raise ValueError("Use up to 64 assignments per boss.")
    seen = set()
    for slot, task in slots.items():
        if (not isinstance(slot, str) or not slot or slot != slot.strip()
                or not slot.isprintable() or len(slot) > 64 or slot.casefold() in seen):
            raise ValueError("Choose a unique slot name of 1 to 64 printable characters.")
        if not isinstance(task, str) or not task.strip() or len(task) > 512 or not task.isprintable():
            raise ValueError("Use one line of 1 to 512 characters for the task.")
        seen.add(slot.casefold())


def roster_set(entry, old, new=None):
    """Rename or retire a set's local assignments without touching other sets."""
    for night in entry.get("roster", {}).values():
        if old in night:
            people = night.pop(old)
            if new is not None:
                night[new] = people


def names_for(entry, day, key, boss):
    return entry.get("roster", {}).get(day, {}).get(key, {}).get(boss, {})


def assign(entry, day, key, boss, slot, name):
    """Keep names local, separate even for identical slots in two sets."""
    if slot not in as_card(entry["strategies"][key]["bosses"][boss]).get("slots", {}):
        raise ValueError("Unknown assignment.")
    roster = entry.setdefault("roster", {})
    night = roster.setdefault(day, {})
    group = night.setdefault(key, {})
    slots = group.setdefault(boss, {})
    if name.strip():
        slots[slot] = name.strip()
    else:
        slots.pop(slot, None)
        if not slots:
            group.pop(boss)
        if not group:
            night.pop(key)
        if not night:
            roster.pop(day)
    for old in sorted(roster)[:-5]:
        del roster[old]


CHAT_BYTES = 255


def brief_line(text, prefix=""):
    """Keep the complete instruction. Include whole link targets only when they fit."""
    if prefix == "• " and text.startswith(("- ", "• ")):
        prefix = ""
    plain = notemarkup.strip(text, chat_bytes=CHAT_BYTES - len(prefix.encode()))
    return " ".join((prefix + plain).split())


def chat_pieces(value):
    """Yield (line, start, end, copy text). Only the clipboard repeats a boss prefix."""
    for number, line in enumerate(value.splitlines(), 1):
        if not line.strip():
            continue
        stop = line.find("] ") + 2 if line.startswith("[") else 0
        # Reserve room for at least one Unicode character even for an invalid boss name.
        if stop < 3 or stop >= len(line) or len(line[:stop].encode()) > CHAT_BYTES - 4:
            stop = 0
        prefix = line[:stop]
        budget = CHAT_BYTES - len(prefix.encode())
        start = stop
        while start < len(line):
            # At most one incomplete character can occur at the end of this byte slice.
            block = line[start:start + budget].encode()[:budget].decode(errors="ignore")
            end = start + len(block)
            if end < len(line) and not line[end].isspace():
                space = block.rfind(" ")
                if space > 0:
                    end = start + space
            yield number, (0 if start == stop else start), end, prefix + line[start:end]
            start = end
            while start < len(line) and line[start].isspace():
                start += 1


def brief(entry, day, key, bosses, values):
    """Build the only deliberately named output. Exchange never uses this."""
    lines = []
    for boss in bosses:
        card = as_card(values.get(boss))
        summary = card.get("summary", "")
        abilities = [s.strip() for s in card.get("abilities", "").splitlines() if s.strip()]
        slots = card.get("slots", {})
        if not (summary or abilities or slots):
            continue
        lines.append(brief_line(summary, f"[{boss}] "))
        for ability in abilities[:3]:
            lines.append(brief_line(ability, "• "))
        names = names_for(entry, day, key, boss)
        for slot, task in slots.items():
            lines.append(brief_line(task, f"{slot} — {names.get(slot, 'Unassigned')} — "))
    return "\n".join(lines)


def viewer_role(cls, role):
    """Follow the same tank and healer spec conventions as the group planner."""
    if role in ("Protection", "Tank", "Feral"):
        return "tank"
    if role in ("Restoration", "Holy", "Healer"):
        return "healer"
    if role in ("Melee", "Enhancement", "Retribution") or cls in ("Warrior", "Rogue"):
        return "melee"
    if role in ("Ranged", "Elemental", "Shadow", "Balance") or cls in (
            "Mage", "Hunter", "Warlock", "Priest"):
        return "ranged"
    return None


def tidy(sets):
    """Empty named sets are intentional. Only prune empty fields inside each set."""
    result = {}
    for name, data in sets.items():
        clean = {}
        for k, value in data.items():
            if k == "bosses":
                value = {boss: compact_card(note) for boss, note in value.items()}
            if isinstance(value, dict):
                value = {key: text for key, text in value.items() if text}
            if value:
                clean[k] = value
        result[name] = clean
    return result
