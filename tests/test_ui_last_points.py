"""The points of the final test run, on the page: searching by names with initials and by years, the
cards of finished tasks, pasted summaries, and the buttons during a conflict."""
import json

import pytest

from helpers import read_saved
from test_ui_keeptext import make_conflict

pytestmark = pytest.mark.browser

TITLE = "Notes on discrete phase spaces"
PEOPLE = {"Steven R. White": 1993, "Guifré Vidal": 2003, "Ulrich Schollwöck": 2011, "John Cardy": 2015}


@pytest.fixture
def ui(demo_library, start_app, open_page):
    path = demo_library / "library_tools" / "library.json"
    db = json.loads(read_saved(path))
    for rec, (name, year) in zip(db["papers"], PEOPLE.items()):
        given, _, family = name.rpartition(" ")
        rec.update({"authors": [{"given": "Sam", "family": "Other"}, {"given": given, "family": family}], "year": year,
                    "locked": True})
    for rec in db["papers"][len(PEOPLE):]:
        rec["year"] = 1980
    db["papers"][0]["arxiv"] = "1602.03837"
    path.write_text(json.dumps(db), encoding="utf-8")
    return open_page(start_app(demo_library), viewport=(1300, 800))


def found(ui, query, field):
    ui.page.select_option("#field", field)
    ui.page.fill("#q", query)
    ui.page.wait_for_timeout(250)
    text = " ".join(ui.page.locator("tr.paper .c-auth").all_inner_texts())
    return {name for name in PEOPLE if name.split()[-1] in text}


@pytest.mark.parametrize("field", ["author", "all"])
def test_names_with_initials(ui, field):
    """Without a field, initials may also stand elsewhere in the entry ("J. Phys."), so those who
    must not be found are only checked for authors."""
    white, vidal, cardy, scholl = "Steven R. White", "Guifré Vidal", "John Cardy", "Ulrich Schollwöck"
    for query, right in [("White, S.", {white}), ("White, S. R.", {white}), ("S. R. White", {white}), ("S.R. White", {white}),
                         ("White S. R.", {white}), ("Vidal, G.", {vidal}), ("Cardy, J.", {cardy}), ("White, J.", set()),
                         ("White, S. Q.", set()), ("schollwoeck", {scholl}), ("Schollwöck, U.", {scholl}),
                         ("schollwock", {scholl})]:
        assert found(ui, query, field) == right or (field == "all" and not right), query
    assert not ui.errors


def test_years_and_addresses(ui):
    names = list(PEOPLE)
    for query, right in [("2011-", names[2:]), (">2011", names[3:]), (">= 2011", names[2:]), ("<2003", names[:1]),
                         ("-2003", names[:2]), ("2003–2011", names[1:3]), ("2015", names[3:])]:
        assert found(ui, query, "year") == set(right), query
    assert found(ui, "arxiv.org/pdf/1602.03837v2.pdf", "all") == {names[0]}


def test_cards_never_cover_the_buttons(ui):
    page = ui.page
    job = {"state": "done", "log": ["a line"] * 30, "notice": "Added, but there is no PDF of it on arXiv.", "error": ""}
    page.route("**/api/job", lambda r: r.fulfill(json={"job": "x"}))
    page.route("**/api/job/x", lambda r: r.fulfill(json=job))
    for n in range(8):
        job["notice"] = f"Added, but there is no PDF of paper {n} on arXiv."
        page.click("header button:has-text('Rescan')")
        page.wait_for_function("n => document.querySelectorAll('#job .jobcard.done').length === n", arg=n + 1)
    boxes = page.evaluate("""() => { const b = q => document.querySelector(q).getBoundingClientRect();
        return [b('header').bottom, b('#job').top, b('#job').bottom, innerHeight]; }""")
    assert boxes[0] <= boxes[1] and boxes[2] <= boxes[3]
    assert page.evaluate("document.querySelector('#job').lastElementChild.getBoundingClientRect().bottom <= innerHeight"), \
        "the newest card is shown whole"
    page.click("header button:has-text('Settings')", timeout=3000)
    page.keyboard.press("Escape")
    page.click("#job button:has-text('Close all')")
    assert page.locator("#job .jobcard").count() == 0 and page.locator("#job button").count() == 0
    assert not ui.errors


@pytest.mark.parametrize("reply, kept", [
    ("Here's a summary of the paper:\n\n> A new method for $x$.\n> It works.\n\nI hope this helps! Would you like a longer one?",
     "A new method for $x$.\nIt works."),
    ("Sure! Here is the summary: A new method. Let me know if you want it shorter!", "A new method."),
    ("A new method.\n\n---\n\nIf you'd like, I can also compare it with DMRG.", "A new method."),
    ("They hope that this helps experiments, for $a > b$.", "They hope that this helps experiments, for $a > b$.")])
def test_chatter_around_a_pasted_summary(ui, reply, kept):
    ui.app.call("/api/ai", {"provider": "chat"})
    page = ui.open()
    page.locator("tr.paper", has_text=TITLE).click()
    page.locator("tr.details button", has_text="Summarize with claude.ai").click()
    page.locator("#mbox textarea").fill(reply)
    page.wait_for_timeout(400)
    page.locator("#mbox button.primary").click()
    page.wait_for_selector("#modal", state="hidden")
    texts = [r["summary"] for r in ui.db().values()]
    assert " ".join(kept.split()) in [" ".join(t.split()) for t in texts]


def test_hiding_the_box_in_a_conflict_says_why_not(demo_library, start_app, open_page):
    ui = open_page(start_app(demo_library))
    make_conflict(ui)
    ui.page.locator("tr.details .notes button", has_text="Hide typing box").click()
    ui.page.locator("#toast", has_text="which version of this note to keep").wait_for()
    assert ui.page.locator("tr.details .notes textarea").is_visible()
