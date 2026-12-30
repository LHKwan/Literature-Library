"""Browser tests of copying highlights and comments into the notes, one at a time."""
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import FreeText, Highlight, Text
from pypdf.generic import ArrayObject, DictionaryObject, FloatObject, NameObject, StreamObject, TextStringObject

from helpers import read_saved, text_pdf
from test_ui_reader import LINE, close_reader, highlight, open_reader

pytestmark = pytest.mark.browser


def highlighted(rows, comment="", x=(48, 300)):
    """A highlight over lines ``rows`` of a :func:`text_pdf` page, as other programs make it."""
    quads = [v for r in rows for y in [778 - 12 * r] for v in (x[0], y + 9, x[1], y + 9, x[0], y - 2, x[1], y - 2)]
    item = Highlight(rect=(x[0], min(quads[1::2]), x[1], max(quads[1::2])), highlight_color="ffff00",
                     quad_points=ArrayObject([FloatObject(v) for v in quads]))
    if comment:
        item[NameObject("/Contents")] = TextStringObject(comment)
    return item


def annotate(path, items):
    writer = PdfWriter()
    writer.append(PdfReader(path))
    for page, item in items:
        writer.add_annotation(page, item)
    writer.write(path)


@pytest.fixture
def marked(library, start_app, open_page):
    """A paper of two pages with four marks made in another program, open in the reader."""
    path = library / "papers" / "marked.pdf"
    text_pdf(path, [["The entropy grows with late-time relax-", "ation of the chain, which costs $5.", "Other late-time words"] +
                    ["Filler"] * 9, ["Second page"] * 5])
    annotate(path, [(1, Text(text="check\nthe sign of $J$", rect=(400, 700, 420, 720))), (0, highlighted([0, 1], "Key claim")),
                    (0, highlighted([2], "Other late-time words")), (0, FreeText(text="a box", rect=(350, 600, 430, 620)))])
    ui = open_page(start_app(library), viewport=(1500, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator(".marks .row").wait_for(timeout=30000)
    return ui


def notes_text(ui):
    files = list((ui.app.root / "notes").glob("*.md"))
    return read_saved(files[0]).split("---\n", 2)[2].strip() if files else ""


def wait_notes(ui, words):
    for _ in range(40):
        if words in notes_text(ui):
            return notes_text(ui)
        ui.page.wait_for_timeout(150)
    raise AssertionError(f"{words!r} not in {notes_text(ui)!r}")


QUOTE = "> “The entropy grows with late-time relaxation of the chain, which costs \\$5.” ([p. 1](#page=1&at=48,764,300,787))\n\nKey claim"


def test_one_at_a_time_then_only_the_new_ones(marked):
    ui, page = marked, marked.page
    assert page.locator(".marklist").count() == 0, "folded to one line"
    page.locator(".marks button", has_text="Highlights and comments (4)").click()
    rows = page.locator(".mark")
    assert rows.count() == 4
    rows.nth(0).locator("text=To notes").click()
    assert wait_notes(ui, "Key claim") == QUOTE
    rows.nth(0).locator("text=In notes ✓").wait_for()
    # my own text stays; a copy edited or deleted in the notes is not offered again
    page.locator("#reader button", has_text="Edit notes").click()
    page.locator("#reader textarea").fill("My own words")
    page.locator("#reader button", has_text="Hide typing box").click()
    page.locator(".marks button", has_text="Add 3 new to notes").click()
    text = wait_notes(ui, "check")
    assert text == ("My own words\n\n> “Other late-time words” ([p. 1](#page=1&at=48,752,300,763))\n\n[p. 1](#page=1&at=350,600,430,620): a box\n\n"
                    "[p. 2](#page=2&at=400,698,422,720): check\nthe sign of $J$")
    page.locator(".marks .hint", has_text="all in your notes").wait_for()
    page.reload()
    page.locator(".marks .hint", has_text="all in your notes").wait_for(timeout=30000)
    page.locator(".marks button", has_text="Highlights and comments (4)").click()
    page.locator(".mark").nth(0).locator("text=In notes ✓").click()     # once more, on purpose
    assert wait_notes(ui, "Key claim").endswith(QUOTE)
    assert not ui.errors


def test_a_page_link_goes_to_the_page_and_back(marked):
    ui, page = marked, marked.page
    page.locator(".marks button", has_text="Add 4 new to notes").click()
    wait_notes(ui, "check")
    fr = page.locator("#reader iframe").element_handle().content_frame()
    shown = "PDFViewerApplication.pdfViewer.currentPageNumber"
    page.locator("#reader .rendered a", has_text="p. 2").click()
    fr.wait_for_function(shown + " === 2")
    fr.evaluate("readerBack()")
    fr.wait_for_function(shown + " === 1")
    close_reader(page)
    page.locator("tr.paper >> text=Details, notes & tags").first.click()   # and from the list
    page.locator(".rendered a[data-page]", has_text="p. 2").first.click()
    page.locator("#reader iframe").wait_for()
    page.wait_for_function("location.hash.includes('page=2')")
    assert not ui.errors


def test_at_the_cursor_of_an_open_typing_box(marked):
    ui, page = marked, marked.page
    page.locator("#reader button", has_text="Add notes").click()
    box = page.locator("#reader textarea")
    box.fill("before\n\nafter")
    box.evaluate("t => t.setSelectionRange(6, 6)")
    page.locator(".marks button", has_text="Highlights and comments").click()
    page.locator(".mark").nth(2).locator("text=To notes").click()
    assert wait_notes(ui, "a box") == "before\n\n[p. 1](#page=1&at=350,600,430,620): a box\n\nafter"


def test_changed_in_another_program_meanwhile(marked):
    ui, page = marked, marked.page
    page.locator(".marks button", has_text="Highlights and comments").click()
    page.locator(".mark").nth(2).locator("text=To notes").click()
    wait_notes(ui, "a box")
    file = next((ui.app.root / "notes").glob("*.md"))
    file.write_text(file.read_text(encoding="utf-8") + "\nfrom VS Code\n", encoding="utf-8")
    page.locator(".mark").nth(0).locator("text=To notes").click()
    text = wait_notes(ui, "Key claim")
    assert text.index("a box") < text.index("from VS Code") < text.index("Key claim")


def test_beside_a_highlight_in_the_pdf(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library), viewport=(1500, 950))
    page = ui.page
    frame = open_reader(page)
    assert page.locator(".marks").is_hidden(), "nothing for a PDF without marks"
    frame.locator("#editorHighlightButton").click()
    highlight(page, frame, LINE)
    frame.locator(".libraryToNotes").click()
    page.locator(".marks button", has_text="Highlights and comments (1)").wait_for()
    page.locator("#reader .rendered blockquote", has_text=LINE).wait_for()
    page.locator(".marks .hint", has_text="all in your notes").wait_for()
    assert frame.locator("#editorHighlightButton").get_attribute("aria-expanded") == "true", "ready for the next one"
    # a comment added later is offered alone
    frame.locator(".editToolbar button.comment").first.click()
    frame.locator("#commentManagerTextInput").fill("Later thought")
    frame.locator("#commentManagerSaveButton").click()
    page.locator(".marks button", has_text="Add 1 new to notes").wait_for()
    page.locator(".marks button", has_text="Highlights and comments").click()
    page.locator(".mark button", has_text="Add comment").click()
    page.locator("#reader .rendered p", has_text="p. 1: Later thought").wait_for()
    page.locator(".marks .hint", has_text="all in your notes").wait_for()
    assert page.locator("#reader .rendered blockquote").count() == 1, "the words are not copied twice"
    page.screenshot(path="/tmp/marks.png")
    assert not ui.errors


def test_words_inside_a_form_and_loose_accents(library, start_app, open_page):
    """Some publishers' PDFs keep a whole page in a form, where pdf.js finds no highlighted words."""
    path = library / "papers" / "form.pdf"
    text_pdf(path, [["The Schr\xc8odinger equation is linear here", "and the rest", "is not marked"]])
    writer = PdfWriter()
    writer.append(PdfReader(path))
    page = writer.pages[0]
    form = StreamObject()
    form.set_data(page.get_contents().get_data())
    form.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                 NameObject("/BBox"): page["/MediaBox"], NameObject("/Resources"): page["/Resources"]})
    content = StreamObject()
    content.set_data(b"/Fm0 Do")
    page[NameObject("/Contents")] = writer._add_object(content)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/XObject"): DictionaryObject({NameObject("/Fm0"): writer._add_object(form)})})
    writer.add_annotation(0, highlighted([0, 1]))
    writer.write(path)
    ui = open_page(start_app(library), viewport=(1500, 900))
    ui.page.locator("tr.paper a.title").first.click()
    ui.page.locator(".marks button", has_text="Add 1 new to notes").click(timeout=30000)
    assert "> “The Schrödinger equation is linear here and the rest”" in wait_notes(ui, "linear")


@pytest.mark.parametrize("waits", ["[900]", "[1500, 200]"])   # the first save can be the last to arrive
def test_copied_while_the_typing_box_is_closing(marked, waits):
    """Closing the box waits for a save: what is added meanwhile is saved too."""
    ui, page = marked, marked.page
    page.locator("#reader button", has_text="Add notes").click()
    page.locator("#reader textarea").fill("My own words")
    slow = """const f = window.fetch, waits = WAITS; let n = 0; window.fetch = async (u, o) => {
        if (String(u).includes('/api/update')) await new Promise(r => setTimeout(r, waits[Math.min(n++, waits.length - 1)]));
        return f(u, o); };""".replace("WAITS", waits)
    page.evaluate(slow)
    page.locator("#reader button", has_text="Hide typing box").click()
    page.locator(".marks button", has_text="Add 4 new to notes").click()
    assert wait_notes(ui, "check").startswith("My own words\n\n> ")
    page.locator("#reader textarea").wait_for(state="detached")
    page.locator("#reader .rendered", has_text="Key claim").wait_for()
    page.locator(".marks .hint", has_text="all in your notes").wait_for()
