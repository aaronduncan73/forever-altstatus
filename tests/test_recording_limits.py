"""Saved collection guard. Check the writers, not only the size of one fixture."""
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "addon/ForeverAltStatus"


def unbounded(source):
    # Direct dictionary and array writes must have a cap. Fixed structures and
    # snapshot assignments (rather than collections) are checked separately.
    policies = re.findall(r"local (?:root|personal) = \{([^}]+)\}", source)
    limits = set(re.findall(r"\b(\w+)\s*=\s*[1-9]\d*\b", " ".join(policies)))
    if 'cap(s[field], 100)' in source:
        limits.update(("bags", "bank"))
    if "status(c.status)" in source:
        limits.add("status")
    if "#store.rows > Flights.LIMIT" in source:
        limits.add("flights")
    if "Walk.KEEP" in source:
        limits.add("walks")
    limits.update(re.findall(r"cap\(\w+\.(\w+),\s*\d+\)", source))
    writes = re.findall(r"\b(?:db|c|state|s|L\.data|ForeverAltStatusDB)\.(\w+)\[[^\n=]+\]\s*=(?!=)", source)
    writes += re.findall(r"\b(?:db|c|state|L\.data|ForeverAltStatusDB)\.(\w+)\s*=\s*(?:[\w.]+ or )?\{\}", source)
    for path, limit in re.findall(r"(?:L\.Bucket|A\.Append)\(([\w.]+),[^\n]+?,\s*(\d+|L\.LIMITS\.\w+)\)", source):
        if limit != "0":
            limits.add(path.split(".")[-1])
    return set(writes) - limits


class CollectionLimits(unittest.TestCase):
    def test_new_list_needs_a_policy(self):
        code = "db.surprises = db.surprises or {}\ndb.surprises[#db.surprises+1] = row"
        self.assertEqual(unbounded(code), {"surprises"})
        self.assertFalse(unbounded(code + "\ncap(db.surprises, 100)"))

    def test_saved_collections(self):
        corpus = "\n".join(p.read_text(encoding="utf-8") for p in ROOT.glob("*.lua") if p.name != "LegacyIDs.lua")
        self.assertFalse(unbounded(corpus))
        self.assertRegex(corpus, r"Append\(db\.errors,.*?,\s*50\)")
        for field, maximum in (("quests", 1000), ("samples", 500), ("mobs", 1000), ("items", 120)):
            self.assertRegex(corpus, rf"L\.LIMITS = \{{[^}}]*\b{field}={maximum}\b")
            self.assertRegex(corpus, rf"(?:Bucket|Append)\([\w.]+\.{field},.*?,\s*L\.LIMITS\.{field}\)")
        self.assertIn("if s.n >= 20 then return end", corpus)
        self.assertIn("if #keys <= 3 then return end", corpus)
