"""What the second full round after the jumps between quotes and highlights found, on the page."""
import json

import pytest

from helpers import add_comments, text_pdf
from test_outside import comments
from test_ui_citations import cited, dot, open_map  # noqa: F401
from test_ui_files import SI_LINES, row
from test_ui_jumps import highlighted
from test_ui_marks import annotate
from test_ui_outside import details
from test_ui_reader import LINE, highlight, open_reader, pdf_path

pytestmark = pytest.mark.browser


def test_highlights_not_saved_and_a_change_by_another_program(demo_library, start_app, open_page):
    """With automatic saving off, the reader says at once that the file was changed; saving keeps both."""
    ui = open_page(start_app(demo_library), viewport=(1500, 950))
    page, path = ui.page, pdf_path(ui)
    page.evaluate("localStorage.setItem('library:autoSave', '0')")
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    highlight(page, frame, LINE)
    page.wait_for_function("() => document.querySelector('#reader iframe').contentWindow.readerFile().dirty")
    add_comments(path, {1: "from the laptop"})
    page.locator("#toast", has_text="not saved yet").wait_for(timeout=15000)
    frame.locator("#librarySave:not([disabled])").click()
    page.wait_for_function("() => !document.querySelector('#reader iframe').contentWindow.readerFile().dirty")
    assert comments(path) == ["from the laptop"] and len(list(path.parent.glob("*your highlights*"))) == 1
    assert not [e for e in ui.errors if "409" not in e]


@pytest.mark.parametrize("quoted", [True, False])
def test_the_question_before_a_highlighted_pdf_is_separated(demo_library, start_app, open_page, quoted):
    path = text_pdf(demo_library / "papers" / "spin-dynamics" / "supp.pdf", [SI_LINES])
    if quoted:
        annotate(path, [(0, highlighted([4]))])
    ui = open_page(start_app(demo_library))
    page = ui.page
    details(ui, "> \u201cwords\u201d ([p. 1](#page=1&file=supp.pdf))")
    page.evaluate("() => { window.asked = []; window.confirm = t => { window.asked.push(t); return false; }; }")
    page.locator("tr.details .file", has_text="_SI.pdf").locator("button", has_text="Separate").click()
    asked = page.evaluate("() => window.asked")
    assert len(asked) == 1 and ("no longer lead to their highlights" in asked[0]) is quoted
    assert row(page).locator(".badge", has_text="+ SI").count() == 1 and not ui.errors


def test_a_name_on_the_map_and_maths_where_a_paper_is_mentioned(cited, start_app, open_page):  # noqa: F811
    ui = open_page(start_app(cited))
    page = open_map(ui)
    page.locator(".map text", has_text="Mock").first.click()
    assert "on" in dot(ui, "Mock2022").get_attribute("class")
    ids = {r["key"]: r["id"] for r in ui.db().values()}
    ui.app.call("/api/update", {"id": ids["Dummy2025"], "fields": {"notes": "The gap $\\Delta$ of [[Mock2022]]"}})
    ui.open()
    page.locator("tr.paper", has_text="Mock").first.click()
    page.locator("tr.details .mention mjx-container").first.wait_for(timeout=15000)
    assert not ui.errors


def test_a_number_looked_up_ends_with_a_word(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1400, 900))
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive").first.click()
    page.locator("tr.details summary", has_text="Wrong paper?").click()
    page.locator("tr.details input[placeholder^='DOI']").fill("10.1038/nature14156")
    page.route("**/api/update", lambda r: r.fulfill(json={"ok": True, "job": "x"}))
    page.route("**/api/job/*", lambda r: r.fulfill(body=json.dumps({"id": "x", "state": "done", "log": [], "error": "", "notice": "", "progress": None, "result": {}}), content_type="application/json"))
    page.locator("tr.details button", has_text="Look it up").click()
    page.locator("#toast", has_text="Found: ").wait_for()
    assert not ui.errors
