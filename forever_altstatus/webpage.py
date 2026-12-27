"""Your characters as a web page: one file that opens on a phone or at a friend's, and that needs no internet itself."""
from html import escape
from typing import NamedTuple

HOME = "https://github.com/aaronduncan73/forever-altstatus"
STYLE = """
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0 auto;max-width:46rem;padding:1rem .8rem 3rem;background:#161410;color:#ddd6c8;font:1rem/1.45 system-ui,sans-serif}
h1{margin:.2rem 0;color:#ffd100;font-size:1.4rem}
h2{margin:1.1rem 0 .3rem;color:#ffd100;font-size:1rem}
a{color:inherit;text-decoration-color:#6b6350;text-underline-offset:.2em}
.dim,dt,small{color:#a39b8b}
details{margin:.6rem 0;background:#211e18;border:1px solid #3a352a;border-radius:.5rem}
summary{padding:.8rem;cursor:pointer;font-size:1.1rem}
summary b{margin-right:.5rem}
section{padding:0 .8rem .9rem;overflow:hidden}
img{float:right;height:15rem;margin:0 0 .5rem .8rem}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.15rem .9rem;margin:0}
dd{margin:0}
ul{margin:0;padding:0;list-style:none}
li{padding:.3rem 0;border-top:1px solid #2e2a21}
li small{display:block}
footer{margin-top:2rem;font-size:.9rem}
"""


class Line(NamedTuple):
    words: str
    beside: str = ""            # smaller, below it
    colour: str = ""
    link: str = ""


class Person(NamedTuple):
    name: str
    colour: str                 # their class's
    kind: str                   # "38 Night Elf Druid"
    facts: tuple = ()           # ((label, words), ...)
    lists: tuple = ()           # ((heading, (Line, ...)), ...)
    picture: str = ""           # the picture itself, as a data: address


def coloured(words, colour):
    return '<span style="color:%s">%s</span>' % (escape(colour), escape(words)) if colour else escape(words)


def line(entry):
    words = coloured(entry.words, entry.colour)
    if entry.link:
        words = '<a href="%s">%s</a>' % (escape(entry.link), words)
    return "<li>%s%s</li>" % (words, "<small>%s</small>" % escape(entry.beside) if entry.beside else "")


def person(who, first):
    parts = ['<details%s><summary><b>%s</b> <span class="dim">%s</span></summary><section>' % (
        " open" if first else "", coloured(who.name, who.colour), escape(who.kind))]
    if who.picture:
        parts.append('<img src="%s" alt="">' % escape(who.picture))
    if who.facts:
        parts.append("<dl>%s</dl>" % "".join("<dt>%s</dt><dd>%s</dd>" % (escape(label), escape(words)) for label, words in who.facts))
    parts += ["<h2>%s</h2><ul>%s</ul>" % (escape(heading), "".join(map(line, entries))) for heading, entries in who.lists if entries]
    return "".join(parts) + "</section></details>"


def page(people, seen, version):
    """The whole file. `seen`: when the newest of it was saved by the game."""
    title = people[0].name if len(people) == 1 else "My characters"
    return "\n".join((
        '<!DOCTYPE html>', '<html lang="en"><head><meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">', '<meta name="robots" content="noindex">',
        "<title>%s</title><style>%s</style></head><body>" % (escape(title), STYLE),
        '<h1>%s</h1><p class="dim">World of Warcraft: Forever, as the game saved them up to %s</p>' % (escape(title), escape(seen)),
        *(person(who, not n) for n, who in enumerate(people)),
        '<footer class="dim">Made with <a href="%s">Forever Alt Status</a> %s</footer></body></html>' % (HOME, escape(version)), ""))
