"""Typed text is never lost: conflicts, hidden details, Quit, a rescan that finishes meanwhile."""
import pytest

from helpers import read_saved

pytestmark = pytest.mark.browser
KEY = "Instance2021"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def row(ui):
    return ui.page.locator("tr.paper", has_text="Gentle Model")


def edit_notes(ui):
    row(ui).locator("text=Details, notes & tags").click()
    ui.page.locator("tr.details button", has_text="Add notes").click()
    return ui.page.locator("tr.details .notes textarea")


def file(ui):
    return ui.app.root / "notes" / f"{KEY}.md"


def saved(ui, text, limit=6000):
    """Wait until the notes file ends with ``text`` and the page has the app's answer, which comes after the file."""
    for _ in range(limit // 100):
        if file(ui).exists() and read_saved(file(ui)).rstrip().endswith(text):
            ui.settle()
            return
        ui.page.wait_for_timeout(100)
    raise AssertionError(read_saved(file(ui)) if file(ui).exists() else "no notes file")


def make_conflict(ui, mine=" MINE"):
    box = edit_notes(ui)
    box.fill("one")
    saved(ui, "one")
    ui.page.locator("tr.details .hint", has_text="Saved").first.wait_for()
    file(ui).write_text(read_saved(file(ui)) + "\noutside\n", encoding="utf-8")
    box.press("End")
    box.type(mine)
    ui.page.locator("tr.details .conflict", has_text="changed in another program").wait_for()
    return box


def test_a_conflict_outlives_hidden_details(ui):
    page = ui.page
    make_conflict(ui)
    row(ui).locator("text=Hide details").click()
    page.locator("#toast", has_text="Not saved yet").wait_for()
    row(ui).locator("text=Details, notes & tags").click()
    box = page.locator("tr.details .notes textarea")
    assert box.input_value() == "one MINE"
    page.locator("tr.details .conflict", has_text="changed in another program").wait_for()
    assert "outside" in read_saved(file(ui)), "nothing is written over"
    page.locator("tr.details .conflict button", has_text="Keep mine").click()
    saved(ui, "one MINE")
    assert not ui.errors


def test_a_conflict_met_in_the_reader_is_kept_too(ui):
    page = ui.page
    row(ui).locator(".title").first.click()
    page.locator("#reader button", has_text="Add notes").click()
    box = page.locator("#reader .notes textarea")
    box.fill("one")
    saved(ui, "one")
    page.wait_for_timeout(300)
    file(ui).write_text(read_saved(file(ui)) + "\noutside\n", encoding="utf-8")
    box.press("End")
    box.type(" MINE")
    page.locator("#reader .conflict", has_text="changed in another program").wait_for()
    page.locator("#reader button", has_text="← Library").click()
    page.wait_for_selector("#reader", state="hidden")
    row(ui).locator("text=Details, notes & tags").click()
    assert page.locator("tr.details .notes textarea").input_value() == "one MINE"
    page.locator("tr.details .conflict button", has_text="Load that version").wait_for()
    page.locator("tr.details .conflict button", has_text="Load that version").click()
    page.wait_for_function("() => document.querySelector('tr.details .notes textarea').value.includes('outside')")
    assert not ui.errors


def test_hiding_details_saves_at_once(ui):
    """Hiding saves by itself: the save after a pause in typing (900 ms) is switched off here, since
    a busy computer can need longer than that to write the file."""
    ui.page.evaluate("() => { const real = window.setTimeout; window.setTimeout = (f, ms, ...a) => ms === 900 ? 0 : real(f, ms, ...a); }")
    edit_notes(ui).type("short")
    ui.page.wait_for_timeout(1300)
    assert not file(ui).exists(), "the pause alone saves nothing now"
    row(ui).locator("text=Hide details").click()
    saved(ui, "short")
    row(ui).locator("text=Details, notes & tags").click()
    assert ui.page.locator("tr.details .notes textarea").count() == 0, "saved and closed"


def test_quit_saves_what_was_just_typed(ui):
    edit_notes(ui).type("just typed")
    ui.page.locator("header button", has_text="Quit").click()
    ui.page.locator(".stopped").wait_for()
    saved(ui, "just typed", 200)
    assert ui.dialogs == ["Stop the library app? (Your changes are saved.)"]


def test_quit_names_what_cannot_be_saved(ui):
    page = ui.page
    make_conflict(ui)
    page.locator("tr.details button", has_text="Write a summary").click()
    page.locator("tr.details .field:not(.notes) textarea").fill("half a summary")
    ui.accept_dialogs = False
    page.locator("header button", has_text="Quit").click()
    page.wait_for_timeout(500)
    assert len(ui.dialogs) == 1 and ui.dialogs[0].startswith("Not saved yet:")
    assert "notes on" in ui.dialogs[0] and "summary of" in ui.dialogs[0]
    assert page.locator(".stopped").count() == 0 and ui.app.up()


def test_typing_goes_on_while_a_rescan_finishes(ui):
    page = ui.page
    box = edit_notes(ui)
    page.locator("header button", has_text="Rescan folder").click()
    box.click()
    text = "abcdefghijklmnopqrstuvwxyz " * 3
    page.keyboard.type(text, delay=50)
    page.locator("#job .spin").wait_for(state="detached")   # the rescan is done
    page.keyboard.type("END")
    assert page.locator("tr.details .notes textarea").input_value() == text + "END"
    saved(ui, text + "END")
    assert page.locator("tr.details .conflict").is_hidden(), "the app's own saves are no conflict"
    assert not ui.errors


def test_a_summary_being_written_outlives_a_redraw(ui):
    page = ui.page
    row(ui).locator("text=Details, notes & tags").click()
    page.locator("tr.details button", has_text="Write a summary").click()
    page.keyboard.type("It shows")
    row(ui).locator("button.star").click()
    page.wait_for_timeout(600)
    page.locator("tr.details .field:not(.notes) textarea").wait_for()
    page.keyboard.press("End")
    page.locator("tr.details .field:not(.notes) textarea").type(" more")
    page.keyboard.press("Control+Enter")
    page.wait_for_timeout(600)
    assert ui.db()[KEY]["summary"] == "It shows more"
    assert page.locator("tr.details textarea").count() == 0
