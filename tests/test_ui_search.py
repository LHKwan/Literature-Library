"""Browser tests of the search box, the import list and renaming a project."""
import json

import pytest

from helpers import add_comments, text_pdf

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    path = text_pdf(demo_library / "papers" / "open systems" / "skin.pdf",
                    [["The non-Hermitian skin effect."], ["Two."]])
    add_comments(path, {2: "Normalisation is off"})
    db = json.loads((demo_library / "library_tools" / "library.json").read_text(encoding="utf-8"))
    ui = open_page(start_app(demo_library))
    ui.n = len([r for r in db["papers"]]) + 1
    job = ui.app.call("/api/job", {"type": "rescan"})[1]["job"]
    ui.app.wait_job(job)
    papers = ui.app.call("/api/library")[1]["papers"]
    ui.skin = next(p for p in papers if p["folder_projects"] == ["open systems"])
    ui.other = next(p for p in papers if p["id"] != ui.skin["id"])
    ui.app.call("/api/update", {"id": ui.other["id"], "fields": {
        "notes": "The class $W^{II}$ and $\\chi$ of Feigel’man: effect\nof a Diósi bath"}})
    ui.open()
    return ui


def shown(ui, query, field="all"):
    page = ui.page
    page.select_option("#field", field)
    page.fill("#q", query)
    page.wait_for_timeout(700 if field == "fulltext" else 100)
    return page.locator("tr.paper").count()


def test_notes_as_typed(ui):
    for query in ("W^{II}", "\\chi", "$\\chi$", "WII", "Feigel'man", "Feigel’man", "diosi",
                  '"effect of a"', '“effect of a”', '"effect of'):
        assert shown(ui, query) == 1, query
    assert shown(ui, '"of effect"') == 0
    assert not ui.errors


def test_comments_in_pdfs_are_found(ui):
    assert shown(ui, "normalisation") == 1
    assert shown(ui, "normalisation", "text") == 1
    assert shown(ui, "normalisation", "fulltext") == 1
    assert "Comment on page 2" in ui.page.locator(".snippet").inner_text()


def test_phrase_is_marked_in_the_snippet(ui):
    assert shown(ui, '"SKIN effect"', "fulltext") == 1
    assert ui.page.locator(".snippet mark").all_inner_texts() == ["skin effect"]


def test_clear_resets_the_field_menu(ui):
    assert shown(ui, "zzz", "author") == 0
    ui.page.click("#clear")
    assert ui.page.input_value("#field") == "all" and ui.page.locator("tr.paper").count() > 1
    assert ui.page.locator("#clear").is_hidden()


def test_rename_project(ui):
    page = ui.page
    assert page.locator("#renameproject").is_hidden()
    page.select_option("#f-project", "open systems")
    page.remove_listener("dialog", ui._dialog)
    page.once("dialog", lambda d: d.accept("Skin effects"))
    page.click("#renameproject")
    page.wait_for_function("document.querySelector('#f-project').value === 'Skin effects'")
    assert page.locator("tr.paper").count() == 1
    assert (ui.app.root / "papers" / "Skin effects").is_dir()
    assert not (ui.app.root / "papers" / "open systems").exists()
    assert not ui.errors


def test_import_list_preview(ui):
    page = ui.page
    doi = next(p for p in ui.app.call("/api/library")[1]["papers"] if p["doi"])["doi"]
    page.click("text=Import list")
    page.fill("#mbox textarea", f"# Open systems\nNow\n{doi}\ncond-mat/0403310\n# Empty\nno paper here")
    page.click("#mbox button.primary")
    page.wait_for_selector("text=Import preview")
    text = page.locator("#mbox").inner_text()
    assert "2 papers found, 1 already in your library" in text and "in library:" in text
    unused = page.locator("#unused").inner_text()
    assert "Empty" in unused and "a heading with no paper under it" in unused and "no paper here" in unused
    # a heading turned into a project keeps its spaces
    row = page.locator("#mbox tr", has=page.locator("td", has_text="Open systems")).first
    assert row.locator("input").input_value() == "open-systems"
    row.locator("select").select_option("project")
    assert page.locator("#mbox tr", has=page.locator("td", has_text="Open systems")).first \
        .locator("input").input_value() == "Open systems"
    assert not ui.errors


def test_project_picker_knows_the_folder(ui):
    page = ui.page
    page.locator("tr.paper").first.click()
    box = page.locator("tr.details .field", has_text="Project").locator(".tp input").first
    box.click()
    box.type("open-sys", delay=20)
    box.fill("open-systems")
    page.keyboard.press("Enter")
    page.wait_for_timeout(700)
    assert ["open systems"] in [r["projects"] for r in ui.db().values()], "not a second project"
