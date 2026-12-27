"""The metric and ratchet tests do not need the optional analysis tools."""
import ast
import json
import unittest
from unittest.mock import Mock, patch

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

    def test_xenon_may_omit_empty_packages_only_when_no_blocks_exist(self):
        paths = ["package/__init__.py"]
        with patch.object(quality.Path, "read_text", return_value='"A package."'):
            self.assertEqual(quality.xenon_coverage(paths, {}), [])
            self.assertTrue(quality.xenon_coverage(paths, {paths[0]: {"error": "failed"}}))
        with patch.object(quality.Path, "read_text", return_value="def build(): pass"):
            self.assertTrue(quality.xenon_coverage(paths, {}))
            self.assertFalse(quality.xenon_coverage(paths, {paths[0]: [{"name": "build"}]}))

    def test_policy_retains_all_structural_and_lint_ceilings(self):
        historical = {"a": {"radon": 30, "lines": 111, "PLR0912": 13},
                      "b": {"mi_deficit": 2}, "c": {"C901": 20, "cognitive": 38}}
        enforced = quality.blocking(historical)
        self.assertEqual(enforced, {"a": {"lines": 111, "PLR0912": 13}})
        self.assertEqual(quality.blocking(enforced), enforced)
        self.assertEqual(set(quality.LIMITS) - quality.ADVISORY,
                         {"lines", "module", "depth", "parameters", "PLR0912", "PLR0913", "PLR0915", *quality.COUNTED})
        self.assertIn("radon", historical["a"])

    def test_advice_visible_without_becoming_an_allowance(self):
        scores = {"a": {"lines": 5, "cognitive": 27, "radon": 17}}
        findings = quality.exceptions(scores)
        self.assertFalse(quality.blocking(findings))
        report = quality.summary(scores, findings, [], True)
        self.assertIn("0 failures", report)
        self.assertIn("worse than B", report)
        self.assertIn("| radon | 15 | 1 | Advisory |", report)
        self.assertIn("27 in `a`", report)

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
        with patch.object(quality, "git", side_effect=["sha", "entry", json.dumps(old), ""]):
            previous = quality.inherited("HEAD", local)
        self.assertTrue(list(quality.regressions(local, previous)))

    def test_a_file_that_moved_keeps_its_allowance(self):
        old = {"a.py": {"module": 1200}, "a.py::f": {"lines": 125}, "b.py::g": {"lines": 130}}
        with patch.object(quality, "git", return_value="R097\ta.py\tinner/a.py\n"):
            now = quality.moved("sha", old)
        self.assertEqual(now, {"inner/a.py": old["a.py"], "inner/a.py::f": old["a.py::f"], "b.py::g": old["b.py::g"]})

    def test_counted_findings_belong_to_the_innermost_function(self):
        spans = {"ui.py": [(1, 20, "ui.py::a"), (5, 9, "ui.py::a.b")]}
        self.assertEqual([quality.owner(spans, "ui.py", row) for row in (3, 7, 30)],
                         ["ui.py::a", "ui.py::a.b", "ui.py"])
        self.assertEqual(quality.owner({}, "new.py", 1), "new.py")

    def test_a_new_rule_starts_from_todays_count_once(self):
        old, local = {"a": {"lines": 125}}, {"a": {"lines": 130, "BLE001": 2}}
        for source, allowed in (("LIMITS = {}", 2), ("COUNTED = ()", None)):
            with patch.object(quality.subprocess, "run", return_value=Mock(stdout=source)):
                previous = quality.introduced("sha", old, local)
            self.assertEqual((previous["a"]["lines"], previous["a"].get("BLE001")), (125, allowed))

    def test_duplicate_names_and_module_size(self):
        functions = metrics("def view(): pass\ndef view(): pass\n")
        self.assertIn("ui.py::view#2", functions)
        self.assertEqual(quality.exceptions({"ui.py": {"module": 1001}}),
                         {"ui.py": {"module": 1001}})
