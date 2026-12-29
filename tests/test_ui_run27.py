"""Browser tests for what round 18 of the test users found."""
import pytest

from helpers import text_pdf
from test_ui_reader_marks import open_first
from test_ui_run26 import columns, highlight

pytestmark = pytest.mark.browser

LINK = "#mbox input[type=text]"
FOUND = {"title": "Spin chains", "authors": "Smith", "year": 2020, "venue": "Test 1", "number": "10.1111/a"}


def test_hits_wait_while_a_form_is_filled_in(demo_library, start_app, open_page):
    page = open_page(start_app(demo_library), viewport=(1400, 900)).page
    state = {"now": "running"}

    def answer(route):
        if route.request.method == "POST":
            return route.fulfill(json={"ok": True, "job": "x"})
        return route.fulfill(json={"state": state["now"], "log": [], "error": "", "notice": "", "result": {"found": {"hits": [FOUND], "missed": []}}})
    page.route("**/api/job**", answer)
    page.route("**/api/job/x", answer)
    page.click("header button:has-text('+ Add paper')")
    page.fill(LINK, "smith spin chains")
    page.click("#mbox button.primary:has-text('Add')")
    page.locator(".jobcard").wait_for()
    page.click("header button:has-text('+ Add paper')")
    page.click("#mbox button:has-text('Enter it by hand')")
    page.locator("#mbox textarea, #mbox input[type=text]").first.fill("My half-typed thesis")
    state["now"] = "done"
    show = page.get_by_role("button", name="Show what was found…")
    show.wait_for()
    page.wait_for_timeout(4500)   # longer than a finished card stays
    assert page.locator("#mbox textarea, #mbox input[type=text]").first.input_value() == "My half-typed thesis"
    page.once("dialog", lambda d: d.accept())   # "Close without saving?"
    page.keyboard.press("Escape")
    show.click()
    page.wait_for_selector("#mbox:has-text('Which one is it?')")
    assert not page.locator(".jobcard").count()


def test_the_numbers_of_footnotes_between_two_columns(library, start_app, open_page):
    rows = ["The left column is as wide as this here"] * 40
    for n in range(4):   # small print at the foot of the left column, with raised numbers
        rows.append([(50, str(n + 4), 0.5, 3), (58, f"footnote {n} about something quite different here", 0.75, 0)])
    rows[-1] += [(310, "The right column is as wide as this one", 1, 12 * n) for n in range(43, 0, -1)]   # after the left one, as in papers
    text_pdf(library / "papers" / "a.pdf", [rows])
    ui = open_page(start_app(library), viewport=(1500, 950))
    _, fr = open_first(ui.page)
    hit = fr.evaluate("""() => {
        const L = document.querySelector('.textLayer'), b = L.getBoundingClientRect(), spans = [...L.querySelectorAll('span')].filter(e => !e.childElementCount && e.textContent.trim());
        const lefts = spans.filter(e => e.textContent.startsWith('The left')), rights = spans.filter(e => e.textContent.startsWith('The right'));
        const a = lefts.at(-2).firstChild, z = rights[1].firstChild, s = getSelection();
        const boxes = [...L.querySelectorAll('span')].length && (s.setBaseAndExtent(a, 0, z, z.data.length), PDFViewerApplication.pdfViewer._layerProperties.annotationEditorUIManager.getSelectionBoxes(L));
        return [s.toString(), spans.filter(e => { const r = e.getBoundingClientRect(); return boxes.some(q => { const x = b.left + (q.x + q.width / 2) * b.width, y = b.top + (q.y + q.height / 2) * b.height;
            return x > r.left && x < r.right && y > r.top && y < r.bottom; }); }).map(e => e.textContent.trim())]; }""")
    assert "footnote" in hit[0] and hit[1] and all(t.startswith("The ") for t in hit[1]), hit[1]


def test_a_quote_over_two_columns_comes_where_it_begins(library, start_app, open_page):
    pdf = text_pdf(library / "papers" / "a.pdf", [columns(["The left column is as wide as this here"] * 40, ["The right column is as wide as this one"] * 40)])
    highlight(pdf, (0, 20, 50, 200))
    from litlib.pdfs import pypdf
    from pypdf.annotations import Highlight
    from pypdf.generic import ArrayObject, FloatObject
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(pdf))
    y0, y1 = 778 - 12 * 39, 778
    writer.add_annotation(0, Highlight(rect=(50, y0 - 2, 460, y1 + 9), quad_points=ArrayObject(
        [FloatObject(v) for x, y in ((50, y0), (310, y1)) for v in (x, y + 9, x + 150, y + 9, x, y - 2, x + 150, y - 2)])))
    writer.write(pdf)
    ui = open_page(start_app(library), viewport=(1500, 950))
    _, fr = open_first(ui.page)
    marks = fr.evaluate("async () => (await window.readerMarks()).map(m => m.quote)")
    assert len(marks) == 2 and "right" not in marks[0] and "right" in marks[1]
