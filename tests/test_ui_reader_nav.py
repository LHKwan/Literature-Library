"""Browser tests of moving around the reader: folding the side panel, Back after a link,
and the reader in its own browser tab (where saving must still work)."""
import pytest

from helpers import text_pdf
from test_ui_reader import LINE, TITLE, annotations, close_reader, highlight, open_reader, pdf_path

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1500, 950))


def paper_id(ui, key="Example2024"):
    return ui.db()[key]["id"]


def test_side_panel_folds_to_a_strip_and_is_remembered(ui):
    page = ui.page
    open_reader(page)
    pdf_width = page.locator(".rpdf").bounding_box()["width"]
    page.click("#reader .rfold")
    assert page.is_hidden("#reader .rside") and page.is_visible("#reader .rstrip")
    assert page.locator(".rpdf").bounding_box()["width"] > pdf_width + 300, "the PDF takes the width"
    close_reader(page)
    open_reader(page)
    assert page.is_hidden("#reader .rside"), "folded stays folded"
    page.click("#reader .rstrip")
    assert page.is_visible("#reader .rside") and page.is_hidden("#reader .rstrip")
    close_reader(page)
    open_reader(page)
    assert page.is_visible("#reader .rside")
    assert not ui.errors


def test_new_tab_opens_the_app_reader_full_width_and_saves(ui, open_page):
    page = ui.page
    rid = paper_id(ui)
    title = page.locator("tr.paper a.title", has_text=TITLE)
    assert title.get_attribute("href") == "#read=" + rid, "Ctrl+click opens the app's reader"
    open_reader(page)
    link = page.locator("#reader a", has_text="Open in new tab")
    assert link.get_attribute("href") == "#read=" + rid and link.get_attribute("target") == "_blank"
    close_reader(page)

    tab = open_page(ui.app)  # a second tab, as the link opens it
    tab.page.goto(ui.app.base + "/#read=" + rid)
    frame = tab.page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    tab.page.wait_for_timeout(1200)
    assert tab.page.is_hidden("#reader .rside"), "full width: the side panel starts folded"
    frame.locator("#editorHighlightButton").click()
    highlight(tab.page, frame, LINE)
    tab.page.keyboard.press("Control+s")
    tab.page.wait_for_timeout(2500)
    assert "Saved" in frame.locator("#libraryStatus").inner_text()
    assert "/Highlight" in [a.get("/Subtype") for a in annotations(pdf_path(ui))]
    close_reader(tab.page)
    assert tab.page.evaluate("location.hash") == "", "closing leaves the reader's address"
    assert tab.page.locator("tr.paper").count() == 6
    page.reload()
    page.wait_for_selector("tr.paper")
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.frame_locator("#reader iframe").locator(".textLayer span").first.wait_for(timeout=30000)
    assert page.is_visible("#reader .rside"), "the new tab's folding is not remembered here"
    assert not ui.errors and not tab.errors


def test_unknown_reader_address_shows_the_library(ui):
    page = ui.page
    page.goto(ui.app.base + "/#read=nope")
    page.wait_for_selector("tr.paper")
    assert page.locator("#reader.on").count() == 0 and not ui.errors


@pytest.fixture
def linked(library, start_app, open_page):
    """A library with one PDF whose page 1 links to page 3 (like a link to an equation)."""
    pages = [["Introduction", "As shown in Eq. (5), the result follows."] + ["filler"] * 40,
             ["Second page"] + ["filler"] * 40,
             ["Equation five", "E = m c^2  (5)"]]
    text_pdf(library / "papers" / "linked.pdf", pages, links=[(0, 1, 2)])
    return open_page(start_app(library), viewport=(1300, 900))


