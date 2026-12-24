"""Browser tests of the arXiv watch: its dialog, and the tab with the papers found."""
import datetime as dt
import json

import pytest

pytestmark = pytest.mark.browser

WISH = {"categories": ["quant-ph"], "words": ["spin liquid"], "authors": ["Ann Other"]}


def paper(title, number, **more):
    return {number: {"title": title, "authors": "A. Other", "authors_full": "Ann Other", "abstract": "We study $x^2$ and more. " * 30,
                     "category": "quant-ph", "submitted": "2026-12-20", "why": ["spin liquid"], **more}}


@pytest.fixture
def watching(demo_library):
    """The demo library with the watch on and three papers found today."""
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**db, "arxiv_watch": {"on": True, **WISH}}), encoding="utf-8")
    found = {**paper("A spin liquid", "2612.00001"), **paper("Another one", "2612.00002"), **paper("A third", "2612.00003")}
    kept = demo_library / "library_tools" / "cache" / "arxiv-watch.json"
    kept.parent.mkdir(exist_ok=True)
    kept.write_text(json.dumps({"asked": dt.date.today().isoformat(), "for": WISH, "more": False, "papers": found}), encoding="utf-8")
    return demo_library


def tab(page):
    return page.locator("#tabs button", has_text="arXiv")


def test_set_up_in_settings(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    assert tab(page).count() == 0, "off by default"
    page.locator("#appbuttons button", has_text="Settings").click()
    page.locator("#mbox button", has_text="Set up").click()
    box = page.locator("#mbox")
    box.locator("button", has_text="Turn on").click()
    box.locator("text=at least one keyword or author").wait_for()
    box.locator("textarea").first.fill("spin liquid\ntensor network")
    box.locator("input[type=text]").fill("quantph")
    box.locator("button", has_text="Turn on").click()
    box.locator("text=arXiv has no category").wait_for()
    assert box.locator("textarea").first.input_value() == "spin liquid\ntensor network", "what was typed stays"
    box.locator("input[type=text]").fill("Quant-ph")
    box.locator("button", has_text="Turn on").click()
    page.locator("#main", has_text="2 keywords, 0 authors, in quant-ph").wait_for()
    assert page.locator(".jobcard").count() == 0, "offline: arXiv is not asked"
    page.locator("#main button", has_text="Change").click()
    page.locator("#mbox button", has_text="Turn off").click()
    page.locator("tr.paper").first.wait_for()
    assert tab(page).count() == 0 and ui.errors == []


def test_dismiss_and_put_back(watching, start_app, open_page):
    ui = open_page(start_app(watching))
    page = ui.page
    assert "3" in tab(page).inner_text()
    tab(page).click()
    cards = page.locator("#main .card")
    assert cards.count() == 3 and "found by: spin liquid" in cards.first.inner_text()
    text = cards.first.locator(".summary")
    low = text.bounding_box()["height"]
    text.click()
    assert text.bounding_box()["height"] > low + 10, "a click shows the whole abstract"
    cards.filter(has_text="Another one").locator("button", has_text="Dismiss").click()
    page.locator("summary", has_text="Dismissed (1)").click()
    assert cards.count() == 2 and "2" in tab(page).inner_text()
    page.locator("button", has_text="Put back").click()
    page.wait_for_timeout(200)
    assert cards.count() == 3
    page.locator("button", has_text="Dismiss all 3").click()
    page.locator("text=No new papers for now.").wait_for()
    assert len(ui.db()) == 6 and ui.errors == []


def test_add_opens_the_usual_dialog(watching, start_app, open_page):
    ui = open_page(start_app(watching))
    tab(ui.page).click()
    ui.page.locator("#main .card", has_text="A third").locator("button", has_text="Add").click()
    assert ui.page.locator("#mbox input[type=text]").first.input_value() == "2612.00003"
