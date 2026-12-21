"""Keep domain imports independent of the application launchers and UI."""
import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "forever_altstatus"


def module_name(path):
    name = path.relative_to(ROOT).with_suffix("").parts
    return ".".join(name[:-1] if name[-1] == "__init__" else name)


def dependencies(tree, package, modules):
    """Include deferred imports and both forms of explicit relative import."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            target = resolve_name("." * node.level + (node.module or ""), package)
            yield target
            for alias in node.names:
                child = f"{target}.{alias.name}"
                if child in modules:
                    yield child


class Architecture(unittest.TestCase):
    def test_no_root_or_window_dependency_or_internal_cycle(self):
        forbidden = {p.stem for p in ROOT.glob("*.py")} | {"tkinter", "tests", "tools"}
        modules = {module_name(p): p for p in PACKAGE.rglob("*.py")}
        self.assertIn(PACKAGE.name, modules)
        graph = TopologicalSorter()
        for name, path in modules.items():
            package = module_name(path.parent / "__init__.py")
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            targets = set(dependencies(tree, package, modules))
            with self.subTest(module=name):
                self.assertFalse({t for t in targets if t.split(".")[0] in forbidden})
            graph.add(name, *targets.intersection(modules))
        graph.prepare()

    def test_planning_boundaries_and_packaging(self):
        spec = ast.parse((ROOT / ".github/ForeverAltStatus.spec").read_text(encoding="utf-8"))
        hidden = next(ast.literal_eval(n.value) for n in spec.body if isinstance(n, ast.Assign)
                      and getattr(n.targets[0], "id", None) == "HIDDEN")
        for module in ("quests.groups", "quests.eligibility", "quests.destination",
                       "quests.paths", "quests.levelling", "equipment.scoring"):
            self.assertIn("forever_altstatus." + module, hidden)
        for name in ("forever_altstatus/quests/routes.py", "hearth.py", "preparation.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            self.assertFalse(attrs.intersection({"_all", "_hubs", "_travel"}), name)

    def test_documented_runtime_matches_build(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn('python-version: "3.12"', workflow)
        self.assertIn("**Python 3.12**", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_deferred_and_relative_imports_are_checked(self):
        source = """from . import ranking
from ..equipment.slots import Worn
def delayed():
    import altgui as gui
"""
        name = "forever_altstatus.quests"
        modules = {name + ".ranking", "forever_altstatus.equipment.slots"}
        actual = dependencies(ast.parse(source), name, modules)
        self.assertEqual(set(actual), modules | {"altgui", name})
