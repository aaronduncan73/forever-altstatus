"""Offline account fixtures. No game installation required."""
from datetime import date
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch
from collections import Counter
import subprocess
import sys

from forever_app.saved import luasv
from tools.smoke_package import sample

from forever_app.program import ownfiles
from forever_app.saved import accounts, altdata
import altstatus
from forever_app.saved import charread, identity
from forever_app.start import carryover


def fixture(home):
    parent = Path(home) / "_forever_" / "WTF" / "Account"
    for number, (account, surname) in enumerate((("BANK", "North"), ("MAIN", "South")), 1):
        sv = parent / account / "SavedVariables"
        shutil.copytree(Path(__file__).parent / "sample-sv", sv)
        (sv / "DataStore_Characters.lua").write_text(
            'DataStore_Characters_Info = {{name="Ada %s",BaseInfo=3117,zone="Elwynn Forest"},'
            '{name="Bram",BaseInfo=2236,zone="Westfall"}}' % surname)
        (sv / "DataStore.lua").write_text(
            'DataStore_CharacterIDs = { Set={["Default..Ada %s"]=1,["Default..Bram"]=2} }\n'
            'DataStore_CharacterGUIDs = {"Player-%d-1","Player-%d-2"}' % (surname, number, number))
        (sv / "Questie.lua").write_text('QuestieConfig = {char={["Bram - Default"]={'
                                       'complete={[%d]=true}}}}' % number)
        (sv / "ForeverAltStatus.lua").write_text(
            'ForeverAltStatusDB = {legacy={updated=%d,who="Bram"},'
            'questSpots={[17]={{kind="start",map=1434,x=0.%d,y=.5,at=100}}},'
            'chars={Bram={pos={map=1434,x=0.%d,y=.5,at=100}}}}' % (number, number, number))
    return str(parent / "MAIN" / "SavedVariables")


def snapshot(folders):
    return {p: p.read_bytes() for _, folder in folders for p in Path(folder).rglob("*") if p.is_file()}


