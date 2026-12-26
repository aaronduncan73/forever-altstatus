"""Keep domain imports independent of the application launchers and UI."""
import ast
from graphlib import CycleError, TopologicalSorter
from importlib import import_module
from importlib.util import find_spec, resolve_name
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "forever_altstatus"
UI = ROOT / "forever_ui"
# View helpers and the note rules an editor may use. Never a tab, launcher or strategyui.
UI_HELPERS = {"briefui", "listkeys", "notemarkup", "strategies", "theme", "widgets"}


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


def imported_modules(tree, package, ours):
    """{name in this file: module} for each of our modules it imports."""
    found = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            pairs = [(a.asname or a.name.split(".")[0], a.name if a.asname else a.name.split(".")[0]) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = resolve_name("." * node.level + (node.module or ""), package)
            pairs = [(a.asname or a.name, base + "." + a.name) for a in node.names]
        else:
            continue
        for local, target in pairs:
            if target.split(".")[0] in ours and find_spec_or_none(target):
                found[local] = import_module(target)
    return found


def find_spec_or_none(name):
    try:
        return find_spec(name)
    except ModuleNotFoundError:               # a class or function, not a module
        return None


def missing_names(tree, package, ours):
    """module.name read where the module has no such name. A local variable or
    argument with the module's name hides the module, so those are left out."""
    modules = imported_modules(tree, package, ours)
    hidden = {n.arg for n in ast.walk(tree) if isinstance(n, ast.arg)}
    hidden |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return {f"{n.value.id}.{n.attr}" for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name)
            and n.value.id in modules.keys() - hidden and not hasattr(modules[n.value.id], n.attr)}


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

    def test_no_import_loops(self):
        """Each file can be read, tested and moved on its own. Imports inside functions count."""
        modules = {module_name(p): p for p in (*ROOT.glob("*.py"), *PACKAGE.rglob("*.py"), *UI.rglob("*.py"))}
        graph = TopologicalSorter()
        for name, path in modules.items():
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            # Nothing under `if TYPE_CHECKING:` is imported when the program runs.
            tree.body = [n for n in tree.body if not (isinstance(n, ast.If) and ast.unparse(n.test) == "TYPE_CHECKING")]
            targets = set(dependencies(tree, module_name(path.parent / "__init__.py"), modules))
            graph.add(name, *targets.intersection(modules) - {name})
        try:
            graph.prepare()
        except CycleError as error:
            self.fail("These files import each other: " + " <- ".join(error.args[1]))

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
        spec = (ROOT / ".github/ForeverAltStatus.spec").read_text(encoding="utf-8")
        built = {"SPECPATH": str(ROOT / ".github")}
        exec(compile(spec.partition("def analyse(")[0], "<spec>", "exec"), built)     # up to where the build starts
        hidden = built["HIDDEN"]
        ours = [*ROOT.glob("*.py"), *PACKAGE.rglob("*.py"), *UI.rglob("*.py")]
        self.assertEqual(set(hidden), {module_name(path) for path in ours} | {"PIL._tkinter_finder"})
        self.assertEqual(len(hidden), len(set(hidden)))
        for name in ("forever_altstatus/quests/routes.py", "hearth.py", "preparation.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            self.assertFalse(attrs.intersection({"_all", "_hubs", "_travel"}), name)

    def test_names_used_from_our_modules_exist(self):
        """`module.name` left behind when the name moves fails only when that line runs."""
        ours = {p.stem for p in ROOT.glob("*.py")} | {PACKAGE.name, UI.name}
        for path in [*ROOT.glob("*.py"), *PACKAGE.rglob("*.py"), *UI.rglob("*.py")]:
            package = module_name(path.parent / "__init__.py")
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            self.assertEqual(missing_names(tree, package, ours), set(), path.name)
        moved = ast.parse("import altdata\nimport legacy as old\naltdata.gone\nold.table\ndef f(altdata): altdata.x")
        self.assertEqual(missing_names(moved, "", ours), set())
        moved = ast.parse("import altdata\naltdata.gone")
        self.assertEqual(missing_names(moved, "", ours), {"altdata.gone"})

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
