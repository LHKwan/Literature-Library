"""Browser tests for what round 17 of the test users found."""
import pytest

from helpers import text_pdf
from litlib.pdfs import pypdf
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject
from test_ui_marks import wait_notes
from test_ui_reader_marks import open_first

pytestmark = pytest.mark.browser

LINE = "This line of running text is as wide as the column of the page, like all the others here."


def highlight(pdf, *places):
    """Mark whole lines: ``(page, line, left, right)``, counted from 0, in points."""
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(pdf))
    for page, line, x0, x1 in places:
        y = 778 - 12 * line
        writer.add_annotation(page, Highlight(rect=(x0, y - 2, x1, y + 9), quad_points=ArrayObject(
            [FloatObject(v) for v in (x0, y + 9, x1, y + 9, x0, y - 2, x1, y - 2)])))
    writer.write(pdf)


def columns(left, right):
    return [[(50, a), (310, b)] for a, b in zip(left, right)]


@pytest.mark.parametrize("pages, marked", [
    ([[*[LINE] * 30, "and the first quote stops here without a stop", *[LINE] * 20], ["while the second one is another", *[LINE] * 20]],
     [(0, 30, 50, 280), (1, 0, 50, 220)]),
    # the first mark is at the end of the left column, and the page goes on in the right one
    ([columns([*["The left column is as wide as this here"] * 39, "and the first quote stops here"], ["The right column is as wide as this one"] * 40),
      columns(["while the second one is another", *["The left column is as wide as this here"] * 39], ["The right column is as wide as this one"] * 40)],
     [(0, 39, 50, 200), (1, 0, 50, 220)])])
def test_two_marks_on_two_pages_are_two_quotes(library, start_app, open_page, pages, marked):
    pdf = text_pdf(library / "papers" / "a.pdf", pages)
    highlight(pdf, *marked)
    ui = open_page(start_app(library), viewport=(1500, 950))
    open_first(ui.page)
    ui.page.locator(".marks button", has_text="Add 2 new to notes").click(timeout=30000)
    text = wait_notes(ui, "another")
    assert text.count("> ") == 2 and "stops here" in text and "here while" not in text


def test_a_sentence_from_the_right_column_to_the_next_page(library, start_app, open_page):
    column = ["The left column is as wide as this here"] * 40
    first = columns(column, [*["The right column is as wide as this one"] * 39, "and the sentence goes on"])
    pdf = text_pdf(library / "papers" / "a.pdf", [[*first, "", "", [(300, "1")]], columns(["over the break of the page", *column[1:]], column)])
    highlight(pdf, (0, 39, 310, 440), (1, 0, 50, 220))
    ui = open_page(start_app(library), viewport=(1500, 950))
    open_first(ui.page)
    ui.page.locator(".marks button", has_text="Add 2 new to notes").click(timeout=30000)
    assert "sentence goes on over the break" in wait_notes(ui, "sentence")


def test_a_caption_without_a_full_stop(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [["The circuit is shown in Fig. 1 of this paper.", *[LINE] * 20], ["", "FIG. 1 The circuit of the measurement", "", *[LINE] * 20]])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, _ = open_first(ui.page)
    frame.locator("a[title*='igure 1'], a[aria-label*='igure 1']").first.wait_for(state="attached", timeout=15000)


def test_the_trash_says_what_becomes_of_the_paper(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [[LINE] * 20])
    page = open_page(start_app(library)).page
    page.evaluate("window.confirm = m => { window._said = m; return false; }")
    page.locator("tr.paper button", has_text="Details").first.click()
    page.locator("tr.details button", has_text="Move to trash").first.click()
    assert "only PDF of this paper" in page.evaluate("window._said")


def test_notes_in_a_folder_that_cannot_be_written(demo_library, start_app, open_page):
    """The box says so until the text is written, which happens by itself."""
    ui = open_page(start_app(demo_library))
    page, notes = ui.page, demo_library / "notes"
    page.locator("tr.paper button", has_text="Details").first.click()
    box = page.locator("tr.details .notes")
    box.locator("button", has_text="notes").or_(box.locator("button", has_text="Add notes")).first.click()
    box.locator("textarea").wait_for()
    aside = demo_library / "aside"
    if notes.exists():
        notes.rename(aside)
    notes.write_text("a file where the folder should be")
    box.locator("textarea").press_sequentially("My thought about this")
    box.locator(".hint", has_text="Not saved").wait_for(timeout=15000)
    notes.unlink()
    if aside.exists():
        aside.rename(notes)
    box.locator(".hint", has_text="Saved ✓").wait_for(timeout=20000)
    assert any("My thought" in f.read_text(encoding="utf-8") for f in notes.glob("*.md"))
