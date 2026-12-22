"""Small things the test users asked for: AI off means off, menus that stay out of the way,
shortcuts, the trash, moving to a paper just added, backups and long papers."""
import re

import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def details(page, text=TITLE):
    page.locator("tr.paper", has_text=text).first.click()
    return page.locator("tr.details")


def test_new_install_has_no_ai_and_offers_none(ui):
    page = ui.page
    box = details(page)
    assert box.locator("button", has_text="Summarize").count() == 0
    page.click("header button:has-text('Settings')")
    assert page.locator("#mbox input[name=aiprovider][value=none]").is_checked()
    page.locator("#mbox input[name=aiprovider][value=chat]").check()
    page.locator("#toast", has_text="Saved").wait_for()
    page.keyboard.press("Escape")
    page.locator("tr.details button", has_text="Summarize with claude.ai").wait_for()
    ui.open()
    page.click("header button:has-text('Settings')")
    assert page.locator("#mbox input[name=aiprovider][value=chat]").is_checked()
    assert re.search(r"Version \d{4}\.\d+\.\d+", page.locator("#mbox").inner_text())
    assert not ui.errors


def test_a_choice_made_just_before_leaving_is_kept(ui):
    page = ui.page
    page.click("header button:has-text('Settings')")
    page.evaluate("document.querySelector('#mbox input[value=chat]').click()")
    page.goto("about:blank")
    page.wait_for_timeout(500)
    assert ui.app.call("/api/ai", {})[1]["ai"]["provider"] == "chat"


def test_topic_menu_closes_and_leaves_the_buttons_free(ui):
    page = ui.page
    for box in page.locator("input.sel").all()[:2]:
        box.click()
    page.click("#selbar button:has-text('Topics…')")
    page.keyboard.type("s")
    menu = page.locator(".tp-menu").bounding_box()
    apply = page.locator("#mbox .mfoot button", has_text="Apply").bounding_box()
    assert menu["y"] + menu["height"] <= apply["y"] or menu["y"] >= apply["y"] + apply["height"]
    page.keyboard.press("Enter")
    assert page.locator(".tp-menu").count() == 0
    page.keyboard.type("new-one")
    assert page.locator(".tp-menu").count() == 1
    page.keyboard.press("Enter")
    page.click("#mbox .mfoot button:has-text('Apply')")
    page.wait_for_selector("#modal", state="hidden")
    assert sum("new-one" in r["tags"] for r in ui.db().values()) == 2
    assert not ui.errors


def test_reading_status_in_the_reader_shows_the_choice(ui):
    page = ui.page
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.locator("#reader .rtabs button", has_text="Details").click()
    page.locator("#reader .seg button", has_text="Someday").click()
    page.locator("#reader .seg button.on", has_text="Someday").wait_for()
    assert page.locator("#reader .seg button.on").count() == 1


def test_shortcuts(ui):
    page = ui.page
    page.keyboard.press("?")
    assert "Keyboard shortcuts" in page.locator("#mbox").inner_text()
    page.keyboard.press("Escape")
    page.locator("#q").focus()
    page.keyboard.type("?")
    assert page.locator("#modal").is_hidden() and page.locator("#q").input_value() == "?"


def test_empty_trash_and_neutral_badge(ui):
    page = ui.page
    for i in range(2):  # extra copies of a paper, moved to the trash
        row = next(p for p in ui.app.call("/api/library")[1]["papers"] if p["title"].startswith(TITLE))
        f = row["files"][0]
        path = ui.app.root / "papers" / f["folder"] / f["name"]
        (path.parent / f"copy{i}.pdf").write_bytes(path.read_bytes())
        job = ui.app.call("/api/job", {"type": "rescan"})[1]["job"]
        ui.app.wait_job(job)
        row = next(p for p in ui.app.call("/api/library")[1]["papers"] if p["id"] == row["id"])
        f = row["files"][-1]
        assert ui.app.call("/api/trash", {"id": row["id"], "sha1": f["sha1"], "folder": f["folder"]})[0] == 200
    ui.open()
    tab = page.locator("#tabs button", has_text="Removed")
    assert tab.locator(".n.alert").count() == 0 and tab.locator(".n").inner_text() == "2"
    tab.click()
    page.locator("button", has_text="Empty trash").click()
    page.locator("#toast", has_text="Trash emptied").wait_for()
    assert "cannot be undone" in ui.dialogs[-1]
    assert not list((ui.app.root / "library_tools" / "trash").glob("*.pdf"))
    assert not ui.errors


