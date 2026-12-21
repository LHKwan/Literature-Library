"""Browser tests of a paper's files: supplementary material and other attachments kept with
its paper."""
import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation in a toy spin chain"
SI_LINES = ["Supplemental Material for", TITLE, "S1. Derivations"] + [
    f"S{i}. The relaxation rate of mode {i} from the exact diagonalisation" for i in range(2, 12)]


@pytest.fixture
def ui(demo_library, start_app, open_page):
    """The demo library with a supplement of one paper dropped into the folder."""
    text_pdf(demo_library / "papers" / "spin-dynamics" / "supp.pdf", [SI_LINES])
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
    page.locator("tr.details .file", has_text="_SI.pdf").locator("select").select_option("main")
    page.wait_for_timeout(1200)
    assert dup_count(page) == 1, "two main PDFs: a duplicate now"
    page.locator(".tab", has_text="Duplicates").click()
    page.locator(".card .file", has_text="_2.pdf").locator("select").select_option("si")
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


def test_the_papers_own_pdf_cannot_be_separated(ui):
    page = ui.page
    row(page).click()
    main = page.locator("tr.details .file").filter(has_not_text="_SI.pdf")
    assert main.locator("button", has_text="Separate").count() == 0
    assert main.locator("select").count() == 0, "the paper's only own PDF stays the paper"


def test_file_actions_from_the_open_reader(ui):
    """The PDF shown is renamed: the reader closes first and opens again on the same file."""
    page = ui.page
    row(page).locator("a.title").click()
    page.locator("#reader .rhead select").select_option(label="spin-dynamics/Example2024_Diffusive_Relaxation_Toy_Spin_Chain_SI.pdf  (supplementary)")
    page.frame_locator("#reader iframe").locator(".textLayer span").first.wait_for(timeout=30000)
    page.locator("#reader .rtabs button", has_text="Details").click()
    page.locator("#reader .rpane .file", has_text="_SI.pdf").locator("select").select_option("main")
    page.wait_for_timeout(1500)
    assert page.locator("#reader.on").count() == 1, "the reader is open again"
    shown = page.locator("#reader iframe").get_attribute("src")
    assert "_SI.pdf" not in shown and "Example2024_Diffusive_Relaxation_Toy_Spin_Chain" in shown
    assert not ui.errors


def test_attach_a_pdf_from_the_computer(ui, tmp_path):
    page = ui.page
    other = "Spin waves in a ladder"  # another demo paper
    row(page).click()
    page.locator("tr.details button", has_text="Attach a PDF").click()
    notes = text_pdf(tmp_path / "my notes.pdf", [["My notes on the toy chain", "p. 3: sign"]])
    page.locator("#mbox input[type=file]").set_input_files(str(notes))
    page.locator("#mbox select").select_option("notes")
    page.locator("#mbox button", has_text="Attach").click()
    page.wait_for_timeout(1500)
    names = [(f["name"], f.get("role")) for f in ui.db()["Example2024"]["files"]]
    assert ("Example2024_Diffusive_Relaxation_Toy_Spin_Chain_Notes.pdf", "notes") in names
    assert row(page).locator(".badge", has_text="+ SI, my notes").count() == 1
    # the same supplement again (another download): attached, with a notice
    if not page.locator("tr.details").count():
        row(page).click()
    page.locator("tr.details button", has_text="Attach a PDF").click()
    again = text_pdf(tmp_path / "supp (1).pdf", [SI_LINES], subject="downloaded again")
    page.locator("#mbox input[type=file]").set_input_files(str(again))
    page.locator("#mbox button", has_text="Attach").click()
    page.wait_for_timeout(1500)
    assert any("looks like the same file" in d for d in ui.dialogs)
    if not page.locator("tr.details").count():
        row(page).click()
    assert page.locator("tr.details .badge", has_text="same as").count() == 1
    assert not ui.errors


def test_attach_a_stray_entry_to_its_paper(demo_library, start_app, open_page):
    text_pdf(demo_library / "papers" / "scan_0001.pdf", [["handwritten page", "toy chain"]])
    ui = open_page(start_app(demo_library))
    page = ui.page
    assert page.inner_text("#count") == "7 papers"
    page.locator("tr.paper", has_text="unidentified").click()
    page.locator("tr.details button", has_text="Attach to another paper").click()
    page.locator("#mbox select").select_option("notes")
    page.locator("#mbox input[type=search]").fill("diffusive toy")
    page.locator("#mbox button.pick", has_text=TITLE).click()
    page.wait_for_timeout(1500)
    assert page.inner_text("#count") == "6 papers", "the stray entry joined its paper"
    names = [(f["name"], f.get("role")) for f in ui.db()["Example2024"]["files"]]
    assert ("Example2024_Diffusive_Relaxation_Toy_Spin_Chain_Notes.pdf", "notes") in names
    assert not ui.errors


@pytest.mark.parametrize("role, word", [("notes", "my notes"), ("other", "attachment")])
def test_page_still_draws_with_an_attachment_after_reload(ui, role, word):
    """Found by the test users: with a "My notes" or "Other" file the list was blank after a
    reload, and Settings stopped working, because the page drew itself before all its scripts
    had run."""
    page = ui.page
    row(page).click()
    page.locator("tr.details .file", has_text="_SI.pdf").locator("select").select_option(role)
    page.wait_for_timeout(1200)
    page.reload()
    page.locator("tr.paper").first.wait_for(timeout=15000)
    assert page.locator("tr.paper").count() == 6
    assert row(page).locator(".badge", has_text="+ " + word).count() == 1
    page.click("header button:has-text('Settings')")
    assert page.locator("#mbox input[type=text]").first.is_visible(), "Settings opens"
    assert not ui.errors
