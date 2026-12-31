"""Matching for the search box: items, quests, recipes, spells, people, dungeons and
characters by name or ID. Kept apart from the window so it can be tested."""
import difflib
import itertools
import re
from typing import NamedTuple
from forever_altstatus.maps import towns


def parse(query):
    """-> (lower-case text, number or None). "#1234", "1234" and an item
    link's "item:1234" all give the number."""
    text = (query or "").strip()
    m = re.search(r"(?:item:|quest:|spell:|#)?(\d+)\s*$", text)
    number = int(m.group(1)) if m and re.fullmatch(
        r"\s*(?:item:|quest:|spell:|#)?\d+\s*", text) else None
    return text.lower(), number


def rank(query, entries, limit=25):
    """Best matches of `query` among (id, name) pairs: the exact ID first,
    then exact names, names starting with it, words starting with it, then
    names containing it. Every word typed must appear. -> [(id, name)]."""
    text, number = parse(query)
    if not text:
        return []
    words = text.split()
    scored = []
    for key, name in entries:
        if not name:
            continue
        low = str(name).lower()
        if number is not None and key == number:
            score = 0
        elif not all(w in low for w in words):
            continue
        elif low == text:
            score = 1
        elif low.startswith(text):
            score = 2
        elif re.search(r"\b" + re.escape(words[0]), low):
            score = 3
        else:
            score = 4
        scored.append((score, len(low), low, key, name))
    scored.sort(key=lambda s: s[:3])
    seen, out = set(), []
    for _s, _n, _l, key, name in scored:
        if key in seen:
            continue
        seen.add(key)
        out.append((key, name))
        if len(out) >= limit:
            break
    return out


class Person(NamedTuple):
    """Somebody in the world, friend or not."""
    name: str
    title: str
    side: str           # "Alliance", "Horde" or "" for both and neither
    zone: str
    spot: tuple | None


def people(db, zones):
    """{NPC: Person} for all whose zone is known."""
    out = {}
    for key in db.npc_meta:
        if not key.startswith("Npc-") or not key.endswith("-S"):
            continue
        npc = int(key[4:-2])
        row = db.npc(npc)
        places = db.npc_places(npc, most=1) if row.get(1) else ()
        if places and zones.get(places[0][0]):
            zone, x, y = places[0]
            out[npc] = Person(row[1], row.get(14) or "", {"A": "Alliance", "H": "Horde"}.get(row.get(13), ""),
                              towns.named(zones[zone], x, y), None if None in (x, y) else (x, y))
    return out


def rank_people(query, folk, limit):
    """By name, then by what they do: "innkeeper", and then by where: "innkeeper dalaran". -> [(NPC,)]"""
    found = rank(query, ((npc, p.name) for npc, p in folk.items()), limit)
    found += rank(query, ((npc, p.title) for npc, p in folk.items() if p.title), limit)
    if len(set(found)) < limit:
        found += rank(query, ((npc, "%s, %s" % (p.title, p.zone)) for npc, p in folk.items() if p.title), limit)
    return [(npc,) for npc in dict.fromkeys(npc for npc, _name in found)][:limit]


def vocabulary(names):
    """The words in these names that a query could have meant."""
    return {word for name in names for word in re.findall(r"[^\W\d_][\w']{2,}", str(name).lower())}


def respell(query, words, most=12):
    """What the query may have meant, the likeliest first: each word that is in no name gives way to one that is.
    Empty when every word is known, or when one has nothing near it."""
    typed, choices = parse(query)[0].split(), []
    for word in typed:
        if len(word) < 3 or word.isdigit() or any(known.startswith(word) for known in words):
            choices.append([word])
        else:
            choices.append(difflib.get_close_matches(word, [w for w in words if abs(len(w) - len(word)) <= 2], 10, .72))
    return [" ".join(meant) for meant in itertools.islice(itertools.product(*choices), most) if list(meant) != typed]
