"""What round 11 found, in the browser: cards that say what happened, Enter in the look-up boxes, backups, a quote
without the numbers of references."""
import pytest

from helpers import text_pdf
from test_ui_entries import TEXT
from test_ui_marks import annotate, highlighted, notes_text

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def test_a_card_does_not_say_done_while_the_paper_waits(ui):
    page = ui.page   # the tests have no network
    page.locator("header button", has_text="Add paper").click()
    page.fill(TEXT, "10.1111/waits")
    page.click("#mbox button.primary")
    page.locator("#job .jobcard.done").wait_for()
    said = page.locator("#job .jhead").inner_text()
    assert "not yet, it waits" in said and "✓" not in said and not ui.errors


def test_a_task_that_cannot_work_offers_no_second_try(ui):
    page = ui.page
    for _ in "12":
        page.locator("header button", has_text="Add paper").click()
        page.fill(TEXT, "10.1111/waits")
        page.route("**/api/job/*", lambda r: r.fulfill(json={"state": "error", "error": "no such paper", "again": False, "log": [], "notice": ""}))
        page.click("#mbox button.primary")
        page.locator("#job .jobcard.done", has_text="no such paper").first.wait_for()
        page.wait_for_timeout(1500)
        page.keyboard.press("Escape")
    assert page.locator("#job .jobcard").count() == 1, "the failure before is old news"
    assert page.locator("#job button", has_text="Try again").count() == 0


def test_the_backup_that_is_as_now(ui):
    page = ui.page
    pid = ui.app.call("/api/library")[1]["papers"][0]["id"]
    ui.app.call("/api/update", {"id": pid, "fields": {"tags": ["then"]}})
    found = ui.app.call("/api/backups")[1]["backups"]
    assert found and ui.app.call("/api/restore_backup", {"name": found[0]["name"]})[0] == 200
    page.reload()
    page.locator("header button[title*='Settings'], header button[aria-label*='Settings']").first.click()
    page.locator("summary", has_text="Backups of the library").click()
    row = page.locator(".backup", has_text="as it is now")
    row.first.wait_for()
    assert row.count() == 1 and row.locator("button").count() == 0 and page.locator(".backup button").count() >= 1


def test_an_equation_number_can_be_reached_in_narrow_notes(demo_library, start_app, open_page):
    app = start_app(demo_library)
    paper = next(p for p in app.call("/api/library")[1]["papers"] if p["files"])
    app.call("/api/update", {"id": paper["id"], "fields": {"notes": "$$ \\int_0^1 f(x)\\,dx = " + "+".join("abcdefghijklmnopqrstuvwxyz" * 2) + " \\tag{12} $$"}})
    page = open_page(app, viewport=(700, 900)).page
    page.locator("tr", has_text=paper["title"]).get_by_text("Details, notes & tags").click()
    drawn = page.locator("mjx-container[display=true]").first
    page.wait_for_timeout(2500);
    drawn.wait_for(timeout=3000)
    size = drawn.evaluate("m => [m.scrollWidth, m.clientWidth, getComputedStyle(m).overflowX, m.getBoundingClientRect().right]")
    assert size[0] > size[1] and size[2] == "auto" and size[3] <= 700, size


def test_a_quote_without_the_numbers_of_references(library, start_app, open_page):
    path = library / "papers" / "quoted.pdf"
    text_pdf(path, [[[(50, "the wider context"), (126, "22,27", .6, 4), (146, "of spins in 2 rows")],
                     [(50, "where the volume is m"), (150, "3", .6, 4), (156, "or so")]] + ["Filler"] * 9])
    annotate(path, [(0, highlighted([0, 1]))])
    ui = open_page(start_app(library), viewport=(1500, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator("text=Add 1 new to notes").click(timeout=30000)
    ui.page.wait_for_timeout(1000)
    text = " ".join(notes_text(ui).split())
    assert "wider context of spins in 2 rows" in text and "m3 or so" in text.replace("m 3", "m3"), text
