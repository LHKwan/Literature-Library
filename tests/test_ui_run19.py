"""What rounds 9 and 10 left open, in the browser: papers that wait, the conference filled in, titles in a pasted
list, a reference of a PDF added, the list by keyboard, and formulas in messages."""
import pytest

from helpers import text_pdf
from test_ui_entries import TEXT, box
from test_ui_marks import annotate, highlighted
from test_ui_reader_marks import open_first
from test_ui_reader_previews import page_one

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def test_a_paper_waits_to_be_added(ui):
    page = ui.page   # the tests have no network
    page.locator("header button", has_text="Add paper").click()
    page.fill(TEXT, "10.1111/waits")
    page.click("#mbox button.primary")
    line = page.locator("#banner .waiting")
    line.wait_for()
    assert "10.1111/waits" in line.inner_text() and page.locator("#modal").is_hidden(), "nothing to type again"
    assert "adds it by itself" in page.locator("#job .jnotice").inner_text()
    page.reload()
    line.locator("button", has_text="Try now").click()
    page.locator("#toast", has_text="No answer yet").wait_for()
    line.locator("button[aria-label^='Do not add']").click()
    line.wait_for(state="detached")
    assert not ui.app.call("/api/library")[1]["waiting"] and not ui.errors


def test_the_list_by_keyboard(ui):
    page = ui.page
    page.keyboard.press("/")
    page.keyboard.press("ArrowDown")
    at = lambda: page.evaluate("document.activeElement.textContent")  # noqa: E731
    titles = page.locator("#main a.title").all_inner_texts()
    assert at() == titles[0]
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowUp")
    assert at() == titles[1]
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    assert page.evaluate("document.activeElement.id") == "q"
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    page.locator("#reader.on").wait_for()
    assert not ui.errors


def test_the_conference_is_filled_in(ui):
    page = ui.page
    page.evaluate("""() => { const real = window.fetch; window.fetch = async (path, o) => { const r = await real(path, o);
        if (!String(path).startsWith('/api/library')) return r; const j = await r.json();
        Object.assign(j.papers[0], {doubts: ['cited as a preprint (Semantic Scholar: Conference on Learning)'],
          appeared: {kind: 'conference', journal: 'Conference on Learning', volume: '', pages: '', year: 2015, doi: ''}});
        window.which = j.papers[0].id; return new Response(JSON.stringify(j)); }; }""")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    ui.app.call("/api/update", {"id": next(iter(ui.db().values()))["id"], "fields": {"starred": True}})
    page.locator("header button", has_text="Rescan").click()
    row = page.locator("tr.paper", has=page.locator(".badge", has_text="check details")).first
    row.wait_for()
    row.locator("button", has_text="Details").click()
    page.locator("tr.details button", has_text="Fill in the conference").first.click()
    assert box(page, "Kind").input_value() == "conference" and box(page, "Proceedings").input_value() == "Conference on Learning"
    assert box(page, "Year").input_value() == "2015" and "the pages are missing" in page.locator("#mbox .warn").inner_text()
    page.click("#mbox button.primary")
    page.locator("#modal").wait_for(state="hidden")
    rec = ui.app.call("/api/library")[1]["papers"][0]
    assert rec["form"]["kind"] == "conference" and rec["locked"] and not ui.errors


def test_titles_in_a_pasted_list(ui):
    page, asked = ui.page, []
    meta = lambda who, doi: {"title": "Heat flow in one dimension", "authors": [{"given": "", "family": who}], "year": 2020, "doi": doi, "arxiv": "", "journal": "Heat"}  # noqa: E731
    choices = [{"meta": meta("Byron", "10.1111/1"), "url": "https://doi.org/10.1111/1", "existing": None}, {"meta": meta("Curie", "10.1111/2"), "url": "https://doi.org/10.1111/2", "existing": None}]
    item = {"text": "Heat flow in one dimension", "line": "Heat flow in one dimension", "section": "", "headings": ["Slow heat in chains"], "failed": "", "unknown": False, **choices[0],
            "urls": [choices[0]["url"]], "choices": choices}
    result = {"items": [item], "headings": [{"name": "Slow heat in chains", "slug": "slow-heat-in-chains", "tag": "slow-heat-in-chains", "kind": "topic"}], "sections": [], "unused": []}

    def job(route):
        asked.append(route.request.post_data_json)
        route.fulfill(json={"ok": True, "job": "list"})
    page.route("**/api/job", job)
    page.route("**/api/job/list", lambda r: r.fulfill(json={"state": "done", "log": [], "error": "", "notice": "", "result": result}))
    page.locator("header button", has_text="Import").click()
    page.fill("#mbox textarea", "x")
    page.click("#mbox button.primary")
    page.locator("#mbox .badge", has_text="found by its title").wait_for()
    page.locator("#mbox select[aria-label='Which paper']").select_option("1")
    page.locator("#mbox tr", has_text="Slow heat in chains").locator("select").first.select_option("paper")
    page.wait_for_function("document.querySelector('#mbox .badge.warn')")
    assert asked[1]["titles"] == ["Slow heat in chains"] and len(asked[1]["known"]["title:Heat flow in one dimension"]) == 2
    page.locator("#mbox select[aria-label='Which paper']").select_option("1")
    page.click("#mbox button.primary")
    page.wait_for_timeout(300)
    assert asked[2]["items"][0]["meta"]["doi"] == "10.1111/2" and asked[2]["items"][0]["url"] == "https://doi.org/10.1111/2" and not ui.errors


