"""Browser tests of the PDF reader: highlights, comments, drawings, saving and undo."""
import io
import re

import pytest
from pypdf import PdfReader

from helpers import read_saved

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation in a toy spin chain"
# Highlighted text: a line of the abstract, below the highlight tool's colour menu, which
# can cover the title (it did on Windows).
LINE = "We study the late-time dynamics"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1500, 950))


def pdf_path(ui):
    return next((ui.app.root / "papers" / "spin-dynamics").glob("Example2024_Diffusive*.pdf"))


def open_reader(page):
    page.locator("tr.paper a.title", has_text=TITLE).click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_timeout(1200)
    return frame


def press_save(page, frame):
    """Ctrl+S, until the reader says that all is saved. It says so for 2.5 s only, and "Nothing to save" when
    it had just saved by itself; what the PDF holds is for the test to check."""
    page.keyboard.press("Control+s")
    frame.locator("#libraryStatus", has_text=re.compile("^(Saved|Nothing to save)")).wait_for(timeout=10000)


def highlight(page, frame, text):
    """Highlight ``text`` on page 1 with the highlight tool (which must be selected).

    Drags the mouse over the text as a person would.
    """
    editors = frame.locator(".highlightEditor")
    before = editors.count()
    span = frame.locator(".page[data-page-number='1'] .textLayer span", has_text=text).first
    box = span.bounding_box()
    y = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + 2, y)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] - 2, y, steps=15)
    page.mouse.up()
    for _ in range(25):
        page.wait_for_timeout(200)
        if editors.count() > before:
            return
    raise AssertionError("no highlight was made")


def close_reader(page):
    page.locator("#reader >> text=← Library").click()
    page.wait_for_timeout(1200)


def annotations(path):
    return [a.get_object() for a in (PdfReader(io.BytesIO(read_saved(path, binary=True))).pages[0].get("/Annots") or [])]


def test_comment_save_reopen_and_undo(ui):
    page, path = ui.page, pdf_path(ui)
    original = path.read_bytes()
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    assert frame.locator(".highlightEditor").count() >= 1

    button = frame.locator(".editToolbar button.comment, "
                           ".editToolbar button[data-l10n-id*='comment']").first
    assert button.count() == 1, "the highlight has a comment button"
    button.click()
    dialog = frame.locator("#commentManagerDialog")
    dialog.wait_for(state="visible")
    frame.locator("#commentManagerTextInput").fill("Key claim: check against $S(k,\\omega)$.")
    frame.locator("#commentManagerSaveButton").click()
    # unsaved changes enable Save, until the app saves by itself 0.8 s later
    frame.locator("#librarySave:not([disabled])").wait_for(timeout=5000)
    dialog.wait_for(state="hidden")

    press_save(page, frame)
    saved = path.read_bytes()
    assert saved.startswith(original) and len(saved) > len(original), "saved incrementally"
    rec = ui.db()["Example2024"]
    assert rec["files"][0].get("original"), "undo information recorded"
    assert any("Key claim" in str(a.get("/Contents") or "") for a in annotations(path)), \
        "the comment is a standard PDF annotation"

    close_reader(page)
    frame = open_reader(page)
    frame.locator("#editorCommentButton").click()
    page.wait_for_timeout(800)
    assert "Key claim" in frame.locator("#editorCommentsSidebarList").inner_text()
    page.wait_for_timeout(600)
    assert frame.locator("#librarySave").is_disabled(), \
        "opening the comments sidebar is not an unsaved change"
    assert "Unsaved" not in frame.locator("#libraryStatus").inner_text()
    close_reader(page)

    page.locator("tr.paper", has_text=TITLE).click()
    assert page.locator("tr.details .badge", has_text="annotated").count() == 1
    page.locator("tr.details button", has_text="Remove my annotations").click()
    page.wait_for_timeout(1800)
    assert path.read_bytes() == original, "Remove my annotations restores the exact original"
    assert page.locator("tr.details .badge", has_text="annotated").count() == 0
    assert not ui.errors


def autosave_off(page):
    """Settings: switch off automatic saving of highlights, as a person would."""
    page.click("header button:has-text('Settings')")
    page.locator("#mbox label.setting", has_text="Save highlights").locator("input").uncheck()
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)


def test_unsaved_drawing_asks_before_closing(ui):
    """With automatic saving off, leaving with unsaved work asks first."""
    page, path = ui.page, pdf_path(ui)
    autosave_off(page)
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    frame.locator("#editorInkButton").click()
    page.wait_for_timeout(300)
    box = frame.locator(".page[data-page-number='1']").bounding_box()
    page.mouse.move(box["x"] + 200, box["y"] + 600)
    page.mouse.down()
    page.mouse.move(box["x"] + 400, box["y"] + 660, steps=10)
    page.mouse.up()
    page.wait_for_timeout(800)
    assert not frame.locator("#librarySave").is_disabled(), "a drawing in progress is unsaved"

    ui.accept_dialogs = False
    page.locator("#reader >> text=← Library").click()
    page.wait_for_timeout(800)
    assert ui.dialogs and "not saved" in ui.dialogs[0]
    assert page.locator("#reader.on").count() == 1, "staying keeps the reader open"

    press_save(page, frame)
    kinds = [a.get("/Subtype") for a in annotations(path)]
    assert "/Ink" in kinds and "/Highlight" in kinds
    ui.dialogs.clear()
    close_reader(page)
    assert not ui.dialogs and page.locator("#reader.on").count() == 0, \
        "after saving, closing does not ask"
    assert ui.db()["Example2024"]["files"][0].get("original")
    assert not ui.errors


