"""The metric and ratchet tests do not need the optional analysis tools."""
import ast
import json
import unittest
from unittest.mock import patch

from tools import maintainability as quality


def metrics(source):
    return {key: quality.function_metrics(node, method)
            for key, node, method in quality.symbols(ast.parse(source), "ui.py")}


class Maintainability(unittest.TestCase):
    def test_builder_cannot_hide_large_nested_functions(self):
        functions = metrics("def build():\n    def work():\n" + "        pass\n" * 100)
        self.assertEqual(functions["ui.py::build"]["lines"], 102)
        self.assertEqual(functions["ui.py::build.work"]["lines"], 101)
        self.assertEqual(len(quality.exceptions(functions)), 2)

    def test_threshold_is_inclusive(self):
        functions = metrics("def build():\n" + "    pass\n" * 99)
        self.assertEqual(quality.exceptions(functions), {})

    def test_method_arguments_and_independent_control_flow(self):
        functions = metrics("""class Tab:
    async def draw(self, a, /, b, *args, pick, **kw):
        def callback():
            if a and b:
                if pick:
                    return
        if a:
            return
        elif b:
            return
""")
        draw = functions["ui.py::Tab.draw"]
        self.assertEqual((draw["parameters"], draw["depth"], draw["cognitive"]), (5, 1, 2))
        child = functions["ui.py::Tab.draw.callback"]
        self.assertEqual((child["depth"], child["cognitive"]), (2, 4))

    def test_debt_is_per_symbol_and_per_measure(self):
        old = {"a": {"lines": 130, "radon": 20}}
        current = {"a": {"lines": 120, "radon": 21}, "b": {"lines": 101}}
        self.assertEqual(list(quality.regressions(current, old)),
                         ["a radon 21 > 20", "b lines 101 > 100"])
        self.assertEqual(list(quality.regressions({}, old)), [])
        self.assertEqual(old, json.loads(quality.serialise(old)))

    def test_pr_cannot_grant_itself_a_higher_limit(self):
        old = {"a": {"lines": 125}}
        local = {"a": {"lines": 126}}
        with patch.object(quality, "git", side_effect=["sha", "entry", json.dumps(old)]):
            previous = quality.inherited("HEAD", local)
        self.assertTrue(list(quality.regressions(local, previous)))

    def test_duplicate_names_and_module_size(self):
        functions = metrics("def view(): pass\ndef view(): pass\n")
        self.assertIn("ui.py::view#2", functions)
        self.assertEqual(quality.exceptions({"ui.py": {"module": 1001}}),
                         {"ui.py": {"module": 1001}})
