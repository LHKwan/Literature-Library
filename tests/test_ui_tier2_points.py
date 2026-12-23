"""In the browser: what the simulated users of 24 December found."""
import json

import pytest

from helpers import text_pdf
from test_ui_reader import TITLE, open_reader

pytestmark = pytest.mark.browser


def change(root, **fields):
    """Change the first paper with a DOI in library.json; gives its key."""
    path = root / "library_tools" / "library.json"
    db = json.loads(path.read_text(encoding="utf-8"))
    rec = next(r for r in db["papers"] if r.get("doi") and r.get("key"))
    rec.update({**fields, "notices_for": rec["doi"].lower(), "notices_on": "2099-01-01"})
    path.write_text(json.dumps(db), encoding="utf-8")
    return rec["key"]


def test_bibtex_of_a_retracted_paper_warns(demo_library, start_app, open_page):
    key = change(demo_library, notices=[{"type": "retraction", "doi": "10.1/notice", "date": "2021-03-08"}])
    ui = open_page(start_app(demo_library))
    page = ui.page
    paper = page.locator("tr.paper", has_text="retracted").first
    paper.locator("button:text-is('BibTeX')").click()
    assert page.locator("#mbox .bibwarn").inner_text() == f"Before you cite: {key} (retracted)."
    page.keyboard.press("Escape")
    paper.locator("input.sel").check()
    page.click("button:has-text('Copy BibTeX')")
    page.wait_for_function(f"document.getElementById('toast').textContent.includes('Before you cite: {key} (retracted)')")
    page.locator("tr.paper", has_not_text="retracted").first.locator("button:text-is('BibTeX')").click()
    assert page.locator("#mbox .bib").count() == 1 and page.locator("#mbox .bibwarn").count() == 0
    assert not ui.errors


def test_an_entry_without_pdf_can_be_deleted(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.evaluate("""async () => { await fetch('/api/new_entry', {method: 'POST', headers: {'X-Token': CFG_TOKEN(), 'Content-Type': 'application/json'},
        body: JSON.stringify({fields: {kind: 'talk', title: 'A talk typed twice', authors: 'Jane Doe', year: '2020'}})}); }""".replace(
        "CFG_TOKEN()", "window.LIBRARY_TOKEN"))
    page.reload()
    paper = page.locator("tr.paper", has_text="A talk typed twice")
    paper.locator("text=Details").first.click()
    before = len(ui.db())
    page.once("dialog", lambda d: d.accept())
    page.click("tr.details button:has-text('Delete entry')")
    paper.wait_for(state="detached")
    assert len(ui.db()) == before - 1 and "A talk typed twice" not in (demo_library / "library.bib").read_text(encoding="utf-8")
    assert not ui.errors


def test_a_pdf_renamed_outside_opens_without_a_rescan(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    page = ui.page
    f = next(r for r in ui.db().values() if r["title"].startswith(TITLE))["files"][0]
    old = demo_library / "papers" / f["folder"] / f["name"]
    old.rename(old.with_name("my own name.pdf"))
    open_reader(page)
    page.wait_for_function("document.querySelector('#reader iframe').src.includes('my%20own%20name.pdf') || document.querySelector('#reader iframe').src.includes('my+own+name.pdf')")
    page.frame_locator("#reader iframe").locator(".textLayer span").first.wait_for(timeout=30000)
    assert not [e for e in ui.errors if "404" in e]


def numbered(n):
    return [f"[{n}] A. Author, A title of the paper with number {n} that is long,", f"Journal of Tests {n}, 100 (2001)."]


def test_reference_whose_link_aims_at_the_entry_before_it(library, start_app, open_page):
    """As in PDFs made with dvips: the target is the last line of the entry before."""
    refs = ["References"] + [line for n in range(1, 9) for line in numbered(n)]
    text_pdf(library / "papers" / "old.pdf", [["see [5] for more"] + ["text"] * 10, refs], links=[(0, 0, 1)])
    ui = open_page(start_app(library), viewport=(1300, 850))
    page = ui.page
    page.locator("tr.paper a.title").first.click()
    frame = page.frame_locator("#reader iframe")
    frame.locator(".textLayer span").first.wait_for(timeout=30000)
    fr = page.locator("#reader iframe").element_handle().content_frame()
    # the link's own target is the top of the page: aim it lower, at the last line of entry 4
    y = fr.evaluate("""async () => (await (await PDFViewerApplication.pdfDocument.getPage(2)).getTextContent()).items
        .find(i => i.str.startsWith('Journal of Tests 4,')).transform[5]""")
    fr.evaluate("""y => { const doc = PDFViewerApplication.pdfDocument, get = doc.getPage.bind(doc);
        doc.getPage = async n => { const p = await get(n); if (n === 1) { const all = p.getAnnotations.bind(p);
            p.getAnnotations = async o => (await all(o)).map(a => a.dest ? {...a, dest: [1, {name: 'XYZ'}, 50, y + 8, null]} : a); } return p; }; }""", y)
    link = frame.locator(".linkAnnotation a").first
    link.wait_for(state="attached")
    link.hover()
    box = frame.locator("#libraryPreview")
    box.wait_for(state="visible", timeout=10000)
    region = json.loads(box.get_attribute("data-region"))
    shown = fr.evaluate("""async r => (await (await PDFViewerApplication.pdfDocument.getPage(2)).getTextContent()).items
        .filter(i => i.str.trim() && i.transform[5] > r.bottom && i.transform[5] + 5 < r.top).map(i => i.str)""", region)
    assert shown == numbered(5)
    # Esc closes the small window first, then the reader
    fr.locator("#viewerContainer").evaluate("e => e.focus()")
    page.keyboard.press("Escape")
    assert box.is_hidden() and page.locator("#reader.on").count() == 1
    page.keyboard.press("Escape")
    page.wait_for_selector("#reader:not(.on)", state="attached")
    assert not ui.errors
