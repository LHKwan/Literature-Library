"""The points of the check run in the browser: the question before a number changes a paper, captions
with brackets, prices, one question at Quit, and notes typed while the app is stopped."""
import pytest

from helpers import read_saved
from test_ui_keeptext import edit_notes, file, make_conflict, saved

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def test_the_question_before_a_number_changes_a_paper(ui):
    page = ui.page
    page.locator("tr.paper", has_text="Diffusive").first.click()
    page.locator("tr.details summary", has_text="Wrong paper?").click()
    page.locator("tr.details input[placeholder^='DOI']").fill("10.1038/nature14156")
    page.route("**/api/update", lambda r: r.fulfill(json={"ok": True, "job": "x"}))
    page.route("**/api/job/*", lambda r: r.fulfill(json={"id": "x", "state": "done", "log": [], "error": "", "notice": "", "progress": None,
        "result": {"other": {"title": "Mitochondrial DNA", "authors": "A. Beta", "year": 2015, "venue": "Nature"}}}))
    sent = []
    page.on("request", lambda r: sent.append(r.post_data_json) if r.url.endswith("/api/update") else None)
    page.locator("tr.details button", has_text="Look it up").click()
    box = page.locator("#mbox", has_text="Is this the right paper?")
    box.wait_for()
    assert "Mitochondrial DNA" in box.inner_text()
    page.locator("#mbox button", has_text="Change nothing").click()
    assert len(sent) == 1
    page.locator("tr.details button", has_text="Look it up").click()
    page.locator("#mbox button", has_text="It is this paper").click()
    page.wait_for_timeout(300)
    assert sent[-1]["merge"] is True and not ui.errors


def test_captions_and_prices(ui):
    box = edit_notes(ui)
    box.fill("![from Ref. [3]](images/x.png)\n\nit costs $5 and $6. I owe 100$. But $2x + 3$ and $5 \\times 6$ and $n$ are maths.")
    note = ui.page.locator("tr.details .notes .rendered")
    note.locator(".caption", has_text="from Ref. [3]").wait_for()
    note.locator("mjx-container").nth(2).wait_for(timeout=15000)
    assert note.locator("mjx-container").count() == 3
    assert "I owe 100$" in note.inner_text()


def test_quit_asks_once_about_text_that_is_lost(ui):
    make_conflict(ui)
    ui.page.click("header button:has-text('Quit')")
    ui.page.locator(".stopped").wait_for()
    assert len(ui.dialogs) == 1 and "then lost" in ui.dialogs[0]


def test_notes_typed_while_the_app_is_stopped(ui):
    page, state = ui.page, {"down": True}
    box = edit_notes(ui)
    page.route("**/api/**", lambda r: r.abort() if state["down"] else r.continue_())
    box.fill("typed while it was stopped")
    page.locator("tr.details .hint", has_text="Not saved: the app is not running").wait_for()
    state["down"] = False
    page.locator("tr.details .hint", has_text="Saved").first.wait_for(timeout=9000)
    saved(ui, "typed while it was stopped")
    assert file(ui).exists()


@pytest.mark.parametrize("reply, kept", [
    ("Sure, here it is:\n\n> A new method.\n\nWant a shorter one?", "A new method."),
    ("Here is the summary:\n---\nA new method.\n---\nHope this helps.", "A new method."),
    ("A new method. ---", "A new method."),
    ("A new method for those who want a theory. Does it hold?", "A new method for those who want a theory. Does it hold?")])
def test_more_chatter_around_a_summary(ui, reply, kept):
    ui.app.call("/api/ai", {"provider": "chat"})
    page = ui.open()
    page.locator("tr.paper", has_text="Notes on discrete phase spaces").click()
    page.locator("tr.details button", has_text="Summarize with claude.ai").click()
    page.locator("#mbox textarea").fill(reply)
    page.wait_for_timeout(400)
    page.locator("#mbox button.primary").click()
    page.wait_for_selector("#modal", state="hidden")
    assert kept in [r["summary"] for r in ui.db().values()]


def test_two_pdfs_swap_names_while_one_is_open(ui):
    """The reader goes on with the right PDF, and highlights go into it."""
    from test_ui_reader import LINE, annotations, highlight, open_reader, pdf_path
    page = ui.page
    frame = open_reader(page)
    mine = pdf_path(ui)
    other = next(p for p in sorted((ui.app.root / "papers").rglob("*.pdf")) if p != mine)
    content = {mine: mine.read_bytes(), other: other.read_bytes()}
    mine.rename(mine.with_suffix(".tmp"))
    other.rename(mine)
    mine.with_suffix(".tmp").rename(other)
    page.wait_for_function("name => { const f = document.querySelector('#reader iframe'); return f && "
                           "new URL(f.contentWindow.location.href).searchParams.get('name') === name; }", arg=other.name, timeout=15000)
    page.wait_for_timeout(1500)
    frame.locator(".textLayer span", has_text=LINE).first.wait_for()
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    for _ in range(60):
        if read_saved(other, binary=True) != content[mine]:
            break
        page.wait_for_timeout(200)
    assert other.read_bytes().startswith(content[mine]) and annotations(other)
    assert mine.read_bytes() == content[other]
    assert not ui.errors
