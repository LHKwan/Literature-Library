"""What was found before and in round 14 of the test users: publishers, editors, "Jr." and collaborations, PDFs of other works with the
same title, long questions to Crossref, and what the app says."""
import json
import re
import urllib.parse

import pytest

from helpers import text_pdf
from litlib import citations, finding, firststart, metadata, openaccess, updates
from litlib.bibtex import bibtex
from litlib.cleanup import better_title, tidy_publisher
from litlib.library import Library, checking, citing
from litlib.library.database import DatabaseMixin
from litlib.people import complete_people
from litlib.reading_lists import parse_reading_list
from litlib.records import new_record
from litlib.settings import NetworkError
from litlib.text import without_suffix

BOOK_PEOPLE = finding.people_of_book   # the fixtures replace it


@pytest.mark.parametrize("name, tidy", [
    ("WORLD SCIENTIFIC", "World Scientific"), ("CRC PRESS", "CRC Press"), ("IEEE", "IEEE"), ("Cambridge University Press (CUP)", "Cambridge University Press"),
    ("Elsevier BV", "Elsevier"), ("Springer Science and Business Media LLC", "Springer Science and Business Media"), ("John Wiley & Sons, Inc.", "John Wiley & Sons"),
    ("World Scientific Publishing Co. Pte. Ltd.", "World Scientific Publishing"), ("Springer Berlin Heidelberg", "Springer Berlin Heidelberg"), ("", "")])
def test_publishers(name, tidy):
    assert tidy_publisher(name) == tidy


@pytest.mark.parametrize("doubts, year, says", [
    ([], 1987, "cited as a preprint (Semantic Scholar: Physics Now, of 1987: perhaps another paper of the same title)"),
    ([], 2005, "cited as a preprint (Semantic Scholar: Physics Now)"),
    (["cited as a preprint (INSPIRE: Contemp. Phys. 5, 1 (1990))"], 1987, None)])
def test_an_older_article_of_the_same_title(library, scan, monkeypatch, doubts, year, says):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2005", title="A method", authors=[{"given": "Ada", "family": "Byron"}], year=2005,
                                  arxiv="hep-th/0500001", type="preprint", published=False, doubts=list(doubts)))
    monkeypatch.setattr(checking, "semantic_fields", lambda papers, fields, patient=True: [{"venue": "Physics Now", "year": year}])
    lib._check_venues()
    assert lib.doubts(lib.records[0]) == (doubts or [says])


# --- titles and people --------------------------------------------------------------------------------------
@pytest.mark.parametrize("title, other, want", [
    ("Study of high-p T particles in Pb", "Study of high-pT particles in Pb", "Study of high-pT particles in Pb"),
    ("Superconductors of class A in Pb", "Superconductors of class A in Pb", "Superconductors of class A in Pb"),
    ("The simulation code gadget-2 for cosmology", "The simulation code GADGET-2 for cosmology", "The simulation code GADGET-2 for cosmology"),
    ("The simulation code gadget-2", "THE SIMULATION CODE GADGET-2", "The simulation code gadget-2"),
    ("Suppression of High-$p_T$ hadrons", "Suppression of high $p_T$ hadrons", "Suppression of High-$p_T$ hadrons")])
def test_titles(title, other, want):
    assert better_title(title, other) == want


def someone(family, given="A."):
    return {"given": given, "family": family}


def test_what_inspire_adds():
    book = {"type": "edited-book", "authors": [someone("Hwa", "Rudolph C."), someone("Wang", "Xin-Nian")]}
    assert "editors" in complete_people(book, {"editors": [someone("Hwa", "R.C."), someone("Wang", "X.N.")]}) and book["editors_only"]
    book = {"type": "edited-book", "authors": [someone("Zee")]}
    assert not complete_people(book, {"authors": [someone("Zee")], "editors": []}) and not book.get("editors_only")
    paper = {"type": "journal-article", "authors": [someone("Callan", "Curtis G."), someone("Coleman", "S.")]}
    assert complete_people(paper, {"authors": [someone("Callan", "Curtis G., Jr."), someone("Coleman", "Sidney")]})
    assert without_suffix(paper["authors"][0]["family"]) == "Callan" != paper["authors"][0]["family"] and "Callan, Jr., Curtis G. and" in bibtex(
        {**paper, "title": "T", "key": "K", "year": 1970, "published": True, "journal": "J"})
    few = {"type": "journal-article", "authors": [someone("Adams", "J.")]}
    many = {"type": "journal-article", "authors": [someone(f"Name{chr(97 + i % 26)}{chr(97 + i // 26)}") for i in range(60)]}
    assert not complete_people(few, {"groups": ["STAR Collaboration"]})
    assert complete_people(many, {"groups": ["STAR Collaboration"]}) == "STAR Collaboration" and many["authors"][-1]["family"] == "STAR Collaboration"
    assert not complete_people(many, {"groups": ["STAR Collaboration"]}) and not complete_people(many, {})


