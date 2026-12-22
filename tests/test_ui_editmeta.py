"""Correcting details by hand in the page, and the journal-name setting."""
import json

import pytest

from helpers import blank_pdf

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    blank_pdf(demo_library / "papers" / "my notes.pdf")  # stays unidentified (the app runs offline)
    return open_page(start_app(demo_library))


def row(page, text):
    return page.locator("tr.paper", has_text=text).first


def saved(ui):
    return json.loads((ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))["papers"]


def test_correct_details_and_key(ui):
    page = ui.page
    row(page, "Diffusive relaxation").click()
    page.locator("tr.details button", has_text="Correct details").click()
    form = page.locator("#mbox")
    form.locator("textarea").fill("Ada Example\nDaley, A. J.")
    form.locator("input[placeholder='e.g. Physical Review B']").fill("Advances in Physics")
    form.locator("input[placeholder='e.g. Phys. Rev. B']").fill("")
    form.locator(".form-grid input").last.fill("Example2024relax")
    form.locator("button", has_text="Save").click()
    page.wait_for_timeout(800)
    rec = next(r for r in saved(ui) if r["key"] == "Example2024relax")
    assert rec["locked"] and rec["authors"][1] == {"given": "A. J.", "family": "Daley"}
    assert rec["journal"] == "Advances in Physics" and rec["journal_abbr"] == ""
    assert "Locked: rescans leave" in page.locator("tr.details").inner_text()
    page.locator("tr.details button", has_text="Unlock").click()
    page.wait_for_timeout(500)
    assert not next(r for r in saved(ui) if r["key"] == "Example2024relax")["locked"]
    assert not ui.errors


def test_wrong_key_says_why(ui):
    page = ui.page
    row(page, "Diffusive relaxation").click()
    page.locator("tr.details button", has_text="Correct details").click()
    messages = []
    page.on("dialog", lambda d: (messages.append(d.message), d.accept()))
    page.locator("#mbox .form-grid input").last.fill("Mock2022")
    page.locator("#mbox button", has_text="Save").click()
    page.wait_for_timeout(500)
    assert messages and "already the key of another paper" in messages[0]
    assert page.locator("#mbox .form-grid").is_visible(), "the form stays open with what was typed"


def test_notes_pdf_title_and_not_a_paper(ui):
    page = ui.page
    badge = page.locator("tr.paper .badge", has_text="unidentified")
    assert badge.count() == 1
    badge.click()
    page.locator("tr.details button", has_text="mark it as not a paper").click()
    page.wait_for_timeout(600)
    assert badge.count() == 0
    assert "Marked as not a paper" in page.locator("tr.details").inner_text()
    page.locator("tr.details button", has_text="Undo").click()
    page.wait_for_timeout(600)
    assert badge.count() == 1
    page.locator("tr.details button", has_text="Give it a title").click()
    page.locator("#mbox input").first.fill("Notes on matrix product states")
    page.locator("#mbox textarea").fill("Me Myself")
    page.locator("#mbox input[placeholder='e.g. 2009']").fill("2026")
    page.locator("#mbox button", has_text="Save").click()
    page.wait_for_timeout(800)
    assert row(page, "Notes on matrix product states").count() == 1 and badge.count() == 0
    assert any(r.get("key") == "Myself2026" for r in saved(ui))
    assert not ui.errors


def test_full_journal_names(ui):
    page = ui.page
    full = next(r["journal"] for r in saved(ui) if r["key"] == "Mock2022")
    page.click("header button:has-text('Settings')")
    page.locator("#mbox select").first.select_option("full")
    page.wait_for_timeout(800)
    assert full in row(page, "discrete phase spaces").inner_text()
    assert "{" + full + "}" in (ui.app.root / "library.bib").read_text(encoding="utf-8")
    assert not ui.errors


def test_doi_field_and_the_papers_name(ui):
    page = ui.page
    row(page, "Diffusive relaxation").click()
    page.locator("tr.details button", has_text="Correct details").click()
    form = page.locator("#mbox")
    assert "Correct the details of Example20" in form.locator(".mhead").inner_text()
    before = next(r["authors"] for r in saved(ui) if r["title"].startswith("Diffusive relaxation"))
    form.locator("input[placeholder^='e.g. 10.1103']").fill("doi:10.1103/PhysRevB.1.2")
    form.locator("button", has_text="Save").click()
    page.wait_for_timeout(800)
    rec = next(r for r in saved(ui) if r.get("doi") == "10.1103/PhysRevB.1.2")
    assert rec["authors"] == before
    assert not ui.errors


def test_surname_of_two_words_survives(ui):
    page = ui.page
    rid = next(p["id"] for p in ui.app.call("/api/library")[1]["papers"] if p["title"].startswith("Diffusive relaxation"))
    names = [{"given": "Juan José", "family": "García Ripoll"}, {"given": "", "family": "CMS Collaboration"}]
    ui.app.call("/api/edit_meta", {"id": rid, "fields": {"authors": names}})
    ui.open()
    row(page, "Diffusive relaxation").click()
    for change in ("volume", "authors"):
        page.locator("tr.details button", has_text="Correct details").click()
        form = page.locator("#mbox")
        assert form.locator("textarea").input_value().startswith("García Ripoll, Juan José")
        if change == "volume":
            form.locator(".form-grid input").nth(4).fill("77")
        else:
            form.locator("textarea").fill("García Ripoll, Juan José\nAda Example")
        form.locator("button", has_text="Save").click()
        page.wait_for_timeout(800)
        rec = next(r for r in saved(ui) if r["id"] == rid)
        assert rec["authors"][0] == names[0]
        assert rec["authors"][1] == (names[1] if change == "volume" else {"given": "Ada", "family": "Example"})
    assert rec["volume"] == "77"


def test_bibtex_switches(ui):
    page = ui.page
    page.click("header button:has-text('Settings')")
    for label, key, value in (("add the arXiv number", "eprint", False), ("write accents as LaTeX", "latex", True)):
        page.locator("#mbox label.setting", has_text=label).locator("input").click()
        page.wait_for_timeout(500)
        db = json.loads((ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))
        assert db["bibtex"][key] is value
    page.reload()
    page.click("header button:has-text('Settings')")
    assert page.locator("#mbox label.setting", has_text="write accents").locator("input").is_checked()
    assert not ui.errors
