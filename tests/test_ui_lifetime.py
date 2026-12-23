"""Browser tests of the app's lifetime as seen from the page, and speed with 3000 papers."""
import copy
import json
import time

import pytest

from helpers import read_saved

pytestmark = pytest.mark.browser


def test_note_typed_just_before_closing_is_saved(demo_library, start_app, open_page):
    app = start_app(demo_library)
    ui = open_page(app)
    page = ui.page
    page.locator("tr.paper", has_text="Notes on discrete phase spaces").click()
    page.locator("tr.details button", has_text="Add notes").click()
    page.locator("tr.details textarea").type("typed just before closing", delay=5)
    page.close(run_before_unload=True)
    time.sleep(1.5)
    note = demo_library / "notes" / "Mock2022.md"
    assert note.exists() and "typed just before closing" in read_saved(note)


@pytest.mark.slow
def test_closing_the_page_stops_the_app(demo_library, start_app, open_page):
    app = start_app(demo_library)
    ui = open_page(app)
    ui.page.close(run_before_unload=True)
    t = app.wait_exit(45)
    assert t is not None and 15 <= t <= 40, t


def test_banner_when_the_app_has_stopped(demo_library, start_app, open_page):
    app = start_app(demo_library)
    ui = open_page(app)
    app.stop()
    ui.page.wait_for_function(
        "() => /has stopped/.test(document.querySelector('#banner').innerText)", timeout=30000)


@pytest.fixture
def big_library(demo_library):
    """The six demo papers plus 2994 copies without PDFs: 3000 papers."""
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(read_saved(path))
    base = db["papers"]
    papers = list(base)
    for i in range(499):
        for rec in base:
            new = copy.deepcopy(rec)
            new["id"] = f"{rec['id']}-{i}"
            new["key"] = f"{rec['key']}x{i}"
            new["title"] = f"{rec['title']} part {i}"
            new["files"], new["link_only"] = [], True
            papers.append(new)
    db["papers"] = papers
    path.write_text(json.dumps(db), encoding="utf-8")
    return demo_library


@pytest.mark.slow
def test_3000_papers_stay_fast(big_library, start_app, open_page):
    ui = open_page(start_app(big_library))
    page = ui.page
    assert page.inner_text("#count") == "3000 papers"

    def timed(js):
        return page.evaluate("async () => { const t = performance.now(); " + js +
                             "; await new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)));"
                             " return performance.now() - t; }")

    typing = [timed("const q = document.getElementById('q'); q.value = " + json.dumps(text) +
                    "; q.dispatchEvent(new Event('input'))") for text in ("t", "te", "tensor 12")]
    assert page.inner_text("#count").startswith("1")  # "11 of 3000 papers" or so
    sort = timed("document.querySelector('th[data-sort=title]').click()")
    print(f"keystrokes {[round(t) for t in typing]} ms, sort {sort:.0f} ms")
    assert max(typing) < 1000 and sort < 2000, "generous limits: slow CI machines"
    timed("const q = document.getElementById('q'); q.value = ''; q.dispatchEvent(new Event('input'))")
    assert page.locator("tr.paper").count() <= 300, "rows are drawn in batches"
    for _ in range(4):
        page.mouse.wheel(0, 30000)
        page.wait_for_timeout(500)
    assert page.locator("tr.paper").count() > 150, "more rows appear on scrolling"
    assert not ui.errors
