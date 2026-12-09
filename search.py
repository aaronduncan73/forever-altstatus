"""Matching for the search box: items, quests, recipes, spells, dungeons and
characters by name or ID. Kept apart from the window so it can be tested."""
import re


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