def test_the_people_of_a_book(monkeypatch):
    book = {"type": "book", "title": "Plasma", "authors": [someone("Hwa", "R.C.")], "editors_only": True}
    monkeypatch.setattr(finding, "_inspire", lambda q, size: [book])
    assert BOOK_PEOPLE("9789812380777") == ([someone("Hwa", "R. C.")], True)

    def silent(*a):
        raise NetworkError("inspirehep.net: no answer")
    monkeypatch.setattr(finding, "_inspire", silent)
    monkeypatch.setattr(finding, "_crossref", lambda params: [{"type": "book", "authors": [someone("Hwa")]}])
    assert BOOK_PEOPLE("9789812380777") == ([someone("Hwa")], False)
    monkeypatch.setattr(finding, "_crossref", silent)
    with pytest.raises(NetworkError):
        BOOK_PEOPLE("9789812380777")


@pytest.mark.parametrize("kind, own, people, editors, field", [
    ("book-chapter", ["Kolb"], ["Hwa"], False, "editors"),    # Crossref calls the editors authors
    ("book-chapter", ["Hwa"], ["Hwa"], False, None),          # a chapter of one's own book
    ("book-chapter", ["Hwa"], ["Hwa"], True, "editors"),
    ("edited-book", [], ["Dodelson"], False, "authors"), ("edited-book", ["Zee"], ["Other"], False, None)])
def test_asked_for_by_the_isbn(monkeypatch, kind, own, people, editors, field):
    monkeypatch.setattr(finding, "people_of_book", lambda code: ([someone(p) for p in people], editors))
    meta = metadata._with_book_people({"type": kind, "title": "T", "authors": [someone(p) for p in own]}, {"isbns": ["9789812380777"]})
    assert [a["family"] for a in meta["authors"]] == (people if field == "authors" else own)
    assert [a["family"] for a in meta.get("editors") or []] == (people if field == "editors" else [])


# --- PDFs of other works ------------------------------------------------------------------------------------
NOTES = "An Introduction to Modern Cosmology. J. Garcia-Bellido. Lectures given at a school. 10.1000/none " + "words of the text " * 40


@pytest.mark.parametrize("rec, fits", [
    ({"title": "An Introduction to Modern Cosmology", "type": "edited-book", "authors": [someone("Dodelson")]}, False),
    ({"title": "An Introduction to Modern Cosmology", "type": "edited-book", "authors": []}, False),
    ({"title": "An Introduction to Modern Cosmology", "type": "book", "authors": [someone("Garcia-Bellido")]}, True),
    ({"title": "An Introduction to Modern Cosmology", "type": "journal-article", "authors": []}, True)])
def test_a_book_with_the_title_of_other_works(rec, fits):
    assert openaccess.shows({"doi": "10.1016/b978", **rec}, NOTES) == fits


def test_a_title_alone_finds_nothing_on_arxiv(monkeypatch):
    monkeypatch.setattr(metadata, "arxiv_entries", lambda q, **k: [{"title": "Modern Cosmology", "authors": [someone("Garcia-Bellido")], "year": 2004, "doi": "", "arxiv": "hep-ph/0407111"}])
    assert metadata.arxiv_search({"title": "Modern Cosmology", "authors": [], "year": 2003, "doi": "10.1016/b978"}) is None
    assert metadata.arxiv_search({"title": "Modern Cosmology", "authors": [someone("Garcia-Bellido")], "year": 2004, "doi": ""})


