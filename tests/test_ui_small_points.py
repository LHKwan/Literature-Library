"""The small points of the third test run: search by number, the keyboard in the reader, what a
rescan found, and things pasted or dropped in the wrong place."""
import json

import pytest

from helpers import read_saved

from litlib.pdfs import find_ids, usable_title
from test_ui_reader import LINE, TITLE, annotations, close_reader, highlight, open_reader, pdf_path

browser = pytest.mark.browser


def test_second_download_and_margin_stamp():
    info = {"text": "", "doi": "", "subject": "", "title": ""}
    ids = find_ids("1208.0928v2 (1).pdf", info)
    assert ids["arxiv"] == "1208.0928" and ids["arxiv_v"] == 2
    assert usable_title("arXiv:quant-ph/0110143v1 24 Oct 2001") == ""


@pytest.fixture
def ui(demo_library, start_app, open_page):
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(read_saved(path))
    rec = next(p for p in db["papers"] if p["title"].startswith(TITLE))
    rec.update({"doi": "10.1103/PhysRevB.37.3759", "arxiv": "cond-mat/0208504",
                "abstract": "Holes in ${\\rm Cu O}_2$ planes, and YBa₂Cu₃O₇."})
    path.write_text(json.dumps(db), encoding="utf-8")
    return open_page(start_app(demo_library), viewport=(1500, 950))


@browser
@pytest.mark.parametrize("query, field", [
    ("10.1103/PhysRevB.37.3759", "all"), ("https://doi.org/10.1103/physrevb.37.3759", "all"), ("PhysRevB.37", "all"),
    ("PRB 37", "all"), ("prb 37, 3759", "all"), ("PRB.37.3759", "journal"), ("cond-mat/0208504", "all"),
    ("arXiv:cond-mat/0208504v2", "all"), ("https://arxiv.org/abs/cond-mat/0208504v1", "all"),
    ("CuO2", "all"), ("CuO₂", "all"), ("YBa2Cu3O7", "all"), ("Example, A", "author")])
def test_search_by_number_and_formula(ui, query, field):
    page = ui.page
    page.select_option("#field", field)
    page.fill("#q", query)
    page.wait_for_timeout(150)
    titles = page.locator("tr.paper a.title").all_inner_texts()
    assert TITLE in titles
    if field != "author":
        assert len(titles) == 1


@browser
def test_escape_in_the_pdf_closes_the_reader(ui):
    page = ui.page
    frame = open_reader(page)
    box = frame.locator(".page[data-page-number='1'] .textLayer span", has_text=LINE).first.bounding_box()
    page.mouse.click(box["x"] - 40, box["y"] + 60)
    # first what is open: the find bar, then the highlight tool, then marked text
    page.keyboard.press("Control+f")
    frame.locator("#findbar").wait_for(state="visible")
    page.keyboard.press("Escape")
    frame.locator("#findbar").wait_for(state="hidden")
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(400)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.querySelector('#reader iframe').contentDocument.querySelector('#editorHighlightButton.toggled')")
    assert page.locator("#reader.on").count() == 1
    page.mouse.dblclick(box["x"] + 30, box["y"] + box["height"] / 2)
    assert page.evaluate("document.querySelector('#reader iframe').contentWindow.getSelection().toString()")
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    assert page.locator("#reader.on").count() == 1
    page.keyboard.press("Escape")
    page.wait_for_selector("#reader.on", state="detached")
    assert not ui.errors


@browser
def test_reading_with_the_keyboard_alone(ui):
    page = ui.page
    page.locator("tr.paper a.title", has_text=TITLE).focus()
    page.keyboard.press("Enter")
    frame = page.frame_locator("#reader iframe")
    frame.locator(".page[data-page-number='1'] .textLayer span").first.wait_for(timeout=30000)
    page.wait_for_function("() => document.activeElement.tagName === 'IFRAME'")
    top = "() => document.querySelector('#reader iframe').contentDocument.querySelector('#viewerContainer').scrollTop"
    before = page.evaluate(top)
    page.keyboard.press("PageDown")
    page.wait_for_function(f"b => ({top})() > b + 100", arg=before)
    page.keyboard.press("Escape")
    page.wait_for_selector("#reader.on", state="detached")
    page.wait_for_function("t => document.activeElement.textContent.startsWith(t)", arg=TITLE)
    assert not ui.errors