def test_back_after_following_a_link(linked):
    page = linked.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    scroll = "PDFViewerApplication.pdfViewer.container.scrollTop"
    iframe = page.locator("#reader iframe").element_handle().content_frame()
    assert frame.locator("#libraryBack").is_hidden(), "nothing to go back to yet"
    start = iframe.evaluate(scroll)

    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    assert iframe.evaluate(scroll) > start + 500, "the link jumped to page 3"
    assert frame.locator("#libraryBack").is_visible()
    frame.locator("#libraryBack").click()
    page.wait_for_timeout(600)
    assert abs(iframe.evaluate(scroll) - start) < 5, "Back returns to the same place"
    assert frame.locator("#libraryBack").is_hidden()

    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    page.locator("#reader .rtitle").click()  # focus on the library page, outside the PDF
    page.keyboard.press("Alt+ArrowLeft")
    page.wait_for_timeout(600)
    assert abs(iframe.evaluate(scroll) - start) < 5, "Alt+Left goes back too"
    page.keyboard.press("Alt+ArrowLeft")  # nothing left: the browser must not leave the page
    page.wait_for_timeout(600)
    assert page.locator("#reader.on").count() == 1 and page.url.startswith(linked.app.base)
    assert not linked.errors


def test_open_in_new_tab_closes_this_reader(ui):
    """Two readers of one PDF would save over each other's changes."""
    page = ui.page
    open_reader(page)
    with page.context.expect_page() as popup:
        page.click("#reader a:has-text('Open in new tab')", button="middle")  # middle click too
    new = popup.value
    new.wait_for_selector("#reader.on", timeout=30000)
    page.wait_for_timeout(800)
    assert page.locator("#reader.on").count() == 0, "the first tab's reader closed"
    assert page.locator("tr.paper").count() == 6
    new.close()


def test_alt_left_in_notes_is_left_to_the_text(linked):
    """In a text box, Option/Alt+Left moves the cursor (macOS): it must not go Back."""
    page = linked.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    if page.is_visible("#reader .rstrip"):
        page.click("#reader .rstrip")
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    page.locator("#reader button", has_text="Add notes").first.click()
    page.locator("#reader textarea").first.focus()
    page.keyboard.press("Alt+ArrowLeft")
    page.wait_for_timeout(400)
    assert page.locator("#reader.on").count() == 1 and page.url.startswith(linked.app.base), \
        "the browser did not go Back, away from the library"
    if page.evaluate("/Mac|iPhone|iPad/.test(navigator.platform)"):
        assert frame.locator("#libraryBack").is_visible(), "Mac: the text box keeps Option+Left"
    else:
        assert frame.locator("#libraryBack").is_hidden(), "elsewhere Alt+Left is Back"


def test_back_lands_right_after_the_panel_folds(linked):
    """Back keeps the place in the paper even when the PDF's width (and zoom) changed."""
    page = linked.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    if page.is_visible("#reader .rstrip"):
        page.click("#reader .rstrip")
        page.wait_for_timeout(800)
    iframe = page.locator("#reader iframe").element_handle().content_frame()
    page_of = "PDFViewerApplication.pdfViewer._location.pageNumber"
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    assert iframe.evaluate(page_of) == 3
    page.click("#reader .rfold")  # wider PDF: page-width zoom grows
    page.wait_for_timeout(1000)
    frame.locator("#libraryBack").click()
    page.wait_for_timeout(800)
    assert iframe.evaluate(page_of) == 1
    top = iframe.evaluate("PDFViewerApplication.pdfViewer._location.top")
    assert top > 700, "back at the top of page 1, where the link was"


def test_one_reader_per_paper_across_tabs(ui):
    page = ui.page
    open_reader(page)
    other = page.context.new_page()  # a tab of the same browser window
    other.goto(ui.app.base + "/#read=" + paper_id(ui))
    other.wait_for_selector("#reader.on", timeout=30000)
    page.wait_for_timeout(1500)
    assert page.locator("#reader iframe").count() == 0, "the first tab's reader of this paper closed"
    assert page.locator(".rparked").count() == 1, "and says why"
    assert other.locator("#reader.on").count() == 1
    other.close()


def open_linked(page, start_scroll=60):
    """Open the linked PDF scrolled a little down page 1 (so "the top" is not "the place")."""
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    iframe = page.locator("#reader iframe").element_handle().content_frame()
    iframe.evaluate(f"PDFViewerApplication.pdfViewer.container.scrollTop = {start_scroll}")
    page.wait_for_timeout(400)
    return frame, iframe