# --- Crossref refuses long questions -------------------------------------------------------------------------
@pytest.mark.parametrize("limit, code", [(14, 403), (3, 403), (3, 400)])
def test_a_question_is_split(monkeypatch, limit, code):
    asked = []

    def http(url, **k):
        dois = re.findall(r"doi:(10[^,&]+)", urllib.parse.unquote(url))
        asked.append(len(dois))
        if len(dois) > limit:
            raise NetworkError(f"api.crossref.org: HTTP {code}")
        return json.dumps({"message": {"items": [{"DOI": d} for d in dois]}})
    monkeypatch.setattr(citations, "http_get", http)
    monkeypatch.setattr(updates, "http_get", http)
    dois = [f"10.1000/{i}" for i in range(19)]
    assert set(citations.crossref_fields(dois, "title")) == set(updates.crossref_notices(dois)) == set(dois)
    assert max(asked) <= 19


def test_a_refusal_of_everything_ends_soon(monkeypatch):
    asked = []

    def http(url, **k):
        asked.append(url)
        raise NetworkError("api.crossref.org: HTTP 403")
    monkeypatch.setattr(updates, "http_get", http)
    with pytest.raises(NetworkError):
        updates.crossref_notices([f"10.1000/{i}" for i in range(12)])
    assert len(asked) <= 5


# --- what the app says and asks ------------------------------------------------------------------------------
def test_numbers_in_the_other_box(library, scan):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2005", title="A method", authors=[someone("Byron")], doi="", arxiv=""))
    assert lib.typed_ids("a", "", "10.1000/x1") == ("10.1000/x1", "")
    with pytest.raises(ValueError, match="not an arXiv number"):
        lib.typed_ids("a", "", "Kolb 2004")


def test_a_damaged_library_is_not_called_missing(library, scan):
    text_pdf(library / "papers" / "a.pdf", [["words"] * 5])
    lib = scan()
    lib.save()
    backups = library / "library_tools" / "backups"
    backups.mkdir(exist_ok=True)
    path = library / "library_tools" / "library.json"
    (backups / "library_20261229-010101.json").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text("{ damaged", encoding="utf-8")
    try:
        firststart.offer_backup(path, backups, assume_yes=True)
        said = Library(library, library / "library_tools").rescued
    finally:
        DatabaseMixin.damaged = ""
    assert "was damaged (it is kept as damaged-library" in said and "missing (deleted" not in said


def test_a_second_notes_file_is_not_written_twice(library, scan):
    text_pdf(library / "papers" / "a.pdf", [["words"] * 5])
    lib = scan()
    rec = lib.records[0]
    lib.write_note(rec, "# Notes\n\nfirst\n\nmine")
    path = lib.note_path(rec)
    other = path.with_name(path.stem + "-LAPTOP.md")
    other.write_text("# Notes\n\nfirst\n\ntheirs\n", encoding="utf-8")
    lib._join_note(rec, other)
    assert lib.read_note(rec)[0].split() == ["#", "Notes", "first", "mine", "theirs"]


def test_a_remark_is_no_heading():
    items, unused = parse_reading_list("ask Priya where the slides from the retreat are\n- 2004.09812\n\nspin liquids\n- 2004.09813\n")
    assert [i["headings"] for i in items] == [[], ["spin liquids"]] and any("Priya" in u["text"] for u in unused)


def test_a_new_key_is_told(library, scan, capsys):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Kolb2004", title="Flow", authors=[someone("Kolb")], year=2004, type="journal-article", published=True, journal="J", doi="10.1000/k"))
    lib.edit_meta("a", {"key": "KolbHeinz2004"})
    assert "Kolb2004 is now KolbHeinz2004" in capsys.readouterr().out


def test_the_year_of_the_journal(monkeypatch, library, scan):
    todo = [{"doi": "10.1000/a", "title": "x", "year": "2001", "by": []}, {"doi": "10.1000/b", "title": "x", "year": "2007", "by": []}]
    lib, kept = scan(), {}
    monkeypatch.setattr(lib, "_without_title", lambda: todo)
    monkeypatch.setattr(lib, "_keep_titles", lambda entries, about, sure: kept.update({e["doi"]: dict(a) for e, a in zip(entries, about)}))
    monkeypatch.setattr(citing, "inspire_descriptions", lambda papers: [{}, {"title": "B", "abstract": "b", "year": "2008"}])
    monkeypatch.setattr(citing, "semantic_descriptions", lambda papers: [{"title": "A", "abstract": "a", "year": "2001"} for _ in papers])
    monkeypatch.setattr(citing, "crossref_descriptions", lambda papers: [{"title": "A", "year": "2002"} for _ in papers])
    lib._name_outsiders(set())
    assert kept["10.1000/a"]["year"] == "2002" and kept["10.1000/b"]["year"] == "2008"
