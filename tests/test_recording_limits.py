"""Saved collection guard. Static checks for snapshots and a full game replay for the recorder."""
import datetime as dt
import re
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import unittest

from forever_altstatus.saved import companion
from forever_app.start.setupcheck import SetupCheck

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
        files = (ROOT / "ForeverAltStatus.toc").read_text(encoding="utf-8").splitlines()
        corpus = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in files if name.endswith(".lua"))
        self.assertFalse(unbounded(corpus))

    def test_runtime_limits(self):
        lua = next((p for name in ("lua5.1", "lua51", "lua") if (p := shutil.which(name))), None)
        if not lua:
            self.skipTest("The companion check runs separately with Lua 5.1")
        subprocess.run([lua, "tests/check_limits.lua"], cwd=ROOT.parents[1], check=True, timeout=10)

    def test_last_diagnostic_with_old_save_fallback(self):
        for last in ({}, {"last": 1641124800, "addon": "new"}):
            error = dict(job="probe", at=1609588800, count=4, message="example", **last)
            report = companion.recordings({"v": 2, "errors": {1: error}})
            page = SetupCheck(SimpleNamespace(loaded=report))
            line = next(row[0] for row in page.recording_health() if row[1] == "bad")
            self.assertIn(dt.datetime.fromtimestamp(last.get("last", error["at"])).strftime("%Y-%m-%d"), line)
            self.assertIn("probe (4)", line)