def test_highlight_saved_automatically(ui):
    """Found by the test users: highlights were lost on Back, F5 or closing the tab. Now each
    finished one is written into the PDF a moment later."""
    page, path = ui.page, pdf_path(ui)
    original = path.read_bytes()
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    for _ in range(40):
        page.wait_for_timeout(250)
        if "Saved automatically" in frame.locator("#libraryStatus").inner_text():
            break                       # not just on disk: the page knows it too
    assert "/Highlight" in [a.get("/Subtype") for a in annotations(path)], "saved without Ctrl+S"
    assert path.read_bytes().startswith(original), "saved incrementally (undo still exact)"
    assert "Saved automatically" in frame.locator("#libraryStatus").inner_text()
    page.reload()                       # F5: nothing to lose, no question asked
    page.wait_for_selector("tr.paper")
    assert not ui.dialogs
    assert not ui.errors


def saved_highlight(ui):
    """Highlight a line and wait until it is in the PDF; returns the reader's frame."""
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    for _ in range(40):
        page.wait_for_timeout(250)
        if "Saved automatically" in frame.locator("#libraryStatus").inner_text():
            break
    assert "/Highlight" in [a.get("/Subtype") for a in annotations(path)]
    return frame


def test_comment_added_after_the_highlight_was_saved(ui):
    """Found by a test user: the highlight was saved automatically while they typed, and the
    comment added to it afterwards was never written, though Save looked done."""
    page, path = ui.page, pdf_path(ui)
    frame = saved_highlight(ui)
    frame.locator(".editToolbar button.comment, "
                  ".editToolbar button[data-l10n-id*='comment']").first.click()
    frame.locator("#commentManagerDialog").wait_for(state="visible")
    frame.locator("#commentManagerTextInput").fill("Slide 3 of my talk")
    frame.locator("#commentManagerSaveButton").click()
    for _ in range(40):
        page.wait_for_timeout(250)
        if any("Slide 3" in str(a.get("/Contents") or "") for a in annotations(path)):
            break
    assert any("Slide 3" in str(a.get("/Contents") or "") for a in annotations(path))
    assert not ui.errors


def test_highlight_deleted_after_it_was_saved(ui):
    """A highlight deleted after its automatic save must not come back."""
    page, path = ui.page, pdf_path(ui)
    frame = saved_highlight(ui)
    frame.locator(".editToolbar button.delete, .editToolbar button.deleteButton").first.click()
    for _ in range(40):
        page.wait_for_timeout(250)
        if "/Highlight" not in [a.get("/Subtype") for a in annotations(path)]:
            break
    assert "/Highlight" not in [a.get("/Subtype") for a in annotations(path)]
    assert not ui.errors


def test_drawing_saved_when_the_reader_closes_at_once(ui):
    """Closing straight after drawing (before the automatic save) saves instead of asking."""
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    frame.locator("#editorInkButton").click()
    page.wait_for_timeout(300)
    box = frame.locator(".page[data-page-number='1']").bounding_box()
    page.mouse.move(box["x"] + 200, box["y"] + 600)
    page.mouse.down()
    page.mouse.move(box["x"] + 400, box["y"] + 660, steps=10)
    page.mouse.up()
    page.locator("#reader >> text=← Library").click()
    page.wait_for_timeout(2500)
    assert not ui.dialogs, "nothing to ask: it was saved"
    assert page.locator("#reader.on").count() == 0
    assert "/Ink" in [a.get("/Subtype") for a in annotations(path)]
    assert not ui.errors


def test_failed_save_says_so_and_stays_unsaved(ui):
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    page.route("**/api/save_pdf**", lambda r: r.fulfill(
        status=400, content_type="application/json", body='{"error": "disk full"}'))
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    for _ in range(30):
        page.wait_for_timeout(250)
        if "Not saved" in frame.locator("#libraryStatus").inner_text():
            break
    assert "Not saved: disk full" in frame.locator("#libraryStatus").inner_text()
    assert not frame.locator("#librarySave").is_disabled(), "Save stays active"
    page.unroute("**/api/save_pdf**")
    page.keyboard.press("Control+s")
    for _ in range(20):
        page.wait_for_timeout(250)
        if "Saved" in frame.locator("#libraryStatus").inner_text():
            break
    assert "/Highlight" in [a.get("/Subtype") for a in annotations(path)]
    ui.dialogs.clear()


def test_escape_closes_the_tool_menu_not_the_reader(ui):
    page = ui.page
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(400)
    menu = frame.locator("#editorHighlightParamsToolbar")
    if not menu.is_visible():
        frame.locator("#editorHighlightButton").click()   # some versions open it on a second click
        page.wait_for_timeout(300)
    if menu.is_visible():
        frame.locator("#viewerContainer").focus()
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
        assert not menu.is_visible()
    assert page.locator("#reader.on").count() == 1


def test_a_read_only_pdf_says_why_it_is_not_saved(ui):
    page, path = ui.page, pdf_path(ui)
    original = path.read_bytes()
    path.chmod(0o444)
    try:
        frame = open_reader(page)
        frame.locator("#editorHighlightButton").click()
        highlight(page, frame, LINE)
        frame.locator("#libraryStatus", has_text="is read-only").wait_for(timeout=10000)
        assert path.read_bytes() == original
    finally:
        path.chmod(0o644)
