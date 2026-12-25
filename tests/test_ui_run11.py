"""Browser tests of what the third round of test users found on the page."""
import json

import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def page_with(demo_library, start_app, open_page):
    """Open the demo library after changing one paper."""
    def _open(**fields):
        path = demo_library / "library_tools" / "library.json"
        db = json.loads(path.read_text(encoding="utf-8"))
        next(p for p in db["papers"] if p.get("key") == "Example2024b").update(fields)
        path.write_text(json.dumps(db), encoding="utf-8")
        return open_page(start_app(demo_library))
    return _open


def row(page):
    return page.locator("tr.paper", has_text="second look at classical")


@pytest.mark.parametrize("pasted", ["spin glass, ageing, spin glass", "spin glass; ageing"])
def test_a_pasted_list_of_topics(page_with, pasted):
    ui = page_with()
    page = ui.page
    row(page).click()
    field = page.locator("tr.details .field", has_text="Topics").locator(".tp input")
    field.click()
    page.evaluate("t => navigator.clipboard.writeText(t)", pasted)
    page.keyboard.press("ControlOrMeta+v")
    page.wait_for_timeout(900)
    tags = ui.db()["Example2024b"]["tags"]
    assert {"spin-glass", "ageing"} <= set(tags) and len(tags) == len(set(tags))
    assert not ui.errors


def test_a_greek_letter_finds_its_command(page_with):
    ui = page_with(title=r"A second look at classical decays of the $J/\psi$")
    page = ui.page
    page.locator("#q").fill("ψ")
    page.wait_for_timeout(400)
    assert row(page).count() == 1 and page.locator("tr.paper").count() < 6


def test_a_summary_in_the_list_has_no_markdown(page_with):
    ui = page_with(summary="# Main result\n- **Bound** on *all* `states` with $a_b * c$, see [here](https://a.b)", summary_source="manual")
    text = row(ui.page).inner_text()
    assert "Main result" in text and "Bound on all states" in text and "see here" in text and "**" not in text and "# Main" not in text


def test_software_and_other_kinds_in_the_form(page_with):
    ui = page_with()
    page = ui.page
    box = lambda label: page.locator(f"#mbox .form-grid label:text-is('{label}') + *")  # noqa: E731
    row(page).click()
    page.click("tr.details button:has-text('Correct details')")
    box("Kind").select_option("software")
    assert box("Kept at").count() == 1 and box("Version").count() == 1
    box("Kind").select_option("other")
    box("Published as").fill("Technical report CERN-95-01")
    box("Note").fill("in preparation")
    page.click("#mbox button:has-text('Save')")
    page.wait_for_timeout(600)
    rec = ui.db()["Example2024b"]
    assert rec["howpublished"] == "Technical report CERN-95-01" and rec["note"] == "in preparation"
    assert "Technical report CERN-95-01" in (ui.app.root / "library.bib").read_text(encoding="utf-8")
