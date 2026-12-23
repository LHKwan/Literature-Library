"""The questions about changes made outside the app, on the page."""
import pytest

from helpers import text_pdf
from test_ui_reader import open_reader, pdf_path

pytestmark = pytest.mark.browser
OTHER = [["Skyrmions in a Thin Film"] + ["skyrmion crystal chiral magnet film current driven motion pinning"] * 6]


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library), viewport=(1400, 900))


def rescan(page):
    page.click("header button:has-text('Rescan folder')")
    page.locator(".jobcard.done", has_text="Rescanned").last.wait_for(timeout=30000)


def test_another_paper_under_an_old_name(ui):
    page, path = ui.page, pdf_path(ui)
    text_pdf(path, OTHER)
    rescan(page)
    banner = page.locator("#banner")
    assert "1 change made outside the app needs your answer" in banner.inner_text()
    banner.locator("button", has_text="Look").click()
    box = page.locator("#mbox .question")
    assert "Skyrmions in a Thin Film" in box.inner_text()
    box.locator("button", has_text="It is another paper").click()
    page.locator(".jobcard.done", has_text="The PDF is with").wait_for(timeout=30000)
    assert page.locator("#banner").is_hidden() and page.locator("#modal").is_hidden()
    assert page.locator("tr.paper", has_text="Skyrmions").count() == 1
    assert "1" in page.locator(".tab", has_text="Removed").inner_text()
    assert not ui.errors


def test_told_in_the_reader(ui):
    page, path = ui.page, pdf_path(ui)
    open_reader(page)
    text_pdf(path, OTHER)
    page.locator("#toast.show", has_text="seems to hold another paper").wait_for(timeout=15000)
    assert not ui.errors


def test_a_renamed_note_and_a_moved_file(ui):
    page, root = ui.page, ui.app.root
    note = next((root / "notes").glob("*.md"))
    text = note.read_text(encoding="utf-8")
    note.rename(note.with_name("thoughts.md"))
    path = pdf_path(ui)
    path.rename(path.with_name("diffusive (read).pdf"))
    rescan(page)
    assert "1 moved or renamed" in page.locator(".jobcard.done").last.inner_text()
    page.locator("#banner button", has_text="Look").click()
    page.locator("#mbox button", has_text="Use it as the notes again").click()
    page.locator("#modal").wait_for(state="hidden")
    assert note.read_text(encoding="utf-8") == text and page.locator("#banner").is_hidden()
    assert not ui.errors


def test_changes_found_at_the_start_are_told_once(demo_library, start_app, open_page):
    first = start_app(demo_library)
    first.stop()
    path = next((demo_library / "papers" / "spin-dynamics").glob("Example2024_Diffusive*.pdf"))
    path.rename(path.with_name("mine.pdf"))
    ui = open_page(start_app(demo_library))
    line = ui.page.locator("#banner .found-changes")
    line.wait_for()
    assert "1 moved or renamed" in line.inner_text()
    line.locator("button", has_text="OK").click()
    ui.page.wait_for_timeout(300)
    ui.page.reload()
    ui.page.locator("tr.paper").first.wait_for()
    assert ui.page.locator("#banner").is_hidden() and not ui.errors
