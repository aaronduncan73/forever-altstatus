"""Offline checks for the contributor and maintainer commands."""
from contextlib import redirect_stdout
import csv
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import export_voidgather as vg
from tools import make_voidgather as build


class Contributions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.raw = self.home / "VoidGather.lua"
        self.share = self.home / "share.json"
        self.ledger = self.home / "ledger.json"
        self.review = self.home / "review.json"
        self.output = self.home / "data"
        self.ledger.write_text(build.document(dict(personal=[], community=[])), encoding="utf-8")
        self.data = json.loads(vg.contents(build.OUTPUT / "nodes.json"))
        self.names = vg.catalogue(self.data)
        self.raw.write_text('''VoidGatherDB = {
            owner="Ada",
            nodes={[1429]={
                {k="herb",n=" earthRoot ",x=.1,y=.2,c=1,t=1797511234},
                {k="herb",n="Earthroot",x=.1,y=.2,c=2},
                {k="herb",n="Earthroot",x=.6,y=.5,c=0,seen=1},
                {k="herb",n="Earthroot",x=.7,y=.5,c=1,by={Bram=true}},
                {k="herb",n="Ada",x=.2,y=.5,c=3},
                {k="mining",n="Earthroot",x=.3,y=.5,c=1},
                {k="herb",n="Earthroot",x=nan,y=.5,c=1},
                {k="herb",n="Earthroot",x=0,y=0,c=1},
                {k="herb",n="Earthroot",x=1.1,y=.5,c=1}},
                [999999]={{k="herb",n="Peacebloom",x=.2,y=.2,c=1}}},
            shared={[1429]={{k="mining",n="Tin Vein",x=.4,y=.8,c=5,f="Bram"}}}
        }''', encoding="utf-8")

    def test_export_is_minimal(self):
        before = self.raw.read_bytes()
        with redirect_stdout(StringIO()):
            vg.export(self.raw, self.share)
        self.assertEqual(json.loads(vg.contents(self.share)),
                         dict(format=vg.FORMAT, spots=[[1429, "h", 1000, 2000, "Earthroot"]]))
        self.assertEqual(vg.own(self.raw, self.names)[1]["no personal gather"], 2)
        with self.assertRaises(FileExistsError):
            vg.export(self.raw, self.raw)
        self.assertEqual(self.raw.read_bytes(), before)

    def test_bad_lua_never_executed_or_echoed(self):
        self.raw.write_text('VoidGatherDB = { nodes = Ada() }', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Cannot parse") as error:
            vg.export(self.raw, self.share)
        self.assertNotIn("Ada", str(error.exception))
        self.assertFalse(self.share.exists())

    def test_strict_community_schema(self):
        good = [1429, "m", 4500, 5500, "Copper Vein"]
        for i, bad in [(0, True), (0, 1414), (1, "h"), (2, 10000), (3, False), (3, 2.5), (4, "Bram")]:
            row = good[:]
            row[i] = bad
            self.share.write_text(json.dumps(dict(format=vg.FORMAT, spots=[good, row])), encoding="utf-8")
            with self.assertRaises(ValueError):
                build.validated(self.share, self.names)
        for text in ('{"format":"forever-gathers-v1","spots":[],"by":"Ada"}',
                     '{"format":"forever-gathers-v1","spots":[],"spots":[]}', vg.contents(self.raw)):
            self.share.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                build.validated(self.share, self.names)

    def test_radii_and_seed_priority(self):
        index = build.Index()
        own = (1429, "h", 1000, 1000, "Earthroot")
        self.assertTrue(index.add(own, seed=True))
        self.assertFalse(index.add((1429, "h", 1030, 1000, "Earthroot")))  # 10.4 yd
        self.assertTrue(index.add((1429, "h", 1040, 1000, "Earthroot")))   # 13.9 yd
        self.assertTrue(index.add((1429, "h", 1000, 1000, "Peacebloom")))
        self.assertTrue(index.add((1411, "h", 1000, 1000, "Earthroot")))
        self.assertTrue(index.add((1429, "s", 1000, 1000, "Durotar Tiger")))
        self.assertFalse(index.add((1429, "s", 1100, 1000, "Durotar Tiger")))
        self.assertTrue(index.add((1429, "s", 1140, 1000, "Durotar Tiger")))

    def run_build(self, **kwargs):
        # Use a fresh fixed-size upstream fixture even after real approvals land.
        maps = {str(mid): [] for mid in range(1, 24)}
        maps["1411"] = [["h", 1, 1, "Earthroot"]] * 1147
        snapshot = dict(maps=maps, requirements=self.data["requirements"])
        with patch.object(build, "parse", return_value=snapshot), \
                patch.object(build.subprocess, "check_output", return_value=b"fixture"), \
                redirect_stdout(StringIO()):
            build.generate(self.home, self.output, ledger=self.ledger, **kwargs)

    def test_review_approval_and_rebuild(self):
        self.share.write_text(json.dumps(dict(format=vg.FORMAT, spots=[
            [1429, "m", 3000, 2000, "Tin Vein"], [1429, "h", 1001, 2000, "Earthroot"],
            [1411, "h", 1, 1, "Earthroot"]])), encoding="utf-8")
        report = self.home / "coverage.csv"
        self.run_build(review=self.review, personal=[self.raw], community=[self.share], report=report)
        self.assertFalse(self.output.exists())
        candidate = build.validated(self.review, self.names, review=True)
        self.assertEqual(candidate["personal"], [(1429, "h", 1000, 2000, "Earthroot")])
        self.assertEqual(candidate["community"], [(1429, "m", 3000, 2000, "Tin Vein")])
        rows = list(csv.DictReader(vg.contents(report).splitlines()))
        self.assertEqual(sum(int(r["After"]) for r in rows), 1149)
        self.assertEqual(sum(int(r["Before"]) for r in rows), 1147)
        with self.assertRaises(ValueError):
            self.run_build(approve=self.review)
        with self.assertRaises(ValueError):
            self.run_build(personal=[self.raw])
        with self.assertRaises(ValueError):
            self.run_build(approve=self.share, confirm=True)
        self.assertFalse(self.output.exists())
        self.run_build(approve=self.review, confirm=True)
        before = (self.output / "nodes.json").read_bytes()
        self.run_build(approve=self.review, confirm=True)
        self.assertEqual((self.output / "nodes.json").read_bytes(), before)
        self.assertEqual(build.validated(self.ledger, self.names, review=True), candidate)
        self.raw.unlink()
        self.share.unlink()
        self.run_build(check=True)
        self.run_build()
        self.assertEqual((self.output / "nodes.json").read_bytes(), before)
        (self.output / "nodes.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_build(check=True)
