"""Turn README-windows.md into the PDF that goes in the .exe download.

    python .github/readme_pdf.py README-windows.md "Read Me.pdf" [--channel msedge]

Markdown -> HTML -> a headless browser's print to PDF (A4, page numbers).
Needs: pip install markdown-it-py pygments playwright. On Windows,
--channel msedge uses the Edge already installed, so no browser download.
"""
import argparse
import html
import pathlib

from markdown_it import MarkdownIt
from playwright.sync_api import sync_playwright
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

MONO = "'Courier New', Courier, 'Liberation Mono', monospace"
SANS = "'Segoe UI', 'Helvetica Neue', Arial, 'Liberation Sans', sans-serif"
GOLD = "#8a6d00"

CSS = """
* { box-sizing: border-box; }
html { font-size: 10.5pt; }
body { font-family: %(sans)s; line-height: 1.5; color: #1f2328; margin: 0;
       padding: 0 4px; overflow-wrap: anywhere; }
h1, h2, h3 { line-height: 1.25; break-after: avoid; }
h1 { font-size: 1.9em; color: %(gold)s; border-bottom: 2px solid %(gold)s;
     padding-bottom: .25em; margin-top: 0; }
h2 { font-size: 1.35em; color: %(gold)s; border-bottom: 1px solid #d0d7de;
     padding-bottom: .2em; margin-top: 1.4em; }
a { color: #0969da; text-decoration: none; }
p, li { orphans: 3; widows: 3; }
pre, code { font-family: %(mono)s; }
pre { border: 1px solid #8c959f; border-radius: 4px; background: #f6f8fa;
      padding: 8px 10px; font-size: 9pt; white-space: pre-wrap; }
pre code { background: none; padding: 0; }
:not(pre) > code { font-size: 9.5pt; background: #eff1f3; border-radius: 3px;
                   padding: .1em .3em; }
table { width: 100%%; table-layout: fixed; border-collapse: collapse;
        margin: 1em 0; font-size: .92em; }
th, td { border: 1px solid #d0d7de; padding: 4px 8px; vertical-align: top;
         overflow-wrap: anywhere; }
th { background: #f0f3f6; text-align: left; }
th:first-child { width: 30%%; } th:nth-child(2) { width: 20%%; }
tr { break-inside: avoid; }
p:has(+ pre), p:has(+ table) { break-after: avoid; }
""" % {"sans": SANS, "mono": MONO, "gold": GOLD}

FOOTER = ('<div style="font-size:8px;width:100%;text-align:center;'
          'font-family:Arial,sans-serif;color:#57606a">'
          'Forever Alt Status &middot; <span class="pageNumber"></span> / '
          '<span class="totalPages"></span></div>')


def code_block(code, lang, _attrs):
    try:
        lexer = get_lexer_by_name(lang.split()[0]) if lang else None
    except ClassNotFound:
        lexer = None
    inner = (highlight(code, lexer, HtmlFormatter(nowrap=True)) if lexer
             else html.escape(code))
    return '<pre class="codehilite"><code>%s</code></pre>' % inner


def to_html(text):
    md = MarkdownIt("commonmark", {"highlight": code_block, "html": True})
    md.enable("table")
    style = CSS + HtmlFormatter().get_style_defs(".codehilite")
    return ("<!doctype html><meta charset=utf-8><title>Forever Alt Status</title>"
            "<style>%s</style>%s" % (style, md.render(text)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--channel", help="msedge or chrome: use an installed browser")
    ap.add_argument("--browser", help="path to a Chromium-based browser instead")
    a = ap.parse_args()
    page_html = to_html(pathlib.Path(a.src).read_text(encoding="utf-8"))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=a.channel, executable_path=a.browser)
        page = browser.new_page()
        page.set_content(page_html, wait_until="load")
        page.pdf(path=a.out, format="A4", print_background=True,
                 margin={"top": "20mm", "bottom": "20mm", "left": "20mm", "right": "20mm"},
                 display_header_footer=True, header_template="<span></span>",
                 footer_template=FOOTER)
        browser.close()
    print(a.out)


if __name__ == "__main__":
    main()
