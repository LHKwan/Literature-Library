"""Browser tests of what the fourth round of test users found on the page."""
import pytest

pytestmark = pytest.mark.browser


def show(ui, text):
    """The notes of one paper as the page shows them, once their file holds ``text``."""
    (ui.app.root / "notes" / "Example2024b.md").write_text(text, encoding="utf-8")
    ui.page.reload()
    ui.page.locator("tr.paper", has_text="second look at classical").click()
    ui.page.wait_for_timeout(900)
    return ui.page.locator("tr.details .notes .rendered")


def test_a_formula_with_a_missing_brace_is_marked_alone(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    shown = show(ui, r"bad $\frac{1}{2$ then good $x+1$ and $\{y^2$ end.")
    assert shown.locator(".macrobad").all_inner_texts() == [r"$\frac{1}{2$"]
    assert "then good" in shown.inner_text() and shown.locator("mjx-container").count() == 2


def test_images_as_obsidian_writes_them(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    shown = show(ui, "![[fig 1.png|300]] ![a](images/my figure (2).png) `![[no.png]]` [see](Example2024b.md)")
    images = [i.get_attribute("src") for i in shown.locator("img").all()]
    assert images == ["notes/fig%201.png", "notes/images/my%20figure%20%282%29.png"]
    assert shown.locator("code").inner_text() == "![[no.png]]" and shown.locator("a.paperlink").inner_text() == "see"


def test_a_note_changed_outside_before_it_is_opened(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    note = ui.app.root / "notes" / "Example2024b.md"
    row = page.locator("tr.paper", has_text="second look at classical")
    row.click()
    page.wait_for_timeout(300)
    text = note.read_text(encoding="utf-8") if note.exists() else "---\npaper: Example2024b\n---\n\n"
    note.write_text(text.rstrip("\n") + "\nfrom outside\n", encoding="utf-8")
    page.locator("tr.details .notes button", has_text="notes").first.click()
    page.wait_for_timeout(600)
    assert "from outside" in page.locator("tr.details .notes textarea").input_value()
    assert not ui.errors
