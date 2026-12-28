"""What the sixth round of test users found, in the browser: entries that are not complete, tasks that did not work."""
import json

import pytest

pytestmark = pytest.mark.browser


def test_an_entry_that_waits_for_a_service(demo_library, start_app, open_page):
    db = demo_library / "library_tools" / "library.json"
    data = json.loads(db.read_text(encoding="utf-8"))
    next(p for p in data["papers"] if p["key"] == "Example2024b").update(partial=True, locked=False)
    db.write_text(json.dumps(data), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    ui.page.locator(".badge", has_text="not complete").first.wait_for()
    ui.page.fill("#q", "not complete")
    ui.page.wait_for_timeout(500)
    assert ui.page.locator("tr.paper").count() == 1


def test_try_again(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator("button", has_text="Add paper").first.click()
    page.locator("#modal input[type=text]").first.fill("Heat in nothing")
    page.locator("#modal button.primary").click()
    card = page.locator(".jobcard.done", has_text="did not work")
    card.wait_for()
    page.keyboard.press("Escape")
    card.locator("button", has_text="Try again").click()
    page.locator(".jobcard.done", has_text="did not work").wait_for()
    assert page.locator(".jobcard").count() == 1
