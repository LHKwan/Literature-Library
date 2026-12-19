"""Browser tests of the PDF reader: highlights, comments, drawings, saving and undo."""
import pytest
from pypdf import PdfReader

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation in a toy spin chain"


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


def highlight(page, frame, text):
    """Highlight ``text`` on page 1 with the highlight tool (which must be selected).

    Drags the mouse over the text as a person would. Where the drag makes no
    highlight (seen on Windows runners), selects the line with a triple click.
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
    for _ in range(15):
        page.wait_for_timeout(200)
        if editors.count() > before:
            return
    span.click(click_count=3)  # select the whole line instead
    for _ in range(15):
        page.wait_for_timeout(200)
        if editors.count() > before:
            return
    raise AssertionError("no highlight was made")


def close_reader(page):
    page.locator("#reader >> text=← Library").click()
    page.wait_for_timeout(1200)


def annotations(path):
    return [a.get_object() for a in (PdfReader(path).pages[0].get("/Annots") or [])]


def test_comment_save_reopen_and_undo(ui):
    page, path = ui.page, pdf_path(ui)
    original = path.read_bytes()
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, TITLE)
    assert frame.locator(".highlightEditor").count() >= 1

    button = frame.locator(".editToolbar button.comment, "
                           ".editToolbar button[data-l10n-id*='comment']").first
    assert button.count() == 1, "the highlight has a comment button"
    button.click()
    dialog = frame.locator("#commentManagerDialog")
    dialog.wait_for(state="visible")
    frame.locator("#commentManagerTextInput").fill("Key claim: check against $S(k,\\omega)$.")
    frame.locator("#commentManagerSaveButton").click()
    page.wait_for_timeout(800)
    assert not dialog.is_visible()
    assert not frame.locator("#librarySave").is_disabled(), "unsaved changes enable Save"

    page.keyboard.press("Control+s")
    page.wait_for_timeout(2500)
    assert "Saved" in frame.locator("#libraryStatus").inner_text()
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


def test_unsaved_drawing_asks_before_closing(ui):
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, TITLE)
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

    page.keyboard.press("Control+s")
    page.wait_for_timeout(2500)
    assert "Saved" in frame.locator("#libraryStatus").inner_text()
    kinds = [a.get("/Subtype") for a in annotations(path)]
    assert "/Ink" in kinds and "/Highlight" in kinds
    ui.dialogs.clear()
    close_reader(page)
    assert not ui.dialogs and page.locator("#reader.on").count() == 0, \
        "after saving, closing does not ask"
    assert ui.db()["Example2024"]["files"][0].get("original")
    assert not ui.errors
