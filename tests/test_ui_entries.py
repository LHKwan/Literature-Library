"""In the browser: entries typed by hand, their form by kind, and choosing among what was found."""
import json

import pytest

from helpers import blank_pdf

pytestmark = pytest.mark.browser
TEXT = "#mbox input[placeholder*='or a title and author']"


def box(page, label):
    return page.locator(f"#mbox .form-grid label:text-is('{label}') + *")


def answer_find(page, hits, missed=()):
    """Let the page's search be answered without a network; everything else goes through."""
    def job(route):
        data = route.request.post_data_json
        if data["type"] in ("add", "find") and not data["text"].startswith("10."):
            hits_and_missed = {"hits": hits, "missed": list(missed)}
            result = {"found": hits_and_missed} if data["type"] == "add" else hits_and_missed
            page.unroute("**/api/job/found")
            page.route("**/api/job/found", lambda r: r.fulfill(json={"state": "done", "log": [], "error": "", "notice": "", "result": result}))
            return route.fulfill(json={"ok": True, "job": "found"})
        return route.continue_()
    page.route("**/api/job", job)


BOOK = {"title": "Quantum Computation", "authors": "Nielsen, Chuang", "year": 2000, "venue": "CUP (book)", "number": "", "doi": "", "arxiv": "", "key": "",
        "fields": {"title": "Quantum Computation", "kind": "book", "year": 2000, "publisher": "CUP", "isbn": "9780521635035",
                   "authors": [{"given": "Michael A.", "family": "Nielsen"}, {"given": "Isaac L.", "family": "Chuang"}]}}


def test_a_thesis_typed_by_hand(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.click("header button:has-text('+ Add paper')")
    page.fill(TEXT, "Spin liquids on a lattice")
    page.click("#mbox button:has-text('Enter it by hand')")
    assert box(page, "Title").input_value() == "Spin liquids on a lattice"
    assert page.locator("#mbox label:text-is('Journal')").count() == 0, "no fields before the kind is chosen"
    box(page, "Kind").select_option("article")
    assert box(page, "Journal").count() == 1
    box(page, "Authors").fill("Jane Doe")
    box(page, "Kind").select_option("thesis")
    assert box(page, "Journal").count() == 0 and box(page, "Authors").input_value() == "Jane Doe", "what was typed stays"
    box(page, "Year").fill("20x9")
    box(page, "University").fill("ETH Zurich")
    page.evaluate("window.alert = m => { window.said = m; }")
    page.click("#mbox button.primary")
    page.wait_for_function("window.said")
    assert box(page, "University").input_value() == "ETH Zurich", "a refusal keeps the form"
    box(page, "Year").fill("2019")
    page.click("#mbox button.primary")
    page.wait_for_selector("tr.paper:has-text('Spin liquids on a lattice')")
    rec = ui.db()["Doe2019"]
    assert (rec["type"], rec["degree"], rec["institution"]) == ("dissertation", "phd", "ETH Zurich")
    row = page.locator("tr.paper", has_text="Spin liquids on a lattice")
    assert "PhD thesis, ETH Zurich" in row.inner_text() and row.locator(".badge", has_text="preprint").count() == 0
    # and corrected later, with the same form
    row.locator("text=Details").first.click()
    page.click("tr.details button:has-text('Correct details')")
    assert box(page, "Kind").input_value() == "thesis" and box(page, "Degree").input_value() == "phd"
    box(page, "Degree").select_option("master")
    page.click("#mbox button.primary")
    page.wait_for_selector("tr.paper:has-text(\"Master's thesis, ETH Zurich\")")
    assert ui.db()["Doe2019"]["authors"] == [{"given": "Jane", "family": "Doe"}]
    assert not [e for e in ui.errors if "400" not in e]


def test_a_book_found_without_a_number_fills_the_form(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    answer_find(page, [BOOK])
    page.click("header button:has-text('+ Add paper')")
    page.fill(TEXT, "0-521-63503-9")
    page.click("#mbox button.primary")
    page.click("#mbox button.pick:has-text('Nielsen, Chuang · 2000')")
    assert box(page, "Kind").input_value() == "book" and box(page, "ISBN").input_value() == "9780521635035"
    page.click("#mbox button:has-text('Back')")
    assert page.locator(TEXT).input_value() == "0-521-63503-9"
    page.click("#mbox button.primary")
    page.click("#mbox button.pick")
    page.click("#mbox button.primary")
    page.wait_for_selector("tr.paper:has-text('Quantum Computation')")
    rec = ui.db()["Nielsen2000"]
    assert rec["publisher"] == "CUP" and [a["family"] for a in rec["authors"]] == ["Nielsen", "Chuang"]
    assert not ui.errors


def test_nothing_found(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    answer_find(page, [])
    page.click("header button:has-text('+ Add paper')")
    page.fill(TEXT, "Something nobody knows")
    page.click("#mbox button.primary")
    page.wait_for_selector("#mbox:has-text('Nothing found')")
    page.click("#mbox button:has-text('Enter it by hand')")
    assert box(page, "Title").input_value() == "Something nobody knows"
    assert not ui.errors


def test_nothing_found_because_a_service_is_busy(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    answer_find(page, [], ["Crossref is busy"])
    page.click("header button:has-text('+ Add paper')")
    page.fill(TEXT, "Bose-Einstein condensation Pethick")
    page.click("#mbox button.primary")
    page.wait_for_selector("#mbox:has-text('Crossref is busy, so this says little. Try again in a minute.')")
    assert page.locator("#mbox .mhead").inner_text().startswith("Nothing found yet")


def test_an_unidentified_pdf(demo_library, start_app, open_page):
    blank_pdf(demo_library / "papers" / "scan 12.pdf", "")
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.click("header button:has-text('Rescan folder')")
    page.wait_for_selector("tr.paper:has-text('scan 12')")
    answer_find(page, [BOOK])
    page.locator("tr.paper", has_text="scan 12").locator("text=Details").first.click()
    find = page.locator("tr.details input.find")
    assert find.input_value() == "scan 12"
    find.fill("Nielsen quantum computation")
    find.press("Enter")
    page.click("#mbox button.pick")
    assert page.locator("#mbox .mhead").inner_text().startswith("Describe this PDF")
    page.click("#mbox button.primary")
    page.wait_for_selector("tr.paper:has-text('Quantum Computation')")
    rec = ui.db()["Nielsen2000"]
    assert rec["type"] == "book" and len(rec["files"]) == 1
    assert json.dumps(rec).count("scan 12") >= 1
    assert not ui.errors
