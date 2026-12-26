"""In the browser: notes and PDFs changed by another program are shown, and both sides are kept."""
import signal

import pytest

from helpers import add_comments, read_saved
from test_outside import comments, noted
from test_ui_reader import LINE, TITLE, annotations, close_reader, highlight, open_reader, pdf_path

pytestmark = pytest.mark.browser
BOX = "tr.details .notes textarea"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1500, 950))


def note(ui):
    """The note file of the paper."""
    rec = next(r for r in ui.db().values() if r["title"].startswith(TITLE))
    return ui.app.root / "notes" / (rec["key"] + ".md")


def outside(path, old, new):
    """Another program replaces a piece of the note file."""
    text = read_saved(path)
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def details(ui, text=None):
    page = ui.page
    page.locator("tr.paper", has_text=TITLE).first.click()
    page.locator("tr.details .notes button", has_text="notes").first.click()
    if text is not None:
        page.fill(BOX, text)
        page.locator("tr.details .notes .hint", has_text="Saved ✓").wait_for()


def wait_file(ui, path, *parts):
    for _ in range(80):
        text = read_saved(path)
        if all(p in text for p in parts):
            return
        ui.page.wait_for_timeout(150)
    raise AssertionError(text)


def test_note_changed_before_it_is_opened(ui):
    path = note(ui)
    ui.app.call("/api/update", {"id": next(r["id"] for r in ui.db().values() if r["title"].startswith(TITLE)),
                                "fields": {"notes": "old words"}})
    ui.open()
    outside(path, "old words", "words from VS Code")
    details(ui)
    ui.page.wait_for_function("s => document.querySelector(s).value === 'words from VS Code'", arg=BOX)
    # and while it is open, without leaving the page
    outside(path, "from VS Code", "from VS Code, again")
    ui.page.wait_for_function("s => document.querySelector(s).value.endsWith('again')", arg=BOX, timeout=9000)
    assert not ui.errors


def test_changes_in_different_lines_are_joined(ui):
    page, path = ui.page, note(ui)
    details(ui, "first\n\nsecond\n\nthird")
    page.locator(BOX).press("End")
    page.keyboard.type(" and mine")
    outside(path, "first", "first, longer, from VS Code")
    wait_file(ui, path, "first, longer, from VS Code", "third and mine")
    assert page.locator("tr.details .conflict").is_hidden()
    page.keyboard.type("!")
    wait_file(ui, path, "third and mine!")
    assert not ui.errors


def test_the_same_line_asks_and_can_keep_both(ui):
    page, path = ui.page, note(ui)
    details(ui, "top\nshared\nend")
    page.fill(BOX, "top\nshared MINE\nend")
    outside(path, "shared", "shared THEIRS")
    page.locator("tr.details .conflict button", has_text="Keep both").click()
    wait_file(ui, path, "top\nshared MINE\n\n*From the other program:*\n\nshared THEIRS\nend")
    assert not [e for e in ui.errors if "409" not in e]


def test_pdf_changed_while_it_is_read(ui):
    page, path = ui.page, pdf_path(ui)
    open_reader(page)
    add_comments(path, {1: "from the laptop"})
    whole = path.read_bytes()
    page.locator("#toast", has_text="the new version is shown").wait_for(timeout=15000)
    page.wait_for_function("() => document.querySelector('#reader iframe').contentWindow.readerFile?.()")   # the page of the new version, which loads
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    highlight(page, frame, LINE)
    close_reader(page)
    assert comments(path) == ["from the laptop"]
    assert any(a["/Subtype"] == "/Highlight" for a in annotations(path))
    assert path.read_bytes().startswith(whole)
    assert len(list(path.parent.glob("*your highlights*"))) == 0 and not ui.errors


def test_pdf_changed_while_highlighting(ui):
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    page.route("**/api/pdf_state?*", lambda r: r.abort())   # the change comes just before saving
    whole = noted(path.read_bytes(), "from the laptop")
    path.write_bytes(whole)
    highlight(page, frame, LINE)
    page.locator("#toast", has_text="Both are kept").wait_for(timeout=15000)
    copy = path.with_name(path.stem + " (your highlights).pdf")
    assert path.read_bytes() == whole
    assert any(a["/Subtype"] == "/Highlight" for a in annotations(copy))
    # the reader goes on with the copy
    assert "your highlights" in page.locator("#reader .rhead select option:checked").inner_text()
    close_reader(page)
    assert path.read_bytes() == whole and len(list(path.parent.glob("*your highlights*"))) == 1


def test_an_old_tab_works_with_the_app_started_again(ui, start_app):
    page, path = ui.page, note(ui)
    details(ui, "before")
    port = ui.app.port
    ui.app.proc.send_signal(signal.SIGTERM)
    ui.app.proc.wait()
    page.fill(BOX, "typed while the app was stopped")
    page.wait_for_timeout(1500)
    for marker in ui.app.root.rglob(".app_port"):
        marker.unlink()
    again = start_app(ui.app.root)
    if again.port != port:
        page.route(f"http://127.0.0.1:{port}/**", lambda r: r.fulfill(
            response=r.fetch(url=r.request.url.replace(str(port), str(again.port)),
                             headers={**r.request.headers, "host": f"127.0.0.1:{again.port}", "cookie": again.cookie})))
    page.locator(BOX).press("End")
    page.keyboard.type(", and after")
    wait_file(ui, path, "typed while the app was stopped, and after")
