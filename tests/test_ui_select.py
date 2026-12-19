"""Browser tests of ticking several papers: bulk Copy BibTeX, topics, status and star."""
import time

import pytest

pytestmark = pytest.mark.browser

TITLES = {  # demo papers, newest first (the default sort)
    "Dummy2025": "Tensor networks for pedagogical lattices",
    "Example2024": "Diffusive relaxation in a toy spin chain",
    "Example2024b": "A second look at classical trajectories",
    "Placeholder2023": "Sampling quantum fluctuations",
    "Mock2022": "Notes on discrete phase spaces",
    "Instance2021": "Open quantum systems: a gentle model",
}


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def tick(page, key, **kw):
    page.locator("tr.paper", has_text=TITLES[key]).locator("input.sel").click(**kw)


def bar(page):
    return page.inner_text("#selbar")


def copied_keys(text):
    return sorted(line.split("{", 1)[1].rstrip(",") for line in text.splitlines() if line.startswith("@"))


def wait_db(ui, check, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check(ui.db()):
                return
        except (ValueError, KeyError):  # file being rewritten
            pass
        time.sleep(0.2)
    raise AssertionError("library.json not saved as expected")


def test_tick_and_copy_bibtex(ui):
    page = ui.page
    assert page.is_hidden("#selbar") and page.is_visible("#selhint")
    assert "give them a topic" in page.inner_text("#selhint")
    tick(page, "Example2024")
    tick(page, "Mock2022")
    assert bar(page).startswith("2 selected")
    assert page.is_hidden("#selhint"), "the hint makes way for the bar"
    assert page.locator("tr.details").count() == 0, "ticking does not open the details"
    assert page.locator("tr.paper.sel").count() == 2
    page.click("#selbar button:has-text('Copy BibTeX')")
    page.wait_for_timeout(300)
    assert copied_keys(ui.clipboard()) == ["Example2024", "Mock2022"]
    assert not ui.errors


def test_click_beside_the_box_ticks_too(ui):
    page = ui.page
    page.locator("tr.paper", has_text=TITLES["Dummy2025"]).locator("td.c-sel").click(position={"x": 4, "y": 30})
    assert bar(page).startswith("1 selected")
    assert page.locator("tr.details").count() == 0


def test_shift_click_ticks_a_range(ui):
    page = ui.page
    tick(page, "Example2024")
    tick(page, "Mock2022", modifiers=["Shift"])
    assert bar(page).startswith("4 selected")
    # Shift+click on a ticked box unticks from it to the last one clicked
    tick(page, "Example2024b", modifiers=["Shift"])
    assert bar(page).startswith("1 selected")
    page.click("#selbar button:has-text('Copy BibTeX')")
    page.wait_for_timeout(300)
    assert copied_keys(ui.clipboard()) == ["Example2024"]


def test_tick_all_follows_filters_and_selection_survives_them(ui):
    page = ui.page
    page.select_option("#f-topic", "reviews")
    page.click("#selall")
    assert bar(page).startswith("2 selected")
    assert page.is_checked("#selall")
    page.select_option("#f-topic", "open-systems")
    assert "2 selected (2 hidden by filters)" in bar(page)
    assert not page.is_checked("#selall")
    tick(page, "Instance2021")
    assert page.is_checked("#selall"), "every shown paper is ticked"
    assert page.evaluate("document.getElementById('selall').indeterminate") is False
    page.click("#clear")
    assert bar(page).startswith("3 selected") and "hidden" not in bar(page)
    assert page.evaluate("document.getElementById('selall').indeterminate") is True
    page.click("#selall")  # some ticked: ticks all
    assert bar(page).startswith("6 selected")
    page.click("#selall")  # all ticked: unticks all
    assert page.is_hidden("#selbar")


def test_escape_and_clear_untick(ui):
    page = ui.page
    tick(page, "Example2024")
    page.keyboard.press("Escape")
    assert page.is_hidden("#selbar") and page.locator("input.sel:checked").count() == 0
    tick(page, "Example2024")
    page.click("#selbar button:has-text('Clear')")
    assert page.is_hidden("#selbar")


def test_selection_kept_across_tabs_and_details(ui):
    page = ui.page
    tick(page, "Example2024")
    page.locator("tr.paper", has_text=TITLES["Example2024"]).click()  # open its details
    assert page.locator("tr.details").count() == 1
    page.click(".tab:has-text('Removed')")
    assert page.is_hidden("#selbar")
    page.click(".tab:has-text('Library')")
    assert bar(page).startswith("1 selected")
    assert page.locator("tr.paper", has_text=TITLES["Example2024"]).locator("input.sel").is_checked()


def test_bulk_topics(ui):
    page = ui.page
    tick(page, "Dummy2025")
    tick(page, "Mock2022")
    page.click("#selbar button:has-text('Topics…')")
    assert "reviews (2)" in page.inner_text("#modal")
    page.keyboard.type("bulk topic")  # the add box has the focus
    page.locator("#modal .chip", has_text="reviews (2)").locator("button.x").click()
    page.click("#modal button:has-text('Apply')")
    wait_db(ui, lambda db: "bulk-topic" in db["Dummy2025"]["tags"] and "bulk-topic" in db["Mock2022"]["tags"])
    db = ui.db()
    assert db["Dummy2025"]["tags"] == ["tensor-networks", "bulk-topic"]
    assert db["Mock2022"]["tags"] == ["phase-space-methods", "bulk-topic"]
    assert "bulk-topic" not in db["Example2024"]["tags"]
    page.wait_for_selector("#modal", state="hidden")
    assert bar(page).startswith("2 selected"), "ticks stay after a change"
    assert "bulk-topic" in page.locator("tr.paper", has_text=TITLES["Mock2022"]).inner_text()
    assert not ui.errors


def test_bulk_status_and_star(ui):
    page = ui.page
    tick(page, "Example2024b")
    tick(page, "Instance2021")
    page.select_option("#selbar select", "read")
    wait_db(ui, lambda db: db["Example2024b"]["reading_status"] == "read"
            and db["Instance2021"]["reading_status"] == "read")
    page.wait_for_timeout(300)
    page.click("#selbar button:has-text('Star')")
    wait_db(ui, lambda db: db["Example2024b"]["starred"] and db["Instance2021"]["starred"])
    page.wait_for_timeout(300)
    assert "Unstar" in bar(page)
    page.click("#selbar button:has-text('Unstar')")
    wait_db(ui, lambda db: not db["Example2024b"]["starred"] and not db["Instance2021"]["starred"])
    page.wait_for_timeout(300)
    page.select_option("#selbar select", "")
    wait_db(ui, lambda db: db["Instance2021"]["reading_status"] == "")
    assert ui.db()["Dummy2025"]["starred"], "others untouched"
    assert not ui.errors


def test_static_page_ticks_and_copies(ui):
    page = ui.page
    page.goto((ui.app.root / "library.html").as_uri())
    page.wait_for_selector("tr.paper")
    page.evaluate("navigator.clipboard.writeText = t => { window._copied = t; return Promise.resolve(); }")
    tick(page, "Dummy2025")
    tick(page, "Instance2021")
    buttons = page.locator("#selbar button").all_inner_texts()
    assert buttons == ["Copy BibTeX", "Clear"], "read-only copy: no edits"
    page.click("#selbar button:has-text('Copy BibTeX')")
    assert copied_keys(page.evaluate("window._copied")) == ["Dummy2025", "Instance2021"]