def test_project_offers_to_file_the_pdf(demo_library, start_app, open_page):
    text_pdf(demo_library / "papers" / "loose.pdf", [["A loose paper about nothing", "text"]])
    ui = open_page(start_app(demo_library))
    page = ui.page
    box = details(page, "loose")
    box.locator("input[aria-label='Add a project']").fill("filing")
    page.keyboard.press("Enter")
    box.locator("button", has_text="Move it into papers/filing/").click()
    page.locator("#toast", has_text="Moved into").wait_for()
    assert list((demo_library / "papers" / "filing").glob("*.pdf"))
    assert not (demo_library / "papers" / "loose.pdf").exists()
    assert not ui.errors


def test_details_come_into_view_on_a_small_screen(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(900, 520))
    page = ui.page
    rows = page.locator("tr.paper")
    last = rows.nth(rows.count() - 1)
    last.scroll_into_view_if_needed()
    last.locator("button", has_text="Details").click()
    page.wait_for_timeout(900)
    assert page.locator("tr.details").bounding_box()["y"] < 400


def test_going_back_to_a_backup(ui):
    page = ui.page
    before = {k: r["tags"] for k, r in ui.db().items()}
    rid = ui.db()["Example2024"]["id"]
    assert ui.app.call("/api/update", {"id": rid, "fields": {"tags": ["oops"]}})[0] == 200
    ui.open()
    page.click("header button:has-text('Settings')")
    page.locator("#mbox summary", has_text="Backups").click()
    page.locator("#mbox .backup button").last.click()
    page.locator("#toast", has_text="Back to ").wait_for(timeout=20000)
    page.wait_for_function("() => !document.body.innerText.includes('oops')", timeout=20000)
    assert ui.db()["Example2024"]["tags"] == before["Example2024"]
    assert "settings" in ui.dialogs[-1] and not ui.errors


def test_long_paper_says_which_pages_were_copied(library, start_app, open_page):
    line = "Spins relax slowly in the long time limit of the model. " * 2
    text_pdf(library / "papers" / "long.pdf", [["A very long review of spins"] + [f"p{i} " + line] * 60 for i in range(30)])
    ui = open_page(start_app(library))
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    page.locator(".rtabs button", has_text="Ask").click()
    page.locator(".askform button", has_text="Generate prompt").click()
    part = page.locator(".askpart")
    part.wait_for()
    said = re.search(r"pages 1 to (\d+) of 30", part.inner_text())
    assert said and f"(pages 1 to {said.group(1)} of 30)" in ui.clipboard()
    part.locator("button", has_text="Copy again").click()
    page.locator(".askpart b", has_text=f"pages {int(said.group(1)) + 1} to 30").wait_for()
    assert "p29 Spins" in ui.clipboard() and "p0 Spins" not in ui.clipboard()
    assert not ui.errors


def test_colours_have_names(ui):
    page = ui.page
    page.click("header button:has-text('Settings')")
    page.locator("#mbox summary", has_text="Colours of").click()
    row = page.locator(".colourrow").first
    row.locator("button[title=Olive]").click()
    row.locator("span", has_text="Olive").wait_for()


def test_the_list_goes_to_a_paper_just_added(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1000, 420))
    page = ui.page
    # the app is offline here: answer for it, as if the last paper of the list had just been added
    key = "Instance2021"
    page.route("**/api/job", lambda r: r.fulfill(json={"ok": True, "job": "j1"}))
    page.route("**/api/job/j1", lambda r: r.fulfill(json={"state": "done", "log": [], "result": key,
                                                          "error": "", "progress": None, "notice": ""}))
    page.click("header button:has-text('+ Add paper')")
    page.fill("#mbox input[placeholder^='e.g.']", "2101.00001")
    page.click("#mbox .mfoot button:has-text('Add')")
    row = page.locator("tr.paper.added")
    row.wait_for()
    page.wait_for_timeout(800)
    assert key in row.locator(".c-cite button").get_attribute("title")
    box = row.bounding_box()
    assert 0 < box["y"] < 420
    assert not ui.errors
