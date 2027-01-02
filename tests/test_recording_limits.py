"""Saved collection guard. Static checks for snapshots and a full game replay for the recorder."""
import datetime as dt
import json
import re
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import unittest

from forever_altstatus.quests import dungeonruns
from forever_altstatus.saved import companion
from forever_app.saved import luasv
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


def interpreter():
    lua = next((p for name in ("lua5.1", "lua51", "lua") if (p := shutil.which(name))), None)
    if not lua:
        raise unittest.SkipTest("The companion check runs separately with Lua 5.1")
    return lua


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
        subprocess.run([interpreter(), "tests/check_limits.lua"], cwd=ROOT.parents[1], check=True, timeout=10)

    def test_last_diagnostic_with_old_save_fallback(self):
        for last in ({}, {"last": 1641124800, "addon": "new"}):
            error = dict(job="probe", at=1609588800, count=4, message="example", **last)
            report = companion.recordings({"v": 2, "errors": {1: error}})
            page = SetupCheck(SimpleNamespace(loaded=report))
            line = next(row[0] for row in page.recording_health() if row[1] == "bad")
            self.assertIn(dt.datetime.fromtimestamp(last.get("last", error["at"])).strftime("%Y-%m-%d"), line)
            self.assertIn("probe (4)", line)

    def test_setup_check_names_what_is_switched_off(self):
        def said(**saved):
            report = companion.recordings(dict(v=2, addon="1.24.0", **saved))
            return "".join(row[0] for row in SetupCheck(SimpleNamespace(loaded=report)).recording_health())
        self.assertIn("Switched off in the game: Bags, bank and mail, Flight times. Type /fas options",
                      said(off={"items": True, "shops": False, "later": True}, flights={"off": True}))
        for saved in ({}, dict(off="items", flights=3), dict(off={}, flights={})):
            self.assertNotIn("Switched off", said(**saved))
        parts = re.findall(r'^    \{ "(\w+)", "([^"]+)",', (ROOT / "Options.lua").read_text(encoding="utf-8"), re.M)
        self.assertEqual(dict(parts), companion.SWITCHES)

    def test_dungeon_boss_ids(self):
        loot = json.loads((ROOT.parents[1] / "data/atlasloot/loot.json").read_text(encoding="utf-8"))
        ids = sorted({b[1] for i in loot["instances"] if not i["raid"] for b in i["bosses"] if b[1]})
        lines = ["    " + ",".join(map(str, ids[i:i+15])) + "," for i in range(0, len(ids), 15)]
        self.assertIn("\n".join(lines), (ROOT / "DungeonBossIDs.lua").read_text(encoding="utf-8"))

    def test_addon_to_pace(self):
        result = subprocess.check_output([interpreter(), "tests/check_dungeonruns.lua", "emit"],
                                         cwd=ROOT.parents[1], timeout=10, encoding="utf-8")
        db = luasv.load(result)["ForeverAltStatusDB"]
        recorded = companion.recordings(db)["ledgers"]["Test"]["runs"]
        run, = map(dungeonruns.run, recorded)
        self.assertEqual((run.active, run.outside, run.deaths, run.xp), (2700, 40, 1, 22500))
        self.assertTrue(run.whole({642}))
        pace = dungeonruns.pace([run])
        self.assertEqual((pace.kills_hour, pace.all_hour, pace.minutes), (24000, 30000, 45))
