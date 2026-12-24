"""In the browser: Recently read, in the menu of reading statuses."""
import json
import time

import pytest
from helpers import read_saved

pytestmark = pytest.mark.browser


def titles(page):
    return page.locator("tr.paper a.title").all_inner_texts()


def test_recently_read(demo_library, start_app, open_page):
    ids = [r["id"] for r in json.loads((demo_library / "library_tools" / "library.json").read_text(encoding="utf-8"))["papers"]]
    day = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400))  # noqa: E731
    places = demo_library / "library_tools" / "places.json"
    places.write_text(json.dumps({
        ids[0]: {"x": {"page": 2, "pages": 9, "at": day(1) + " 09:30"}}, ids[1]: {"x": {"page": 4, "at": day(3)}},
        ids[2]: {"x": {"page": 1, "at": day(60)}}}), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page
    before, menu = titles(page), page.locator("#f-status")
    assert "Recently read (2)" in menu.inner_text() and "opened" not in page.inner_text("table.lib")
    menu.select_option("recent")
    assert len(titles(page)) == 2
    rows = page.locator("tr.paper").all_inner_texts()
    assert "opened yesterday at 09:30, page 2 of 9" in rows[0] and f"opened {day(3)}, page 4" in rows[1]
    page.locator("#clear").click()
    assert titles(page) == before, "the usual order again"
    # a paper just read comes first
    page.locator("tr.paper a.title").last.click()
    page.frame_locator("#reader iframe").locator(".page canvas").first.wait_for()
    # the reader keeps a place once the PDF has been open for a moment: wait for that, not a fixed time
    deadline = time.monotonic() + 20
    while f'"at": "{day(0)}' not in read_saved(places) and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    page.locator("#reader button", has_text="Library").first.click()
    page.locator("#reader.on").wait_for(state="detached")
    menu.select_option("recent")
    page.locator("tr.paper").first.filter(has_text="opened today at").wait_for()   # once the list was read again
    assert titles(page)[0] == before[-1]
    page.locator("th[data-sort=year]").click()   # another order is still possible
    assert len(titles(page)) == 3
    menu.select_option("")
    page.reload()
    page.locator("tr.paper").first.wait_for()
    assert len(titles(page)) == len(before) and ui.errors == []
