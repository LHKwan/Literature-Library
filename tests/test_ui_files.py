"""Browser tests of a paper's files: supplementary material kept with its paper."""
import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation in a toy spin chain"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    """The demo library with a supplement of one paper dropped into the folder."""
    text_pdf(demo_library / "papers" / "spin-dynamics" / "supp.pdf",
             [["Supplemental Material for", TITLE, "S1. Derivations"]])
    return open_page(start_app(demo_library))


def row(page):
    return page.locator("tr.paper", has_text=TITLE)


def dup_count(page):
    return int(page.locator(".tab", has_text="Duplicates").locator(".n").inner_text())


def test_supplement_kept_with_its_paper(ui):
    page = ui.page
    assert row(page).locator(".badge", has_text="+ SI").count() == 1
    assert row(page).locator(".badge", has_text="PDFs").count() == 0
    assert dup_count(page) == 0, "not a duplicate"
    names = [f["name"] for f in ui.db()["Example2024"]["files"]]
    assert "Example2024_Diffusive_Relaxation_Toy_Spin_Chain_SI.pdf" in names
    row(page).click()
    details = page.locator("tr.details")
    assert details.locator(".lbl", has_text="Files").count() == 1
    assert details.locator(".file", has_text="_SI.pdf").locator(".badge", has_text="supplementary").count() == 1
    assert not ui.errors


def test_mark_main_then_supplementary_again(ui):
    page = ui.page
    row(page).click()
    page.locator("tr.details .file", has_text="_SI.pdf").locator("button", has_text="Mark as main PDF").click()
    page.wait_for_timeout(1200)
    assert dup_count(page) == 1, "two main PDFs: a duplicate now"
    page.locator(".tab", has_text="Duplicates").click()
    page.locator(".card .file", has_text="_2.pdf").locator("button", has_text="Mark as supplementary").click()
    page.wait_for_timeout(1200)
    assert dup_count(page) == 0
    assert any(f["name"].endswith("_SI.pdf") and f["role"] == "si" for f in ui.db()["Example2024"]["files"])
    assert not ui.errors


def test_separate_a_file(ui):
    page = ui.page
    row(page).click()
    page.locator("tr.details .file", has_text="_SI.pdf").locator("button", has_text="Separate").click()
    page.wait_for_timeout(1200)
    assert page.inner_text("#count") == "7 papers"
    assert row(page).locator(".badge", has_text="+ SI").count() == 0
    assert not ui.errors
