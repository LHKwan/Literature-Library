"""In the browser: what the simulated users found after the code was streamlined."""
import pytest

from test_ui_reader import TITLE, open_reader
from test_ui_summaries import chat_app, row

pytestmark = pytest.mark.browser


def test_back_after_the_key_was_changed_leads_to_the_list(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    open_reader(page)
    pid = next(r["id"] for r in ui.db().values() if r["title"].startswith(TITLE))
    ui.app.call("/api/edit_meta", {"id": pid, "fields": {"key": "Renamed2024"}})   # renames the PDF too
    page.wait_for_function("document.querySelector('#reader iframe').contentWindow.location.href.includes('name=Renamed2024')",
                           timeout=15000)
    page.wait_for_timeout(1000)
    page.go_back()
    page.wait_for_function("!document.getElementById('reader').classList.contains('on')", timeout=5000)
    assert page.locator("tr.paper", has_text=TITLE).is_visible()
    assert not ui.errors


def test_back_just_after_turning_a_page_closes_the_reader(demo_library, start_app, open_page):
    """The page turned to is written into the address a moment later: not into the list's, which would
    open the reader again (seen on a slow computer)."""
    ui = open_page(start_app(demo_library))
    page = ui.page
    open_reader(page)
    page.evaluate("""() => {
        const frame = document.querySelector('#reader iframe').contentWindow, save = frame.readerLeaving;
        frame.readerLeaving = () => new Promise(done => setTimeout(done, 1000)).then(save);   // a slow computer
        window.libraryReaderPage(frame, 2); history.back(); }""")
    page.wait_for_timeout(2500)
    assert "#read" not in page.url and page.locator("#reader.on").count() == 0
    assert not ui.errors


def test_esc_shows_the_saved_summary_again(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator("tr.paper", has_text=TITLE).first.click()
    page.locator("tr.details button", has_text="summary").first.click()
    box = page.locator("tr.details textarea[data-keep^='summary:']")
    for wait in (0, 500):   # at once, and after the preview was drawn
        box.fill("a draft that is not saved")
        page.wait_for_timeout(wait)
        box.press("Escape")
        page.wait_for_timeout(500)
        assert "a draft that is not saved" not in page.locator("tr.details").inner_text()
        page.locator("tr.details button", has_text="summary").first.click()
        assert box.input_value() == "a draft that is not saved"
    assert not ui.errors


def test_the_prompt_pasted_back_is_no_summary(demo_library, start_app, open_page):
    ui = open_page(chat_app(start_app, demo_library))
    page = ui.page
    row(page, "Notes on discrete phase spaces").click()
    page.locator("tr.details button", has_text="Summarize with claude.ai").click()
    page.wait_for_timeout(600)
    save = page.locator("#mbox button.primary")
    page.locator("#mbox textarea").fill(ui.clipboard())
    page.wait_for_timeout(400)
    assert save.is_disabled() and "This is the prompt" in page.locator("#mbox").inner_text()
    page.locator("#mbox textarea").fill("=== Mock2022\nWigner functions on grids.")
    page.wait_for_timeout(400)
    save.click()
    page.wait_for_timeout(1000)
    assert ui.db()["Mock2022"]["summary"] == "Wigner functions on grids."
    assert not ui.errors


def test_import_a_choice_for_one_paper_keeps_the_heading(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    doi = next(p for p in ui.app.call("/api/library")[1]["papers"] if p["doi"])["doi"]
    page.click("text=Import list")
    page.fill("#mbox textarea", f"# Old ones\n{doi}")
    page.click("#mbox button.primary")
    page.wait_for_selector("text=Import preview")
    papers = page.locator("#mbox table").last
    papers.locator("select").select_option(index=1)       # a status for this paper
    chosen = papers.locator("select").input_value()
    heading = page.locator("#mbox tr", has=page.locator("td", has_text="Old ones")).first
    heading.locator("select").select_option("none")        # and then no topic from the heading
    papers = page.locator("#mbox table").last
    assert "old-ones" not in papers.inner_text() and papers.locator("select").input_value() == chosen
    assert not ui.errors
