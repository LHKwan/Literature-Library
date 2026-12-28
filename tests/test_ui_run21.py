"""What round 12 found, in the browser: a look-up of an entry corrected by hand, a preprint typed with its number, the
panel beside the PDF in a narrow window, and quotes without page numbers."""
import pytest

from helpers import text_pdf
from test_ui_entries import TEXT, box
from test_ui_marks import annotate, highlighted, notes_text

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def test_a_look_up_asks_before_it_replaces_a_correction(ui):
    page, paper = ui.page, next(p for p in ui.app.call("/api/library")[1]["papers"] if p["doi"])
    ui.app.call("/api/edit_meta", {"id": paper["id"], "fields": {"title": "Corrected by me"}})
    page.reload()
    page.locator("tr", has_text="Corrected by me").get_by_text("Details, notes & tags").click()
    page.locator("summary", has_text="Wrong paper?").click()
    page.route("**/api/job/*", lambda r: r.fulfill(json={"state": "done", "log": [], "notice": "", "error": "", "result": {
        "corrected": [{"field": "Title", "mine": "Corrected by me", "found": "As registered"}]}}))
    page.locator("button", has_text="Look it up").click()
    page.locator("#mbox", has_text="You corrected this entry by hand").wait_for()
    assert "As registered" in page.locator("#mbox table").inner_text()
    sent = []
    page.route("**/api/update", lambda r: (sent.append(r.request.post_data_json), r.fulfill(json={"ok": True, "job": "x"})))
    page.locator("#mbox button", has_text="Keep mine").click()
    page.wait_for_timeout(300)
    assert sent[0]["corrected"] == "keep" and not ui.errors


def test_a_preprint_by_hand_with_its_number(ui):
    page = ui.page
    page.locator("header button", has_text="Add paper").click()
    page.fill(TEXT, "A method typed by hand")
    page.click("#mbox button:has-text('Enter it by hand')")
    box(page, "Kind").select_option("preprint")
    box(page, "arXiv number").fill("arXiv:1511.01451")
    page.click("#mbox button.primary")
    page.locator("tr", has_text="A method typed by hand").first.wait_for()
    assert next(p for p in ui.app.call("/api/library")[1]["papers"] if p["title"] == "A method typed by hand")["arxiv"] == "1511.01451"


def test_the_panel_stays_whole_in_a_narrow_window(ui):
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    bar = page.locator(".rdiv")
    bar.wait_for()
    at = bar.bounding_box()
    page.mouse.move(at["x"] + 3, 400)
    page.mouse.down()
    page.mouse.move(1380, 400, steps=5)
    page.mouse.up()
    page.set_viewport_size({"width": 700, "height": 900})
    side = page.locator(".rside").bounding_box()
    assert side["x"] + side["width"] <= 701 and side["width"] >= 255


def test_a_quote_without_the_page_number(library, start_app, open_page):
    path = library / "papers" / "quoted.pdf"
    text_pdf(path, [["The dynamics must be such that", "it holds for a chain of", "3"], ["a second page", "4"]])
    annotate(path, [(0, highlighted([0, 1, 2]))])
    ui = open_page(start_app(library), viewport=(1500, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator("text=Add 1 new to notes").click(timeout=30000)
    ui.page.wait_for_timeout(1000)
    text = " ".join(notes_text(ui).split())
    assert "it holds for a chain of" in text and "chain of 3" not in text, text
