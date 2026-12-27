from contextlib import redirect_stdout, redirect_stderr
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ahprice
from forever_app.saved import altdata, belongings
from tests.test_safe_saving import window


class Prices(unittest.TestCase):
    def test_empty_partial_all_and_zero(self):
        rows = [{"value": None} for _ in range(3)]
        self.assertEqual(altdata.coverage(rows), "No auction prices · 3 stacks unpriced")
        rows[0]["value"] = 124000
        self.assertIn("1 of 3 stacks priced", altdata.coverage(rows))
        rows[1]["value"] = rows[2]["value"] = 0
        self.assertEqual(altdata.coverage(rows), "Priced subtotal 12g 40s 00c · 3 of 3 stacks priced")
        self.assertEqual(altdata.price_text(0), "0c")
        self.assertEqual(altdata.price_text(None), "no price")

    def test_groups_count_original_stacks(self):
        def check(ui):
            tab = ui.items.items_tab
            ui.app.items[:] = [
                dict(id=i, item="Test %s" % i, character="Ada", where=bucket,
                     count=1, unit=value, value=value)
                for i, bucket, value in [(1, "bank", None), (1, "bags", None), (2, "bags", 0)]]
            for grouped in (False, True):
                ui.items.group_var.set(grouped)
                ui.items.fill_items()
                self.assertIn("1 of 3 stacks priced", tab.footer["text"])
                values = [tab.tree.set(iid, "Value") for iid in tab.tree.get_children()]
                self.assertEqual(values.count("no price"), 1 if grouped else 2)
                self.assertIn("0c", values)

        with tempfile.TemporaryDirectory() as folder:
            window(self, Path(folder), check)

    def test_coverage_only_on_stderr(self):
        items = [dict(id=i, count=2, item="Bread") for i in (1, 2)]

        def run(fmt, *options):
            out, err = io.StringIO(), io.StringIO()
            with patch("sys.argv", ["ahprice", "--sv", tmp, "--holdings", fmt, *options]), \
                    patch.object(belongings, "collect_items", return_value=items), \
                    patch.object(ahprice, "load", return_value={"Realm": {"1": {"m": 12}}}), \
                    redirect_stdout(out), redirect_stderr(err):
                ahprice.main()
            return out.getvalue(), err.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "DataStore_Containers.lua").touch()
            for fmt in ("--csv", "--json"):
                original, quiet = run(fmt)
                summary, message = run(fmt, "--coverage")
                self.assertEqual(original, summary)
                self.assertEqual(quiet, "")
                self.assertIn("1 of 2 stacks priced", message)
                self.assertIn("24", original)
