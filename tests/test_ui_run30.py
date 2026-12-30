"""What the first full round after the jumps between quotes and highlights found, on the page."""
import pytest
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject

from helpers import text_pdf
from test_ui_bibimport import BIB, choose
from test_ui_files import TITLE
from test_ui_jumps import on_page, pdf_frame, lit, shown_in_pdf
from test_ui_marks import annotate, wait_notes
from test_ui_outside import BOX, details, note, wait_file
from test_ui_reader import highlight

pytestmark = pytest.mark.browser
LINES = ["Difficulties remain and a particular", "challenge has been achieving Bose-", "Einstein condensation of atoms [13, 14]"]
ENDS = [200.6, 210.6, 225.1]   # where these lines end, in Helvetica of 10 points


def mark(ends):
    """A highlight of the lines, each to its own end."""
    quads = [v for r, end in enumerate(ends) for y in [778 - 12 * r] for v in (48, y + 9, end, y + 9, 48, y - 2, end, y - 2)]
    return Highlight(rect=(48, min(quads[1::2]), max(ends), 787), highlight_color="ffff00", quad_points=ArrayObject([FloatObject(v) for v in quads]))


def opened(library, start_app, open_page, items=(), width=1500):
    path = library / "papers" / "one.pdf"
    text_pdf(path, [LINES + ["Filler words"] * 9])
    if items:
        annotate(path, items)
    ui = open_page(start_app(library), viewport=(width, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.frame_locator("#reader iframe").locator(".textLayer span").first.wait_for(timeout=30000)
    return ui


@pytest.mark.parametrize("short", [0, 1, 2.5])
def test_no_letter_is_lost_at_the_end_of_a_line(library, start_app, open_page, short):
    """A mark that ends a hair before its line: pdf.js leaves out the last letter, and with it the line break."""
    ui = opened(library, start_app, open_page, [(0, mark([e - short for e in ENDS]))])
    ui.page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=30000)
    text = wait_notes(ui, "Difficulties")
    assert text.startswith("> \u201cDifficulties remain and a particular challenge has been achieving Bose-Einstein condensation of atoms [13, 14]\u201d (["), text


def test_a_quote_that_ends_inside_a_bracket(library, start_app, open_page):
    ui = opened(library, start_app, open_page, [(0, mark([ENDS[0], ENDS[1], 206]))])
    page = ui.page
    page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=30000)
    assert "atoms [13\u201d ([p. 1](#page=1" in wait_notes(ui, "Difficulties")
    assert "atoms [13\u201d (p. 1)" in page.locator("#reader .rendered blockquote").inner_text()
    assert page.locator("#reader .rendered a[data-page]").inner_text() == "p. 1"
    page.locator("#reader .rendered blockquote").dblclick()
    shown_in_pdf(page, 3)
    on_page(page, 1, 100, 757)
    assert "Difficulties" in lit(page) and not ui.errors


def test_the_buttons_beside_a_highlight_stay_inside(library, start_app, open_page):
    ui = opened(library, start_app, open_page, width=1000)
    page = ui.page
    frame = page.frame_locator("#reader iframe")
    pdf_frame(page).evaluate("PDFViewerApplication.pdfViewer.currentScaleValue = '2'")
    page.wait_for_timeout(500)
    pdf_frame(page).evaluate("document.querySelector('#viewerContainer').scrollLeft = 90")
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, "Difficulties")
    bar = frame.locator(".editToolbar:visible")
    bar.wait_for()
    page.wait_for_timeout(300)
    assert bar.evaluate("""b => { const r = b.getBoundingClientRect(), v = document.querySelector('#viewerContainer').getBoundingClientRect(); return r.left >= v.left && r.right <= v.right; }""")
    assert not ui.errors


def test_a_notes_file_renamed_while_its_paper_is_open(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1500, 950))
    page, path = ui.page, note(ui)
    details(ui, "my thoughts")
    page.locator("tr.paper a.title", has_text=TITLE).first.click()
    page.locator("#reader .rendered", has_text="my thoughts").wait_for()
    path.rename(path.with_name("quasi thoughts.md"))
    said = page.locator("#reader .rendered", has_text="was renamed or deleted outside the app")
    said.wait_for(timeout=20000)
    said.locator("button", has_text="Find it").click()
    page.locator("#mbox button", has_text="Use it as the notes again").click(timeout=20000)
    page.locator("#reader .rendered", has_text="my thoughts").wait_for(timeout=20000)
    wait_file(ui, path, "my thoughts")
    assert BOX and not ui.errors


def test_the_setting_for_names_wins_in_an_import(demo_library, tmp_path, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator("header button", has_text="Settings").click()
    page.locator("#mbox select", has=page.locator("option[value='off']", has_text="Keep all file names")).select_option("off")
    page.locator("#toast", has_text="Saved").wait_for()
    page.keyboard.press("Escape")
    (tmp_path / "x.bib").write_text(BIB, encoding="utf-8")
    choose(page, "#mbox input[type=file][accept*='.bib']", tmp_path / "x.bib")
    names = page.locator("#bibpreview select", has=page.locator("option[value='rename']"))
    assert names.input_value() == "keep" and names.is_disabled() and not ui.errors


def test_backups_that_differ_in_nothing_are_one_line(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    first = next(iter(ui.db().values()))["id"]
    ui.app.call("/api/update", {"id": first, "fields": {"starred": True}})
    for _ in range(3):
        name = ui.app.call("/api/backups")[1]["backups"][0]["name"]
        ui.page.wait_for_timeout(1100)
        assert ui.app.call("/api/restore_backup", {"name": name})[0] == 200
    page = ui.page
    page.reload()
    page.locator("header button", has_text="Settings").click()
    page.locator("#mbox summary", has_text="Backups of the library").click()
    page.locator("#mbox .backup").first.wait_for()
    rows = page.locator("#mbox .backup").all_inner_texts()
    assert sum("the same papers and details as now" in r for r in rows) <= 1 and len(rows) < len(ui.app.call("/api/backups")[1]["backups"]), rows
    assert not ui.errors
