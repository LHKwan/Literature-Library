"""What round 13 found, in the browser: links of old PDFs that aim beside the equation, the figure or the reference, and
a summary by an AI that was written anew by hand."""
import json

import pytest

from helpers import text_pdf
from test_ui_reader_marks import open_first

pytestmark = pytest.mark.browser
LONG = "This line of running text is as wide as the column of the page, like all the others here."


@pytest.mark.parametrize("words, target, shown, other", [
    ("Eq. (4)", [*[LONG] * 12, "", [(200, "a = b + c"), (500, "(3)")], "", *[LONG] * 14, "", [(200, "x = y + z"), (500, "(4)")], "", *[LONG] * 6],
     "x = y + z", "a = b + c"),
    ("[2]", [*[LONG] * 25, "", "REFERENCES", "", "[1] A. Doe, Journal of Tests 1, 1 (2001).", "[2] B. Roe, Journal of Tests 2, 2 (2002).",
             "[3] C. Poe, Journal of Tests 3, 3 (2003).", "[4] D. Moe, Journal of Tests 4, 4 (2004)."], "[2] B. Roe, Journal of Tests 2, 2 (2002).", LONG),
])
def test_a_link_that_aims_too_high(library, start_app, open_page, words, target, shown, other):
    text_pdf(library / "papers" / "old.pdf", [[words, *[LONG] * 20], target], links=[(0, 0, 1)])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    link = frame.locator(".annotationLayer .linkAnnotation a").first
    link.wait_for(state="attached")
    link.hover()
    preview = frame.locator("#libraryPreview")
    preview.wait_for(state="visible", timeout=10000)
    text = fr.evaluate("""async r => (await (await PDFViewerApplication.pdfDocument.getPage(r.page)).getTextContent()).items
        .filter(i => i.str.trim() && i.transform[5] > r.bottom && i.transform[5] + 5 < r.top).map(i => i.str)""", json.loads(preview.get_attribute("data-region")))
    assert shown in text and other not in text and not ui.errors


def test_your_own_summary_is_not_the_ais(demo_library, start_app, open_page):
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    db["papers"][0].update(summary="By a machine.", summary_source="claude")
    path.write_text(json.dumps(db), encoding="utf-8")
    page = open_page(start_app(demo_library), viewport=(1400, 900)).page
    row = page.locator("tr", has_text="By a machine.").first
    assert "by claude" in row.inner_text().lower()
    row.get_by_text("Details, notes & tags").click()
    page.locator("button", has_text="Edit summary").first.click()
    page.locator("textarea").first.fill("In my own words.")
    page.locator("textarea").first.press("Control+Enter")
    row = page.locator("tr", has_text="In my own words.").first
    row.wait_for()
    assert "by claude" not in page.locator("#rows, table").first.inner_text().lower()
