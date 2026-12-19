"""Render a Markdown file (the README) to an A4 PDF through a headless browser.

Usage::

    python scripts/md2pdf.py README.md README.pdf

Needs ``python -m pip install markdown playwright`` (and a browser: Chrome, Edge, or
``python -m playwright install chromium``).
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import markdown
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _browser import launch  # noqa: E402

CSS = """
@page { size: A4; margin: 20mm 18mm 20mm 18mm; }
body { font-family: "Liberation Sans", Arial, sans-serif; font-size: 10.8pt; line-height: 1.45; color: #1d2125; }
h1 { font-size: 21pt; margin: 0 0 6pt; letter-spacing: -0.01em; }
h2 { font-size: 13.5pt; margin: 18pt 0 6pt; padding-bottom: 3pt; border-bottom: 1px solid #d9d6cc; page-break-after: avoid; }
p, li { margin: 4pt 0; }
ul, ol { padding-left: 18pt; }
code { font-family: "DejaVu Sans Mono", Consolas, monospace; font-size: 9.2pt; background: #f1efe8; padding: 0 2pt; border-radius: 2pt; }
pre { background: #f4f3ee; border: 1px solid #e2e0d8; border-radius: 4pt; padding: 7pt 9pt; page-break-inside: avoid; white-space: pre-wrap; }
pre code { background: none; padding: 0; font-size: 8.8pt; line-height: 1.35; }
blockquote { margin: 6pt 0 6pt 4pt; padding: 2pt 10pt; border-left: 3px solid #2b5f8e; color: #3b434c; background: #f6f8fb; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0; font-size: 9.8pt; page-break-inside: auto; }
th, td { border: 1px solid #dcd9cf; padding: 4pt 6pt; vertical-align: top; text-align: left; }
th { background: #efede6; }
tr { page-break-inside: avoid; }
strong { font-weight: 700; }
"""
FOOTER = ("<div style='font-size:8pt;color:#777;width:100%;text-align:center;font-family:Arial'>"
          "Literature library &middot; README &middot; <span class='pageNumber'></span>/"
          "<span class='totalPages'></span></div>")


def main(src, out):
    """Write ``out`` (PDF) from ``src`` (Markdown).

    Parameters
    ----------
    src : Path
        Markdown file; relative image paths are resolved from its folder.
    out : Path
        PDF to write.
    """
    body = markdown.markdown(src.read_text(encoding="utf-8"),
                             extensions=["tables", "fenced_code", "sane_lists"])
    page_html = (f"<!DOCTYPE html><html><head><meta charset='utf-8'>"
                 f"<base href='{src.resolve().parent.as_uri()}/'><style>{CSS}</style></head>"
                 f"<body>{body}</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / "page.html"
        html_file.write_text(page_html, encoding="utf-8")
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page()
            page.goto(html_file.as_uri())
            page.pdf(path=str(out), format="A4", print_background=True,
                     display_header_footer=True, header_template="<span></span>",
                     footer_template=FOOTER,
                     margin={"top": "18mm", "bottom": "18mm", "left": "17mm", "right": "17mm"})
            browser.close()
    print(f"wrote {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
