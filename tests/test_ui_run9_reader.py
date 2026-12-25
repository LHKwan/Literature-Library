"""In the browser: the reader, projects and the Ask tab, after the second round of test users of 25 December 2026."""
import io

import pytest

from pypdf import PdfReader
from test_run9_files import encrypted
from test_ui_reader import open_reader, pdf_path, press_save, read_saved, ui  # noqa: F401
from helpers import text_pdf

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation"


def details(page):
    page.locator("tr.paper", has_text=TITLE).first.locator("div.more button", has_text="Details").click()
    return page.locator("tr.details")


def test_a_refused_project_goes_away_and_the_next_is_saved(ui):  # noqa: F811
    field = details(ui.page).locator(".field", has_text="Projects").first
    box = field.locator("input")
    box.fill("bad:name")
    with ui.page.expect_event("dialog") as said:
        box.press("Enter")
    assert "cannot contain" in said.value.message
    field.locator(".chip", has_text="bad:name").wait_for(state="detached")
    box.fill("thesis")
    box.press("Enter")
    ui.page.locator("tr.paper", has_text=TITLE).locator(".chip", has_text="thesis").wait_for()   # shown once saved
    assert ui.db()["Example2024"]["projects"][-1] == "thesis"


@pytest.fixture
def loose(demo_library, start_app, open_page):
    """The demo library with its first paper's PDF in papers/ itself."""
    path = next((demo_library / "papers" / "spin-dynamics").glob("Example2024_Diffusive*.pdf"))
    path.rename(demo_library / "papers" / path.name)
    return open_page(start_app(demo_library), viewport=(1500, 950))


def test_the_offer_to_move_a_pdf_stays(loose):
    page = loose.page
    box = details(page).locator(".field", has_text="Projects").first.locator("input")
    box.fill("thesis")
    box.press("Enter")
    offer = page.locator("tr.details button", has_text="Move it into papers/thesis/")
    offer.wait_for()
    page.reload()
    page.locator("tr.paper").first.wait_for()
    if not page.locator("tr.details").count():
        details(page)
    offer.click()
    page.locator("tr.details code", has_text="papers/thesis/").wait_for()
    assert offer.count() == 0


def drag(page, start, end):
    """Drag from the middle of one line of text to the middle of another."""
    a, b = start.bounding_box(), end.bounding_box()
    page.mouse.move(a["x"] + a["width"] / 3, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2 - 5, steps=12)
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=3)
    page.mouse.up()


@pytest.fixture
def pages(library, start_app, open_page):
    """A library with a paper of two pages full of text, shown so that the page break is in the middle."""
    text_pdf(library / "papers" / "long.pdf", [[f"Page {p} line {n} of the text" for n in range(60)] for p in (1, 2)])
    ui = open_page(start_app(library), viewport=(1500, 950))   # noqa: F811
    ui.page.locator("tr.paper a.title").first.click()
    frame = ui.page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    end = frame.locator(".textLayer span", has_text="Page 1 line 59")
    end.evaluate("e => { const v = document.getElementById('viewerContainer'); v.scrollTop += e.getBoundingClientRect().top - 400; }")
    frame.locator(".textLayer span", has_text="Page 2 line 2 of").wait_for()
    ui.page.wait_for_timeout(800)
    return ui, frame, library / "papers"


@pytest.mark.parametrize("tool_first", [True, False])
def test_highlight_over_a_page_break(pages, tool_first):
    ui, frame, papers = pages   # noqa: F811
    page = ui.page
    if tool_first:
        frame.locator("#editorHighlightButton").click()
    drag(page, frame.locator(".textLayer span", has_text="Page 1 line 58"),
         frame.locator(".textLayer span", has_text="Page 2 line 1 of"))
    if not tool_first:
        frame.locator(".editToolbar button.highlightButton").click()
    frame.locator(".highlightEditor").nth(1).wait_for(timeout=8000)
    press_save(page, frame)
    path = next(papers.glob("*.pdf"))
    reader = PdfReader(io.BytesIO(read_saved(path, binary=True)))
    marks = [[a.get_object() for a in p.get("/Annots") or []] for p in reader.pages]
    assert [len([a for a in m if a["/Subtype"] == "/Highlight"]) for m in marks] == [1, 1]
    # on the first page two lines at its end, on the second two at its start: no whole page
    assert all(len(m[0]["/QuadPoints"]) <= 8 * 4 for m in marks if m)


def test_a_pdf_with_a_password_can_be_highlighted(library, start_app, open_page):
    path = encrypted(text_pdf(library / "papers" / "lecture.pdf", [[""] * 25 + ["Lectures on spin chains and their dynamics"]] * 2), "secret")
    ui = open_page(start_app(library), viewport=(1500, 950))   # noqa: F811
    page = ui.page
    row = page.locator("tr.paper").first
    assert row.locator(".badge", has_text="password").count() == 1 and row.locator(".badge", has_text="damaged").count() == 0
    row.locator("a.title").click()
    frame = page.frame_locator("#reader iframe")
    frame.locator("#passwordCancel").click()
    frame.locator("#libraryBroken", has_text="needs its password").wait_for()
    page.locator("#reader >> text=← Library").click()
    page.locator("tr.paper a.title").first.click()
    frame.locator("#password").fill("secret")
    frame.locator("#passwordSubmit").click()
    line = frame.locator(".page[data-page-number='1'] .textLayer span").first
    line.wait_for(timeout=30000)
    page.wait_for_timeout(1000)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    box = line.bounding_box()
    page.mouse.move(box["x"] + 2, box["y"] + box["height"] / 2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] - 2, box["y"] + box["height"] / 2, steps=12)
    page.mouse.up()
    frame.locator(".highlightEditor").first.wait_for()
    press_save(page, frame)
    path = next((library / "papers").glob("*.pdf"))
    reader = PdfReader(io.BytesIO(read_saved(path, binary=True)))
    assert reader.is_encrypted and reader.decrypt("secret")
    assert [a.get_object()["/Subtype"] for a in reader.pages[0]["/Annots"]].count("/Highlight") == 1
    assert [e for e in ui.errors if "PasswordException" not in e] == []   # pdf.js's own word for Cancel


def test_ask_tab_with_claude_ai_by_copy_and_paste(ui):  # noqa: F811
    page = ui.page
    page.click("header button:has-text('Settings')")
    page.locator("#mbox label.setting", has_text="claude.ai, by copy and paste").locator("input").check()
    page.keyboard.press("Escape")
    open_reader(page)
    page.locator("#reader button", has_text="Ask").first.click()
    page.locator(".asksetup", has_text="Answers come from claude.ai").wait_for()
    assert "AI answers are off" not in page.locator(".asksetup").inner_text()
