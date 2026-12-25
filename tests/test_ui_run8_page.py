"""In the browser: what the test users of 25 December found on the page."""
import pytest

from test_ui_citations import IDS, cited, open_map, ui  # noqa: F401

pytestmark = pytest.mark.browser


def test_the_map_draws_what_you_chose(ui):  # noqa: F811
    page = open_map(ui)
    page.fill("#q", "Placeholder")
    page.wait_for_function("() => document.querySelectorAll('.map circle').length === 1")
    page.locator(".map circle").click()
    assert "not fetched yet" in page.locator(".mapside").inner_text()
    page.fill("#q", "zzzz")
    page.locator(".mapview", has_text="No paper matches").wait_for()
    assert ui.errors == []


def test_details_say_that_a_list_may_lack_papers(cited, start_app, open_page):  # noqa: F811
    import json
    path = cited / "library_tools" / "cache" / "references" / f"{IDS['Example2024']}.json"
    path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "sure": False}), encoding="utf-8")
    ui = open_page(start_app(cited))  # noqa: F811
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive relaxation").locator("div.more button", has_text="Details").click()
    fields = page.locator("tr.details .field", has=page.locator(".lbl", has_text="Cite"))
    assert "May be incomplete" in fields.nth(0).inner_text() and "1 reference list not fetched yet" in fields.nth(1).inner_text()
    open_map(ui)
    assert "1 reference list may be incomplete" in page.locator(".mapside").inner_text()
    assert ui.errors == []


def test_the_first_pdf_is_the_paper(ui):  # noqa: F811
    page = ui.page
    for key, kind in (("Placeholder2023", None), ("Example2024", "si")):
        paper = page.evaluate("id => fetch('/api/library', {headers: {'X-Token': JSON.parse(document.documentElement.innerHTML.match(/\"token\": ?(\"[^\"]*\")/)[1])}})"
                              ".then(r => r.json()).then(d => d.papers.find(p => p.id === id))", IDS[key])
        kind = kind or ("si" if any(f["role"] in ("", "main") for f in paper["files"]) else "main")
        page.fill("#q", paper["title"][:30])
        page.locator("tr.paper").first.locator("div.more button", has_text="Details").click()
        page.locator("tr.details button", has_text="Attach a PDF").click()
        assert page.locator("#mbox select").input_value() == kind
        page.keyboard.press("Escape")
        page.locator("tr.paper").first.locator("div.more button", has_text="Details").click()
    assert ui.errors == []


def test_boxes_fold_and_say_things_once(ui):  # noqa: F811
    page, job = ui.page, {"state": "running", "log": ["a line"] * 9, "notice": "", "error": ""}
    page.route("**/api/job", lambda r: r.fulfill(json={"job": "x"}))
    page.route("**/api/job/x", lambda r: r.fulfill(json=job))
    page.click("header button:has-text('Rescan')")
    log = page.locator("#job pre").first
    log.wait_for()
    page.click("#job button:has-text('Hide steps')")
    assert not log.is_visible()
    page.click("#job button:has-text('Show steps')")
    assert log.is_visible()
    job.update(state="done", notice="Crossref did not answer.")
    page.locator("#job .jnotice").wait_for()
    assert not log.is_visible()
    page.evaluate("document.querySelector('#job .jobcard').id = 'first'")
    page.click("header button:has-text('Rescan')")
    page.locator("#job .jobcard:not(#first) .jnotice").wait_for()
    assert page.locator("#job .jobcard").count() == 1, "the same notice is not shown twice"


def test_a_locked_copy_is_told(ui):  # noqa: F811
    page = ui.page

    def with_lock(route):
        data = route.fetch().json()
        route.fulfill(json={**data, "unwritten": ["library.html"]})
    page.route("**/api/library", with_lock)
    page.click("header button:has-text('Rescan')")
    page.locator("#banner", has_text="library.html could not be written").wait_for()
    assert "saved in the app" in page.locator("#banner").inner_text()


def test_a_labelled_formula_is_numbered(ui):  # noqa: F811
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive relaxation").locator("div.more button", has_text="Details").click()
    page.locator("tr.details button", has_text="Write notes").or_(page.locator("tr.details button", has_text="Edit notes")).first.click()
    page.locator("tr.details textarea").last.fill(r"$$a=b \label{dft}$$ so \eqref{dft}")
    ui.settle()
    shown = page.locator("mjx-container[display='true'] mjx-mlabeledtr, mjx-container mjx-mtable")
    shown.first.wait_for()
    assert "???" not in page.locator("#main").inner_text()
