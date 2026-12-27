"""The Read Me and its pages: every link goes somewhere, and every page can be reached."""
import ast
from pathlib import Path
import re
import unittest

from forever_app.help import helptopics
from forever_app.start import capabilities

ROOT = Path(__file__).resolve().parents[1]
PAGES = [ROOT/name for name in ("README.md", "README-mac.md", "README-windows.md", "MAINTAINABILITY.md",
                                    "CONTRIBUTING.md")] \
    + sorted((ROOT/"docs").glob("*.md"))


def prose(path):
    """The page without code blocks and `code`, where a bracket isn't a link."""
    text = re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "code", text)


def anchors(path):
    """The addresses GitHub gives the headings of a page."""
    heads = re.findall(r"^#+ (.+)$", re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S), re.M)
    return {re.sub(r"[^\w\- ]", "", head.lower()).strip().replace(" ", "-") for head in heads}


def links(path):
    """(link, file, heading) of each link to something in the project, those in HTML too."""
    for link in re.findall(r'(?:\]\(|\b(?:src|href)=")([^)"\s]+)', prose(path)):
        if not re.match(r"[a-z]+:", link):
            name, _, heading = link.partition("#")
            yield link, (path.parent/name).resolve() if name else path, heading


def program_texts():
    """Every text in the program's code, without the dots that a menu puts after some of its names."""
    for path in [*ROOT.glob("*.py"), *(ROOT/"forever_altstatus").rglob("*.py"), *(ROOT/"forever_ui").rglob("*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value.rstrip(".…")


class Pages(unittest.TestCase):
    def test_every_link_goes_somewhere(self):
        for path in PAGES:
            for link, target, heading in links(path):
                with self.subTest(page=path.name, link=link):
                    self.assertTrue(target.exists())
                    self.assertTrue(not heading or heading in anchors(target))

    def test_the_read_me_names_every_tab(self):
        table = " ".join(re.findall(r"^\| (\[.+?) \|", (ROOT/"README.md").read_text(encoding="utf-8"), re.M))
        self.assertEqual([], [tab for tab in helptopics.VISITS if not re.search(r"\b%s\b" % re.escape(tab), table)])

    def test_every_picture_is_shown_and_described(self):
        shown = set()
        for path in PAGES:
            pictures = re.findall(r"!\[([^]]*)\]\(([^)\s]+)\)", prose(path))
            pictures += [(alt, name) for name, alt in re.findall(r'<img src="([^"]+)"[^>]* alt="([^"]*)"', prose(path))]
            for alt, name in pictures:
                with self.subTest(page=path.name, picture=name):
                    self.assertGreaterEqual(len(alt.split()), 8)
                shown.add((path.parent/name).resolve())
        self.assertEqual(set((ROOT/"docs").glob("*.png")), shown)

    def test_the_read_me_leads_to_every_page(self):
        reached, todo = set(), [ROOT/"README.md"]
        while todo:
            page = todo.pop()
            if page not in reached:
                reached.add(page)
                todo.extend(target for _, target, _ in links(page) if target.suffix == ".md")
        self.assertLessEqual(set((ROOT/"docs").glob("*.md")), reached)

    def test_the_guides_and_the_program_send_people_to_the_same_page_for_an_addon(self):
        pages = {addon.name: addon.page for addon in capabilities.ADDONS if addon.page and addon.name != "QuestieDB"}
        self.assertEqual({addon.name for addon in capabilities.ADDONS if not addon.page}, {"Forever Alt Status", "VendorPrices"})
        for name, linked in (("README.md", 5), ("README-windows.md", 5), ("docs/addons.md", len(pages))):
            text = (ROOT/name).read_text(encoding="utf-8")
            links = dict(re.findall(r"^\| \[\*\*([^*]+)\*\*\]\(([^)]+)\)", text, re.M))
            self.assertEqual({label: link for label, link in links.items() if label in pages},
                             {label: pages[label] for label in links if label in pages})
            self.assertEqual(len(set(links) & set(pages)), linked, name)
            for label in re.findall(r"^\| \*\*([^*]+)\*\* ", text, re.M):
                self.assertNotIn(label, pages, name)            # named, but without its link

    def test_the_guides_name_the_menus_as_the_program_does(self):
        texts = set(program_texts())
        places = [(path.name, " ".join(place.split())) for path in PAGES
                  for place in re.findall(r"\*\*((?:Characters|Data|View|Help)\s>\s[^*]+)\*\*", prose(path))]
        self.assertGreater(len(places), 30)
        self.assertEqual([], [(page, place) for page, place in places
                              if any(name.rstrip(".…") not in texts for name in place.split(" > "))])

    def test_every_module_is_described(self):
        listed = set(re.findall(r"^\| `([^`]+\.py)` \|", (ROOT/"docs/files.md").read_text(encoding="utf-8"), re.M))
        ours = {path.name for path in ROOT.glob("*.py")}
        for package in ("forever_altstatus", "forever_ui", "tools"):
            ours |= {path.relative_to(ROOT/package).as_posix() for path in (ROOT/package).rglob("*.py")
                     if path.name != "__init__.py"}
        self.assertEqual(ours - listed, set(), "Add these to docs/files.md")
        self.assertEqual(listed - ours, set(), "docs/files.md lists files that have gone")


if __name__ == "__main__":
    unittest.main()
