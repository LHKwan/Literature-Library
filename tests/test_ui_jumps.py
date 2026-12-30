"""Browser tests of the jumps between a highlight in the PDF and its quote in the notes."""
from urllib.parse import quote

import pytest

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, StreamObject

from helpers import text_pdf
from test_ui_marks import annotate, highlighted, marked, notes_text, wait_notes  # noqa: F401  (marked is a fixture)
from test_ui_reader import close_reader, highlight

pytestmark = pytest.mark.browser
FLASHED = "document.querySelectorAll('.libraryFlash').length"


def pdf_frame(page):
    return page.locator("#reader iframe").element_handle().content_frame()


def on_made(page):
    """Double-click the middle of the highlight made last: how high it stands depends on the fonts of the computer."""
    r = pdf_frame(page).evaluate("""() => { const all = document.querySelectorAll('.highlightEditor'), e = all[all.length - 1],
        div = e.closest('.page'), v = PDFViewerApplication.pdfViewer.getPageView(Number(div.dataset.pageNumber) - 1), a = e.getBoundingClientRect(), b = div.getBoundingClientRect();
        return [v.id, ...v.viewport.convertToPdfPoint(a.left + a.width / 2 - b.left, a.top + a.height / 2 - b.top)]; }""")
    on_page(page, *r)


def on_page(page, number, x, y):
    """Double-click a place of a page of the PDF, given in points from its lower left corner."""
    pdf_frame(page).locator(".highlightAnnotation, .highlightEditor").first.wait_for(state="attached")
    was = None
    while True:   # the PDF takes its new size a moment after the panel beside it was folded
        at = pdf_frame(page).evaluate("""([n, x, y]) => { const v = PDFViewerApplication.pdfViewer.getPageView(n - 1), r = v.div.getBoundingClientRect();
            const [a, b] = v.viewport.convertToViewportPoint(x, y); return [r.left + a, r.top + b]; }""", [number, x, y])
        if at == was:
            break
        was = at
        page.wait_for_timeout(250)
    box = page.locator("#reader iframe").bounding_box()
    page.evaluate("""() => { window.LIT = null; if (window.WATCHED) return; window.WATCHED = true;
        new MutationObserver(all => { for (const {target: t} of all) if (t.matches('#reader .rendered .flash')) window.LIT = t.innerText; })
            .observe(document.body, {subtree: true, attributes: true, attributeFilter: ['class']}); }""")
    page.mouse.dblclick(box["x"] + at[0], box["y"] + at[1])


def write_notes(page, text):
    page.locator("#reader button", has_text="notes").filter(has_text="Edit").or_(page.locator("#reader button", has_text="Add notes")).first.click()
    page.locator("#reader textarea").fill(text)
    page.locator("#reader button", has_text="Hide typing box").click()
    page.locator("#reader textarea").wait_for(state="detached")


def lit(page):
    """The words of what lit up in the notes since the last :func:`on_page` (a slow computer may miss the light itself)."""
    for _ in range(100):
        words = page.evaluate("window.LIT")
        if words is not None:
            return words
        page.wait_for_timeout(100)
    raise AssertionError("nothing lit up; the page says: " + page.evaluate("document.querySelector('#toast').textContent + ' | ' + location.hash") +
                         " | " + str(pdf_frame(page).evaluate("[document.querySelector('#libraryStatus').textContent, PDFViewerApplication.pdfViewer.currentScale, readerFile()]")))


def dark(page):
    page.wait_for_function("!document.querySelector('.flash')")


def shown_in_pdf(page, boxes):
    pdf_frame(page).wait_for_function(f"() => {FLASHED} === {boxes}")
    pdf_frame(page).wait_for_function(f"() => {FLASHED} === 0")


def test_there_and_back(marked):
    ui, page = marked, marked.page
    page.locator(".marks button", has_text="Add 4 new to notes").click()
    wait_notes(ui, "check")
    page.locator("#reader .rendered blockquote", has_text="entropy").dblclick()
    shown_in_pdf(page, 2)      # two lines
    assert pdf_frame(page).evaluate("readerCanGoBack()")
    on_page(page, 1, 100, 757)
    assert "Other late-time words" in lit(page)
    # the highlighter is not switched on by it
    assert pdf_frame(page).evaluate("PDFViewerApplication.pdfViewer.annotationEditorMode") == 0
    dark(page)
    page.locator("#reader .rendered a", has_text="p. 2").click()     # a comment without words
    shown_in_pdf(page, 1)
    assert pdf_frame(page).evaluate("PDFViewerApplication.pdfViewer.currentPageNumber") == 2
    assert not ui.errors


