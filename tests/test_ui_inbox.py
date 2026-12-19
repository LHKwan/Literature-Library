"""Browser tests of the New tab: papers found since you last looked wait there."""
import json
import time

import pytest

pytestmark = pytest.mark.browser

NEW = {"Mock2022": "Notes on discrete phase spaces",
       "Instance2021": "Open quantum systems: a gentle model"}


@pytest.fixture
def ui(demo_library, start_app, open_page):
    """The demo library with two untagged papers in the New tab."""
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    for rec in db["papers"]:
        if rec["key"] in NEW:
            rec["tags"], rec["inbox"] = [], True
    path.write_text(json.dumps(db, indent=2), encoding="utf-8")
    return open_page(start_app(demo_library))


def tab(page, name):
    return page.locator(".tab", has_text=name)


def new_count(page):
    return int(tab(page, "New").locator(".n").inner_text())


def wait_db(ui, check, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check(ui.db()):
                return
        except (ValueError, KeyError):
            pass
        time.sleep(0.2)
    raise AssertionError("library.json not saved as expected")


def shown_titles(page):
    return page.locator("tr.paper a.title").all_inner_texts()


def test_new_tab_lists_new_papers(ui):
    page = ui.page
    assert new_count(page) == 2
    assert page.locator("tr.paper .badge", has_text="new").count() == 2, "marked in the Library list"
    tab(page, "New").click()
    assert sorted(shown_titles(page)) == sorted(NEW.values())
    assert page.locator("tr.paper .badge", has_text="new").count() == 0, "no badge needed in New"
    assert page.is_visible("#doneall") and page.is_visible("#filters")
    assert not ui.errors


def test_done_on_one_paper(ui):
    page = ui.page
    tab(page, "New").click()
    page.locator("tr.paper", has_text=NEW["Mock2022"]).locator("button.done").click()
    wait_db(ui, lambda db: "inbox" not in db["Mock2022"])
    page.wait_for_function("document.querySelectorAll('tr.paper').length === 1")
    assert new_count(page) == 1 and ui.db()["Instance2021"]["inbox"] is True


def test_topic_takes_paper_out(ui):
    page = ui.page
    tab(page, "New").click()
    page.locator("tr.paper", has_text=NEW["Instance2021"]).click()  # details
    topic = page.locator("tr.details input[placeholder='add topic…']")
    topic.fill("open-systems")
    topic.press("Enter")
    wait_db(ui, lambda db: db["Instance2021"]["tags"] == ["open-systems"] and "inbox" not in db["Instance2021"])
    page.wait_for_timeout(300)
    assert page.locator("tr.details").count() == 1, "the paper stays on screen while you edit it"
    tab(page, "Library").click()
    tab(page, "New").click()
    assert shown_titles(page) == [NEW["Mock2022"]]


def test_done_with_all_shown_and_empty_tab(ui):
    page = ui.page
    tab(page, "New").click()
    page.click("#doneall")
    wait_db(ui, lambda db: all("inbox" not in db[k] for k in NEW))
    page.wait_for_selector("text=No new papers")
    assert tab(page, "New").count() == 1, "the tab stays while you are on it"
    tab(page, "Library").click()
    assert tab(page, "New").count() == 0, "then it goes away"
    assert page.locator("tr.paper .badge", has_text="new").count() == 0


def test_done_with_ticked_papers(ui):
    page = ui.page
    tab(page, "New").click()
    page.locator("tr.paper", has_text=NEW["Mock2022"]).locator("input.sel").click()
    assert page.is_hidden("#doneall"), "the bar takes over while papers are ticked"
    page.click("#selbar button:has-text('Done')")
    wait_db(ui, lambda db: "inbox" not in db["Mock2022"])
    page.wait_for_function("document.querySelectorAll('tr.paper').length === 1")
    assert page.is_hidden("#selbar"), "done papers are unticked"
    assert ui.db()["Instance2021"]["inbox"] is True


def test_filters_apply_in_new_tab(ui):
    page = ui.page
    tab(page, "New").click()
    page.fill("#q", "discrete")
    page.wait_for_timeout(200)
    assert shown_titles(page) == [NEW["Mock2022"]]
    page.click("#doneall")  # only the shown one
    wait_db(ui, lambda db: "inbox" not in db["Mock2022"])
    assert ui.db()["Instance2021"]["inbox"] is True


def test_static_page_has_no_new_tab(ui):
    page = ui.page
    page.goto((ui.app.root / "library.html").as_uri())
    page.wait_for_selector("tr.paper")
    assert tab(page, "New").count() == 0
    assert page.locator("tr.paper .badge", has_text="new").count() == 0


def test_ticks_do_not_cross_into_new_tab(ui):
    """Actions in the New tab never reach papers ticked in the Library tab."""
    page = ui.page
    page.locator("tr.paper", has_text="Tensor networks for pedagogical lattices").locator("input.sel").click()
    tab(page, "New").click()
    assert page.is_hidden("#selbar")
    page.locator("tr.paper", has_text=NEW["Mock2022"]).locator("input.sel").click()
    assert page.inner_text("#selbar").startswith("1 selected")
    page.click("#selbar button:has-text('Topics…')")
    page.keyboard.type("fresh")
    page.keyboard.press("Escape")  # closes the suggestion menu, which covers Apply
    page.click("#modal button:has-text('Apply')")
    wait_db(ui, lambda db: db["Mock2022"]["tags"] == ["fresh"])
    assert "fresh" not in ui.db()["Dummy2025"]["tags"]
    page.wait_for_selector("#modal", state="hidden")
    page.wait_for_timeout(300)
    assert page.is_hidden("#selbar"), "a paper that left the tab is unticked"


def test_done_with_all_hidden_while_fulltext_search_runs(ui):
    """Until the full-text results arrive every paper is listed: no "all shown" then."""
    page = ui.page
    tab(page, "New").click()
    page.route("**/api/search*", lambda route: None)  # the answer never comes
    page.select_option("#field", "fulltext")
    page.fill("#q", "lindblad")
    page.wait_for_timeout(500)
    assert page.is_hidden("#doneall")
