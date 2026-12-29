"""Browser tests for what the trial before round 16 of the test users found."""
import pytest

from helpers import text_pdf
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