def test_an_edited_quote_and_other_quotes(marked):
    ui, page = marked, marked.page
    # the first was rewritten, the second is from before links held a place, the third is my own
    write_notes(page, "> “S rises” ([p. 1](#page=1&at=48,764,300,787))\n> “Other late-time words here” ([p. 1](#page=1))\n\n> My own thought about something\n\n"
                      "- “entropy grows with late-time relaxation” ([p. 1](#page=1&at=48,764,300,787))\n\nSee [p. 2](#page=2) for more words")
    quote = page.locator("#reader .rendered blockquote").first
    size = quote.bounding_box()
    quote.dblclick(position={"x": 40, "y": 10})
    shown_in_pdf(page, 2)
    quote.dblclick(position={"x": 40, "y": size["height"] - 8})
    shown_in_pdf(page, 1)
    page.locator("#reader .rendered blockquote").nth(1).dblclick()
    page.locator("#toast", has_text="No highlight in this PDF clearly matches").wait_for()
    page.locator("#reader .rendered li").dblclick(position={"x": 60, "y": 8})
    shown_in_pdf(page, 2)
    # a paragraph of mine only selects a word
    page.locator("#reader .rendered p").dblclick(position={"x": 150, "y": 8})
    page.wait_for_timeout(400)
    assert pdf_frame(page).evaluate(FLASHED) == 0
    # copied twice: one after the other
    on_page(page, 1, 100, 780)
    page.locator("#toast", has_text="Place 1 of 2").wait_for()
    assert "S rises" in lit(page)
    on_page(page, 1, 100, 780)
    page.locator("#toast", has_text="Place 2 of 2").wait_for()
    assert not ui.errors


def test_a_highlight_without_a_quote_offers_to_copy_it(marked):
    ui, page = marked, marked.page
    on_page(page, 1, 100, 780)
    page.locator("#toast", has_text="Not in your notes yet").wait_for()
    pdf_frame(page).locator(".libraryToNotes:visible").click()
    wait_notes(ui, "entropy")
    page.keyboard.press("Escape")
    dark(page)
    on_page(page, 1, 100, 780)
    assert "entropy" in lit(page)
    assert not ui.errors


def test_from_other_tabs_a_folded_panel_and_the_typing_box(marked):
    ui, page = marked, marked.page
    quote = "> “x” ([p. 1](#page=1&at=48,764,300,787))"
    write_notes(page, "\n\n".join(["Filler"] * 80 + [quote] + ["Filler"] * 80))
    page.locator("#reader .rtabs .tab", has_text="Details").click()
    page.locator("#reader .rfold").click()
    on_page(page, 1, 100, 780)
    assert "x" in lit(page)
    dark(page)
    page.locator("#reader button", has_text="Edit notes").click()
    area = page.locator("#reader textarea")
    area.evaluate("t => { t.setSelectionRange(3, 3); t.scrollTop = 0; }")
    on_page(page, 1, 100, 780)
    lit(page)
    top, height, whole, at = area.evaluate("t => [t.scrollTop, t.clientHeight, t.scrollHeight, t.selectionStart]")
    assert top < whole / 2 < top + height and at == 3
    assert not ui.errors


def test_from_the_list_of_papers(marked):
    ui, page = marked, marked.page
    page.locator(".marks button", has_text="Add 4 new to notes").click()
    wait_notes(ui, "check")
    close_reader(page)
    page.locator("tr.paper >> text=Details, notes & tags").first.click()
    page.locator(".rendered blockquote", has_text="entropy").dblclick()
    page.locator("#reader iframe").wait_for()
    page.wait_for_function("() => document.querySelector('#reader iframe').contentWindow.PDFViewerApplication?.pdfViewer")
    shown_in_pdf(page, 2)
    assert not pdf_frame(page).evaluate("readerCanGoBack()")
    assert not ui.errors


