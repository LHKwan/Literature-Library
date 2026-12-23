"""The Notes tab: hiding the typing box, Markdown (tables, nested lists, links...), numbered
equations, and summaries pasted from a chat."""
import base64
import json

import pytest

from helpers import read_saved

pytestmark = pytest.mark.browser
TITLE = "Diffusive relaxation"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


@pytest.fixture
def ui(demo_library, start_app, open_page):
    images = demo_library / "notes" / "images"
    images.mkdir(parents=True, exist_ok=True)
    (images / "x.png").write_bytes(PNG)
    ui = open_page(start_app(demo_library))
    ui.page.locator("tr.paper", has_text=TITLE).first.click()
    return ui


def write(ui, text):
    """Type notes in Details; returns the drawn result (the typing box stays open)."""
    page = ui.page
    if not page.locator("tr.details .notes textarea").count():
        page.locator("tr.details .notes button", has_text="notes").first.click()
    page.locator("tr.details .notes textarea").fill(text)
    page.locator("tr.details .notes .hint", has_text="Saved ✓").wait_for()
    return page.locator("tr.details .notes .rendered")


def test_typing_box_is_hidden_and_shown_again(ui):
    page = ui.page
    note = write(ui, "# Plan\nsome **bold** words")
    box = page.locator("tr.details .notes textarea")
    left, right = box.bounding_box(), note.bounding_box()
    assert left["x"] + left["width"] <= right["x"] and abs(left["y"] - right["y"]) < 5, "side by side"
    page.locator("tr.details .notes button", has_text="Hide typing box").click()
    box.wait_for(state="detached")
    assert note.locator("strong").inner_text() == "bold"
    page.locator("tr.details .notes button", has_text="Edit notes").click()
    assert box.input_value() == "# Plan\nsome **bold** words"
    box.press("Escape")
    box.wait_for(state="detached")
    # below each other where there is no room
    page.set_viewport_size({"width": 560, "height": 800})
    page.locator("tr.details .notes button", has_text="Edit notes").click()
    left, right = box.bounding_box(), note.bounding_box()
    assert left["y"] + left["height"] <= right["y"]
    assert not ui.errors


def test_typing_box_grows_with_the_text(ui):
    write(ui, "one line")
    box = ui.page.locator("tr.details .notes textarea")
    small = box.bounding_box()["height"]
    write(ui, "\n".join(f"line {n}" for n in range(25)))
    assert small >= 200 and box.bounding_box()["height"] > small


def test_nested_lists(ui):
    note = write(ui, "1. first\n   - inner\n     goes on\n     - deepest\n   - inner two\n2. second\n\n3. third\n"
                     "- [x] done\n- [ ] open\n\n4. later")
    assert note.locator(":scope > ol").count() == 2 and note.locator(":scope > ol").first.locator(":scope > li").count() == 3
    assert note.locator("ol > li > ul > li > ul > li").inner_text() == "deepest"
    assert "goes on" in note.locator("ol > li > ul > li").first.inner_text()
    assert note.locator(":scope > ul").inner_text().split("\n") == ["☑ done", "☐ open"]
    assert note.locator("ol[start='4']").inner_text() == "later"


def test_tables(ui):
    note = write(ui, "Before\n| Model | $T_c$ |\n|:--|--:|\n| $|x|$ | `a|b` |\n| p \\| q |\n\nafter | no table")
    cells = note.locator("td")
    assert cells.count() == 4 and note.locator("th").count() == 2
    assert cells.nth(0).locator("mjx-container").count() == 1, "a | in maths is no border"
    assert cells.nth(1).inner_text() == "a|b" and cells.nth(2).inner_text() == "p | q"
    assert cells.nth(1).evaluate("c => getComputedStyle(c).textAlign") == "right"
    assert note.locator("p").first.inner_text() == "Before" and note.locator("p").last.inner_text() == "after | no table"


def test_links_strikethrough_rule_and_caption(ui):
    note = write(ui, "See https://en.wikipedia.org/wiki/Spin_(physics), <https://arxiv.org/abs/1> (https://a.org/x_y_z).\n"
                     "`https://code.org` and [a *link*](https://b.org/?a=1&b=2) but javascript:alert(1)\n\n---\n~~wrong~~ 1~2\n\n"
                     "![Decay of $\\langle S\\rangle$](images/x.png)")
    links = note.locator("a:not(.noteimg)").evaluate_all("a => a.map(x => x.getAttribute('href'))")
    assert links == ["https://en.wikipedia.org/wiki/Spin_(physics)", "https://arxiv.org/abs/1", "https://a.org/x_y_z",
                     "https://b.org/?a=1&b=2"]
    assert note.locator("a em").inner_text() == "link" and note.locator("code").inner_text() == "https://code.org"
    assert note.locator("hr").count() == 1 and note.locator("del").inner_text() == "wrong"
    caption = note.locator(".caption")
    assert caption.inner_text().startswith("Decay of") and caption.locator("mjx-container").count() == 1
    assert note.locator("img").get_attribute("alt").startswith("Decay of")
    assert not ui.errors


def test_labelled_equation_survives_typing(ui):
    text = "\\begin{align} E &= mc^2 \\label{eq:x} \\end{align}\nFrom \\eqref{eq:x} it follows"
    for more in ("", " that", " that all"):
        note = write(ui, text + more)
        ui.page.wait_for_timeout(500)
        assert note.locator("mjx-container").count() == 2
        assert note.locator("mjx-merror, [data-mjx-error]").count() == 0
        assert "mc^2" not in note.inner_text()
    # the reference has its number: "(1)", not "(???)"
    drawn = note.locator("mjx-container").last.evaluate("n => [...n.querySelectorAll('mjx-c')].map(c => c.className)")
    assert any("mjx-c31" in c for c in drawn) and not any("mjx-c3F" in c for c in drawn)


def test_reply_pasted_from_a_chat(ui):
    page = ui.page
    assert ui.app.call("/api/ai", {"provider": "chat"})[0] == 200
    ui.open()
    page.locator("tr.paper", has_text=TITLE).first.click()
    page.locator("tr.details button", has_text="Summarize with claude.ai").first.click()
    reply = "Sure! Here is the summary:\n\n**Summary:** A chain *relaxes* diffusively."
    page.fill("#mbox textarea", reply)
    page.locator("#mbox .rendered em").wait_for()
    assert page.locator("#mbox .rendered").inner_text() == "A chain relaxes diffusively."
    page.keyboard.press("Escape")
    page.locator("tr.details button", has_text="Summarize with claude.ai").first.click()
    page.wait_for_selector("#mbox textarea")
    assert page.locator("#mbox textarea").input_value() == reply, "Esc loses nothing"
    page.locator("#mbox button", has_text="Save summary").click()
    page.wait_for_selector("#modal", state="hidden")
    db = json.loads(read_saved(ui.app.root / "library_tools" / "library.json"))
    rec = next(p for p in db["papers"] if p["title"].startswith(TITLE))
    assert rec["summary"] == "A chain *relaxes* diffusively."
    assert not ui.errors
