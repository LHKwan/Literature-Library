"""What the ninth round of test users found, in the browser: a tall highlight, and corrections that Esc threw away."""
import pytest
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject

from helpers import text_pdf
from test_ui_reader_marks import add_annotations, open_first

pytestmark = pytest.mark.browser


def test_a_tall_highlight_quotes_its_own_line(library, start_app, open_page):
    """Its box also touches the feet of the line above."""
    path = library / "papers" / "old.pdf"
    text_pdf(path, [["The line that is above", "The words that were marked", "The line that is below"] + ["A line about spin chains"] * 30])
    items = []
    for top, bottom in ((779, 762), (779, 746)):   # one line, and two
        items.append((0, Highlight(rect=(45, bottom, 300, top), highlight_color="ffff00",
                                   quad_points=ArrayObject([FloatObject(v) for v in (45, top, 300, top, 45, bottom, 300, bottom)]))))
    add_annotations(path, items)
    ui = open_page(start_app(library), viewport=(1400, 900))
    _, fr = open_first(ui.page)
    quotes = sorted(m["quote"] for m in fr.evaluate("window.readerMarks()"))
    assert quotes == ["The words that were marked", "The words that were marked The line that is below"] and not ui.errors


def test_typed_corrections_are_not_dropped(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive relaxation").first.click()
    page.locator("tr.details button", has_text="Correct details").click()
    year = page.locator("#mbox input[aria-label=Year]")
    page.keyboard.press("Escape")
    assert not page.locator("#mbox .form-grid").count() and not ui.dialogs, "nothing typed, nothing asked"
    page.locator("tr.details button", has_text="Correct details").click()
    year.fill("2023")
    ui.accept_dialogs = False
    page.keyboard.press("Escape")
    assert year.input_value() == "2023" and "without saving" in ui.dialogs[-1]
    year.press("Enter")
    ui.pause(600)
    ui.pause(300)
    assert ui.db()["Example2024"]["year"] == 2023 and not ui.errors
