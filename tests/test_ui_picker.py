"""Browser tests of the topic and project picker, and the Add paper dialog."""
import json

import pytest

pytestmark = pytest.mark.browser
TITLE = "A second look at classical trajectories"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    ui.page.locator("tr.paper", has_text=TITLE).click()
    return ui


def tags(ui):
    return ui.db()["Example2024b"]["tags"]


def topics_input(page):
    return page.locator("tr.details .field", has_text="Topics").locator(".tp input")


def test_menu_lists_topics_with_counts(ui):
    topics_input(ui.page).click()
    menu = ui.page.locator(".tp-menu")
    assert menu.count() == 1
    text = menu.inner_text()
    assert "topics in your library" in text.lower() and "paper" in text


def test_keyboard_picking(ui):
    page = ui.page
    topics_input(page).click()
    topics_input(page).type("ten", delay=30)
    assert "tensor" in page.locator(".tp-menu .tp-item").first.inner_text()
    page.keyboard.press("Enter")
    page.wait_for_timeout(900)
    assert "tensor-networks" in tags(ui) and "ten" not in tags(ui)
    assert page.evaluate("document.activeElement.closest('tr.details .tp') !== null"), \
        "focus stays in the topic field"
    assert page.locator(".tp-menu").count() == 0, "the menu closes after a choice"

    page.keyboard.type("Spin squeezing", delay=20)
    assert "Create" in page.locator(".tp-menu").inner_text()
    page.keyboard.press("Enter")
    page.wait_for_timeout(900)
    assert "Spin-squeezing" in tags(ui), "spaces become hyphens"

    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    name = page.locator(".tp-menu .tp-item.active").inner_text().split("\n")[0]
    page.keyboard.press("Enter")
    page.wait_for_timeout(900)
    assert name in tags(ui)

    before = len(tags(ui))
    page.keyboard.press("Backspace")
    page.wait_for_timeout(900)
    assert len(tags(ui)) == before - 1, "Backspace in the empty field removes the last topic"
    page.keyboard.press("Escape")
    assert page.locator(".tp-menu").count() == 0 and page.locator("tr.details").count() == 1
    assert not ui.errors


def test_mouse_picking_and_removing(ui):
    page = ui.page
    topics_input(page).click()
    item = page.locator(".tp-menu .tp-item").nth(1)
    name = item.inner_text().split("\n")[0]
    item.click()
    page.wait_for_timeout(900)
    assert name in tags(ui)
    page.locator("tr.details .tp .chip", has_text=name).locator("button.x").click()
    page.wait_for_timeout(900)
    assert name not in tags(ui)


def test_folder_project_is_locked(ui):
    page = ui.page
    proj = page.locator("tr.details .field", has_text="Projects")
    chip = proj.locator(".chip.project", has_text="spin-dynamics")
    assert chip.count() == 1 and chip.locator("button.x").count() == 0
    proj.locator("input").click()
    assert "to-learn" in page.locator(".tp-menu").inner_text()


def test_add_paper_dialog_sends_topics(ui):
    page = ui.page
    posted = []
    page.on("request", lambda r: posted.append(r.post_data)
            if r.url.endswith("/api/job") and r.method == "POST" else None)
    page.click("text=+ Add paper")
    page.locator("#mbox input[type=text]").first.fill("2004.09812")
    box = page.locator("#mbox .tp input")
    box.click()
    assert page.locator(".tp-menu").count() == 1
    box.type("open-sys", delay=30)
    page.keyboard.press("Enter")
    box.type("brand new", delay=30)
    page.keyboard.press("Enter")
    assert page.locator("#mbox .tp .chip").count() == 2 and page.locator("#modal").is_visible(), \
        "Enter adds a chip and does not submit the dialog"
    box.type("half typed")
    page.click("#mbox button.primary")
    page.wait_for_timeout(800)
    body = json.loads(posted[0])
    assert body["tags"] == ["open-systems", "brand-new", "half-typed"]