SCROLL = "PDFViewerApplication.pdfViewer.container.scrollTop"


def press(page, keys):
    """Press keys with the left or right modifier named (``AltRight+ArrowLeft``)."""
    *mods, key = keys.split("+")
    for m in mods:
        page.keyboard.down(m)
    page.keyboard.press(key)
    for m in reversed(mods):
        page.keyboard.up(m)


# Left and right Alt/Shift are pressed separately: keyboards and remapping tools treat them
# differently (a right Alt is AltGr on many layouts).
@pytest.mark.parametrize("focus", ["pdf", "library"])
@pytest.mark.parametrize("keys", ["AltLeft+ArrowLeft", "AltRight+ArrowLeft", "Backspace"])
def test_back_keys(linked, keys, focus):
    page = linked.page
    frame, iframe = open_linked(page)
    start = iframe.evaluate(SCROLL)
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    assert iframe.evaluate(SCROLL) > start + 500
    if focus == "library":
        page.locator("#reader .rtitle").click()
    press(page, keys)
    page.wait_for_timeout(700)
    assert abs(iframe.evaluate(SCROLL) - start) < 5, f"{keys} goes back to the place, not the top"
    assert frame.locator("#libraryBack").is_hidden()
    press(page, keys)  # nothing left to go back to: the browser must not leave the page
    page.wait_for_timeout(500)
    assert page.locator("#reader.on").count() == 1 and page.url.startswith(linked.app.base)
    assert not linked.errors


@pytest.mark.parametrize("keys", ["ShiftLeft+Backspace", "ShiftRight+Backspace",
                                  "ShiftLeft+AltLeft+ArrowLeft", "ShiftRight+AltRight+ArrowLeft"])
def test_shifted_keys_are_not_back(linked, keys):
    page = linked.page
    frame, iframe = open_linked(page)
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    press(page, keys)
    page.wait_for_timeout(500)
    assert frame.locator("#libraryBack").is_visible(), f"{keys} is not Back"
    assert page.locator("#reader.on").count() == 1


def test_backspace_in_the_notes_deletes_text(linked):
    page = linked.page
    frame, iframe = open_linked(page)
    if page.is_visible("#reader .rstrip"):
        page.click("#reader .rstrip")
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    page.locator("#reader button", has_text="Add notes").first.click()
    box = page.locator("#reader textarea").first
    box.fill("abc")
    box.press("Backspace")
    assert box.input_value() == "ab"
    assert frame.locator("#libraryBack").is_visible(), "not Back while typing"


def test_backspace_with_a_drawing_tool_on_is_not_back(linked):
    """With an annotation tool on, Backspace deletes the selected highlight or drawing."""
    page = linked.page
    frame, iframe = open_linked(page)
    frame.locator(".page[data-page-number='1'] .annotationLayer a").first.click()
    page.wait_for_timeout(800)
    iframe.evaluate("PDFViewerApplication.eventBus.dispatch('switchannotationeditormode', {source: null, mode: 9})")
    page.wait_for_timeout(300)
    frame.locator("#viewerContainer").click(position={"x": 400, "y": 300})
    press(page, "Backspace")
    page.wait_for_timeout(400)
    assert frame.locator("#libraryBack").is_visible()


@pytest.mark.parametrize("reopen", [True, False])
def test_reopen_at_last_place_setting(linked, reopen):
    page = linked.page
    if not reopen:
        page.click("#appbuttons button:has-text('Settings')")
        page.locator("#mbox label.setting", has_text="where I last left it").locator("input").uncheck()
        page.locator("#mbox .close").click()
    open_linked(page, start_scroll=1500)
    page.wait_for_timeout(800)  # pdf.js stores the place after a moment
    close_reader(page)
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    iframe = page.locator("#reader iframe").element_handle().content_frame()
    where = iframe.evaluate(SCROLL)
    if reopen:
        assert where > 1000, "opens where it was left"
    else:
        assert where < 50, "opens at the first page"
    assert not linked.errors