@browser
def test_remove_my_annotations_is_there_at_once(ui):
    page = ui.page
    frame = open_reader(page)
    page.locator("#reader .rtabs button", has_text="Details").click()
    button = page.locator("#reader button", has_text="Remove my annotations")
    assert button.count() == 0
    frame.locator("#editorHighlightButton").click()
    page.wait_for_timeout(500)
    highlight(page, frame, LINE)
    button.wait_for(timeout=15000)
    close_reader(page)


@browser
def test_pencil_strokes_are_saved_after_a_pause(ui):
    page, path = ui.page, pdf_path(ui)
    frame = open_reader(page)
    frame.locator("#editorInkButton").click()
    page.wait_for_timeout(500)
    box = frame.locator(".page[data-page-number='1']").bounding_box()
    for dy in (0, 30):
        page.mouse.move(box["x"] + 200, box["y"] + 300 + dy)
        page.mouse.down()
        page.mouse.move(box["x"] + 320, box["y"] + 320 + dy, steps=8)
        page.mouse.up()
        page.wait_for_timeout(300)
    for _ in range(60):
        page.wait_for_timeout(300)
        if any(a["/Subtype"] == "/Ink" for a in annotations(path)):
            break
    ink = [a for a in annotations(path) if a["/Subtype"] == "/Ink"]
    assert len(ink) == 1 and len(ink[0]["/InkList"]) == 2, "two strokes, one drawing"
    close_reader(page)
    assert not ui.errors


@browser
def test_rescan_says_what_it_found(ui):
    page = ui.page
    page.click("header button:has-text('Rescan folder')")
    page.wait_for_selector("#job:has-text('nothing new')")
    (ui.app.root / "papers" / "another.pdf").write_bytes(pdf_path(ui).read_bytes().replace(b"%%EOF", b"%%EOF\n%x"))
    pdf_path(ui).unlink()
    page.click("header button:has-text('Rescan folder')")
    page.wait_for_selector("#job:has-text('Rescanned: ')")
    page.wait_for_function("() => /Rescanned: [1-9]/.test(document.querySelector('#job').innerText)")
    assert not ui.errors


@browser
def test_long_topic_stays_inside(ui):
    page = ui.page
    rec = next(r for r in ui.db().values() if r["title"].startswith(TITLE))
    ui.app.call("/api/update", {"id": rec["id"], "fields": {"tags": ["very-long-topic-" * 20]}})
    page.set_viewport_size({"width": 900, "height": 900})
    ui.open()
    page.locator("tr.paper", has_text=TITLE).locator("button", has_text="Details, notes").click()  # not on the topic
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    x = page.locator("tr.details .chip .x").last.bounding_box()
    assert x["x"] + x["width"] < 900


@browser
def test_things_in_the_wrong_place(ui):
    page = ui.page
    ui.app.call("/api/ai", {"provider": "gemini"})
    ui.open()
    page.click("header button:has-text('Settings')")
    model = page.locator("#mbox .aidetail input[type=text]")
    model.fill("AIzaSyExampleExampleExample")
    model.press("Enter")
    page.locator("#toast", has_text="That is a key").wait_for()
    assert model.input_value() == "" and "AIza" not in json.dumps(ui.app.call("/api/ai", {})[1])
    page.keyboard.press("Escape")
    prevented = page.evaluate("""() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'x.pdf', {type: 'application/pdf'}));
        const e = new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: d});
        document.querySelector('tr.paper').dispatchEvent(e); return e.defaultPrevented; }""")
    assert prevented
    page.locator("#toast", has_text="cannot be dropped here").wait_for()
    assert not ui.errors
