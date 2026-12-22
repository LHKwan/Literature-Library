"""First-start help in the page: PDFs outside papers/, the file-name setting, progress."""
import json

import pytest

from helpers import blank_pdf

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    blank_pdf(demo_library / "old stuff" / "a.pdf")
    return open_page(start_app(demo_library))


def test_outside_pdfs_banner_and_file_names_setting(ui):
    page = ui.page
    banner = page.locator("#banner")
    assert banner.is_visible() and "1 PDF in old stuff/ is outside the papers folder" in banner.inner_text()
    page.click("header button:has-text('Settings')")
    page.locator("#mbox select").nth(1).select_option("off")
    page.wait_for_timeout(500)
    db = json.loads((ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))
    assert db["renaming"] == "off"
    assert not ui.errors


def test_rescan_shows_progress(ui):
    page = ui.page
    for i in range(3):
        blank_pdf(ui.app.root / "papers" / f"new{i}.pdf", keywords=str(i))
    seen = []
    page.on("response", lambda r: "/api/job/" in r.url and seen.append(r.json()))
    page.click("header button:has-text('Rescan folder')")
    page.wait_for_timeout(3000)
    assert any((j.get("progress") or {}).get("total", 0) >= 3 for j in seen)
    assert not ui.errors
