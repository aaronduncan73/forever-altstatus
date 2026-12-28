"""One damaged addon file never hides the rest."""
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from forever_app.program import ownfiles
from forever_app.saved import accounts, altdata, charread
from forever_altstatus.saved.reader import ChangedInput, Unusable
from tests.window_fixture import FAULTS, opened
from tools.smoke_package import sample, sample_market

SKILLS = 'ForeverAltStatusDB = {chars={Ada={level=24,completed={[7]=true}}}}'


class DamagedFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(charread.set_roster, [])
        self.sv = sample(Path(tmp.name))
        (self.sv / "ForeverAltStatus.lua").write_text(SKILLS)
        sample_market(self.sv)

    def test_every_optional_file_can_be_damaged(self):
        whole = altdata.load_all(self.sv)
        self.assertNotIn("load_warnings", whole)
        for path in sorted(self.sv.glob("*.lua")):
            good = path.read_bytes()
            for bad in (good[:len(good) // 2], b"", bytes(2000), good.split(b"=")[0] + b"= 5\n"):
                path.write_bytes(bad)
                with self.subTest(path.name, bad=bad[:20]):
                    self.check_load(path.name)
            path.write_bytes(good)

    def check_load(self, damaged):
        if damaged == "DataStore_Characters.lua":
            with self.assertRaisesRegex(Unusable, "damaged"):
                altdata.load_all(self.sv)
        else:
            data = altdata.load_all(self.sv)
            self.assertEqual([c["name"] for c in data["characters"]], ["Ada", "Bram"])

    def test_the_previous_save_is_used_and_named(self):
        for name in ("ForeverAltStatus.lua", "DataStore_Characters.lua"):
            shutil.copy(self.sv / name, self.sv / (name + ".bak"))
            (self.sv / name).write_text("Broken = {")
        data = altdata.load_all(self.sv)
        self.assertEqual(data["completed"]["Ada"], {7})
        self.assertEqual(data["load_warnings"], [
            "DataStore_Characters.lua is damaged. Its previous save is shown instead.",
            "ForeverAltStatus.lua is damaged. Its previous save is shown instead."])

    def test_prices_come_from_the_previous_scan(self):
        path = self.sv / "Auctionator.lua"
        shutil.copy(path, str(path) + ".bak")
        path.write_bytes(path.read_bytes()[:60])
        data = altdata.load_all(self.sv)
        self.assertEqual(data["markets"][""][2589]["m"], 12)
        self.assertEqual([w.lower() for w in data["market_warnings"]], ["auctionator.lua is damaged."])
        path.write_text("AUCTIONATOR_CONFIG = {\n}\n")          # installed, never scanned
        data = altdata.load_all(self.sv)
        self.assertEqual((data["markets"], data.get("market_warnings")), ({}, None))

    def test_an_unknown_shape_costs_only_that_part(self):
        (self.sv / "Questie.lua").write_text('QuestieConfig = {char={["Ada - X"]={journey={{Event="Quest",'
                                             'Quest=3,Timestamp="soon"}}}}}')
        data = altdata.load_all(self.sv)
        self.assertEqual(data["quest_logs"], {})
        self.assertIn("The quest logs saved for Ada couldn't be read.", data["load_warnings"])
        self.assertEqual(data["completed"]["Ada"], {7})

    def test_one_damaged_entry_costs_only_that_character(self):
        saved = {"ForeverAltStatus.lua": "ForeverAltStatusDB = {chars={Ada={skills={[43]={rank=9,max=10}}},"
                                         "Bram={skills={[43]={rank='x',max=10}}}}}",
                 "AltsForever.lua": 'AltsForeverDB = {chars={["Ada-X"]={reps={[72]="friendly"}},["Bram-X"]={reps={[72]=500}}}}',
                 "DataStore.lua": 'DataStore_CharacterIDs = {Set={["Default..Ada"]=1,["Default..Bram"]=2}}',
                 "DataStore_Inventory.lua": 'DataStore_Inventory_Characters = {{Inventory={}},{Inventory="?"}}'}
        for name, text in saved.items():
            (self.sv / name).write_text(text)
        data = altdata.load_all(self.sv)
        self.assertEqual(data["skills"], {"Ada": {43: (9, 10)}})
        self.assertEqual(data["reputation"][1], {"Bram": {72: 500}})
        self.assertEqual(list(data["equipment"]), ["Ada"])
        self.assertEqual(data["load_warnings"], [
            "The equipment saved for Bram couldn't be read.", "The reputation saved for Ada couldn't be read.",
            "The weapon skills saved for Bram couldn't be read."])

    def test_one_damaged_character_record_costs_only_itself(self):
        path = self.sv / "DataStore_Characters.lua"
        good = path.read_text()
        path.write_text('DataStore_Characters_Info = {{name="Ada", BaseInfo=24, zone={}, maxXP="many", money=50},'
                        ' 7, {name="Bram", BaseInfo="?", restXP={}}}')
        data = altdata.load_all(self.sv)
        ada, bram = data["characters"]
        self.assertEqual((ada["level"], ada["zone"], ada["copper"], bram["level"]), (24, "", 50, 0))
        self.assertEqual(data["load_warnings"], [
            "The maxXP, zone saved for Ada couldn't be read.", "The saved record of one character couldn't be read.",
            "The restXP, BaseInfo saved for Bram couldn't be read."])
        path.write_text(good)
        self.assertNotIn("load_warnings", altdata.load_all(self.sv))

    def test_the_first_load_waits_for_the_game_to_finish_saving(self):
        folders = [("MAIN", str(self.sv))]
        with patch.object(accounts, "load", side_effect=[ChangedInput("x"), "data"]) as load:
            self.assertEqual(accounts.load_settled(folders, wait=0), "data")
        self.assertEqual(load.call_count, 2)
        with patch.object(accounts, "load", side_effect=ChangedInput("x")), \
                self.assertRaisesRegex(Unusable, "still saving"):
            accounts.load_settled(folders, tries=2, wait=0)

    def test_the_window_opens_and_says_so(self):
        (self.sv / "ForeverAltStatus.lua").write_text("ForeverAltStatusDB = {")
        settings = dict(ownfiles.DEFAULT_SETTINGS, auto_download=False, setup_shown=True)
        with patch.object(ownfiles, "load_settings", lambda: dict(settings)), opened(self, self.sv) as window:
            bar = window.app.update_bar
            row = bar.grid_slaves(row=bar.DAMAGED, column=0)[0]
            words = [w.cget("text") for w in row.winfo_children() if w.winfo_class() == "TLabel"]
            self.assertTrue(any("ForeverAltStatus.lua is damaged" in t for t in words), words)
            FAULTS.clear()              # as it should be: the damage is in the log
            next(b for c in row.winfo_children() for b in c.winfo_children()
                 if b.winfo_class() == "TButton").invoke()
            window.describe_load("Refreshed.")
            self.assertFalse(bar.grid_slaves(row=bar.DAMAGED))
            (self.sv / "ForeverAltStatus.lua").write_text(SKILLS)
            window.apply(accounts.load([("MAIN", str(self.sv))], publish_roster=False))
            self.assertFalse(bar.grid_slaves(row=bar.DAMAGED))
            self.assertNotIn("load_warnings", window.app.loaded)
