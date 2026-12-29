"""What round 15 found, in the browser: a drawing on a page that is not the current one, a highlight that is mostly footnote,
and a reference of a paper that is here already."""
import json

import pytest

from helpers import text_pdf
from litlib.pdfs import pypdf
from test_ui_reader import press_save
from test_ui_reader_marks import open_first
from test_ui_run9_reader import drag
from test_ui_run23 import LINE, line

pytestmark = pytest.mark.browser


def marks(path, kind):
    return [a.get_object() for p in pypdf.PdfReader(path).pages for a in p.get("/Annots") or [] if a.get_object()["/Subtype"] == kind]


def test_a_drawing_on_a_page_that_is_not_the_current_one(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [["words"] * 30] * 3)
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    frame.locator("#editorInkButton").click()
    fr.evaluate("document.getElementById('viewerContainer').scrollTop += 700")
    ui.page.wait_for_timeout(700)
    box = frame.locator(".page").nth(1).bounding_box()
    assert fr.evaluate("PDFViewerApplication.page") == 1 and box["y"] < 700
    ui.page.mouse.move(box["x"] + 300, box["y"] + 60)
    ui.page.mouse.down()
    ui.page.mouse.move(box["x"] + 400, box["y"] + 100, steps=8)
    ui.page.mouse.up()
    ui.page.keyboard.press("Control+s")
    pdf = next((library / "papers").glob("*.pdf"))
    for _ in range(40):
        if marks(pdf, "/Ink"):
            break
        ui.page.wait_for_timeout(200)
    assert len(marks(pdf, "/Ink")) == 1 and not ui.errors


def test_a_short_selection_with_a_long_footnote(library, start_app, open_page):
    foot = ["", *[[(50, f"* line {n} of a long footnote", 0.75, 0)] for n in range(6)]]
    text_pdf(library / "papers" / "a.pdf", [[*[LINE.format(1, n) for n in range(50)], *foot], [LINE.format(2, n) for n in range(50)]])
    ui = open_page(start_app(library), viewport=(1500, 950))
    frame, fr = open_first(ui.page)
    line(frame, 1, 49).evaluate("e => { const v = document.getElementById('viewerContainer'); v.scrollTop += e.getBoundingClientRect().top - 400; }")
    line(frame, 2, 1).wait_for()
    ui.page.wait_for_timeout(800)
    frame.locator("#editorHighlightButton").click()
    drag(ui.page, line(frame, 1, 49), line(frame, 2, 0))
    frame.locator(".highlightEditor").nth(1).wait_for(timeout=8000)
    each = line(frame, 1, 49).bounding_box()["height"]
    assert all(b.bounding_box()["height"] < 2.2 * each for b in frame.locator(".highlightEditor").all()), "one line on each page"
    press_save(ui.page, frame)


def test_a_reference_of_a_paper_that_is_here(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1400, 900))
    _, fr = open_first(ui.page)
    papers = json.loads((demo_library / "library_tools" / "library.json").read_text(encoding="utf-8"))["papers"]
    rec = next(r for r in papers if r.get("key") and r.get("volume") and len(str(r.get("pages") or "")) > 1)
    name, page = rec["authors"][0]["family"], str(rec["pages"]).split("-")[0]
    for text in (f"X. {name}. {rec['title']}. Some Journal, 1998.", f"X. {name} et al., J. Some {rec['volume']}, {page} ({rec['year']})"):
        ui.page.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())")
        fr.evaluate("text => parent.libraryAddReference(window, text)", text)
        ui.page.get_by_text("In your library already: " + rec["key"]).first.wait_for()
        assert not ui.page.locator("#mbox input[type=text]").count()
    fr.evaluate("text => parent.libraryAddReference(window, text)", f"X. {name}, J. Some 9999, 1 (1900)")
    ui.page.locator("#mbox input[type=text]").first.wait_for()


def test_a_caption_inside_a_highlight(library, start_app, open_page):
    text_pdf(library / "papers" / "a.pdf", [[*[LINE.format(1, n) for n in range(10)], "", *[[(50, f"FIG. 1. line {n} of the caption of a figure", 0.8, 0)] for n in range(4)], "",
                                             [(50, "Page 1 line 10 of the text with an index"), (236, "2", 0.6, -2), (242, "beside it")], *[LINE.format(1, n) for n in range(11, 30)]]])
    ui = open_page(start_app(library), viewport=(1500, 950))
    _, fr = open_first(ui.page)
    got = fr.evaluate("""() => {
        const L = document.querySelector('.textLayer'), b = L.getBoundingClientRect(), spans = [...L.querySelectorAll('span')].filter(e => !e.childElementCount && e.textContent.trim());
        const find = t => spans.find(e => e.textContent.startsWith(t)).firstChild, a = find('Page 1 line 8'), z = find('Page 1 line 12');
        getSelection().setBaseAndExtent(a, 0, z, z.data.length);
        const boxes = PDFViewerApplication.pdfViewer._layerProperties.annotationEditorUIManager.getSelectionBoxes(L);
        const hit = spans.filter(e => { const r = e.getBoundingClientRect(); return boxes.some(q => { const x = b.left + (q.x + q.width / 2) * b.width, y = b.top + (q.y + q.height / 2) * b.height;
            return x > r.left && x < r.right && y > r.top && y < r.bottom; }); });
        return [getSelection().toString(), hit.map(e => e.textContent.trim())]; }""")
    assert "FIG. 1" in got[0] and not any("FIG" in t for t in got[1])
    assert "2" in got[1] and sum(t.startswith("Page 1") for t in got[1]) == 5, "the index stays"
