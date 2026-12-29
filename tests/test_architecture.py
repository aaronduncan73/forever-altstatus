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
APP = ROOT / "forever_app"
# View helpers and the note rules an editor may use. Never a tab, launcher or strategyui.
UI_HELPERS = {"forever_app.dungeons.briefui", "forever_app.dungeons.notemarkup", "forever_app.dungeons.strategies",
              "forever_app.window.listkeys", "forever_app.window.theme", "forever_app.window.widgets"}
# What is started. Everything else has a folder.
STARTED = {"ahprice", "altgui", "altstatus"}


def program():
    """Every module of the program."""
    return [*ROOT.glob("*.py"), *(path for folder in (PACKAGE, UI, APP) for path in folder.rglob("*.py"))]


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
        forbidden.update({"tkinter", "_tkinter", UI.name, APP.name})
        return {t for t in targets if t.split(".")[0] in forbidden}
    # `from forever_app.window import theme` names the folder and the module. The folder alone is harmless.
    folders = {module_name(path.parent) for path in APP.rglob("__init__.py")}
    return {t for t in targets if t.split(".")[0] in forbidden
            or t.split(".")[0] == APP.name and t not in folders
            and not any(t == helper or t.startswith(helper + ".") for helper in UI_HELPERS)}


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
            targets = set(dependencies(tree, package, {module_name(p) for p in program()}))
            with self.subTest(module=name):
                self.assertFalse(violations(name, targets))
            graph.add(name, *targets.intersection(modules))
        graph.prepare()

    def test_no_import_loops(self):
        """Each file can be read, tested and moved on its own. Imports inside functions count."""
        modules = {module_name(p): p for p in program()}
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

    def test_only_what_is_started_is_at_the_top(self):
        """A new module goes into the folder of its subject: see docs/files.md."""
        self.assertEqual({path.stem for path in ROOT.glob("*.py")}, STARTED)

    def test_only_safefile_replaces_files(self):
        """Its `put` tries again when Windows refuses because another program reads the old file at that moment."""
        replacing = {module_name(path) for path in program() for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig")))
                     if isinstance(node, ast.Attribute) and node.attr == "replace" and getattr(node.value, "id", "") == "os"}
        self.assertEqual(replacing, {"forever_app.program.safefile"})

    def test_forbidden_edges(self):
        tree = ast.parse("def deferred():\n import altgui\n from tkinter import ttk\n import forever_ui.jobs")
        targets = set(dependencies(tree, PACKAGE.name, {}))
        self.assertEqual(violations(PACKAGE.name, targets), {"altgui", "tkinter", "forever_ui.jobs"})
        self.assertEqual(violations(UI.name, targets), {"altgui"})
        for name in ("dungeons.strategyui", "dungeons.bossreview", "dungeons.tab_dungeons", "start.mainwindow",
                     "dungeons.dungeonshare"):
            name = f"{APP.name}.{name}"
            self.assertEqual(violations(UI.name, {name, "forever_app.window", "forever_app.window.theme"}), {name})
        for name in UI_HELPERS:
            self.assertEqual(violations(PACKAGE.name, {name}), {name})

    def test_note_editor_helpers_stay_leaves(self):
        """What forever_ui may import must not lead back to a tab, a launcher or itself."""
        back = {"altgui", "bossreview", "mainwindow", "strategyui", UI.name}
        modules = {module_name(p) for p in program()}
        for name in UI_HELPERS:
            tree = ast.parse((ROOT / (name.replace(".", "/") + ".py")).read_text(encoding="utf-8-sig"))
            parts = {part for target in dependencies(tree, "", modules) for part in target.split(".")}
            self.assertFalse({part for part in parts if part in back or part.startswith("tab_")}, name)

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
        ours = program()
        self.assertEqual(set(hidden), {module_name(path) for path in ours} | {"PIL._tkinter_finder"})
        self.assertEqual(len(hidden), len(set(hidden)))
        for name in ("forever_altstatus/quests/routes.py", "forever_app/quests/hearth.py", "forever_app/dungeons/preparation.py"):
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
            attrs = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
            self.assertFalse(attrs.intersection({"_all", "_hubs", "_travel"}), name)

    def test_names_used_from_our_modules_exist(self):
        """`module.name` left behind when the name moves fails only when that line runs."""
        ours = {p.stem for p in ROOT.glob("*.py")} | {PACKAGE.name, UI.name, APP.name}
        for path in program():
            package = module_name(path.parent / "__init__.py")
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            self.assertEqual(missing_names(tree, package, ours), set(), path.name)
        moved = ast.parse("from forever_app.saved import altdata\nfrom forever_app.legacy import legacy as old\naltdata.gone\nold.table\ndef f(altdata): altdata.x")
        self.assertEqual(missing_names(moved, "", ours), set())
        moved = ast.parse("from forever_app.saved import altdata\naltdata.gone")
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
