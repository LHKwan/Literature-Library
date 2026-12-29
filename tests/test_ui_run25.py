"""Browser tests for what round 16 of the test users and the trial before it found."""
import pytest

from helpers import text_pdf
from litlib.pdfs import pypdf
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject
from test_ui_marks import wait_notes
from test_ui_reader_marks import open_first
from test_ui_run24 import marks

pytestmark = pytest.mark.browser


def test_a_line_that_ends_outside_the_page(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [["words"] * 30])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, _ = open_first(ui.page)
    frame.locator("#editorInkButton").click()
    box = frame.locator(".page").first.bounding_box()
    ui.page.mouse.move(box["x"] + 60, box["y"] + 400)
    ui.page.mouse.down()
    ui.page.mouse.move(box["x"] - 8, box["y"] + 420, steps=10)
    ui.page.mouse.up()
    frame.locator("#librarySave").click(timeout=4000)
    pdf = next((library / "papers").glob("*.pdf"))
    for _ in range(40):
        if marks(pdf, "/Ink"):
            break
        ui.page.wait_for_timeout(200)
    assert len(marks(pdf, "/Ink")) == 1 and not ui.errors


def test_a_reference_whose_link_aims_at_the_line_before(library, start_app, open_page):
    """The list is numbered "10.", not "[10]", and the target stands above the end of the entry before."""
    entries = [f"{n}. A. Author{n}, Journal of Tests {n}, {n} (20{n:02})." for n in range(1, 13)]
    line = "This line of running text is as wide as the column of the page, like all the others here."
    text_pdf(library / "papers" / "a.pdf", [["[11]", *[line] * 20], [*[line] * 20, "References", *entries]],
             links=[(0, 0, 1, 778 - 12 * 31 + 16, "cite.author11")])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, _ = open_first(ui.page)
    link = frame.locator(".annotationLayer .linkAnnotation a").first
    link.wait_for(state="attached")
    link.hover()
    frame.locator("#libraryPreview").wait_for(state="visible", timeout=10000)
    assert frame.locator("#libraryPreview button").get_attribute("data-text").startswith("A. Author11")


def test_a_library_that_cannot_be_saved(demo_library, start_app, open_page):
    """The page says so until it is written, and Quit does not say that everything is saved."""
    ui = open_page(start_app(demo_library))
    page, db = ui.page, demo_library / "library_tools" / "library.json"
    kept = db.read_bytes()
    db.unlink()
    db.mkdir()   # nothing can be written over a folder, whoever runs the tests
    (db / "x").write_text("")
    page.locator("button.star").first.click()
    page.locator("#banner .unsaved").wait_for(timeout=15000)
    assert "not saved yet" in page.locator("#banner .unsaved").inner_text()
    (db / "x").unlink()
    db.rmdir()
    db.write_bytes(kept)
    page.locator("#banner .unsaved").wait_for(state="detached", timeout=25000)
    assert '"starred": true' in db.read_text(encoding="utf-8")


def test_a_sentence_over_a_page_break_is_one_quote(library, start_app, open_page):
    """Two marks in the PDF, the first ending in half a word."""
    lines = ["words of the page"] * 55
    pdf = text_pdf(library / "papers" / "a.pdf", [[*lines, "The entropy is a function of the reparame-"], ["terization alone. More", *lines]])
    reader = pypdf.PdfReader(pdf)
    writer = pypdf.PdfWriter(clone_from=reader)
    for page, y in ((0, 778 - 12 * 55), (1, 778)):
        x1 = 260 if page == 0 else 130
        writer.add_annotation(page, Highlight(rect=(50, y - 2, x1, y + 9), quad_points=ArrayObject(
            [FloatObject(v) for v in (50, y + 9, x1, y + 9, 50, y - 2, x1, y - 2)])))
    writer.write(pdf)
    ui = open_page(start_app(library), viewport=(1500, 950))
    open_first(ui.page)
    ui.page.locator(".marks button", has_text="Add 2 new to notes").click(timeout=30000)
    text = wait_notes(ui, "entropy")
    assert "function of the reparameterization alone" in text and text.count("> ") == 1
    ui.page.locator(".marks .hint", has_text="all in your notes").wait_for()