def test_a_deleted_highlight_and_a_new_one(library, start_app, open_page):
    path = library / "papers" / "one.pdf"
    text_pdf(path, [["The gap closes at the transition", "Filler", "Another line of words here"] + ["Filler"] * 9])
    ui = open_page(start_app(library), viewport=(1500, 900))
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".textLayer span").first.wait_for(timeout=30000)
    write_notes(page, "> “The gap” ([p. 1](#page=1&at=48,776,300,787))")
    page.locator("#reader .rendered blockquote").dblclick()
    page.locator("#toast", has_text="no longer in the PDF").wait_for()
    # made just now, with the highlighter still on
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, "Another line")
    frame.locator(".libraryToNotes:visible").click()
    wait_notes(ui, "Another line")
    dark(page)
    before = frame.locator(".highlightEditor").count()
    on_made(page)
    assert "Another line" in lit(page)
    page.wait_for_timeout(1200)
    assert frame.locator(".highlightEditor").count() == before
    frame.locator("#editorHighlightButton").click()
    page.wait_for_function("() => document.querySelector('#reader iframe').contentWindow.PDFViewerApplication.pdfViewer.annotationEditorMode === 0")
    dark(page)
    on_made(page)
    assert "Another line" in lit(page)
    assert not ui.errors


def test_over_a_page_break(library, start_app, open_page):
    path = library / "papers" / "two.pdf"
    text_pdf(path, [["Filler words"] * 11 + ["The gap closes when the"], ["coupling reaches one"] + ["Filler words"] * 11])
    annotate(path, [(0, highlighted([11])), (1, highlighted([0]))])
    ui = open_page(start_app(library), viewport=(1500, 900))
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    page.locator(".marks button", has_text="Add 2 new to notes").click(timeout=30000)
    assert "&then=48,776,300,787))" in wait_notes(ui, "reaches one")
    page.locator("#reader .rendered blockquote").dblclick()
    shown_in_pdf(page, 2)
    pdf_frame(page).evaluate("readerGoTo(2)")
    page.wait_for_timeout(300)
    on_page(page, 2, 100, 780)
    assert "closes when the coupling" in lit(page)
    assert notes_text(ui).count("[p. 1]") == 1
    assert not ui.errors


def test_the_other_pdf_of_a_paper(demo_library, start_app, open_page):
    from test_ui_files import SI_LINES, TITLE
    path = demo_library / "papers" / "spin-dynamics" / "supp.pdf"
    text_pdf(path, [SI_LINES])
    annotate(path, [(0, highlighted([4]))])
    ui = open_page(start_app(demo_library), viewport=(1500, 900))
    page = ui.page
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.locator("#reader .rhead select").select_option("1")
    page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=30000)
    page.locator("#reader .rendered blockquote").wait_for()
    page.locator("#reader .rhead select").select_option("0")
    page.wait_for_function("() => !location.hash.includes('file=1')")
    page.locator("#reader .rendered blockquote").last.dblclick()     # opens the supplement again
    page.wait_for_function("() => location.hash.includes('file=1')")
    page.wait_for_function("() => document.querySelector('#reader iframe').contentDocument.querySelectorAll('.libraryFlash').length === 1")
    dark(page)
    on_page(page, 1, 100, 733)
    assert "mode 3" in lit(page) or "exact diagonalisation" in lit(page)
    assert not ui.errors


