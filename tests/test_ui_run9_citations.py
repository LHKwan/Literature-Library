"""In the browser: the form *Correct details*, after the second round of test users of 25 December 2026."""
import pytest

from test_ui_citations import cited, ui  # noqa: F401

pytestmark = pytest.mark.browser


def correct(page, kind=None):
    """Open the form of the article, and choose another kind."""
    page.locator("tr.details button", has_text="Correct details").click()
    if kind:
        page.locator("#mbox select").first.select_option(kind)
        return
    chosen = page.locator("#mbox select").first.input_value()
    page.keyboard.press("Escape")
    return chosen


def test_an_article_becomes_a_preprint_and_a_chapter(ui, cited):  # noqa: F811
    page, bib = ui.page, cited / "library.bib"
    page.fill("#q", "Diffusive relaxation")
    page.locator("tr.paper").first.locator("div.more button", has_text="Details").click()
    correct(page, "preprint")
    page.locator("#mbox button", has_text="Save").click()
    page.locator("#mbox").wait_for(state="hidden")
    page.locator("tr.details", has_text="Locked").wait_for()
    assert correct(page) == "preprint"
    assert "@misc{Example2024," in bib.read_text(encoding="utf-8")
    correct(page, "chapter")
    page.locator("#mbox").get_by_label("Volume").fill("")   # the article's volume can be seen and taken out
    page.locator("#mbox button", has_text="Save").click()
    page.locator("#mbox").wait_for(state="hidden")
    entry = bib.read_text(encoding="utf-8").partition("{Example2024,")[2].partition("\n}")[0]
    assert "volume" not in entry
    assert ui.errors == []
