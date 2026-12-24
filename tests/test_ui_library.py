"""Browser tests of the library page (Playwright): list, details, notes, filters, tabs."""
import shutil
import time

import pytest

from helpers import read_saved

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def row(page, text):
    return page.locator("tr.paper", has_text=text)


def wait_job(page):
    page.wait_for_function(
        "() => /done|Rescanned|did not work/.test(document.querySelector('#job').innerText)", timeout=60000)


def wait_saved(ui, check, key="Example2024b", timeout=10):
    """Wait until the record ``key`` in library.json passes ``check``."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if check(ui.db()[key]):
                return
        except (ValueError, KeyError):  # file being rewritten
            pass
        time.sleep(0.2)
    raise AssertionError(f"{key} not saved as expected: {ui.db().get(key)}")


def test_list_shows_demo_papers(ui):
    assert ui.page.inner_text("#count") == "6 papers"
    assert not ui.errors


def test_star_status_topic_and_notes_persist(ui):
    page = ui.page
    title = "A second look at classical trajectories"
    # Wait for each save: the page redraws after it, and a person is slower than this.
    row(page, title).locator("button.star").click()
    wait_saved(ui, lambda rec: rec["starred"])
    row(page, title).click()
    page.locator("tr.details .seg button", has_text="Reading").click()
    wait_saved(ui, lambda rec: rec["reading_status"] == "reading")
    page.wait_for_timeout(300)
    topic = page.locator("tr.details input[placeholder='add topic…']")
    topic.fill("hydrodynamics")
    topic.press("Enter")
    wait_saved(ui, lambda rec: "hydrodynamics" in rec["tags"] and rec["starred"]
               and rec["reading_status"] == "reading")
    page.locator("tr.details button", has_text="Add notes").click()
    page.locator("tr.details textarea").fill("List note with $x^2$ and <script>alert(1)</script>")
    page.wait_for_timeout(1600)
    page.locator("tr.details button", has_text="Hide typing box").click()
    page.wait_for_timeout(600)
    note = ui.app.root / "notes" / "Example2024b.md"
    assert note.exists() and "List note" in read_saved(note)
    assert not ui.dialogs, "the <script> in a note is not run"
    page.reload()
    page.wait_for_selector("tr.paper")
    text = row(page, title).inner_text()
    assert "Reading" in text and "hydrodynamics" in text and "has notes" in text and "★" in text
    rec = ui.db()["Example2024b"]
    assert rec["starred"] and rec["reading_status"] == "reading" and "hydrodynamics" in rec["tags"]
    assert not ui.errors


def test_note_edited_outside_appears_on_focus(ui):
    page = ui.page
    note = ui.app.root / "notes" / "Example2024.md"
    row(page, "Diffusive relaxation").click()
    time.sleep(1.1)
    note.write_text("---\npaper: Example2024\n---\n\nEdited outside.\n", encoding="utf-8")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(800)
    assert "Edited outside" in page.inner_text("tr.details .rendered")


def test_filters_and_search(ui):
    page = ui.page
    page.select_option("#f-project", "to-learn")
    assert page.inner_text("#count") == "3 of 6 papers"
    page.click("#clear")
    assert page.inner_text("#count") == "6 papers"
    page.select_option("#field", "text")
    page.fill("#q", "KPZ scaling")  # only in the notes of Example2024
    page.wait_for_timeout(300)
    assert page.inner_text("#count") == "1 of 6 papers"
    page.fill("#q", "")
    page.select_option("#field", "all")
    page.fill("#q", "dummy")      # author
    page.wait_for_timeout(300)
    assert page.inner_text("#count") == "1 of 6 papers"


def test_removed_tab_after_pdf_disappears_and_returns(ui, tmp_path):
    page = ui.page
    pdf = next((ui.app.root / "papers" / "to-learn").glob("Mock2022*.pdf"))
    shutil.move(pdf, tmp_path / "away.pdf")
    page.click("text=Rescan folder")
    wait_job(page)
    page.wait_for_timeout(800)
    assert "Removed1" in page.inner_text("#tabs").replace("\n", "").replace(" ", "")
    shutil.move(tmp_path / "away.pdf", pdf)
    page.evaluate("document.querySelectorAll('#job .jobcard.done').forEach(c => c.remove())")   # only the next one counts
    page.click("text=Rescan folder")
    wait_job(page)
    page.wait_for_timeout(800)
    assert "Removed0" in page.inner_text("#tabs").replace("\n", "").replace(" ", "")


def test_copy_bibtex_of_shown(ui):
    page = ui.page
    page.select_option("#f-project", "spin-dynamics")
    assert page.locator("#copyall").count() == 0, "the tick boxes do this now"
    page.click("#selall")
    page.click("#selbar button:has-text('Copy BibTeX')")
    page.wait_for_timeout(300)
    bib = ui.clipboard()
    assert bib.count("@") == 3 and "{Example2024," in bib and "{Dummy2025," not in bib


def test_static_page_is_read_only(ui):
    page = ui.page
    page.goto((ui.app.root / "library.html").as_uri())
    page.wait_for_selector("tr.paper")
    assert page.locator("text=+ Add paper").count() == 0
    assert "Read-only" in page.inner_text("#banner")
    row(page, "Diffusive relaxation").click()
    assert "Key result" in page.inner_text("tr.details")


def test_hover_preview_is_sharp(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), scale=1.5)
    page = ui.page
    page.locator("tr.paper a.title", has_text="Diffusive relaxation").hover()
    page.wait_for_function("() => { const i = document.querySelector('#pop img');"
                           " return i && i.complete && i.naturalWidth > 0; }", timeout=10000)
    natural, shown = page.evaluate("(() => { const i = document.querySelector('#pop img');"
                                   " return [i.naturalWidth, i.clientWidth]; })()")
    assert natural >= 1.5 * shown
    box = page.locator("#pop").bounding_box()
    assert box["y"] >= 0 and box["y"] + box["height"] <= 920, "preview fits in the window"


def test_long_summary_shows_three_lines_until_more(ui):
    page = ui.page
    long = "A long summary sentence about spin chains and phase space. " * 12
    db = ui.db()
    key = "Example2024b"
    rid = db[key]["id"]
    ui.app.call("/api/update", {"id": rid, "fields": {"summary": long}})
    page.reload()
    target = row(page, db[key]["title"][:30])
    summary = target.locator("p.summary")
    line = float(page.evaluate("getComputedStyle(document.querySelector('p.summary')).lineHeight").replace("px", ""))
    assert summary.bounding_box()["height"] <= 3.5 * line, "three lines at most"
    target.locator("button.summore", has_text="more").click()
    assert summary.bounding_box()["height"] > 4 * line, "the whole summary after 'more'"
    target.locator("button.summore", has_text="less").click()
    assert summary.bounding_box()["height"] <= 3.5 * line
    # short summaries have no button
    assert page.locator("tr.paper button.summore").count() == 1
    assert not ui.errors


def test_details_keep_the_place_on_the_page(ui):
    page = ui.page
    page.set_viewport_size({"width": 1200, "height": 500})
    target = row(page, "Diffusive relaxation")
    target.scroll_into_view_if_needed()
    # the row ends at 320 of 500 pixels, whatever the fonts: its details open in plain view
    target.evaluate("r => window.scrollBy(0, r.getBoundingClientRect().bottom - 320)")
    assert abs(target.evaluate("r => r.getBoundingClientRect().bottom") - 320) < 2
    y = page.evaluate("window.scrollY")
    assert y > 50, "the page must be scrolled for this test to mean anything"
    target.locator("text=Details, notes & tags").click()
    page.wait_for_selector("tr.details")
    page.wait_for_timeout(700)                  # a smooth scroll would show by now
    assert abs(page.evaluate("window.scrollY") - y) < 5, "opening details keeps the place"
    page.locator("tr.paper", has_text="Diffusive relaxation").locator("text=Hide details").click()
    page.wait_for_function("() => !document.querySelector('tr.details')")
    assert abs(page.evaluate("window.scrollY") - y) < 5, "hiding details keeps the place"
    assert not ui.errors


def test_library_name_from_settings(ui):
    page = ui.page
    page.click("header button:has-text('Settings')")
    name = page.locator("#mbox input[type=text]").first
    name.fill("Spin papers")
    name.press("Enter")
    page.wait_for_function("() => document.title === 'Spin papers'")
    assert page.inner_text("header h1") == "Spin papers"
    page.reload()
    assert page.title() == "Spin papers"
    assert not ui.errors


def test_tab_has_an_icon(ui):
    href = ui.page.get_attribute("link[rel=icon]", "href")
    assert href.startswith("data:image/svg+xml,")


def test_notes_typed_during_a_rescan_are_kept(ui):
    """Found by the test users: notes typed while the app was busy rescanning stayed at
    "Saving…", then the redrawn page showed "No notes yet" and nothing was saved."""
    page = ui.page
    title = "A second look at classical trajectories"
    busy = {"on": True}

    def answer(route):
        if busy["on"]:
            route.fulfill(status=409, content_type="application/json",
                          body='{"error": "Please wait: the app is busy with Rescanning"}')
        else:
            route.continue_()
    page.route("**/api/update", answer)
    row(page, title).click()
    page.locator("tr.details button", has_text="Add notes").click()
    page.locator("tr.details textarea").fill("Typed while the app was busy")
    page.wait_for_timeout(1500)
    assert "Waiting" in page.locator("tr.details .notes .hint").first.inner_text()
    page.click("text=Rescan folder")      # the page is redrawn when the rescan ends
    wait_job(page)
    page.wait_for_timeout(800)
    assert page.locator("tr.details textarea").input_value() == "Typed while the app was busy"
    busy["on"] = False
    note = ui.app.root / "notes" / "Example2024b.md"
    for _ in range(50):          # page waits, not sleeps: the route answers only during them
        if note.exists():
            break
        page.wait_for_timeout(200)
    assert "Typed while the app was busy" in read_saved(note)
    assert not ui.errors


def test_escape_in_write_a_summary_neither_saves_nor_loses_the_text(ui):
    """Found by test users: Esc threw a typed summary away; later it saved, which surprised."""
    page = ui.page
    title = "A second look at classical trajectories"
    row(page, title).click()
    page.locator("tr.details button", has_text="Write a summary").click()
    page.locator("tr.details textarea").fill("My own summary with $x^2$.")
    page.keyboard.press("Escape")
    page.locator("#toast", has_text="Not saved").wait_for()
    assert page.locator("tr.details .editor, tr.details textarea").count() == 0
    assert not any(r.get("summary") == "My own summary with $x^2$." for r in ui.db().values())
    page.locator("tr.details button", has_text="Write a summary").click()
    assert page.locator("tr.details textarea").input_value() == "My own summary with $x^2$."
    page.keyboard.press("Control+Enter")
    wait_saved(ui, lambda rec: rec.get("summary") == "My own summary with $x^2$.")
    assert not ui.errors