@pytest.mark.parametrize("line, typed", [
    ("[2] B. Curie, Heat flow in one dimension, Phys. Rev. B 2, 2 (2021).", "B. Curie, Heat flow in one dimension, Phys. Rev. B 2, 2 (2021)."),
    ("[2] B. Curie, Heat flow, Phys. Rev. B 2, 2 (2021), arXiv:2101.00001.", "2101.00001"), ("[2] B. Curie, Heat flow (2021), doi:10.1000/heat.2.", "10.1000/heat.2")])
def test_a_reference_is_added(library, start_app, open_page, line, typed):
    text_pdf(library / "papers" / "plain.pdf", [page_one("[2]"), ["References", "[1] A. Author, First paper, Phys. Rev. B 1, 1 (2020).", line, "[3] C. Author, Third, Phys. Rev. B 3, 3 (2022)."]])
    ui = open_page(start_app(library), viewport=(1400, 900))
    page = ui.page
    frame, fr = open_first(page)
    link = frame.locator(".libraryGuessed a").first
    link.wait_for(state="attached", timeout=15000)
    link.hover()
    add = frame.locator("#libraryPreview button", has_text="Add to library")
    add.wait_for(timeout=10000)
    at = add.bounding_box()
    page.mouse.move(at["x"] + 8, at["y"] + 8, steps=6)
    page.wait_for_timeout(600)
    add.click()
    assert page.locator(TEXT).input_value() == typed and page.locator("#mbox").is_visible() and not ui.errors


def test_search_by_isbn(ui):
    ui.app.call("/api/new_entry", {"fields": {"kind": "book", "title": "Learning machines", "authors": "Jane Doe", "year": "2000", "isbn": "0-521-63503-9"}})
    page = ui.page
    page.reload()
    for typed in ("0-521-63503-9", "9780521635035", "978-0-521-63503-5", "0521635039"):
        page.fill("#q", typed)
        page.wait_for_function("document.querySelectorAll('tr.paper').length === 1")
        assert "Learning machines" in page.locator("tr.paper").inner_text()
    page.fill("#q", "978-0-521-63503-4")
    page.wait_for_function("document.querySelectorAll('tr.paper').length === 0")


def test_a_highlighted_line_with_joined_letters_is_quoted_whole(library, start_app, open_page):
    """fi and fl are one letter in many papers: such a line was left out of the quote."""
    path = library / "papers" / "joined.pdf"
    text_pdf(path, [["Before the mark", "The speed has a \xaexed length and", "the \xafow is con\xaened to one side", "After the mark"] + ["Filler"] * 9])   # as in the standard encoding of a font
    annotate(path, [(0, highlighted([1, 2]))])
    ui = open_page(start_app(library), viewport=(1500, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator(".marks button", has_text="Highlights and comments (1)").click(timeout=30000)
    assert "The speed has a fixed length and the flow is confined to one side" in ui.page.locator(".mark").first.inner_text()


def test_a_long_task_has_a_bar(ui):
    page = ui.page
    job = {"id": "x", "state": "running", "log": [], "error": "", "notice": "", "progress": {"done": 4, "total": 10, "what": "identifying new PDFs"}}
    page.route("**/api/job/*", lambda r: r.fulfill(json=job))
    page.locator("header button", has_text="Rescan").click()
    bar = page.locator("#job progress")
    bar.wait_for()
    assert bar.evaluate("b => [b.value, b.max]") == [3, 10] and "4 of 10 (identifying new PDFs)" in page.locator("#job").inner_text()
    job["progress"] = None
    bar.wait_for(state="hidden")
    page.unroute("**/api/job/*")
    assert not ui.errors
