"""Colours of reading statuses, projects and topics: chosen in Settings, readable, kept."""
import json

import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def open_colours(page):
    page.click("header button:has-text('Settings')")
    page.locator("#mbox summary", has_text="Colours").click()


def row_of(page, label):
    return page.locator("#mbox .colourrow", has=page.locator(".cname", has_text=label)).first


def style_of(locator):
    return locator.evaluate("e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).color, getComputedStyle(e).borderRadius]")


def test_default_look_and_shapes(ui):
    page = ui.page
    project = page.locator("tr.paper .chip.project").first
    topic = page.locator("tr.paper .chip:not(.project)").first
    assert project.get_attribute("style") is None and topic.get_attribute("style") is None
    assert style_of(project)[2] != style_of(topic)[2], "projects and topics differ in shape"
    assert not ui.errors


def test_pick_colours_text_stays_readable(ui):
    page = ui.page
    open_colours(page)
    row_of(page, "spin-dynamics").locator("button.swatch[title='Blue']").click()
    page.wait_for_timeout(500)
    chips = page.locator("tr.paper .chip.project", has_text="spin-dynamics")
    bg, ink, _ = style_of(chips.first)
    assert bg == "rgb(43, 95, 142)" and ink == "rgb(255, 255, 255)", "white on a dark colour"
    row_of(page, "Next").locator("button.swatch[title='Light yellow']").click()
    page.wait_for_timeout(500)
    bg, ink, _ = style_of(page.locator("tr.paper .status.next").first)
    assert bg == "rgb(217, 195, 106)" and ink == "rgb(17, 20, 24)", "near-black on a light colour"
    db = json.loads((ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))
    assert db["colors"] == {"project:spin-dynamics": "#2b5f8e", "status:next": "#d9c36a"}
    assert "project:spin-dynamics" in (ui.app.root / "library.html").read_text(encoding="utf-8"), "read-only page too"
    # back to the default
    row_of(page, "spin-dynamics").locator("button", has_text="Default").click()
    page.wait_for_timeout(500)
    assert chips.first.get_attribute("style") is None
    page.reload()
    assert page.locator("tr.paper .status.next").first.get_attribute("style")
    assert not ui.errors


def test_bad_colours_refused(ui):
    assert ui.app.call("/api/set_color", {"kind": "topic", "name": "x", "color": "red"})[0] == 400
    assert ui.app.call("/api/set_color", {"kind": "status", "name": "nope", "color": "#000000"})[0] == 400
    assert ui.app.call("/api/set_color", {"kind": "folder", "name": "x", "color": "#000000"})[0] == 400
    status, out = ui.app.call("/api/set_color", {"kind": "topic", "name": " reviews ", "color": "#ABCDEF"})
    assert status == 200 and out["colors"] == {"topic:reviews": "#abcdef"}
