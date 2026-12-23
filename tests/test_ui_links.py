"""Browser tests of links between papers in the notes: [[Key]], the list to pick from, Mentioned in."""
import pytest

from helpers import read_saved
from test_ui_reader import TITLE, open_reader

pytestmark = pytest.mark.browser


@pytest.fixture
def ui(demo_library, start_app, open_page):
    notes = demo_library / "notes"
    (notes / "Mock2022.md").write_text("See [[Example2024]] and [[instance2021|the review]], not [[Nobody1999]].\n"
                                       "The code [[7,1,3]] and `[[Example2024]]` stay.\n", encoding="utf-8")
    return open_page(start_app(demo_library), viewport=(1400, 900))


def paper(ui, key):
    return ui.db()[key]


def read(ui, key):
    """Open a paper in the reader."""
    ui.page.locator("tr.paper a.title", has_text=paper(ui, key)["title"]).first.click()
    ui.page.locator("#reader .rtitle").wait_for()


def editor(ui, key="Placeholder2023"):
    """The typing box of a paper's notes, opened in the reader."""
    read(ui, key)
    ui.page.locator("#reader button", has_text="Add notes").click()
    return ui.page.locator("#reader textarea")


def saved(ui, key, words):
    path = ui.app.root / "notes" / f"{key}.md"
    for _ in range(40):
        if path.exists() and words in read_saved(path):
            return read_saved(path)
        ui.page.wait_for_timeout(150)
    raise AssertionError(words)


def test_links_are_drawn_and_open_the_paper(ui):
    page = ui.page
    read(ui, "Mock2022")
    note = page.locator("#reader .rendered")
    assert note.locator("a.paperlink").all_inner_texts() == ["Example2024", "the review"]
    assert TITLE in note.locator("a.paperlink").first.get_attribute("title")
    assert note.locator(".nolink").inner_text() == "[[Nobody1999]]", "said, and left as typed"
    text = note.inner_text()
    assert "The code [[7,1,3]] and [[Example2024]] stay." in text
    note.locator("a.paperlink").first.click()
    page.locator("#reader .rtitle", has_text=TITLE).wait_for()
    # Mentioned in, and back the way we came
    page.locator("#reader .rtabs button", has_text="Details").click()
    row = page.locator("#reader .mention")
    assert row.count() == 1 and "Mock2022" in row.inner_text() and "and the review, not" in row.inner_text()
    page.go_back()
    page.locator("#reader .rendered a.paperlink", has_text="the review").wait_for()
    page.go_forward()
    page.locator("#reader .rtitle", has_text=TITLE).wait_for()
    page.locator("#reader >> text=← Library").click()
    page.locator("#reader iframe").wait_for(state="detached")
    assert page.evaluate("location.hash") == "" and page.locator("tr.paper").first.is_visible()
    assert not ui.errors


def test_a_link_from_the_list_and_its_way_back(ui):
    page = ui.page
    page.locator("tr.paper", has_text=TITLE).locator("text=Details, notes & tags").click()
    page.locator(".mention a", has_text="Mock2022").click()
    page.locator("#reader .rendered a.paperlink").first.wait_for()
    page.go_back()
    page.locator("#reader iframe").wait_for(state="detached")
    assert page.locator("tr.paper").first.is_visible()


def test_pick_a_paper_while_typing(ui):
    page, box = ui.page, editor(ui)
    box.press_sequentially("As in [[")
    menu = page.locator(".linkmenu")
    menu.wait_for()
    keys = menu.locator("b").all_inner_texts()
    assert sorted(keys) == ["Dummy2025", "Example2024", "Example2024b", "Instance2021", "Mock2022"], "not itself"
    box.press_sequentially("diffusive toy")                      # words of the title
    assert menu.locator("b").all_inner_texts() == ["Example2024"]
    assert TITLE in menu.inner_text() and menu.locator(".linksum").count() == 1
    box.press("Enter")
    assert box.input_value() == "As in [[Example2024]]" and menu.count() == 0
    box.press("ControlOrMeta+z")
    assert box.input_value() == "As in [[diffusive toy"
    box.fill("As in [[")
    box.press_sequentially("exa")
    assert menu.locator("b").all_inner_texts() == ["Example2024", "Example2024b"]
    box.press("ArrowDown")
    box.press("Tab")
    box.press_sequentially(" and the [[7,1,3]] code\nend")         # no list in the way of a code
    assert menu.count() == 0
    assert box.input_value() == "As in [[Example2024b]] and the [[7,1,3]] code\nend"
    saved(ui, "Placeholder2023", "[[Example2024b]] and the [[7,1,3]] code")
    assert not ui.errors


def test_esc_closes_the_list_then_the_box_and_a_click_picks(ui):
    page, box = ui.page, editor(ui)
    box.press_sequentially("[[mock")
    page.locator(".linkmenu").wait_for()
    box.press("Escape")
    assert page.locator(".linkmenu").count() == 0 and box.is_visible()
    box.press_sequentially("x")
    assert page.locator(".linkmenu").count() == 0, "stays closed for this link"
    box.fill("")
    box.press_sequentially("[[]]")
    box.press("ArrowLeft")
    box.press("ArrowLeft")
    box.press_sequentially("inst")
    page.locator(".linkmenu .tp-item").first.click()
    assert box.input_value() == "[[Instance2021]]", "the brackets already there are used"
    box.press("Escape")
    page.locator("#reader textarea").wait_for(state="detached")
    page.locator("#reader .rendered a.paperlink", has_text="Instance2021").wait_for()


def test_the_list_opens_at_the_cursor_inside_the_window(ui):
    page, box = ui.page, editor(ui)
    box.fill("line\n" * 60)
    box.press("Control+End")
    box.press_sequentially("[[")
    menu = page.locator(".linkmenu")
    menu.wait_for()
    m, t = menu.bounding_box(), box.bounding_box()
    assert m["y"] >= 0 and m["y"] + m["height"] <= 900 and m["x"] + m["width"] <= 1400
    assert m["y"] + m["height"] <= t["y"] + t["height"] or m["y"] >= t["y"], "beside the line"
    page.locator("#reader .rtitle").click()
    menu.wait_for(state="detached")


def test_links_follow_a_changed_key(ui):
    page = ui.page
    code, _ = ui.app.call("/api/edit_meta", {"id": paper(ui, "Example2024")["id"], "fields": {"key": "Toy24"}})
    assert code == 200
    page.reload()
    page.locator("tr.paper").first.wait_for()
    read(ui, "Mock2022")
    link = page.locator("#reader .rendered a.paperlink").first
    link.wait_for()
    assert link.inner_text() == "Toy24"
    assert "[[Example2024]]" in read_saved(ui.app.root / "notes" / "Mock2022.md"), "the note is not touched"
    link.click()
    page.locator("#reader .rtitle", has_text=TITLE).wait_for()
