"""What the third full round after the jumps between quotes and highlights found, on the page."""
import pytest

from helpers import text_pdf
from test_ui_files import SI_LINES, TITLE
from test_ui_jumps import dark, highlighted, on_page, shown_in_pdf
from test_ui_marks import annotate

pytestmark = pytest.mark.browser


def test_a_quote_finds_its_supplement_under_a_new_name(demo_library, start_app, open_page):
    """The supplement was renamed in the file manager: its quotes still lead to its highlights."""
    path = text_pdf(demo_library / "papers" / "spin-dynamics" / "supp.pdf", [SI_LINES])
    annotate(path, [(0, highlighted([4]))])
    ui = open_page(start_app(demo_library), viewport=(1500, 900))
    page = ui.page
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.locator("#reader .rhead select").select_option("1")
    page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=30000)
    page.locator("#reader .rendered blockquote").wait_for()
    page.locator("#toast", has_text="Copied into your notes").wait_for()
    si = next(f for p in ui.db().values() if p["title"].startswith(TITLE) for f in p["files"] if f.get("role") == "si")
    folder = demo_library / "papers" / "spin-dynamics"
    page.locator("#reader button", has_text="← Library").click()
    (folder / si["name"]).rename(folder / "SI lindblad.pdf")
    page.locator("header button", has_text="Rescan folder").click()
    for _ in range(60):
        page.wait_for_timeout(250)
        if any(f["name"] == "SI lindblad.pdf" for p in ui.db().values() for f in p["files"]):
            break
    page.wait_for_timeout(1500)
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.locator("#reader .rendered blockquote").dblclick()
    page.wait_for_function("() => location.hash.includes('file=1')")
    shown_in_pdf(page, 1)
    dark(page)
    on_page(page, 1, 100, 733)
    assert not ui.errors
