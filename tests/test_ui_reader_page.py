"""Browser tests of the reader as a page of its own: its address, Back, F5 and bookmarks, the
same paper in two tabs, the last place, the toolbar in small windows, and Esc."""
import json

import pytest

from helpers import text_pdf
from test_ui_reader import open_reader

pytestmark = pytest.mark.browser
PAGE_NOW = "PDFViewerApplication.pdfViewer.currentPageNumber"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1300, 850))


@pytest.fixture
def long_paper(library, start_app, open_page):
    """A library with one PDF of six pages."""
    text_pdf(library / "papers" / "long.pdf", [[f"Page number {n}"] + ["filler"] * 50 for n in range(1, 7)])
    return open_page(start_app(library), viewport=(1300, 850))


def frame_of(page):
    """The PDF frame of the open reader, once its first page is drawn."""
    page.frame_locator("#reader iframe").locator(".textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(900)
    return page.locator("#reader iframe").element_handle().content_frame()


def open_first(page):
    page.locator("tr.paper a.title").first.click()
    return frame_of(page)


def test_browser_back_and_forward(ui):
    page = ui.page
    open_reader(page)
    rid = ui.db()["Example2024"]["id"]
    assert "#read=" + rid in page.url
    page.go_back()
    page.wait_for_selector("#reader.on", state="hidden")
    assert page.url.rstrip("/").endswith(str(ui.app.port)), "back at the list, still in the app"
    assert page.locator("tr.paper").count() == 6
    page.go_forward()
    page.wait_for_selector("#reader.on")
    frame_of(page)
    page.locator("#reader >> text=← Library").click()
    page.wait_for_selector("#reader.on", state="hidden")
    assert page.evaluate("location.hash") == ""
    assert not ui.errors


def test_closing_leaves_no_extra_steps_in_the_history(ui):
    page = ui.page
    before = page.evaluate("history.length")
    for _ in range(3):
        open_reader(page)
        page.locator("#reader >> text=← Library").click()
        page.wait_for_selector("#reader.on", state="hidden")
        page.wait_for_timeout(300)
    assert page.evaluate("history.length") <= before + 1
    assert not ui.errors


def test_double_click_on_library_stays_in_the_app(ui):
    page = ui.page
    open_reader(page)
    page.locator("#reader >> text=← Library").dblclick()
    page.wait_for_selector("#reader.on", state="hidden")
    page.wait_for_timeout(800)
    assert page.url.startswith(ui.app.base) and page.locator("tr.paper").count() == 6
    assert not ui.errors


def test_reload_keeps_paper_page_and_panel(long_paper):
    page = long_paper.page
    fr = open_first(page)
    fr.evaluate(PAGE_NOW + " = 4")
    page.wait_for_timeout(1000)
    assert page.url.endswith("&page=4")
    page.reload()
    fr = frame_of(page)
    assert fr.evaluate(PAGE_NOW) == 4
    assert page.is_visible("#reader .rside"), "the side panel is as before, not folded"
    page.go_back()                      # and Back still leads to the list
    page.wait_for_selector("#reader.on", state="hidden")
    assert page.locator("tr.paper").count() == 1
    assert not long_paper.errors


def test_bookmark_opens_its_page(long_paper):
    page = long_paper.page
    open_first(page)
    url = page.url + "&page=5"
    page.go_back()
    page.wait_for_selector("#reader.on", state="hidden")
    other = page.context.new_page()
    other.goto(url)
    assert frame_of(other).evaluate(PAGE_NOW) == 5
    other.close()


def test_place_and_zoom_are_kept_with_the_library(long_paper, open_page):
    page, cancelled = long_paper.page, []
    page.on("requestfailed", lambda r: cancelled.append(r.url) if "/api/place" in r.url else None)
    fr = open_first(page)
    fr.evaluate("PDFViewerApplication.pdfViewer.currentScaleValue = '1.5'")
    fr.evaluate(PAGE_NOW + " = 3")
    page.wait_for_timeout(800)
    page.go_back()
    page.wait_for_timeout(1200)
    assert not cancelled, "closing waits until the place is saved (macOS lost it)"
    places = json.loads((long_paper.app.root / "library_tools" / "places.json").read_text())
    (place,), = [list(v.values()) for v in places.values()]
    assert place["page"] == 3 and place["scale"] == "1.5"
    fresh = open_page(long_paper.app, viewport=(1300, 850))   # another browser
    fr = open_first(fresh.page)
    assert fr.evaluate(PAGE_NOW) == 3
    assert fr.evaluate("PDFViewerApplication.pdfViewer.currentScale") == pytest.approx(1.5)
    assert not long_paper.errors and not fresh.errors


def test_second_tab_takes_over_and_the_first_says_so(ui):
    page = ui.page
    open_reader(page)
    other = page.context.new_page()
    other.goto(page.url)
    frame_of(other)
    page.wait_for_selector(".rparked")
    assert "open in another tab" in page.inner_text(".rparked")
    assert page.locator("#reader iframe").count() == 0
    page.click("text=Read it here instead")
    frame_of(page)
    other.wait_for_selector(".rparked")
    other.locator("#reader >> text=← Library").click()
    other.wait_for_selector("tr.paper")
    other.close()
    page.go_back()
    page.wait_for_selector("#reader.on", state="hidden")
    assert not ui.errors


# 1024 x 576 is a 1280 x 720 screen at 125 % zoom.
@pytest.mark.parametrize("size", [(1600, 900), (1280, 720), (1090, 700), (1024, 576), (860, 600)])
def test_save_stays_visible_and_nothing_moves(ui, size):
    page = ui.page
    page.set_viewport_size({"width": size[0], "height": size[1]})
    open_reader(page)
    fr = page.locator("#reader iframe").element_handle().content_frame()
    where = """() => Object.fromEntries(['librarySave', 'editorHighlightButton', 'viewsManagerToggleButton']
        .map(id => { const r = document.getElementById(id).getBoundingClientRect(); return [id, [r.left, r.right]]; }))"""
    start, width = fr.evaluate(where), fr.evaluate("innerWidth")
    assert start["librarySave"][1] <= width and start["viewsManagerToggleButton"][0] >= 0
    more = fr.evaluate("document.getElementById('secondaryToolbarToggleButton').getBoundingClientRect().right")
    assert more <= width, "the whole toolbar fits"
    fr.evaluate("""() => { document.getElementById('libraryBack').hidden = false;
        document.getElementById('libraryStatus').textContent = 'Not saved: the disk is full'; }""")
    assert fr.evaluate(where) == start, "Back and the status move nothing"


def test_escape_closes_the_find_bar_first(ui):
    page = ui.page
    frame = open_reader(page)
    fr = page.locator("#reader iframe").element_handle().content_frame()
    frame.locator("#viewFindButton").click()
    assert frame.locator("#findbar").is_visible()
    page.locator("#reader .rtitle").click()     # the keys now go to the page around the PDF
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert not frame.locator("#findbar").is_visible()
    assert page.locator("#reader.on").count() == 1, "only the find bar closed"
    frame.locator("#editorInkButton").click()
    page.wait_for_timeout(300)
    page.locator("#reader .rtitle").click()
    for _ in range(3):
        if fr.evaluate("PDFViewerApplication.pdfViewer.annotationEditorMode") == 0:
            break
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        assert page.locator("#reader.on").count() == 1
    page.keyboard.press("Escape")
    page.wait_for_selector("#reader.on", state="hidden")
    assert not ui.errors