class Accounts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.anchor = fixture(self.home)
        self.folders = accounts.siblings(self.anchor)
        old = charread._SHARED_FIRST.copy()
        self.addCleanup(lambda: charread._SHARED_FIRST.update(old))
        self.addCleanup(charread._SHARED_FIRST.clear)

    def test_session_times_follow_the_account(self):
        for name, path in self.folders:
            seconds = 90 if name == "MAIN" else 120
            (Path(path) / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {v=2,chars={Bram={ledger={quests={{id=1,level=12,seconds=%d,at=100}}}}}}' % seconds)
        data = accounts.load(self.folders)
        self.assertEqual(data["ledgers"]["Bram (BANK)"]["quests"][0]["seconds"], 120)
        self.assertEqual(data["ledgers"]["Bram (MAIN)"]["quests"][0]["seconds"], 90)

    def test_completion_union_is_local_to_each_account(self):
        for name, path in self.folders:
            ids = "1, 1, 3" if name == "BANK" else "4"
            (Path(path) / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB = {chars={Bram={completed={%s}}}}' % ids)
        data = accounts.load(self.folders)
        self.assertEqual(data["completed"], {"Bram (BANK)": {1, 3}, "Bram (MAIN)": {2, 4}})
        self.assertEqual(data["completion_sources"]["Bram (BANK)"], {"Companion": 2, "Questie": 1})
        self.assertEqual(data["completion_sources"]["Bram (MAIN)"], {"Companion": 1, "Questie": 1})

    def test_two_reads_separate_owners_and_no_writes(self):
        before = snapshot(self.folders)
        reader = Mock(wraps=altdata.load_all)
        data = accounts.load(self.folders, reader)
        self.assertEqual([c.args[0] for c in reader.call_args_list], [p for _, p in self.folders])
        rows = {accounts.display(r): r for r in data["characters"]}
        self.assertEqual(set(rows), {"Ada North", "Ada South", "Bram (MAIN)", "Bram (BANK)"})
        self.assertEqual(charread.label("Ada North"), "Ada North")
        self.assertEqual(rows["Ada South"]["account"], "MAIN")
        self.assertEqual(data["completed"], {"Bram (BANK)": {1}, "Bram (MAIN)": {2}})
        self.assertEqual(len(data["quest_spots"][17]), 2)
        self.assertEqual(data["positions"]["Bram (BANK)"]["x"], .1)
        self.assertEqual(data["legacies"]["MAIN"]["updated"], 2)
        self.assertEqual(data["legacies"]["BANK"]["updated"], 1)
        self.assertEqual(set(data["bags"]), {"Ada North", "Ada South"})
        self.assertIn("Bram (BANK)", data["mail"])
        self.assertEqual({row["character"] for row in data["items"] if row["id"] == 2589},
                         {"Ada North", "Ada South"})
        self.assertEqual(identity.owner(rows, "Player-1-2"), "Bram (BANK)")
        self.assertIsNone(identity.owner(rows, "Bram"))
        self.assertEqual(snapshot(self.folders), before)

    def test_no_guid_collision_and_market_revaluation(self):
        parts = [(n, altdata.load_all(p)) for n, p in self.folders]
        for _, data in parts:
            data["characters"][1]["guid"] = None
        day = date(2026, 12, 15)
        later = date(2026, 12, 16)
        old = dict(days=[(day, 5, 5, 1)], m=5, today=day)
        new = dict(days=[(later, 7, 7, 1)], m=7, today=later)
        parts[0][1]["markets"] = {"": {2589: new, 1: old, 2: old}}
        parts[1][1]["markets"] = {"": {2589: old, 1: dict(old, m=10), 2: dict(m=9, days=[])}}
        data = accounts.merge(parts, {"MAIN": 200, "BANK": 100})
        self.assertEqual({k: r["m"] for k, r in data["markets"][""].items()}, {2589: 7, 1: 10, 2: 5})
        self.assertEqual(data["markets"][""][1]["today"], later)
        self.assertEqual(old["today"], day)
        self.assertTrue(all(r["value"] == 7*r["count"] for r in data["items"] if r["id"] == 2589))
        rows = {accounts.display(r): r for r in data["characters"]}
        keys = {identity.key(rows, w) for w in rows}
        self.assertEqual(len(keys), 4)
        self.assertEqual({identity.owner(rows, k) for k in keys}, set(rows))

    def test_settings_single_combined_and_carryover(self):
        settings = {}
        accounts.remember(settings, accounts.Combined(self.anchor))
        source, dest = self.home / "old", self.home / "new"
        source.mkdir()
        dest.mkdir()
        filename = "altstatus-settings.json"
        (source / filename).write_text(json.dumps(settings))
        carryover.carry_over(str(source), str(dest))
        copied = json.loads((dest / filename).read_text())
        self.assertEqual(accounts.folders_for(self.anchor, copied), self.folders)
        accounts.remember(copied, self.anchor)
        self.assertNotIn("accounts", copied)
        single = accounts.folders_for(self.anchor, copied)
        self.assertEqual(single, [("MAIN", self.anchor)])
        self.assertEqual([accounts.display(r) for r in accounts.load(single)["characters"]], ["Ada", "Bram"])
        other = fixture(self.home / "another")
        self.assertEqual(accounts.folders_for(other, settings), [("MAIN", other)])

    def test_failed_reload_does_not_change_the_visible_roster(self):
        def read(path):
            if path == self.anchor:
                raise OSError("unavailable")
            return altdata.load_all(path)

        reader = Mock(side_effect=read)
        charread.set_roster(["Ada North", "Ada South"])
        with self.assertRaises(OSError):
            accounts.load(self.folders, reader)
        self.assertEqual(charread.label("Ada North"), "Ada North")

    def test_combined_level_owners_and_shared_gathering(self):
        for i, (_, folder) in enumerate(self.folders, 1):
            (Path(folder) / "VoidGather.lua").write_text(
                'VoidGatherDB={nodes={[1429]={{k="herb",n="Earthroot",x=0.%d,y=.5}}}}' % i)
            (Path(folder) / "ForeverAltStatus.lua").write_text(
                'ForeverAltStatusDB={chars={Bram={levels={[20]={played=%d}}}}}' % i)
        data = accounts.load(self.folders)
        self.assertEqual(len(data["gathering"][1429]), 2)
        for i, (account, _) in enumerate(self.folders, 1):
            self.assertEqual(data["levels"][f"Bram ({account})"]["rows"][20]["played"], i)

    def test_character_specific_tables_and_legacy_credit(self):
        from types import SimpleNamespace
        from forever_app.legacy import legacy
        parts = [(n, altdata.load_all(p)) for n, p in self.folders]
        for name, data in parts:
            for table in accounts.PERSONAL:
                data[table]["Bram"] = name
            data["reputation"][1]["Bram"] = {72: name}
            data["legacy"].update(credit={1: {2: {"Bram": 7}}}, allocations={"Bram": {}})
            data["catalog"] = {1: {"profession": "Cooking"}}
        merged = accounts.merge(parts, {"BANK": 0, "MAIN": 0})
        for account, _ in parts:
            key = f"Bram ({account})"
            for field in accounts.PERSONAL:
                self.assertEqual(merged[field][key], account)
            self.assertEqual(merged["reputation"][1][key], {72: account})
            state = merged["legacies"][account]
            self.assertEqual(set(state["allocations"]), {key})
            _, credit = legacy.attribution(SimpleNamespace(id=1), {"index": 2}, state, {}, {})
            self.assertEqual(credit, {key})
        self.assertEqual(merged["catalog"][1]["profession"], "Cooking")
        roster = {accounts.display(r): r for r in merged["characters"]}
        self.assertEqual(identity.owner(roster, "name:Bram (MAIN)"), "Bram (MAIN)")
        self.assertIsNone(identity.owner(roster, "name:Bram"))

    def test_per_file_stamp(self):
        import os
        folder = Path(self.folders[0][1])
        path = folder / "Extra.lua"

        def observe():
            return accounts.stamp(self.folders)

        before = observe()
        (folder / "Extra.lua.bak").write_text("ignored")
        self.assertEqual(observe(), before)
        path.write_bytes(b"one")
        os.utime(path, ns=(1000, 1000))
        added = observe()
        self.assertNotEqual(added, before)
        self.assertEqual(added, observe())
        path.write_bytes(b"longer")
        os.utime(path, ns=(1000, 1000))
        resized = observe()
        self.assertNotEqual(resized, added)
        os.utime(path, ns=(900, 900))
        older = observe()
        self.assertNotEqual(older, resized)
        renamed = path.rename(folder / "Renamed.LUA")
        self.assertNotEqual(older, observe())
        renamed.unlink()
        self.assertEqual(before, observe())

    def test_stamp_tracks_each_account_independently(self):
        import os
        for index, (_, folder) in enumerate(self.folders):
            for f in Path(folder).glob("*.lua"):
                os.utime(f, (1000 + index, 1000 + index))
        before = accounts.stamp(self.folders)
        os.utime(Path(self.folders[0][1]) / "Questie.lua", (1001, 1001))
        self.assertNotEqual(accounts.stamp(self.folders), before)

    def test_combined_window_filter_legacy_and_anchor_switch(self):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        import altgui
        from forever_app.window import theme

        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs a display")

        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)

        settings = dict(sv_path=self.anchor, accounts="combined", setup_shown=True,
                        auto_download=False, check_updates_on_start=False, portraits=False)

        def check(root):
            try:
                root.update_idletasks()
                self.assertIn("Combined", root.title())
                tabs = next(w for w in children(root) if isinstance(w, ttk.Notebook))
                pages = {tabs.tab(i, "text"): root.nametowidget(i) for i in tabs.tabs()}
                chars = pages["Characters"]
                tree = next(w for w in children(chars) if isinstance(w, ttk.Treeview))
                self.assertEqual(len(tree.get_children()), 4)
                self.assertIn("Account", tree["columns"])
                picker = next(w for w in children(chars) if isinstance(w, ttk.Combobox))
                picker.set("BANK")
                picker.event_generate("<<ComboboxSelected>>")
                self.assertEqual([tree.set(i, "Account") for i in tree.get_children()], ["BANK"] * 2)
                legacy = pages["Legacy"]
                tabs.select(legacy)
                root.update()
                selector = next(w for w in children(legacy)
                                if isinstance(w, ttk.Combobox) and tuple(w["values"]) == ("BANK", "MAIN"))
                for index, account in enumerate(("BANK", "MAIN"), 1):
                    selector.set(account)
                    selector.event_generate("<<ComboboxSelected>>")
                    self.assertEqual(legacy.account["updated"], index)
                    self.assertIn(f"Bram ({account})", legacy.choice["values"])
                menu = next(w for w in children(root) if isinstance(w, tk.Menu)
                            and w.index("end") == 3 and w.type(3) == "radiobutton"
                            and w.entrycget(3, "label") == accounts.ALL)
                self.assertEqual(menu.type(2), "separator")
                menu.invoke(1)  # choose MAIN, the current anchor
            finally:
                try:
                    root.destroy()
                except tk.TclError:
                    pass

        original = snapshot(self.folders)
        with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.object(tk.Tk, "mainloop", check), \
                patch.multiple(ownfiles, HERE=str(self.home), SETTINGS_FILE=str(self.home / "settings.json"),
                               ROLES_FILE=str(self.home / "roles.json"),
                               load_settings=lambda: settings, save_settings=lambda _: None):
            self.assertEqual(altgui.launch(self.anchor), self.anchor)
        self.assertNotIn("accounts", settings)
        self.assertEqual(snapshot(self.folders), original)


class ShowAccountSetting(unittest.TestCase):
    """One account: the Account column appears only when the setting asks for it."""

    def columns(self, show):
        import tkinter as tk
        from tkinter import ttk
        from unittest.mock import patch
        import altgui
        from forever_app.window import theme

        try:
            tk.Tk().destroy()
        except tk.TclError:
            self.skipTest("Needs a display")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        anchor = fixture(home)
        shutil.rmtree(Path(anchor).parents[1] / "BANK")
        settings = dict(sv_path=anchor, setup_shown=True, auto_download=False,
                        check_updates_on_start=False, portraits=False, show_account=show)
        seen = {}

        def children(widget):
            for child in widget.winfo_children():
                yield child
                yield from children(child)

        def check(root):
            try:
                root.update_idletasks()
                tree = next(w for w in children(root) if isinstance(w, ttk.Treeview))
                seen["columns"] = tuple(tree["columns"])
                seen["menu"] = any(isinstance(w, tk.Menu) and w.index("end") is not None
                                   and w.type(0) == "radiobutton" and w.entrycget(0, "label") == "MAIN"
                                   for w in children(root))
            finally:
                root.destroy()

        old = charread._SHARED_FIRST.copy()
        self.addCleanup(lambda: charread._SHARED_FIRST.update(old))
        self.addCleanup(charread._SHARED_FIRST.clear)
        with patch.multiple(theme, _ROOT=[], _FONTS={}, SIZE=theme.SIZE, FAMILY=theme.FAMILY), \
                patch.object(tk.Tk, "mainloop", check), \
                patch.multiple(ownfiles, HERE=str(home), SETTINGS_FILE=str(home / "settings.json"),
                               ROLES_FILE=str(home / "roles.json"),
                               load_settings=lambda: settings, save_settings=lambda _: None):
            altgui.launch(anchor)
        return seen

    def test_hidden_by_default(self):
        seen = self.columns(False)
        self.assertNotIn("Account", seen["columns"])
        self.assertFalse(seen["menu"])

    def test_shown_when_asked(self):
        seen = self.columns(True)
        self.assertIn("Account", seen["columns"])
        self.assertTrue(seen["menu"])


class RosterIsolation(unittest.TestCase):
    def test_single_reader_failure_preserves_published_names(self):
        from concurrent.futures import ThreadPoolExecutor

        def failing_reader(path):
            charread.set_roster(["Ada Sky", "Ada Moon"])
            self.assertEqual(charread.label("Ada Sky"), "Ada Sky")
            raise ValueError("late failure")

        self.addCleanup(charread.set_roster, [])
        charread.set_roster(["Ada Sky"])
        with ThreadPoolExecutor(max_workers=1) as pool:
            job = pool.submit(accounts.load, [("A", ".")], failing_reader)
            with self.assertRaisesRegex(ValueError, "late failure"):
                job.result()
        self.assertEqual(charread.label("Ada Sky"), "Ada")
        with self.assertRaisesRegex(ValueError, "late failure"):
            accounts.load([("A", ".")], failing_reader)
        self.assertEqual(charread.label("Ada Sky"), "Ada")


class AccountBaseline(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.sv = sample(Path(home.name))
        self.addCleanup(charread.set_roster, [])

    def test_one_parse_per_file(self):
        opened, parsed = Counter(), Counter()
        real_open, parse = open, luasv.load
        current = None

        def observe(path, *args, **kwargs):
            nonlocal current
            stream = real_open(path, *args, **kwargs)
            current = Path(path)
            opened[current.name] += 1
            return stream

        def spy(text):
            parsed[current] += 1
            return parse(text)

        with patch("builtins.open", observe), patch.object(luasv, "load", spy):
            data = altdata.load_all(str(self.sv))
        self.assertEqual({r["name"] for r in data["characters"]}, {"Ada", "Bram"})
        self.assertEqual(parsed, Counter(self.sv.glob("*.lua")))
        self.assertEqual(opened["Syndicator.lua"], 2)  # one raw link scan and one table parse

    def test_cli_streams(self):
        def invoke(*args):
            proc = subprocess.run([sys.executable, altstatus.__file__, "--sv", str(self.sv),
                                   "--json", *args], capture_output=True, text=True, timeout=30)
            return proc.returncode, proc.stdout, proc.stderr

        expected = Path(__file__).with_name("sample-cli.txt").read_text(encoding="utf-8")
        self.assertEqual(invoke(), (0, expected, ""))
        self.assertEqual(invoke("--name", "Ada*Bram"), (1, "", "No characters match those filters.\n"))
        path = self.sv / "DataStore_Characters.lua"
        path.write_text("DataStore_Characters_Info = {}")
        self.assertEqual(invoke(), (1, "", f"No DataStore_Characters_Info in {path} - is Altoholic installed?\n"))
        path.unlink()
        self.assertEqual(invoke(), (1, "", f"No characters in {self.sv}\n"
                                    "Is the companion addon (or Altoholic) on, and has each character logged out once since?\n"))

    def test_duplicate_missing_and_deleted_owners_are_order_independent(self):
        folders = accounts.siblings(fixture(self.sv.parent))
        parts = [(name, altdata.load_all(path)) for name, path in folders]
        for name, data in parts:
            for row in data["characters"]:
                row["guid"] = None if row["name"] == "Bram" else "Player-1-1"
            if name == "MAIN":
                data["characters"] = [r for r in data["characters"] if r["name"] != "Bram"]
        for ordered in (parts, parts[::-1]):
            merged = accounts.merge(ordered, dict.fromkeys(("MAIN", "BANK"), 0))
            rows = {accounts.display(r): r for r in merged["characters"]}
            self.assertEqual(set(rows), {"Ada North", "Ada South", "Bram"})
            self.assertEqual(len({identity.key(rows, name) for name in rows}), 3)
            self.assertEqual(merged["completed"]["Bram"], {1})
            self.assertEqual(merged["completed"]["Bram (MAIN)"], {2})
            self.assertNotIn("Bram (MAIN)", rows)
