"""What the eighth round of test users found, in the browser: web links in a PDF, joined letters in quotes, a reply that was cut off,
and the PDF in the trash when an entry is deleted."""
import pytest
from pypdf import PdfWriter
from pypdf.annotations import Highlight, Link
from pypdf.generic import ArrayObject, FloatObject, NameObject, StreamObject

from helpers import text_pdf
from test_ui_reader_marks import add_annotations, open_first

pytestmark = pytest.mark.browser


def fonts_without_letters(path):
    """Let the font say that each letter is its own code, as pdf.js reads old TeX fonts."""
    writer = PdfWriter(clone_from=path)
    letters = StreamObject()
    letters.set_data(b"/CMapName /X def 1 begincodespacerange <00> <FF> endcodespacerange 1 beginbfrange <00> <FF> <0000> endbfrange endcmap")
    for page in writer.pages:
        page["/Resources"]["/Font"]["/F1"].get_object()[NameObject("/ToUnicode")] = writer._add_object(letters)
    writer.write(path)


def test_links_and_joined_letters(library, start_app, open_page):
    path = library / "papers" / "old.pdf"
    text_pdf(path, [["The identi\x1ccation of di\x1berent \x1dows"] + ["A line about spin chains"] * 30])
    corners = (45, 790, 400, 790, 45, 774, 400, 774)
    fonts_without_letters(path)
    add_annotations(path, [(0, Highlight(rect=(45, 774, 400, 790), highlight_color="ffff00", quad_points=ArrayObject([FloatObject(v) for v in corners]))),
                           (0, Link(rect=(45, 700, 200, 720), url="https://example.org/paper"))])
    ui = open_page(start_app(library), viewport=(1400, 900))
    frame, fr = open_first(ui.page)
    link = frame.locator(".annotationLayer a[href='https://example.org/paper']")
    link.wait_for()
    assert link.get_attribute("target") == "_blank", "it would replace the library, which then stops"
    assert [m["quote"] for m in fr.evaluate("window.readerMarks()")] == ["The identification of different flows"]
    assert not ui.errors


def test_a_reply_that_was_cut_off(demo_library, start_app, open_page):
    app = start_app(demo_library)
    app.call("/api/ai", {"provider": "chat"})
    ui = open_page(app)
    page = ui.page
    page.locator("tr.paper", has_text="Notes on discrete phase spaces").first.click()
    page.locator("tr.details button", has_text="claude.ai").first.click()
    box = page.locator("#mbox textarea")
    box.fill("Discrete Wigner functions in mean-field revi")
    cut = page.locator("#mbox", has_text="stops in the middle of a sentence")
    cut.wait_for()
    box.fill("Discrete Wigner functions in $d=2$.")
    cut.wait_for(state="detached")
    assert page.locator("#mbox button.primary").is_enabled() and not ui.errors


def test_deleting_an_entry_says_first_that_its_pdf_goes(demo_library, start_app, open_page):
    app = start_app(demo_library)
    ui = open_page(app)
    rec = ui.db()["Mock2022"]
    f = rec["files"][0]
    assert app.call("/api/trash", {"id": rec["id"], "sha1": f["sha1"], "folder": f["folder"]})[0] == 200
    page, asked = ui.page, []
    page.reload()
    page.on("dialog", lambda d: (asked.append(d.message), d.dismiss()))
    page.get_by_role("button", name="Removed").first.click()
    page.get_by_role("button", name="Delete entry").first.click()
    page.wait_for_timeout(300)
    assert asked and asked[0].index("Its PDF in the trash is deleted too") < asked[0].index("Its topics")
