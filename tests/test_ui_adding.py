"""In the browser: + Add paper and Import list keep what was typed; tasks wait in line."""
import os

import pytest

pytestmark = pytest.mark.browser
LINK = "#mbox input[placeholder^='e.g.']"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def test_import_keeps_the_list_and_tries_again(ui):
    page = ui.page
    pasted = "# Magnets\n2004.09812\n1405.6694"
    page.click("header button:has-text('Import list')")
    page.fill("#mbox textarea", pasted)
    page.click("#mbox button:has-text('Look up')")
    failed = page.locator("#lookupfailed")
    failed.wait_for(timeout=20000)
    assert "2 papers could not be looked up" in failed.inner_text() and "--offline" in failed.inner_text()
    page.locator("#mbox tr:has-text('2004.09812') input[type=checkbox]").uncheck()
    failed.locator("button", has_text="Try again").click()
    failed.wait_for(state="detached")
    failed.wait_for(timeout=20000)
    assert not page.locator("#mbox tr:has-text('2004.09812') input[type=checkbox]").is_checked(), "choices are kept"
    page.click("#mbox button:has-text('Back to the list')")
    assert page.locator("#mbox textarea").input_value() == pasted
    page.keyboard.press("Escape")
    page.click("header button:has-text('Import list')")
    assert page.locator("#mbox textarea").input_value() == pasted
    assert not ui.errors


def test_two_papers_added_one_after_the_other(ui):
    page = ui.page
    for text in ("Jumps in heat", "Heat in ice"):
        page.click("header button:has-text('+ Add paper')")
        page.fill(LINK, text)
        page.click("#mbox button:has-text('Add')")
        page.wait_for_selector(f"#job .jobcard:has-text('{text}')")
        page.wait_for_selector(LINK, timeout=20000)   # offline: the dialog comes back
        assert page.locator(LINK).input_value() == text
        page.keyboard.press("Escape")
    assert page.locator("#job .jobcard:has-text('did not work')").count() == 2
    page.locator("#job .jobcard .close").first.click()
    assert page.locator("#job .jobcard").count() == 1
    # the card never covers an open dialog's buttons
    page.click("header button:has-text('+ Add paper')")
    assert page.evaluate("+getComputedStyle(document.querySelector('#job')).zIndex < "
                         "+getComputedStyle(document.querySelector('#modal')).zIndex")
    assert not ui.errors


def test_a_refused_task_gives_the_text_back(ui):
    page = ui.page
    page.route("**/api/job", lambda r: r.fulfill(status=409, json={"error": "Please wait: busy."}))
    page.evaluate("window.alert = m => { window.said = m; }")
    page.click("header button:has-text('+ Add paper')")
    page.fill(LINK, "2004.09812")
    page.click("#mbox button:has-text('Add')")
    page.wait_for_function("window.said")
    assert page.locator(LINK).input_value() == "2004.09812"


def test_title_alone_asks_first(ui):
    page = ui.page
    sent = []

    def answer(route):
        if route.request.method == "POST":
            sent.append(route.request.post_data_json)
            return route.fulfill(json={"ok": True, "job": "x"})
        found = {"title": "Spin chains", "authors": "Smith", "year": 2020, "venue": "Test 1", "number": "10.1111/a"}
        return route.fulfill(json={"state": "done", "log": [], "error": "", "notice": "",
                                   "result": "Smith2020" if len(sent) > 2 else {"found": {"hits": [found], "missed": []}}})
    page.route("**/api/job**", answer)
    page.route("**/api/job/x", answer)

    def add():
        page.click("#mbox button.primary:has-text('Add')")
        page.wait_for_selector("#mbox:has-text('Which one is it?')")
    page.click("header button:has-text('+ Add paper')")
    page.fill(LINK, "spin chain")
    add()
    assert "Smith · 2020 · Test 1" in page.locator("#mbox").inner_text()
    page.click("#mbox button:has-text('Back')")
    assert page.locator(LINK).input_value() == "spin chain"
    add()
    page.click("#mbox button.pick:has-text('Spin chains')")
    page.wait_for_selector("#job:has-text('done')")
    assert [s["text"] for s in sent] == ["spin chain", "spin chain", "10.1111/a"] and "folderChoice" not in sent[2]
    assert not ui.errors


def test_page_opens_while_the_first_scan_runs(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library, {**os.environ, "LITLIB_START_WAIT": "0"}))
    ui.page.wait_for_selector("tr.paper")
    ui.page.wait_for_function("() => !document.querySelector('#job .spin')", timeout=20000)
    assert ui.app.call("/api/job/current")[1] == {}
    assert not ui.errors
