"""Browser tests of what a hover preview in the reader shows of the page a link leads to."""

import json

import pytest

from helpers import text_pdf
from test_ui_reader_marks import open_first

LONG = "This line of running text is as wide as the column of the page, like all the others here."
LEFT, RIGHT = 50, 310
HALF = "A line of running text in one of two columns."


def page_one(words):
    return [f"See {words} for this."] + [LONG] * 30


def preview_text(page, words):
    """Hover over the guessed link in ``words`` and give what the preview shows.

    Returns
    -------
    tuple of (list of str, dict)
        The pieces of text of the target page inside the part shown, and that part.
    """
    frame, fr = open_first(page)
    link = frame.locator(".libraryGuessed a").first
    link.wait_for(state="attached", timeout=15000)
    link.hover()
    frame.locator("#libraryPreview").wait_for(state="visible", timeout=10000)
    region = json.loads(frame.locator("#libraryPreview").get_attribute("data-region"))
    shown = fr.evaluate("""async r => (await (await PDFViewerApplication.pdfDocument.getPage(r.page)).getTextContent()).items
        .filter(i => i.str.trim() && i.transform[5] > r.bottom && i.transform[5] + 5 < r.top
                     && i.transform[4] + 5 > r.left && i.transform[4] + 5 < r.right).map(i => i.str)""", region)
    box = frame.locator("#libraryPreview").bounding_box()
    assert box["width"] <= 570
    if not region.get("picture"):   # text about as large as on the screen: not blown up
        picture = frame.locator("#libraryPreview canvas").bounding_box()
        assert picture["width"] <= 1.25 * (region["right"] - region["left"])
    return shown, region


@pytest.fixture
def preview(library, start_app, open_page):
    def run(words, target):
        text_pdf(library / "papers" / "plain.pdf", [page_one(words), target])
        ui = open_page(start_app(library), viewport=(1400, 900))
        shown = preview_text(ui.page, words)
        assert not ui.errors
        return shown
    return run


def test_figure_is_shown_with_its_whole_caption(preview):
    shown, _ = preview("Fig. 1", [LONG] * 10 + [""] * 3 + [[(200, "axis label")]] + [""] * 6 + [
        "FIG. 1. The first line of a caption that is long enough to be about as wide as the page is,",
        "and its last line."] + [""] * 2 + [LONG] * 10)
    assert "axis label" in shown and "and its last line." in shown
    assert LONG not in shown


def test_table_above_or_below_its_caption(preview):
    row = [(120, "alpha"), (260, "1.25"), (400, "0.5")]
    shown, _ = preview("Table I", [LONG] * 10 + ["", "", row, row, row, ""] + [
        "TABLE I. Values of the parameters."] + [""] * 3 + [LONG] * 10)
    assert shown.count("alpha") == 3 and "TABLE I. Values of the parameters." in shown and LONG not in shown


def test_table_below_its_caption(preview):
    row = [(120, "alpha"), (260, "1.25"), (400, "0.5")]
    shown, _ = preview("Table I", [LONG] * 10 + ["", "", "TABLE I. Values of the parameters.", "",
                                                 row, row, row, "", ""] + [LONG] * 10)
    assert shown.count("alpha") == 3 and "TABLE I. Values of the parameters." in shown and LONG not in shown


def test_only_the_one_reference_is_shown(preview):
    shown, _ = preview("[2]", ["References", "[1] A. Author, First paper, Phys. Rev. B 1, 1 (2020).",
                               "[2] B. Author, Second paper with a title so long that it goes on, and on,",
                               [(66, "Phys. Rev. B 2, 2 (2021).")],
                               "[3] C. Author, Third paper, Phys. Rev. B 3, 3 (2022)."])
    assert len(shown) == 2 and shown[0].startswith("[2]") and shown[1].endswith("(2021).")


def test_equation_in_the_right_column_is_shown_over_its_whole_width(preview):
    two = [(LEFT, HALF), (RIGHT + 5, HALF)]
    shown, region = preview("Eq. (2)", [two] * 15 + [
        [(LEFT, HALF)], [(LEFT, HALF), (360, "E = m c^2"), (495, "(2)")], [(LEFT, HALF)]] + [two] * 15)
    assert "E = m c^2" in shown and "(2)" in shown
    assert region["left"] > 280, "the left column is not shown"
    assert shown.count(HALF) <= 3, "only a line or two of text around the equation"


def test_section_leads_to_its_heading_not_to_the_contents(preview):
    shown, region = preview("Sec. II", ["CONTENTS", "", "I. INTRODUCTION", "", "II. THE MODEL", ""] + [""] * 6
                            + ["", "", "II. THE MODEL", ""] + [LONG] * 6)
    assert LONG in shown
