"""Browser tests of what is on the page in the reader: comments made in other programs, the
highlighter, small citation numbers and the previews of links."""
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import FreeText, Highlight, Text
from pypdf.generic import ArrayObject, FloatObject, NameObject, TextStringObject

from helpers import text_pdf
from test_ui_reader import LINE, annotations, highlight, open_reader, pdf_path

pytestmark = pytest.mark.browser
MODE = "PDFViewerApplication.pdfViewer.annotationEditorMode"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def open_first(page):
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1000)
    return frame, page.locator("#reader iframe").element_handle().content_frame()


def add_annotations(path, items):
    """Add annotations as another PDF program would: ``items`` = (page index, annotation)."""
    writer = PdfWriter()
    writer.append(PdfReader(path))
    for page, item in items:
        writer.add_annotation(page, item)
    writer.write(path)


def test_comments_of_other_programs_are_listed_without_a_wrong_date(library, start_app, open_page):
    path = library / "papers" / "old.pdf"
    text_pdf(path, [["A line about spin chains"] * 40] * 2)
    box = (50, 700, 300, 712)
    mark = Highlight(rect=box, highlight_color="ffff00", quad_points=ArrayObject(
        [FloatObject(v) for v in (50, 712, 300, 712, 50, 700, 300, 700)]))
    mark[NameObject("/Contents")] = TextStringObject("TDVP section")
    note = Text(text="MPO W1 vs W2", rect=(400, 700, 420, 720), open=False)
    note[NameObject("/M")] = TextStringObject("D:20190305120000Z")
    add_annotations(path, [(0, FreeText(text="parity trick", rect=(350, 600, 530, 620))), (0, mark), (1, note)])
    ui = open_page(start_app(library), viewport=(1400, 900))
    page = ui.page
    frame, fr = open_first(page)
    frame.locator("#editorCommentButton").click()
    frame.locator(".libraryOld").first.wait_for()
    items = frame.locator("#editorCommentsSidebarList li").all_inner_texts()
    assert len(items) == 3 and frame.locator("#editorCommentsSidebarCount").inner_text() == "3"
    assert "TDVP section" in items[0] and "parity trick" in items[1] and "MPO W1 vs W2" in items[2]
    assert "1970" not in " ".join(items) and "2019" in items[2]
    frame.locator(".libraryOld").nth(2).click()
    page.wait_for_timeout(700)
    assert fr.evaluate("PDFViewerApplication.pdfViewer.currentPageNumber") == 2, "a click goes there"
    frame.locator("#editorCommentButton").click()
    page.wait_for_timeout(500)
    fr.evaluate("PDFViewerApplication.pdfViewer.currentPageNumber = 1")
    page.wait_for_timeout(700)
    frame.locator(".page[data-page-number='1'] .highlightAnnotation").click()
    popup = frame.locator("#commentPopup")
    popup.wait_for(state="visible")
    assert "TDVP section" in popup.inner_text() and "19" not in frame.locator(".commentPopupTime").inner_text()
    assert frame.locator("#librarySave").is_disabled(), "looking changes nothing"
    assert not ui.errors


def test_highlighter_follows_the_lines_when_started_beside_the_letters(ui):
    page = ui.page
    frame = open_reader(page)
    fr = page.locator("#reader iframe").element_handle().content_frame()
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    box = frame.locator(".page[data-page-number='1'] .textLayer span", has_text=LINE).first.bounding_box()
    page.mouse.move(box["x"] - 8, box["y"] + box["height"] / 2)      # just before the line
    page.mouse.down()
    page.mouse.move(box["x"] + 200, box["y"] + box["height"] / 2 + 3, steps=12)  # not quite level
    page.mouse.up()
    for _ in range(40):
        page.wait_for_timeout(200)
        if annotations(pdf_path(ui)):
            break
    made = annotations(pdf_path(ui))
    assert [a["/Subtype"] for a in made] == ["/Highlight"], "a text highlight, not a drawn band"
    x0, y0, x1, y1 = [float(v) for v in made[0]["/Rect"]]
    assert y1 - y0 < 25 and x1 - x0 > 60, "one level line"
    assert fr.evaluate(MODE) == 9, "an automatic save leaves the highlighter on"
    assert not ui.errors


