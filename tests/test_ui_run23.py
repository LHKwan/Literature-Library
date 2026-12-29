"""What round 14 found, in the browser: a drag that ends over the highlighter's colours, footnotes and running heads in a
highlight over a page break, the reader's tools in a narrow window, and adding a reference by its old arXiv number."""
import pytest

from helpers import text_pdf
from test_ui_reader import press_save
from test_ui_reader_marks import open_first
from test_ui_run9_reader import drag

pytestmark = pytest.mark.browser
LINE = "Page {} line {} of the running text, which is as wide as the page, up to its right margin, like all other lines of it"


def line(frame, page, n):
    return frame.locator(".textLayer span", has_text=f"Page {page} line {n} of").first



def test_a_drag_that_ends_over_the_colours(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [[LINE.format(1, n) for n in range(60)]])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    frame.locator("#editorHighlightButton").click()
    panel = frame.locator("#editorHighlightParamsToolbar")
    panel.wait_for()
    ui.page.wait_for_timeout(500)
    box = panel.bounding_box()
    under = [n for n in range(60) if line(frame, 1, n).bounding_box() and box["y"] + 20 < line(frame, 1, n).bounding_box()["y"] < box["y"] + box["height"] - 20]
    end, start = under[len(under) // 2], under[-1] + 2
    a, b = line(frame, 1, start).bounding_box(), line(frame, 1, end).bounding_box()
    ui.page.mouse.move(a["x"] + 60, a["y"] + a["height"] / 2)
    ui.page.mouse.down()
    ui.page.mouse.move(box["x"] + 20, b["y"] + b["height"] / 2 + 6, steps=10)
    ui.page.mouse.move(box["x"] + 20, b["y"] + b["height"] / 2, steps=3)
    ui.page.mouse.up()
    frame.locator(".highlightEditor").first.wait_for()
    tall = frame.locator(".highlightEditor").first.bounding_box()["height"]
    assert tall < (start - end + 1.5) * (line(frame, 1, 9).bounding_box()["y"] - line(frame, 1, 8).bounding_box()["y"]), "it is no highlight of the whole page"
    ui.page.wait_for_timeout(200)
    assert not fr.evaluate("document.body.classList.contains('libraryDragging')") and not ui.errors


def test_a_sentence_over_a_page_break(library, start_app, open_page):
    foot = ["", [(50, "* A footnote about the address of the author", 0.7, 0)], [(50, "and its second line", 0.7, 0)]]
    first = [*[LINE.format(1, n) for n in range(54)], *foot]
    second = ["A running head of the paper", "", "", *[LINE.format(2, n) for n in range(50)]]
    text_pdf(library / "papers" / "a.pdf", [first, second])
    ui = open_page(start_app(library), viewport=(1500, 950))
    frame, fr = open_first(ui.page)
    line(frame, 1, 53).evaluate("e => { const v = document.getElementById('viewerContainer'); v.scrollTop += e.getBoundingClientRect().top - 400; }")
    line(frame, 2, 2).wait_for()
    ui.page.wait_for_timeout(800)
    frame.locator("#editorHighlightButton").click()
    drag(ui.page, line(frame, 1, 52), line(frame, 2, 1))
    frame.locator(".highlightEditor").nth(1).wait_for(timeout=8000)
    tall = [b.bounding_box()["height"] for b in frame.locator(".highlightEditor").all()]
    each = line(frame, 1, 52).bounding_box()["height"]
    assert all(h < 3.2 * each for h in tall), "two lines on each page, no footnote and no running head"
    press_save(ui.page, frame)


def test_tools_in_a_narrow_window(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [[LINE.format(1, n) for n in range(20)]])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    frame.locator("#secondaryToolbarToggleButton").click()
    assert not frame.locator("#libraryMoreText").is_visible()
    ui.page.keyboard.press("Escape")
    fr.evaluate("() => parent.document.querySelector('#reader iframe').style.maxWidth = '500px'")
    ui.page.wait_for_timeout(300)
    assert not frame.locator("#editorFreeTextButton").is_visible()
    frame.locator("#secondaryToolbarToggleButton").click()
    assert frame.locator("#libraryMoreImage").is_visible()
    frame.locator("#libraryMoreText").click()
    fr.wait_for_function("PDFViewerApplication.pdfViewer.annotationEditorMode === 3")
    assert not ui.errors


@pytest.mark.parametrize("text, typed", [("P. Creminelli, JCAP 0310, 003 (2003) [astro-ph/0306122].", "astro-ph/0306122"),
                                         ("C. Armendariz et al., [hep-th/9904075]", "hep-th/9904075"),
                                         ("A. Doe, see page and/or 1234567 of the book", None)])
def test_add_a_reference_by_its_old_number(library, start_app, open_page, text, typed):
    text_pdf(library / "papers" / "a.pdf", [["words"] * 20])
    ui = open_page(start_app(library), viewport=(1400, 900))
    _, fr = open_first(ui.page)
    fr.evaluate("text => parent.libraryAddReference(window, text)", text)
    box = ui.page.locator("#mbox input[type=text]").first
    box.wait_for()
    assert box.input_value() == (typed or text)
