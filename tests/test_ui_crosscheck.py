"""Browser tests of papers whose sources disagree."""
import json

import pytest

pytestmark = pytest.mark.browser
SAID = "year 2024 (INSPIRE: 2023)"


def test_a_flagged_paper(demo_library, start_app, open_page):
    db = demo_library / "library_tools" / "library.json"
    data = json.loads(db.read_text(encoding="utf-8"))
    rec = next(p for p in data["papers"] if p["key"] == "Example2024b")
    rec.update(doubts=[SAID], locked=False)
    db.write_text(json.dumps(data), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.fill("#q", "check details")
    page.wait_for_timeout(500)
    row = page.locator("tr.paper")
    assert row.count() == 1 and SAID in row.locator(".badge", has_text="check details").get_attribute("title")
    row.locator("button", has_text="BibTeX").click()
    page.get_by_text("sources disagree: " + SAID).first.wait_for()
    page.keyboard.press("Escape")
    row.click()
    line = page.locator("tr.details .doubts")
    assert SAID in line.inner_text()
    line.locator("button", has_text="It is right").click()
    page.get_by_text("Taken as right").wait_for()
    page.fill("#q", "")
    page.wait_for_timeout(500)
    assert page.locator(".badge", has_text="check details").count() == 0 and page.locator(".doubts").count() == 0
    assert ui.db()["Example2024b"]["agreed"] == [SAID] and not ui.errors
