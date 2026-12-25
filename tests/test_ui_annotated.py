"""Browser tests of the annotated bibliography: from ticked papers and from a project."""
import zipfile

import pytest

from test_note_images import picture

pytestmark = pytest.mark.browser


def preview(page):
    page.locator("#mbox button", has_text="Download").and_(page.locator(":enabled")).wait_for()
    return page.locator("#mbox pre").inner_text()


def test_ticked_papers(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    rows = page.locator("tr.paper input.sel")
    rows.nth(0).click()
    rows.nth(1).click()
    page.locator("#selbar button", has_text="Bibliography").click()
    text = preview(page)
    assert text.startswith("# Annotated bibliography") and text.count("\n## ") == 2 and "**Summary.**" in text
    page.locator("#mbox label", has_text="Summaries").click()
    page.locator("#mbox pre", has_not_text="Summary.").wait_for()
    page.locator("#mbox select").select_option("latex")
    page.locator("#mbox pre", has_text="documentclass").wait_for()
    text = preview(page)
    page.locator("#mbox button", has_text="Copy").click()
    page.locator("#mbox .mfoot", has_text="Copied").wait_for()
    assert ui.clipboard().replace("\r\n", "\n") == text
    with page.expect_download() as got:
        page.locator("#mbox button", has_text="Download").click()
    assert got.value.suggested_filename == "Annotated bibliography.tex"
    with open(got.value.path(), encoding="utf-8") as f:
        assert f.read().strip() == text.strip()
    page.keyboard.press("Escape")
    page.locator("#selbar button", has_text="Bibliography").click()
    assert "documentclass" in preview(page) and not page.locator("#mbox label", has_text="Summaries").locator("input").is_checked(), "the choices are kept"
    assert ui.errors == []


def test_whole_project_with_an_image(demo_library, start_app, open_page):
    (demo_library / "notes" / "images").mkdir(exist_ok=True)
    (demo_library / "notes" / "images" / "a.png").write_bytes(picture())
    note = demo_library / "notes" / "Example2024.md"
    note.write_text(note.read_text(encoding="utf-8") + "\n![A plot](images/a.png)\n", encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page
    link = page.locator("#annotateproject")
    assert link.is_hidden(), "only with a project chosen"
    page.locator("#f-project").select_option("spin-dynamics")
    page.locator("#q").fill("nothing has this")   # the other filters do not matter: it is the whole project
    link.click()
    text = preview(page)
    papers = [p for p in ui.db().values() if any(f["folder"].startswith("spin-dynamics") for f in p.get("files", []))]
    assert text.startswith("# Annotated bibliography: spin-dynamics") and text.count("\n## ") >= len(papers) > 1
    page.locator("#mbox", has_text="ZIP file with 1 image").wait_for()
    with page.expect_download() as got:
        page.locator("#mbox button", has_text="Download").click()
    assert got.value.suggested_filename == "Annotated bibliography spin-dynamics (Markdown).zip"
    assert sorted(zipfile.ZipFile(got.value.path()).namelist()) == ["Annotated bibliography spin-dynamics.md", "images/a.png"]
    assert ui.errors == []


def test_text_typed_a_moment_ago_is_in_it(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator("tr.paper input.sel").first.click()
    page.locator("tr.paper").first.locator("button", has_text="Details").click()
    page.locator(".notes button", has_text="notes").first.click()
    page.locator(".notes textarea").first.press_sequentially("Just typed")
    page.locator("#selbar button", has_text="Bibliography").click()
    assert "Just typed" in preview(page) and ui.errors == []