def test_the_stamp_in_the_margin_is_not_highlighted(library, start_app, open_page):
    """arXiv's stamp runs upwards beside the text, and comes last in the page."""
    path = text_pdf(library / "papers" / "stamped.pdf", [["Filler words"] * 11 + ["The gap closes when the"], ["coupling reaches one"] + ["Filler words"] * 11])
    writer = PdfWriter(clone_from=PdfReader(path))
    first, stamp = writer.pages[0], StreamObject()
    stamp.set_data(first.get_contents().get_data() + b"\nBT /F1 20 Tf 0 1 -1 0 30 400 Tm (arXiv:1711.0 [quant-ph]) Tj ET")
    first[NameObject("/Contents")] = writer._add_object(stamp)
    writer.write(path)
    ui = open_page(start_app(library), viewport=(1500, 900))
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='2'] .textLayer span").first.wait_for(timeout=30000)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    pdf_frame(page).evaluate("""() => { const at = (n, words) => [...document.querySelectorAll(`.page[data-page-number='${n}'] .textLayer span`)].find(s => s.textContent.startsWith(words)).firstChild;
        getSelection().setBaseAndExtent(at(1, 'The gap'), 0, at(2, 'coupling'), 20);
        PDFViewerApplication.pdfViewer._layerProperties.annotationEditorUIManager.highlightSelection('test'); }""")
    page.locator(".marks button", has_text="Add 2 new to notes").click(timeout=15000)
    assert wait_notes(ui, "reaches one").startswith("> \u201cThe gap closes when the coupling reaches one\u201d")
    marks = pdf_frame(page).evaluate("readerMarks().then(l => l.map(m => m.boxes.length))")
    assert marks == [1, 1]
    # with the highlighter on, a double-click on other words is not a jump
    dark(page)
    on_page(page, 2, 60, 755)
    page.wait_for_timeout(1500)
    assert "in your notes" not in page.locator("#toast").inner_text()
    assert not ui.errors


def test_two_pdfs_with_one_name_and_another_order(demo_library, start_app, open_page):
    """The link names the folder where the names are the same; what was copied from another PDF than its link says is found too."""
    from test_ui_files import SI_LINES, TITLE
    for folder, rows in (("one", [4]), ("two", [6])):
        path = text_pdf(demo_library / "papers" / "spin-dynamics" / folder / "supp.pdf", [[*SI_LINES, folder]])
        annotate(path, [(0, highlighted(rows))])
    ui = open_page(start_app(demo_library), viewport=(1500, 900))
    page = ui.page
    files = next(p for p in ui.db().values() if p["title"].startswith(TITLE))["files"]
    assert len(files) == 3 and files[1]["name"] == files[2]["name"] and files[1]["folder"] != files[2]["folder"]
    page.locator("tr.paper a.title", has_text=TITLE).click()
    choice, shown = page.locator("#reader .rhead select"), "n => document.querySelector('#reader .rhead select')?.value === n"
    choice.select_option("2")
    page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=20000)
    page.locator("#toast", has_text="Copied into your notes").wait_for()
    link = page.locator("#reader .rendered a[data-page]").get_attribute("data-page")
    assert link.endswith("&file=" + quote(files[2]["folder"] + "/" + files[2]["name"], safe=""))
    choice.select_option("1")
    page.wait_for_function(shown, arg="1")
    page.locator("#reader .rendered blockquote").dblclick(position={"x": 40, "y": 8})
    page.wait_for_function(shown, arg="2")
    shown_in_pdf(page, 1)
    # a link that names no file, or the wrong one, as after the order or the names of the PDFs changed
    write_notes(page, "> \u201cx\u201d ([p. 1](" + link.split("&file=")[0] + "))")
    on_page(page, 1, 100, 709)
    assert "x" in lit(page)
    choice.select_option("0")
    page.wait_for_function(shown, arg="0")
    page.locator("#reader .rendered a[data-page]").click()
    page.wait_for_function(shown, arg="2", timeout=20000)
    shown_in_pdf(page, 1)
    assert not ui.errors


def test_nothing_is_saved_with_automatic_saving_off(library, start_app, open_page):
    text_pdf(library / "papers" / "one.pdf", [["The gap closes at the transition", "Filler", "Another line of words here"] + ["Filler"] * 9])
    ui = open_page(start_app(library), viewport=(1500, 900))
    page = ui.page
    page.evaluate("localStorage.setItem('library:autoSave', '0')")
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".textLayer span").first.wait_for(timeout=30000)
    pdf = next((library / "papers").glob("*.pdf"))
    before = pdf.read_bytes()
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, "Another line")
    frame.locator(".libraryToNotes:visible").click()
    wait_notes(ui, "Another line of words here")
    on_made(page)
    assert "Another line" in lit(page)
    assert pdf.read_bytes() == before
    frame.locator("#librarySave:not([disabled])").click()
    page.wait_for_function("() => !document.querySelector('#reader iframe').contentWindow.readerFile().dirty")
    dark(page)
    on_made(page)
    assert "Another line" in lit(page)
    assert not ui.errors
