"""What the tenth round found, in the browser: notes typed in a second tab while the first goes back to a backup,
the list of backups, a title typed into + Add paper, and a book from a catalogue."""
import pytest

from test_ui_entries import BOOK, TEXT, answer_find, box

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


@pytest.mark.parametrize("seen", [False, True])
def test_notes_of_a_paper_that_left_the_library(ui, seen):
    """seen: this tab has drawn the library of then before the text is saved."""
    ui.app.call("/api/update", {"id": next(iter(ui.db().values()))["id"], "fields": {"tags": ["x"]}})
    _, new = ui.app.call("/api/new_entry", {"fields": {"kind": "other", "title": "Typed since"}})
    page = ui.page
    page.reload()
    page.locator("tr.paper", has_text="Typed since").first.click()
    page.locator("tr.details .notes button", has_text="Add notes").click()
    name = ui.app.call("/api/backups")[1]["backups"][-1]["name"]
    assert ui.app.call("/api/restore_backup", {"name": name})[0] == 200
    page.locator("tr.details .notes textarea").type("my thoughts")
    if seen:
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    box = page.locator("#mbox textarea[aria-label='Your notes']")
    box.wait_for()
    assert box.input_value() == "my thoughts" and "no longer in the library" in page.locator("#mbox").inner_text()
    page.locator("#mbox button", has_text="Copy the text").click()
    page.locator("#modal").wait_for(state="hidden")
    assert ui.clipboard() == "my thoughts" and new["id"]


def test_backups_say_what_differs(ui):
    papers = list(ui.db().values())
    ui.app.call("/api/update", {"id": papers[0]["id"], "fields": {"tags": ["x"]}})
    ui.app.call("/api/update", {"id": papers[1]["id"], "fields": {"tags": ["y"]}})
    page = ui.page
    page.reload()
    page.locator("header button", has_text="Settings").click()
    page.locator("#mbox summary", has_text="Backups of the library").click()
    page.locator("#mbox .backup").first.wait_for()
    assert "with other details, topics or status" in page.locator("#mbox .backup").first.inner_text() and not ui.errors


def test_a_typed_title_is_not_dropped(ui):
    page = ui.page
    page.locator("header button", has_text="Add paper").click()
    page.keyboard.press("Escape")
    assert page.locator("#modal").is_hidden() and not ui.dialogs, "nothing typed, nothing asked"
    page.locator("header button", has_text="Add paper").click()
    page.keyboard.type("Condensed matter field theory")
    ui.accept_dialogs = False
    page.keyboard.press("Escape")
    assert "without saving" in ui.dialogs[-1] and page.locator("#modal").is_visible()


@pytest.mark.parametrize("compared", [False, True])
def test_a_book_from_a_catalogue(ui, compared):
    """Taken over as found, it is marked; corrected in the form, it is not."""
    page, doubt = ui.page, "the year, which is from Open Library"
    answer_find(page, [{**BOOK, "fields": {**BOOK["fields"], "unsure": [doubt]}}])
    page.click("header button:has-text('+ Add paper')")
    page.fill(TEXT, "Quantum Computation")
    page.click("#mbox button.primary")
    page.click("#mbox .pick")
    assert "Compare with the title page" in page.locator("#mbox").inner_text()
    if compared:
        box(page, "Year").fill("2010")
    page.click("#mbox button.primary")
    page.wait_for_selector("tr.paper:has-text('Quantum Computation')")
    rec = next(r for r in ui.db().values() if r["title"] == "Quantum Computation")
    assert rec.get("file_says", []) == ([] if compared else [doubt]) and not ui.errors
