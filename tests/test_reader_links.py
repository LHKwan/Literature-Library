"""Links guessed from the text for PDFs that have none of their own (``ui/reader/links.js``).

The guessing itself is tested on made-up pages (each case is something that went wrong, or
nearly, on real papers); the reader tests check that the links appear, jump and come back.
"""
import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser

SCROLL = "PDFViewerApplication.pdfViewer.container.scrollTop"


def items(lines, size=10, top=760, step=12):
    """pdf.js-like text items: ``lines`` of pieces ``(x, text)`` or ``(x, text, font)`` (or one
    string at x = 50). The text is in font "body" unless a piece names another."""
    out = []
    for i, line in enumerate(lines):
        pieces = [(50, line)] if isinstance(line, str) else line
        for k, (x, text, *font) in enumerate(pieces):
            out.append({"s": text, "t": [size, 0, 0, size, x, top - step * i], "f": font[0] if font else "body",
                        "w": 0.5 * size * len(text), "h": size, "eol": k == len(pieces) - 1})
    return out


def page(lines, **kw):
    return {"view": [0, 0, 595, 842], "items": items(lines, **kw)}


REFS = page(["References", "[1] A. Author, First paper (2020).", "[2] B. Author, Second (2021).",
             "[3] C. Author, Third (2022).", "[4] D. Author, Fourth (2023)."])
EQ_PAGE = page(["Some text before the equation that fills a line of the column.",
                [(200, "E = m c^2"), (500, "(2)")], "and some text after it."])


def blank_page(library, start_app, open_page):
    """The library page (with one paper) and ``links.js`` loaded into it."""
    text_pdf(library / "papers" / "one.pdf", [["One page"]])
    pg = open_page(start_app(library)).page
    pg.add_script_tag(url="/reader-links.js")
    return pg


@pytest.fixture
def guess(library, start_app, open_page):
    """``guess(pages)``: the links that ``links.js`` finds, as (page, kind, label, target page)."""
    pg = blank_page(library, start_app, open_page)

    def run(pages, full=False):
        links = pg.evaluate("p => LibraryGuessedLinks.guess(p)", pages)
        return links if full else [(x["page"], x["kind"], x["label"], x["to"]["page"]) for x in links]
    return run


def test_equations_references_figures_and_tables(guess):
    text = page(["As shown in Eq. (2) and Eqs. (2)-(2), see also [1, 3-4] and [2].",
                 "Fig. 1(b) and Table II show it."])
    fig = page(["", "", "", "FIG. 1. A figure with its caption.", "", "TABLE II. Numbers."])
    found = guess([text, EQ_PAGE, fig, REFS])
    assert found.count((1, "eq", "2", 2)) == 3
    assert [x for x in found if x[1] == "ref"] == [(1, "ref", n, 4) for n in ("1", "3", "4", "2")]
    assert (1, "fig", "1", 3) in found and (1, "table", "II", 3) in found
    assert not [x for x in found if x[0] != 1], "nothing links from the targets themselves"


def test_where_a_link_lands(guess):
    links = guess([page(["See Eq. (2) and [3]."]), EQ_PAGE, REFS], full=True)
    eq, ref = links
    assert 1 <= eq["rect"][0] - 50 - 5 * len("See Eq. ") <= 3 + 5 * 3, "on the number"
    assert eq["to"]["page"] == 2 and eq["to"]["y"] > 760 - 12, "a little above the equation"
    assert ref["to"]["page"] == 3 and abs(ref["to"]["y"] - (760 - 36)) < 30, "at reference 3"


def test_a_number_in_running_text_is_not_an_equation(guess):
    """A list item "(2) The second" or "(2)" in a sentence is not an equation number."""
    prose = page(["Two points: (1) the first one, and", "(2) The second one is here too.",
                  "See Eq. (2) for this."])
    assert guess([prose]) == []


def test_numbers_inside_formulas_and_figures(guess):
    small = page([[(200, "x + y"), (500, "(2)")]], size=6)      # a figure's own label
    text = page(["See Eq. (2) here, the [[4, 2, 2]] code, the [3, 2, 2] code, x in [1, 2]",
                 "and the interval x = [1, 2] or [1]x, as well as [24, Eq. (2)] and",
                 "Eqs. (2) of Ref. [3] differ from [5] which is not in the list."])
    body = page(["Body text of normal size that makes ten points the usual size here."])
    found = guess([text, small, body, REFS])
    assert not [x for x in found if x[1] == "eq"]
    assert [x[2] for x in found if x[1] == "ref"] == ["1", "2", "3"], "only x in [1, 2] and Ref. [3]"


