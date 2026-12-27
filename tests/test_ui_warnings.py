"""Browser tests: warnings on a task's card, the list of messages, PDFs without text, and mistakes of the page."""
import json

import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser


def test_warnings_stay_and_are_listed(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    assert page.get_by_role("button", name="Messages (").count() == 0
    text_pdf(demo_library / "papers" / "scan0001.pdf", [[]])
    page.get_by_role("button", name="Rescan folder").click()
    card = page.locator(".jobcard .jwarn")
    card.get_by_text("it has no text (a scan?)").wait_for()
    page.wait_for_timeout(4500)
    assert card.is_visible(), "it stays until it is closed"
    page.get_by_role("button", name="Messages (").click()
    box = page.locator("#mbox .messages")
    box.get_by_text("scan0001.pdf: it has no text").wait_for()
    assert box.locator(".message.new").count() == box.locator(".message").count() > 0
    page.keyboard.press("Escape")
    assert page.get_by_role("button", name="Messages (").count() == 0
    page.reload()
    page.locator("tr.paper").first.wait_for()
    assert page.get_by_role("button", name="Messages (").count() == 0, "seen"
    page.get_by_role("button", name="Settings").click()
    page.locator("#mbox").get_by_role("button", name="Messages").click()
    box.locator(".message").first.wait_for()
    assert box.locator(".message.new").count() == 0 and not ui.errors


def test_what_the_app_did_by_itself(demo_library, start_app, open_page):
    (demo_library / "library_tools" / "messages.json").write_text(json.dumps({"seen": 0, "last": 2, "messages": [
        {"id": 1, "at": "2026-12-27 10:00", "text": "a.pdf was renamed to b.pdf", "warn": False}, {"id": 2, "at": "2026-12-27 10:01", "text": "<b>no</b> answer", "warn": True}]}))
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.get_by_role("button", name="Messages (1)").click()
    lines = page.locator("#mbox .message")
    lines.first.wait_for()
    assert lines.count() == 1 and "<b>no</b> answer" in lines.inner_text()
    page.locator("#mbox .toggle input").check()
    assert lines.count() == 2 and "renamed" in lines.nth(1).inner_text() and not ui.errors


def test_a_pdf_without_text(library, start_app, open_page):
    text_pdf(library / "papers" / "scan0001.pdf", [[]])
    text_pdf(library / "papers" / "words.pdf", [["Spin chains with long tails and other words of a page"] * 5])
    ui = open_page(start_app(library))
    page = ui.page
    page.locator("tr.paper", has_text="scan0001").first.click()
    page.locator("tr.details .badge", has_text="no readable text").wait_for()
    assert "null" not in page.locator("tr.details").inner_text()
    page.select_option("#field", "fulltext")
    page.fill("#q", "chains")
    page.locator("#unsearched", has_text="One PDF could not be searched").wait_for()
    assert page.locator("tr.paper").count() == 1 and not ui.errors


def test_a_mistake_of_the_page_is_said(demo_library, start_app, open_page):
    app = start_app(demo_library)
    ui = open_page(app)
    ui.page.evaluate("setTimeout(() => { throw new Error('broken button'); }, 0)")
    ui.page.locator("#toast", has_text="Something in the page went wrong").wait_for()
    ui.pause(300)
    assert any("broken button" in m["text"] for m in app.call("/api/messages")[1]["messages"])
    ui.errors.clear()


def test_every_pdf_renamed_is_asked_first(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.get_by_role("button", name="Settings").click()
    choice = page.locator("#mbox select", has_text="for every PDF")
    choice.select_option("all")
    ui.pause(300)
    assert any("Your names are not kept" in m for m in ui.dialogs) and not ui.errors
