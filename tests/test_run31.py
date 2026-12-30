"""What the second full round after the jumps between quotes and highlights found, in the program."""
import pytest

from litlib import finding, metadata
from litlib.bibfile import describe, read_bib
from litlib.bibtex import bibtex
from litlib.crosscheck import disagreements
from litlib.library import adding
from litlib.reading_lists import A_BOOK, NO_DOI, parse_reading_list
from litlib.suspicions import suspicions
from litlib.text import bare_doi

from helpers import blank_pdf, text_pdf
from test_ui_jumps import highlighted
from test_ui_marks import annotate


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


def person(family, given="J."):
    return {"given": given, "family": family}


def paper(**more):
    return {"title": "A title", "authors": [person("Roe")], "year": 2006, "journal": "", "volume": "", "issue": "", "pages": "", "doi": "", "arxiv": "",
            "type": "journal-article", "published": True, **more}


# --- the arXiv number of a published paper ------------------------------------------------------------------
REVIEW = {"title": "Dynamics of dark energy", "authors": [person("Copeland"), person("Sami"), person("Tsujikawa")], "year": 2006, "doi": "", "arxiv": "hep-th/0603057", "journal_ref": ""}


@pytest.mark.parametrize("authors, same", [(["Copeland", "Rajantie", "Contaldi", "Dauncey", "Stoica"], False), (["Copeland"], True),
                                           (["Copeland", "Sami", "Tsujikawa", "Rajantie", "Stoica"], True), (["Copeland", "Sami"], True)])
def test_one_title_by_other_people(monkeypatch, authors, same):
    """A talk with the title of a review and one common author does not get the review's number. A list that names
    the first author only, or the editors too, still does."""
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: [dict(REVIEW)])
    monkeypatch.setattr(metadata, "_numbered_by_inspire", lambda target: None)
    found = metadata.arxiv_search({"title": "Dynamics of Dark Energy", "authors": [person(a) for a in authors], "year": 2007, "doi": "10.1063/1.1"})
    assert bool(found) is same


def test_a_doi_with_two_slashes():
    assert bare_doi("10.1103//RevModPhys.80.517") == bare_doi("https://doi.org/10.1103//RevModPhys.80.517") == "10.1103/RevModPhys.80.517"
    assert bare_doi("10.1002/(sici)1//2") == "10.1002/(sici)1//2", "only the first ones"


# --- titles -------------------------------------------------------------------------------------------------
def test_a_title_that_lost_its_formulas():
    meta = {"title": "Renormalisation of?4-Theory on Noncommutative?4 in the Matrix Base", "authors": [person("Grosse")], "doi": "10.1/x"}
    fixed = metadata._with_lost_letters(dict(meta), {"title": "Renormalisation of \u03c6^4-theory on noncommutative R^4 in the matrix base"})
    assert bibtex(paper(key="K", **{**meta, "title": fixed["title"]})).count("$^4$") == 2
    assert "?" not in fixed["title"]


@pytest.mark.parametrize("title, lost", [("Renormalisation of ?4-theory", True), ("Renormalisation of?4-theory", True), ("What is life? A study", False), ("Is it real?", False)])
def test_a_title_with_a_sign_missing_is_marked(title, lost):
    assert any("lost" in str(s) for s in suspicions(paper(title=title))) is lost


def test_a_subtitle_that_only_inspire_has():
    inspire = {"titles": ["Noncommutative geometry and matrix theory: Compactification on tori"], "authors": [person("Roe")]}
    told = disagreements(paper(title="Noncommutative Geometry and Matrix Theory"), inspire)
    assert any("Compactification on tori" in str(t) for t in told)
    assert not disagreements(paper(title="Noncommutative Geometry and Matrix Theory: Compactification on Tori"), inspire)
    assert not disagreements(paper(title="Noncommutative Geometry and Matrix Theory"), {**inspire, "titles": [*inspire["titles"], "Noncommutative geometry and matrix theory"]})


