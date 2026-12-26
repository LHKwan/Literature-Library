"""Browser tests of what a careful reading of the page's code found."""
import json

import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    return open_page(start_app(demo_library))


def test_numbers_and_signs_in_the_list(demo_library, start_app, open_page):
    db = demo_library / "library_tools" / "library.json"
    data = json.loads(db.read_text(encoding="utf-8"))
    rec = next(p for p in data["papers"] if p["key"] == "Example2024b")
    rec.update(title="Phases for U<0 and U>0", arxiv="2101.00001", doi="10.1002/(SICI)1:1/3<3::AID-P3>3.0.CO;2-#", locked=True,
               authors=[{"given": "A.", "family": "Þórðarson"}])
    db.write_text(json.dumps(data), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    for typed in ("10.48550/arXiv.2101.00001v2", "https://doi.org/10.48550/arXiv.2101.00001", '"U<0 and U>0"', "thordarson"):
        ui.page.fill("#q", typed)
        ui.page.wait_for_timeout(200)
        assert ui.page.locator("tr.paper a.title").all_inner_texts() == [rec["title"]], typed
    link = ui.page.locator("tr.paper .links a", has_text="DOI").get_attribute("href")
    assert link == "https://doi.org/10.1002/(SICI)1:1/3%3C3::AID-P3%3E3.0.CO;2-%23" and not ui.errors


def test_a_refused_import_keeps_the_choices(ui):
    page = ui.page
    doi = next(p for p in ui.app.call("/api/library")[1]["papers"] if p["doi"])["doi"]
    page.click("text=Import list")
    page.fill("#mbox textarea", f"# Open systems\n{doi}")
    page.click("#mbox button.primary")
    page.wait_for_selector("text=Import preview")
    page.route("**/api/job", lambda r: r.fulfill(status=409, json={"error": "The app is busy."}), times=1)
    page.click("#mbox button.primary")
    page.wait_for_function("!document.querySelector('#mbox button.primary').disabled")
    assert "1 paper found" in page.locator("#mbox").inner_text()
    page.click("#mbox button.primary")
    page.get_by_text("Importing: done").wait_for()
    assert page.locator("#modal").is_hidden() and not [e for e in ui.errors if "409" not in e]