def test_freehand_highlight_still_works_away_from_text(ui):
    page = ui.page
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    box = frame.locator(".page[data-page-number='1']").bounding_box()
    page.mouse.move(box["x"] + 12, box["y"] + 60)       # the empty corner of the page
    page.mouse.down()
    page.mouse.move(box["x"] + 30, box["y"] + 130, steps=10)
    page.mouse.up()
    page.wait_for_timeout(700)
    assert frame.locator(".highlightEditor.free").count() == 1


def test_saving_by_hand_switches_the_highlighter_off(ui):
    page = ui.page
    frame = open_reader(page)
    fr = page.locator("#reader iframe").element_handle().content_frame()
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    page.keyboard.press("Control+s")
    for _ in range(30):
        page.wait_for_timeout(200)
        if fr.evaluate(MODE) == 0:
            break
    assert fr.evaluate(MODE) == 0
    assert "/Highlight" in [a["/Subtype"] for a in annotations(pdf_path(ui))]
    assert not ui.errors


@pytest.fixture
def cited(library, start_app, open_page):
    """A PDF whose page 1 has a citation link to page 2, one point high (as in PRB preprints)."""
    path = library / "papers" / "cited.pdf"
    text_pdf(path, [["Introduction", "The ground state is known exactly 3"] + ["filler"] * 40,
                    ["filler"] * 20 + ["3 I. Affleck and others, Phys. Rev. Lett. 59, 799"]],
             links=[(0, 1, 1)])
    data = path.read_bytes()
    start = data.index(b"/Rect [") + 7
    end = data.index(b"]", start)
    x0, y0, x1, _y1 = data[start:end].split()
    thin = b"%s %s %s %d" % (b"200", y0, b"206", int(y0) + 1)
    path.write_bytes(data[:start] + thin.ljust(end - start) + data[end:])
    return open_page(start_app(library), viewport=(1400, 900))


def test_thin_citation_link_can_be_clicked_and_previews_its_target(cited):
    page = cited.page
    frame, fr = open_first(page)
    link = frame.locator(".page[data-page-number='1'] .linkAnnotation a")
    section = frame.locator(".page[data-page-number='1'] .linkAnnotation").bounding_box()
    assert section["height"] < 7, "the PDF's own link is a line"
    x, y = section["x"] + section["width"] / 2, section["y"] - 5      # on the raised number
    page.mouse.move(x, y)
    preview = frame.locator("#libraryPreview")
    preview.wait_for(state="visible", timeout=5000)
    assert "Page 2" in preview.inner_text()
    ink = fr.evaluate("""() => { const c = document.querySelector('#libraryPreview canvas');
        const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
        let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] < 128) n++; return n; }""")
    assert ink > 50, "the place itself is shown"
    assert link.get_attribute("title") is None, "no second label from the browser"
    page.mouse.click(x, y)
    page.wait_for_timeout(700)
    assert preview.is_hidden()
    assert fr.evaluate("PDFViewerApplication.pdfViewer.currentPageNumber") == 2
    assert not cited.errors


def test_guessed_link_has_the_same_preview(library, start_app, open_page):
    from test_reader_links import unlinked_pdf
    unlinked_pdf(library / "papers" / "plain.pdf")
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    for _ in range(30):
        if frame.locator(".libraryGuessed a").count():
            break
        ui.page.wait_for_timeout(200)
    frame.locator(".libraryGuessed a").first.hover()
    preview = frame.locator("#libraryPreview")
    preview.wait_for(state="visible", timeout=5000)
    assert "guessed from the text" in preview.inner_text() and "equation (2)" in preview.inner_text()
    assert not ui.errors
