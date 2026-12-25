"""In the browser: import of a folder that Zotero exports, and of a .bib file alone."""
import pytest

from helpers import text_pdf

pytestmark = pytest.mark.browser

BIB = r"""
@misc{smith_quantum_2020,
	title = {Quantum dynamics of spin chains}, author = {Smith, Anna}, year = {2020},
	keywords = {Spin chains, Numerics}, annote = {Read the appendix},
	file = {Full Text PDF:files/12/Smith - 2020 - Quantum.pdf:application/pdf},
}
@phdthesis{jones_classical_2019,
	title = {Classical limits of quantum maps}, school = {ETH Z{\"u}rich}, author = {Jones, Bob}, year = {2019},
	mendeley-tags = {maps}, mendeley-groups = {Chaos}, file = {PDF:files/13/lost.pdf:application/pdf},
}
"""


@pytest.fixture
def export(tmp_path):
    folder = tmp_path / "My Library"
    text_pdf(folder / "files" / "12" / "Smith - 2020 - Quantum.pdf", [["Quantum dynamics of spin chains", "A. Smith"]])
    (folder / "My Library.bib").write_text(BIB, encoding="utf-8")
    return folder


def choose(page, where, path):
    page.click("header button:has-text('Import list')")
    page.set_input_files(where, str(path))
    page.locator("#bibpreview").wait_for()


def finished(page):
    page.locator("#mbox .mfoot button:enabled", has_text="Close").wait_for()
    text = page.locator("#mbox .mbody").inner_text()
    page.locator("#mbox .mfoot button").click()
    page.wait_for_selector(".jobcard.done", state="attached")
    return text


def test_exported_folder(demo_library, export, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    choose(page, "#bibfolder", export)
    shown = page.locator("#bibpreview").inner_text()
    assert "2 papers found, 1 PDF to copy" in shown and "1 PDF cannot be found, files/13/lost.pdf" in shown and "Smith2020_Quantum_Dynamics_Spin_Chains.pdf" in shown
    chip = page.locator("#bibpreview .chip", has_text="spin-chains")
    assert chip.get_attribute("aria-pressed") == "false"
    assert page.locator("#bibpreview .chip", has_text="maps").get_attribute("aria-pressed") == "true", "those you gave it yourself"
    chip.click()
    page.locator("#bibpreview [aria-label='Add a project']").fill("Thesis")
    page.keyboard.press("Enter")
    page.locator("#mbox button", has_text="Import 2 papers").click()
    assert "2 papers added, 1 PDF copied" in finished(page)
    papers = {p.get("key"): p for p in ui.db().values()}
    smith, jones = papers["smith_quantum_2020"], papers["jones_classical_2019"]
    assert [(f["folder"], f["name"]) for f in smith["files"]] == [("Thesis", "Smith2020_Quantum_Dynamics_Spin_Chains.pdf")]
    assert smith["tags"] == ["spin-chains"] and jones["tags"] == ["maps"] and jones["projects"] == ["Thesis", "Chaos"]
    assert "Read the appendix" in (demo_library / "notes" / "smith_quantum_2020.md").read_text(encoding="utf-8")
    # again, keeping names this time: nothing is added twice
    choose(page, "#bibfolder", export)
    assert "2 already in your library" in page.locator("#bibpreview").inner_text()
    page.locator("#bibchoices select").first.select_option("keep")
    page.locator("#bibpreview tbody input[type=checkbox]").last.click()
    page.locator("#mbox button", has_text="Import 1 paper").click()
    page.locator("#mbox .mfoot button:enabled", has_text="Close").click()
    assert len(ui.db()) == len(papers)
    choose(page, "#bibfolder", export)
    assert page.locator("#bibchoices select").first.input_value() == "keep", "remembered"
    assert ui.errors == []


def test_file_alone_in_an_old_encoding(demo_library, tmp_path, start_app, open_page):
    mine = text_pdf(tmp_path / "Zotero" / "a paper.pdf", [["Notes on maps"]])
    file = tmp_path / "refs.bib"
    path = str(mine).replace("\\", "\\\\").replace(":", "\\:")
    file.write_bytes(("@article{muller, title={Notes on maps}, author={Müller, J.}, year=1990, file={PDF:%s:application/pdf}}" % path).encode("latin-1"))
    ui = open_page(start_app(demo_library))
    page = ui.page
    choose(page, "#bibfile", file)
    assert "Müller" in page.locator("#bibpreview").inner_text() and "1 PDF to copy" in page.locator("#bibpreview").inner_text()
    page.locator("#bibchoices select").first.select_option("keep")
    page.locator("#bibchoices select").nth(1).select_option("usual")
    page.locator("#mbox button", has_text="Import 1 paper").click()
    finished(page)
    paper = next(p for p in ui.db().values() if p.get("key") == "Muller1990")
    assert [f["name"] for f in paper["files"]] == ["a paper.pdf"] and mine.is_file()
    assert ui.errors == []


def test_keys_of_papers_known_already(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    key = next(p["key"] for p in ui.db().values() if p.get("doi") and p["state"] == "ok")
    doi = next(p["doi"] for p in ui.db().values() if p.get("key") == key)
    text = "@article{mine:1, title={A}, doi={%s}}\n@article{mine_2, title={A}, doi={%s}}" % (doi, doi)

    def preview(text):
        page.click("header button:has-text('Import list')")
        page.fill("#mbox textarea", text)
        page.click("#mbox button:has-text('Look up the papers')")
        page.locator("#bibpreview").wait_for()

    preview(text.replace("mine:1", "mine_1"))
    also = page.locator("label:has(#knownkeys)")
    assert f"also for 1 paper already here: {key} becomes mine_1" in also.inner_text()
    page.locator("#bibchoices select").nth(1).select_option("usual")
    assert not also.is_visible()
    page.locator("#bibchoices select").nth(1).select_option("own")
    page.locator("#mbox button", has_text="Import 1 paper").click()
    page.locator("#mbox .mfoot button:enabled", has_text="Close").wait_for()
    report = page.locator("#mbox .mbody").inner_text()
    assert f"mine_1 is {key}" in report and f"mine_2 is {key}" in report
    page.locator("#mbox .mfoot button").click()
    preview(text.replace("mine:1", "mine_1"))
    page.check("#knownkeys")
    page.locator("#mbox button", has_text="Import 1 paper").click()
    page.locator("#mbox .mfoot button:enabled", has_text="Close").wait_for()
    assert "mine_2 is mine_1" in page.locator("#mbox .mbody").inner_text()
    assert "mine_1" in {p.get("key") for p in ui.db().values()}
    assert ui.errors == []


def test_pasted_entries(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.click("header button:has-text('Import list')")
    page.fill("#mbox textarea", BIB)
    page.click("#mbox button:has-text('Look up the papers')")
    page.locator("#bibpreview").wait_for()
    assert "choose the whole folder" in page.locator("#bibpreview").inner_text()
    page.click("#mbox button:has-text('Back')")
    assert page.input_value("#mbox textarea").strip() == BIB.strip(), "what was pasted is still there"
    assert ui.errors == []