BODY = ["Body text in the usual font that makes up most of the paper, line after line."] * 6


def test_expressions_and_numbers_on_the_left(guess):
    """Many mathematics papers put equation numbers at the left margin (amsart)."""
    left = page(["Text before it that fills a whole line of the page here.", "", [(50, "(2.1)"), (200, "u = f(x)")],
                 "", "and text after it.", "", [(50, "(2.2)"), (200, "v = g(x)")]])
    text = page(["By expression (2.1), relation (2.2) and inequalities (2.1)-(2.2) we get it; also (2.2)."])
    found = guess([left, text])
    assert sorted(x[2] for x in found) == ["2.1", "2.1", "2.2", "2.2", "2.2"]
    assert all(x[0] == 2 and x[3] == 1 for x in found)


def test_theorems_where_they_are_stated(guess):
    stated = page(BODY + ["", "", [(50, "Theorem 1.2.", "bold"), (120, "Let u be a solution. Then it is smooth.", "italic")],
                          "", "", [(50, "Lemma 3.1", "bold"), (110, "(Gronwall).", "body"), (180, "If f is ...", "italic")]])
    text = page(["By Theorem 1.2 and Lemma 3.1, and Lemmas 3.1 and 3.1 again, but not Theorem 1.2 of [1]",
                 "nor [1, Theorem 1.2], nor Lemma 4.4 which is not stated, nor Lem. 3.1 being a stated one?"])
    found = guess([stated, text, REFS])
    assert [x[1:] for x in found if x[0] == 2 and x[1] != "ref"] == \
        [("theorem", "1.2", 1), ("lemma", "3.1", 1), ("lemma", "3.1", 1), ("lemma", "3.1", 1), ("lemma", "3.1", 1)]
    assert (2, "ref", "1", 3) in found, "[1, Theorem 1.2] links to reference 1"
    # without another font, a mention at the start of a line is not where it is stated
    plain = page(BODY + ["", "", "Theorem 1.2. Then the claim follows from the bound above."])
    assert guess([plain, page(["By Theorem 1.2 it holds."])]) == []


def test_sections_and_appendices(guess):
    heads = page(["2  J. DOE AND A. ROE"] + [""] * 5 + BODY + ["", "", "II. METHODS", "", "The methods are these."] +
                 BODY + ["", "", [(50, "A.", "bold"), (66, "The model", "bold")], "", "Text of it."] +
                 ["", "", [(50, "Appendix A: Details", "bold")], "", "More text."], top=830)
    toc = page(["Contents", "", "", [(50, "3", "bold"), (60, "Results . . . . . . 7", "bold")]])
    text = page(["As in Sec. II, Sec. II A, Section 3, Appendix A and App. A; Sec. II of [1]; Sec. 2 and Ref. [1]."])
    found = guess([toc, heads, text, REFS])
    assert [x[1:] for x in found if x[0] == 3 and x[1] != "ref"] == [
        ("section", "II", 2), ("section", "II A", 2), ("appendix", "A", 2), ("appendix", "A", 2)]


def test_a_numbered_list_in_a_theorem_is_not_a_section(guess):
    """Items "3. There is ..." of a list in a theorem (italic) are full lines, unlike headings."""
    thm = page(BODY + ["", "", [(50, "3.", "italic"), (62, "There is a constant C such that every solution u satisfies the bound.", "italic")]])
    assert guess([thm, page(["See Section 3 for this."])]) == []


def test_reference_list_must_be_a_run_of_numbers(guess):
    """A stray "[1]" in a formula far away does not start the reference list."""
    stray = page(["[1] in a formula at the start of a line"])
    filler = [page(["text"]) for _ in range(3)]
    found = guess([page(["Cited [2]."]), stray] + filler + [REFS])
    assert found[0] == (1, "ref", "2", 6) and all(x[3] == 6 for x in found)


def test_reference_entries_do_not_link_to_themselves(guess):
    refs = page(["References", "[1] A. Author, First paper, see also [2].", "[2] B. Author, Second.",
                 "[3] C. Author, Third (2022)."])
    assert guess([refs]) == [(1, "ref", "2", 1)]


def test_caption_needs_space_above_or_capitals(guess):
    """ "Fig. 2." starting a line of text is not the caption of Figure 2."""
    text = page(["The result is plain from the data plotted in", "Fig. 2. This is just a sentence.",
                 "Compare Fig. 2 with the rest."])
    caption = page(["Text above.", "", "", "", "Fig. 2. The real caption, below its figure."])
    found = guess([text, caption])
    assert set(found) == {(1, "fig", "2", 2)}


