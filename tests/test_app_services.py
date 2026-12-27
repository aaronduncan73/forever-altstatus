"""Hold every use of the shared `App` to what appcore declares."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Lower these when a name goes. A new screen is one service, not a handful of loose names.
MOST_NAMES = 90
MOST_FOR_A_SCREEN = 34


def program():
    for path in sorted((*ROOT.glob("*.py"), *(ROOT / "forever_app").rglob("*.py"), *(ROOT / "forever_ui").rglob("*.py"))):
        yield path, ast.parse(path.read_text(encoding="utf-8-sig"))


def is_app(node):
    return isinstance(node, ast.Name) and node.id == "app" or isinstance(node, ast.Attribute) and node.attr == "app"


def own_members(cls):
    """Methods, class values and everything the class sets on itself."""
    for node in cls.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            yield node.name
        elif isinstance(node, ast.AnnAssign):
            yield node.target.id
        elif isinstance(node, ast.Assign):
            yield from (t.id for t in node.targets if isinstance(t, ast.Name))
    for node in ast.walk(cls):
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and ast.unparse(node.value) == "self":
            yield node.attr


class Services(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = list(program())
        cls.classes = {node.name: node for _, tree in cls.files for node in ast.walk(tree)
                       if isinstance(node, ast.ClassDef)}
        app = cls.classes["App"]
        cls.declared = {n.target.id: ast.unparse(n.annotation) for n in app.body if isinstance(n, ast.AnnAssign)}
        cls.methods = {n.name for n in app.body if isinstance(n, ast.FunctionDef)}

    def members(self, name):
        found = set()
        for base in self.classes[name].bases:
            base = ast.unparse(base).split(".")[-1]
            if base not in self.classes:
                return None                     # a Tk widget: anything may be there
            inherited = self.members(base)
            if inherited is None:
                return None
            found |= inherited
        return found | set(own_members(self.classes[name]))

    def uses(self):
        for path, tree in self.files:
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and is_app(node.value):
                    yield path, node

    def test_every_name_is_declared(self):
        unknown = {f"{path.name}:{node.lineno} app.{node.attr}" for path, node in self.uses()
                   if node.attr not in self.declared and node.attr not in self.methods}
        self.assertFalse(unknown)

    def test_every_service_has_what_is_asked_of_it(self):
        known = {name: self.members(kind) for name, kind in self.declared.items() if kind in self.classes}
        missing = set()
        for path, tree in self.files:
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute) \
                        and is_app(node.value.value):
                    members = known.get(node.value.attr)
                    if members is not None and node.attr not in members:
                        missing.add(f"{path.name}:{node.lineno} app.{node.value.attr}.{node.attr}")
        self.assertFalse(missing)

    def test_a_shared_part_finds_what_it_expects_of_its_owner(self):
        """A class such as GearResults lists what the tab built on it provides."""
        missing = set()
        for cls in self.classes.values():
            for base in (self.classes.get(ast.unparse(b)) for b in cls.bases):
                expected = {n.target.id for n in base.body if isinstance(n, ast.AnnAssign) and n.value is None} if base else ()
                parts = [cls, *(self.classes[ast.unparse(b)] for b in cls.bases if ast.unparse(b) in self.classes)]
                has = {name for part in parts for name in own_members(ast.ClassDef(
                    name="", bases=[], keywords=[], decorator_list=[],
                    body=[n for n in part.body if not (isinstance(n, ast.AnnAssign) and n.value is None)]))}
                missing |= {f"{cls.name} has no {name}, which {base.name} uses" for name in set(expected) - has}
        self.assertFalse(missing)

    def test_the_parts_of_the_dungeons_tab(self):
        """`self.tab.loot.bosses_of`: the part has it, whichever file asks."""
        made = {node.targets[0].attr: node.value.func.id for node in ast.walk(self.classes["DungeonTab"])
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and ast.unparse(node.value).endswith("(self)")}
        parts = {name: self.members(kind) for name, kind in made.items()}
        self.assertEqual(len(parts), 7)
        missing = set()
        for path, tree in self.files:
            inside = path.name.startswith("dungeon") or path.name in ("floorrender.py", "tab_dungeons.py")
            for node in ast.walk(tree):
                if not isinstance(node, ast.Attribute) or not isinstance(node.value, ast.Attribute):
                    continue
                owner = ast.unparse(node.value.value)
                asked = owner.endswith("dungeons_tab") or inside and owner == "self.tab" or \
                    path.name == "tab_dungeons.py" and owner == "self"
                if asked and node.attr not in parts.get(node.value.attr, {node.attr}):
                    missing.add(f"{path.name}:{node.lineno} {node.value.attr}.{node.attr}")
        self.assertFalse(missing)

    def test_the_list_does_not_grow(self):
        self.assertLessEqual(len(self.declared), MOST_NAMES)
        used = {}
        for path, node in self.uses():
            used.setdefault(path.name, set()).add(node.attr)
        del used["mainwindow.py"]               # it puts the services together
        for name, names in used.items():
            with self.subTest(file=name):
                self.assertLessEqual(len(names), MOST_FOR_A_SCREEN)


if __name__ == "__main__":
    unittest.main()
