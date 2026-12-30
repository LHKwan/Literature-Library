"""library.json changed on another computer while the page is open."""
import json

import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def papers(ui):
    return [p for p in ui.app.call("/api/library")[1]["papers"] if p["state"] == "ok"]


def elsewhere(ui, change):
    """Another computer saves the library: ``change`` gets its database. It has another version than ours after that."""
    path = ui.app.root / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    change(db)
    db["saves"] = (db.get("saves", "") + " 0ther:1").strip()
    path.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def set_fields(rid, **fields):
    return lambda db: next(r for r in db["papers"] if r["id"] == rid).update(fields)


def look(page):
    """Come back to the page from another program."""
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")


def details(page, title):
    page.locator("tr.paper", has_text=title).first.click()
    page.locator("tr.details").wait_for()


@pytest.fixture
def first(ui):
    """A paper, after a first saving by this app (its library then says which version it is)."""
    p = papers(ui)[0]
    assert ui.app.call("/api/update", {"id": p["id"], "fields": {"starred": True}})[0] == 200
    return p


def test_it_is_shown_and_said(ui, first):
    page = ui.page
    elsewhere(ui, set_fields(first["id"], tags=["from-the-laptop"]))
    look(page)
    line = page.locator("#banner .arrived")
    line.wait_for()
    assert f"{first['key']} (topics)" in line.inner_text()
    assert page.locator("tr.paper", has_text="from-the-laptop").count() == 1
    line.locator("button", has_text="OK").click()
    assert page.locator("#banner").is_hidden()
    page.reload()
    page.locator("tr.paper").first.wait_for()
    assert page.locator("#banner").is_hidden()
    assert not ui.errors


def test_a_click_does_not_replace_what_came_in(ui, first):
    page = ui.page
    details(page, first["title"][:25])
    elsewhere(ui, set_fields(first["id"], tags=["from-the-laptop"]))
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    box = page.locator("tr.details input[aria-label='Add a topic']")
    box.fill("mine")
    box.press("Enter")   # at once, before the page has looked
    page.locator("tr.details .chip", has_text="from-the-laptop").wait_for()
    assert len(said) == 1 and "Not saved" in said[0] and "topics" in said[0]
    box = page.locator("tr.details input[aria-label='Add a topic']")
    box.fill("mine")
    box.press("Enter")
    page.wait_for_function("document.querySelectorAll('tr.details .chip').length && [...document.querySelectorAll('tr.details .chip')].some(c => /mine/.test(c.textContent))")
    page.wait_for_timeout(300)
    now = next(p for p in papers(ui) if p["id"] == first["id"])
    assert set(now["tags"]) == {"from-the-laptop", "mine"}
    assert [e for e in ui.errors if "409" not in e] == []


def test_a_change_to_something_else_goes_through(ui, first):
    elsewhere(ui, set_fields(first["id"], tags=["from-the-laptop"]))
    p = papers(ui)[1]
    page = ui.page
    page.locator("tr.paper", has_text=p["title"][:25]).first.locator("button.star, .star").first.click()
    page.wait_for_timeout(500)
    now = {q["id"]: q for q in papers(ui)}
    assert now[first["id"]]["tags"] == ["from-the-laptop"] and now[p["id"]]["starred"] != p["starred"]
    assert not list((ui.app.root / "library_tools").glob("library-*.json"))


def test_an_open_form_says_what_it_would_replace(ui, first):
    page = ui.page
    details(page, first["title"][:25])
    page.locator("tr.details button", has_text="Correct details").click()
    elsewhere(ui, set_fields(first["id"], year=1901))
    look(page)
    page.locator("#banner .arrived").wait_for(state="attached")
    said = []
    page.on("dialog", lambda d: (said.append(d.message), d.accept()))
    page.locator("#mbox input[aria-label='Volume']").fill("77")
    page.locator("#mbox button.primary", has_text="Save").click()
    page.wait_for_timeout(800)
    assert len(said) == 1 and "details" in said[0] and page.locator("#modal").is_visible()
    assert page.locator("#mbox input[aria-label='Volume']").input_value() == "77", "what was typed is kept"
    assert next(p for p in papers(ui) if p["id"] == first["id"])["year"] == 1901
    page.locator("#mbox button.primary", has_text="Save").click()
    page.locator("#modal").wait_for(state="hidden")
    assert next(p for p in papers(ui) if p["id"] == first["id"])["volume"] == "77"


def test_a_half_written_summary_stays_and_the_new_one_is_shown(ui, first):
    page = ui.page
    details(page, first["title"][:25])
    page.locator("tr.details button", has_text="summary").first.click()
    page.locator("tr.details textarea[data-keep^='summary:']").fill("My half")
    elsewhere(ui, set_fields(first["id"], summary="Theirs", summary_source="manual"))
    look(page)
    page.locator("tr.details .warn", has_text="Theirs").wait_for()
    assert page.locator("tr.details textarea[data-keep^='summary:']").input_value() == "My half"
    assert not ui.errors


def test_a_topic_being_typed_is_not_cut_off(ui, first):
    page = ui.page
    details(page, first["title"][:25])
    box = page.locator("tr.details input[aria-label='Add a topic']")
    box.fill("half a wo")
    elsewhere(ui, set_fields(first["id"], reading_status="read"))
    look(page)
    page.wait_for_timeout(700)
    assert box.input_value() == "half a wo"
    box.fill("")
    look(page)
    page.locator("#banner .arrived").wait_for()
    assert not ui.errors


def test_changes_on_both_sides_are_asked_about(ui, first):
    page = ui.page
    other = papers(ui)[1]
    before = (ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8")
    ui.app.call("/api/update", {"id": first["id"], "fields": {"tags": ["only-here"]}})
    (ui.app.root / "library_tools" / "library.json").write_text(before, encoding="utf-8")
    elsewhere(ui, set_fields(other["id"], tags=["only-there"]))
    look(page)
    page.locator("#banner .asks button").click()
    text = page.locator("#mbox .question").inner_text()
    assert "library-from-this-computer-" in text and first["key"] in text
    assert "Messages (1)" in page.locator("header").inner_text()
    assert not ui.errors
