"""Browser tests of what the fifth round of test users found on the page."""
import json

import pytest

from test_ui_outside import BOX, details, note, wait_file
from test_ui_run7_points import chat_app, row

pytestmark = pytest.mark.browser


@pytest.mark.parametrize("gone", ["renamed", "deleted"])
def test_a_notes_file_that_goes_away_while_you_type(demo_library, start_app, open_page, gone):
    ui = open_page(start_app(demo_library))
    path = note(ui)
    details(ui, "the first words")
    elsewhere = path.with_name("my own name.txt")
    path.rename(elsewhere)
    if gone == "deleted":
        elsewhere.unlink()
    ui.page.fill(BOX, "the first words, and more")
    ui.page.get_by_text("was renamed or deleted in another program").wait_for()
    wait_file(ui, path, "the first words, and more")
    if gone == "renamed":
        assert "and more" not in elsewhere.read_text(encoding="utf-8")
    ui.page.fill(BOX, "the first words, and more still")
    wait_file(ui, path, "and more still")
    assert not ui.errors


def test_a_reply_about_another_paper_is_pointed_out(demo_library, start_app, open_page):
    ui = open_page(chat_app(start_app, demo_library))
    page = ui.page
    row(page, "Notes on discrete phase spaces").click()
    page.locator("tr.details button", has_text="Summarize with claude.ai").click()
    box = page.locator("#mbox textarea")
    for key, warned in (("Other1999", True), ("Mock2022", False)):
        box.fill(f"=== {key}\nWigner functions on grids.")
        page.wait_for_timeout(500)
        assert ("line for another paper" in page.locator("#mbox").inner_text()) is warned
    assert not ui.errors


def test_blackboard_letters_are_found_as_plain_ones(demo_library, start_app, open_page):
    db = demo_library / "library_tools" / "library.json"
    data = json.loads(db.read_text(encoding="utf-8"))
    data["papers"][0]["title"] = "ℤ₂ gauge theory of 𝒩 = 4"
    db.write_text(json.dumps(data), encoding="utf-8")
    page = open_page(start_app(demo_library)).page
    for words in ("Z2 gauge", '"N = 4"', "ℤ₂"):
        page.fill("#q", words)
        page.wait_for_timeout(500)
        assert page.locator("tr.paper").count() == 1