# --- importing ----------------------------------------------------------------------------------------------
def test_a_chapter_of_the_book_that_the_title_names():
    entries = read_bib("@inbook{p93, author={Peebles, P. J. E.}, title={Principles of Physical Cosmology}, chapter={13}, year={1993}, publisher={Princeton University Press}}\n"
                       "@inbook{q93, author={Peebles, P. J. E.}, title={The start}, booktitle={A book}, year={1993}, publisher={Press}}")[0]
    whole, part = (describe(e) for e in entries)
    assert whole["kind"] == "book" and whole["meta"]["note"] == "Chapter 13" and whole["meta"]["publisher"] == "Princeton University Press"
    assert part["kind"] == "chapter"


def test_a_heading_that_is_a_paper_leaves_the_status_in_force():
    title = "Tripp 1998 A two-parameter luminosity correction"
    text = f"Read\n{title}\n- arXiv:2004.09812\n"
    items, _ = parse_reading_list(text)
    assert items[0]["headings"] == [title]
    items, unused = parse_reading_list(text, [title])
    assert items[0]["section"] == "Read" and not items[0]["headings"]
    assert [(u["text"], u["section"]) for u in unused if u["text"] == title] == [(title, "Read")]


def test_why_a_line_was_not_added(lib, monkeypatch):
    for kind, reason in (("journal-article", NO_DOI), ("book", A_BOOK)):
        monkeypatch.setattr(adding, "named_in", lambda text, kind=kind: [paper(type=kind)])
        out = lib.import_preview("- A two-parameter luminosity correction for supernovae")
        assert [u["reason"] for u in out["unused"]] == [reason]


def test_a_title_of_common_words(monkeypatch):
    asked, other = [], {**REVIEW, "title": "Something about the dark"}
    monkeypatch.setattr(finding, "arxiv_entries", lambda q, **k: asked.append(q["search_query"]) or ([dict(REVIEW)] if q["search_query"].startswith("ti:") else [dict(other)] * 6))
    assert finding._arxiv(["dynamics", "dark", "energy"], "Dynamics of dark energy")[-1]["arxiv"] == REVIEW["arxiv"]
    assert asked[-1] == 'ti:"Dynamics of dark energy"' and len(asked) == 2


def test_an_entry_without_a_doi_is_completed(lib, monkeypatch):
    told = []
    monkeypatch.setattr(adding, "notice", told.append)
    lib.records.append(dict(lib._new_entry(paper(title="Discovery of a supernova", journal="Nature")), state="ok"))
    lib._finalise()
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: paper(title="Discovery of a supernova", journal="Nature", volume="391", pages="51-54", doi="10.1038/34124", arxiv="astro-ph/9712212"))
    lib.add("10.1038/34124")
    rec = lib.records[-1]
    assert (rec["doi"], rec["volume"], rec["journal"], rec["arxiv"]) == ("10.1038/34124", "391", "Nature", "astro-ph/9712212")
    assert any("volume" in t and "arXiv number" in t and "journal" not in t for t in told)


# --- PDFs ---------------------------------------------------------------------------------------------------
def test_a_separated_pdf_keeps_the_name_you_gave(library, scan, fake_meta):
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    blank_pdf(library / "papers" / "mine.pdf", keywords="2")
    lib = scan()
    paper = next(r for r in lib.records if r["state"] == "ok")
    lone = next(r for r in lib.records if r is not paper)
    lone["files"][0].update(role="other", app_name="Byron2020_Attachment.pdf", own_name=True, original_name="calc.pdf")
    paper["files"] += lone["files"]
    lib.records.remove(lone)
    new = lib.find(lib.separate_file(paper["id"], paper["files"][1]["sha1"], "")["id"])
    assert new["files"][0]["name"] == "mine.pdf" and new["title"] == "mine"


def test_an_attached_copy_with_highlights_opens_first_at_once(library, scan, fake_meta):
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    annotate(text_pdf(library / "papers" / "mine.pdf", [["words that say nothing about it"]]), [(0, highlighted([0]))])
    lib = scan()
    paper = next(r for r in lib.records if r["state"] == "ok")
    f = next(r for r in lib.records if r is not paper)["files"][0]
    lib.attach_to(next(r for r in lib.records if r is not paper)["id"], f["sha1"], f["folder"], paper["id"], "main")
    assert [g.get("marks", 0) for g in lib.find(paper["id"])["files"]] == [1, 0]