def test_pdfs_with_their_own_links_are_left_alone(library, start_app, open_page):
    pg = blank_page(library, start_app, open_page)
    own = [[{"subtype": "Link", "url": "https://arxiv.org"}], [{"subtype": "Link", "dest": "eq.2"}]]
    web_only = [[{"subtype": "Link", "url": "https://arxiv.org"}], []]
    assert pg.evaluate("a => LibraryGuessedLinks.hasOwnLinks(a)", own)
    assert not pg.evaluate("a => LibraryGuessedLinks.hasOwnLinks(a)", web_only)


# ---------- in the reader ----------

def unlinked_pdf(path, links=()):
    pages = [["Introduction", "As shown in Eq. (2) and Fig. 1, see also [2]."] + ["filler"] * 40,
             ["filler"] * 20 + [[(150, "E = m c^2"), (500, "(2)")], "", "", "", "",
                                "FIG. 1. A figure and its caption."],
             ["References", "[1] A. Author, First paper (2020).", "[2] B. Author, Second (2021).",
              "[3] C. Author, Third (2022)."]]
    return text_pdf(path, pages, links=links)


def open_reader(ui):
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    iframe = page.locator("#reader iframe").element_handle().content_frame()
    iframe.wait_for_function("window.readerGuessedLinks && readerGuessedLinks() !== null || "
                             "PDFViewerApplication.pdfDocument", timeout=10000)
    page.wait_for_timeout(1500)
    return frame, iframe


# Is this text of this page inside the reader's window, with room to spare?
SHOWN = """([n, text]) => {
  const box = PDFViewerApplication.pdfViewer.container.getBoundingClientRect();
  const span = [...document.querySelectorAll(`.page[data-page-number='${n}'] .textLayer span`)]
    .find(s => s.textContent.startsWith(text));
  if (!span) return false;
  const r = span.getBoundingClientRect();
  return r.top > box.top + 10 && r.bottom < box.bottom - 10;
}"""


def test_reader_follows_guessed_links_and_comes_back(library, start_app, open_page):
    unlinked_pdf(library / "papers" / "plain.pdf")
    ui = open_page(start_app(library), viewport=(1300, 900))
    frame, iframe = open_reader(ui)
    links = iframe.evaluate("readerGuessedLinks()")
    assert sorted((x["kind"], x["label"]) for x in links) == [("eq", "2"), ("fig", "1"), ("ref", "2")]
    guessed = frame.locator(".page[data-page-number='1'] .annotationLayer .libraryGuessed a")
    assert guessed.count() == 3
    assert "equation (2)" in guessed.first.get_attribute("aria-label")
    start = iframe.evaluate(SCROLL)
    for i, (name, target, text) in enumerate((("equation (2)", 2, "(2)"), ("figure 1", 2, "FIG. 1."),
                                              ("reference 2", 3, "[2] B. Author"))):
        guessed.and_(frame.locator(f"[aria-label*='{name}']")).click()
        ui.page.wait_for_timeout(500)
        assert iframe.evaluate(SCROLL) > start + 500
        assert iframe.evaluate(SHOWN, [target, text]), f"link {i} shows {text!r} on page {target}"
        frame.locator("#libraryBack").click()
        ui.page.wait_for_timeout(500)
        assert abs(iframe.evaluate(SCROLL) - start) < 5, "Back returns to the same place"
    # still there after zooming (pdf.js redraws the page)
    iframe.evaluate("PDFViewerApplication.pdfViewer.currentScaleValue = '1.5'")
    ui.page.wait_for_timeout(1200)
    assert frame.locator(".page[data-page-number='1'] .annotationLayer .libraryGuessed a").count() == 3
    assert not ui.errors


def test_reader_keeps_a_pdfs_own_links(library, start_app, open_page):
    unlinked_pdf(library / "papers" / "linked.pdf", links=[(0, 1, 1)])
    ui = open_page(start_app(library), viewport=(1300, 900))
    frame, iframe = open_reader(ui)
    assert iframe.evaluate("readerGuessedLinks()") is None
    assert frame.locator(".libraryGuessed").count() == 0
    assert frame.locator(".annotationLayer a").count() == 1


def test_guessing_can_be_switched_off(library, start_app, open_page):
    unlinked_pdf(library / "papers" / "plain.pdf")
    ui = open_page(start_app(library), viewport=(1300, 900))
    ui.page.click("#appbuttons button:has-text('Settings')")
    ui.page.locator("#mbox label.setting", has_text="Guess links").locator("input").uncheck()
    ui.page.locator("#mbox .close").click()
    frame, iframe = open_reader(ui)
    assert iframe.evaluate("readerGuessedLinks()") is None
    assert frame.locator(".libraryGuessed").count() == 0
    assert not ui.errors
