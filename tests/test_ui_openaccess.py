"""In the browser: Details of a paper without a PDF offers the right download."""
import pytest

pytestmark = pytest.mark.browser


def test_find_a_free_pdf(library, fake_meta, scan, start_app, open_page):
    fake_meta.papers["10.1234/abc"] = ("Smith", 2020, "Quantum dynamics of spin chains")
    lib = scan()
    lib.add("10.1234/abc")
    lib.new_entry({"title": "Notes of a course", "authors": "Jones, Bob", "year": "2019", "type": "lecture"})
    ui = open_page(start_app(library))
    page = ui.page
    for title, offered in (("Quantum dynamics", 1), ("Notes of a course", 0)):   # nothing without a DOI
        row = page.locator("tr.paper", has_text=title)
        row.get_by_text("etails").first.click()
        page.get_by_text("Hide details").wait_for()
        assert page.get_by_role("button", name="Find a free PDF").count() == offered
        assert page.get_by_role("button", name="Download PDF from arXiv").count() == 0
        if offered:
            page.get_by_role("button", name="Find a free PDF").click()   # the test's app is offline
            page.locator(".jobcard.done", has_text="Looking for a free PDF did not work: The app was started offline").wait_for()
        row.get_by_text("etails").first.click()
    assert ui.errors == []
