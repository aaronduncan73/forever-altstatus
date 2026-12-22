"""Keep domain imports independent of the application launchers and UI."""
import ast
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "forever_altstatus"
UI = ROOT / "forever_ui"
# View helpers and the note rules an editor may use. Never a tab, launcher or strategyui.
UI_HELPERS = {"briefui", "notemarkup", "strategies", "theme", "widgets"}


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


def violations(name, targets):
    forbidden = {p.stem for p in ROOT.glob("*.py")} | {"tests", "tools"}
    if name.split(".")[0] == PACKAGE.name:
        forbidden.update({"tkinter", "_tkinter", UI.name})
    else:
        forbidden -= UI_HELPERS
    return {t for t in targets if t.split(".")[0] in forbidden}


class Architecture(unittest.TestCase):
    def test_no_root_or_window_dependency_or_internal_cycle(self):
        modules = {module_name(p): p for folder in (PACKAGE, UI) for p in folder.rglob("*.py")}
        for folder in (PACKAGE, UI):
            self.assertIn(folder.name, modules)
        graph = TopologicalSorter()
        for name, path in modules.items():
            package = module_name(path.parent / "__init__.py")
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            targets = set(dependencies(tree, package, modules))
            with self.subTest(module=name):
                self.assertFalse(violations(name, targets))
            graph.add(name, *targets.intersection(modules))
        graph.prepare()

    def test_forbidden_edges(self):
        tree = ast.parse("def deferred():\n import altgui\n from tkinter import ttk\n import forever_ui.jobs")
        targets = set(dependencies(tree, PACKAGE.name, {}))
        self.assertEqual(violations(PACKAGE.name, targets), {"altgui", "tkinter", "forever_ui.jobs"})
        self.assertEqual(violations(UI.name, targets), {"altgui"})
        for name in ("strategyui", "bossreview", "tab_dungeons", "mainwindow", "dungeonshare"):
            self.assertEqual(violations(UI.name, {name, "theme"}), {name})
        for name in UI_HELPERS:
            self.assertEqual(violations(PACKAGE.name, {name}), {name})

    def test_note_editor_helpers_stay_leaves(self):
        """What forever_ui may import must not lead back to a tab, a launcher or itself."""
        back = {"altgui", "bossreview", "mainwindow", "strategyui", UI.name}
        for name in UI_HELPERS:
            tree = ast.parse((ROOT / (name + ".py")).read_text(encoding="utf-8-sig"))
            targets = {t.split(".")[0] for t in dependencies(tree, "", {})}
            self.assertFalse({t for t in targets if t in back or t.startswith("tab_")}, name)

    def test_no_frame_access_in_tests(self):
        for path in (ROOT / "tests").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            used = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
            self.assertFalse(used.intersection({"_getframe", "f_locals"}), path.name)

    def test_planning_boundaries_and_packaging(self):
        spec = ast.parse((ROOT / ".github/ForeverAltStatus.spec").read_text(encoding="utf-8"))
        hidden = next(ast.literal_eval(n.value) for n in spec.body if isinstance(n, ast.Assign)
                      and getattr(n.targets[0], "id", None) == "HIDDEN")
        for path in UI.glob("[!_]*.py"):
            self.assertIn("forever_ui." + path.stem, hidden)
        for module in ("quests.groups", "quests.eligibility", "quests.destination", "quests.itinerary",
                       "quests.paths", "quests.levelling", "equipment.scoring", "maps.request", "journeys.edits",
                       "journeys.hazards", "journeys.book"):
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
