"""Messages in the page: damaged PDFs, a failed + Add paper, the Removed count, maths offline."""
import re

import pytest

from helpers import blank_pdf

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    whole = blank_pdf(demo_library / "papers" / "whole.pdf")
    (demo_library / "papers" / "Download (3).pdf").write_bytes(whole.read_bytes()[:-60])
    whole.unlink()
    return open_page(start_app(demo_library))


def test_damaged_pdf_badge(ui):
    badge = ui.page.locator("tr.paper .badge:has-text('damaged PDF')")
    assert badge.count() == 1
    assert "incomplete" in badge.get_attribute("title")
    assert ui.page.locator("tr.paper:has-text('damaged PDF') .badge:has-text('unidentified')").count() == 0
    assert not ui.errors


def test_failed_add_reopens_the_dialog_with_what_was_typed(ui):
    page = ui.page
    page.click("header button:has-text('+ Add paper')")
    page.fill("#mbox input[placeholder^='e.g.']", "2004.09812")
    page.click("#mbox button:has-text('Add')")
    page.wait_for_selector("#job:has-text('did not work')", timeout=20000)
    page.wait_for_selector("#mbox input[placeholder^='e.g.']", timeout=10000)
    assert page.locator("#mbox input[placeholder^='e.g.']").input_value() == "2004.09812"
    text = page.locator("#job").inner_text()
    assert "offline" in text and "Errno" not in text
    assert not ui.errors


def test_maths_offline_note(ui):
    note = ui.page.locator("#mjnote")
    note.wait_for(timeout=5000)
    assert "typed LaTeX" in note.inner_text()
    assert not ui.errors


def test_removed_tab_counts_a_trashed_paper_once(ui):
    """Found by a test user: putting a paper's only PDF in the trash counted it twice."""
    page = ui.page
    rec = next(r for r in ui.db().values() if any(f.get("damaged") for f in r["files"]))
    f = rec["files"][0]
    status, _ = ui.app.call("/api/trash", {"id": rec["id"], "sha1": f["sha1"], "folder": f["folder"]})
    assert status == 200
    ui.open()
    tab = page.locator("button:has-text('Removed')").first
    assert re.search(r"(\d+)\s*$", tab.inner_text()).group(1) == "1", tab.inner_text()
    assert not ui.errors
