"""Maths in notes: MathJax shipped with the app, physics macros, own macros, dollar signs."""
import json

import pytest

pytestmark = pytest.mark.browser

NOTE = r"""Maths $\ket{\psi}$, $\Tr\rho$, $\expval{O}$, $\braket{a}{b}$, $\braket{a|b}$, $a \div b$, $\bm{x}$.

It cost $5 and $6, or \$7, and `$x$` is code. With spaces $ y $. Spin $S=\tfrac12$.
"""
TITLE = "Diffusive relaxation"


@pytest.fixture
def ui(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    ui.asked = []
    ui.page.on("request", lambda r: ui.asked.append(r.url))
    ui.open()
    return ui


def draw_note(ui, text):
    """Write the text in the paper's notes in Details; return the drawn note."""
    page = ui.page
    if not page.locator("tr.details").count():
        page.locator("tr.paper", has_text=TITLE).first.click()
    page.locator("tr.details .notes button", has_text="notes").first.click()
    page.locator("tr.details .notes textarea").fill(text)
    page.locator("tr.details .notes button", has_text="Hide typing box").click()
    note = page.locator("tr.details .notes .rendered")
    note.locator("mjx-container").first.wait_for()
    page.wait_for_timeout(300)
    return note


def unknown(note):
    """Commands drawn in red because MathJax does not know them."""
    return note.locator("mjx-mtext[style*='red'], mjx-merror").count()


def symbols(note):
    """The characters MathJax drew, by code (it draws them with CSS, not as text)."""
    return note.evaluate("n => [...n.querySelectorAll('mjx-c')].map(c => c.className.replace(/^mjx-c| .*$/g, ''))")


def test_maths_needs_no_internet_and_knows_physics(ui):
    note = draw_note(ui, NOTE)
    assert unknown(note) == 0
    assert note.locator("mjx-container").count() == 9
    drawn = symbols(note)
    assert "F7" in drawn                                  # \div is still the division sign
    assert drawn.count("27E9") == 4                       # one ⟩ each: ket, expval, both brakets
    text = note.inner_text()
    assert "It cost $5 and $6, or $7, and $x$ is code" in text.replace("\xa0", " ")
    assert not [u for u in ui.asked if "jsdelivr" in u]
    assert not ui.page.locator("#mjnote").count() and not ui.errors


def test_same_in_the_reader(ui):
    draw_note(ui, NOTE)
    page = ui.page
    page.locator("tr.paper a.title", has_text=TITLE).click()
    page.wait_for_selector("#reader.on")
    page.locator("#reader button", has_text="Notes").first.click()
    note = page.locator("#reader .notes .rendered")
    note.locator("mjx-container").first.wait_for()
    page.wait_for_timeout(300)
    assert unknown(note) == 0 and note.locator("mjx-container").count() == 9
    assert not ui.errors


def test_own_macros(ui):
    page = ui.page
    note = draw_note(ui, r"In $\Hil$, $\sgn x$ and $\half{y}$.")
    assert unknown(note) == 3
    page.click("header button:has-text('Settings')")
    box = page.locator("#mbox textarea.macros")
    box.fill("\\usepackage{amsmath}  % pasted from a preamble\n"
             "\\newcommand{\\Hil}{\\mathcal{H}}\n\\DeclareMathOperator{\\sgn}{sgn}\n"
             "\\providecommand*{\\half}[1]{\\frac{#1}{2}}\n\\newcommand{\\broken}{\\frac{1}")
    box.blur()
    bad = page.locator("#mbox .macrobad")
    bad.wait_for()
    assert "\\broken" in bad.inner_text() and "Hil" not in bad.inner_text()
    page.keyboard.press("Escape")
    note = page.locator("tr.details .notes .rendered")
    note.locator("mjx-container").first.wait_for()
    page.wait_for_timeout(300)
    assert unknown(note) == 0
    ui.open()                                             # kept in the library, not in the page
    page.locator("tr.paper", has_text=TITLE).first.click()
    note.locator("mjx-container").first.wait_for()
    page.wait_for_timeout(300)
    assert unknown(note) == 0
    db = json.loads((ui.app.root / "library_tools" / "library.json").read_text(encoding="utf-8"))
    assert "\\DeclareMathOperator{\\sgn}{sgn}" in db["macros"]
    assert not ui.errors


def test_note_when_mathjax_is_missing(ui):
    page = ui.page
    page.route("**/mathjax/**", lambda route: route.abort())
    ui.open()
    page.locator("tr.paper", has_text=TITLE).first.click()
    page.locator("tr.details .notes button", has_text="notes").first.click()
    page.locator("tr.details .notes textarea").fill("$x$")
    note = page.locator("#mjnote")
    note.wait_for(timeout=8000)
    assert "library_tools/mathjax" in note.inner_text()


def test_read_only_page_uses_the_web(ui):
    page = (ui.app.root / "library.html").read_text(encoding="utf-8")
    assert "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml-full.js" in page
    assert "__MATHJAX__" not in page
