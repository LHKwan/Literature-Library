"""What the third full round after the jumps between quotes and highlights found, in the program."""
import json

import pytest

from helpers import blank_pdf
from litlib import citations
from litlib.bibtex import bibtex
from litlib.library import adding, bibimport
from litlib.records import same_paper


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


def person(family, given="J."):
    return {"given": given, "family": family}


def paper(**more):
    return {"title": "A title", "authors": [person("Roe")], "year": 2006, "journal": "", "journal_abbr": "", "volume": "", "issue": "", "pages": "", "doi": "", "arxiv": "",
            "type": "journal-article", "published": True, "publisher": "", "abstract": "", **more}


GV = "On the Gauge Theory/Geometry Correspondence. Rajesh Gopakumar and Cumrun Vafa. " + "We study M-theory and topological strings on Calabi-Yau spaces. " * 6


@pytest.mark.parametrize("title, right", [("M-Theory and Topological Strings--I", False), ("On the gauge theory/geometry correspondence", True)])
def test_a_sister_paper_is_asked_about(lib, title, right):
    """Same authors, words that the PDF uses too: but the PDF has the title it is filed under."""
    rec = {"title": "On the Gauge Theory/Geometry Correspondence"}
    assert lib._looks_right(rec, paper(title=title, authors=[person("Gopakumar")]), GV, True) is right
    assert lib._looks_right({"title": "scan 12"}, paper(title="M-Theory and Topological Strings--I", authors=[person("Gopakumar")]), GV, True), "filed under another title"


def test_a_book_of_lectures(lib, monkeypatch):
    """The publisher registers the chapter as a talk: the kind and the ISBN of the file stay, and the publisher is printed."""
    text = ("@incollection{p17, author={Roe, J.}, title={The problem}, booktitle={New Frontiers}, publisher={World Scientific}, year={2017}, pages={353--397}, doi={10.1142/1_0006}}\n"
            "@book{b82, author={Roe, J.}, title={Quantum fields}, publisher={CUP}, year={1982}, isbn={978-0-521-27858-4}, doi={10.1017/b}}")
    found = {"10.1142/1_0006": paper(title="The problem", journal="New Frontiers", publisher="World Scientific", year=2017, pages="353-397", doi="10.1142/1_0006", type="proceedings-article"),
             "10.1017/b": paper(title="Quantum fields", publisher="CUP", year=1982, doi="10.1017/b", type="book", isbn="9780521233859")}
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: dict(found[ids["doi"]]))
    lib.bib_import(text, {})
    lib.complete_import()
    chapter, book = (next(r for r in lib.records if r["title"] == t) for t in ("The problem", "Quantum fields"))
    assert bibtex(chapter).startswith("@incollection") and "World Scientific" in bibtex(chapter)
    assert book["isbn"].replace("-", "") == "9780521278584"


def test_the_publisher_of_proceedings():
    talk = paper(key="K", journal="Proceedings of X", publisher="World Scientific", type="proceedings-article", doi="10.1/x")
    assert "publisher" in bibtex(talk) and "publisher" not in bibtex({**talk, "volume": "133"})


def test_pages_typed_with_spaces():
    text = lambda pages: bibtex(paper(key="K", journal="J. X", pages=pages))   # noqa: E731
    assert "{101--120}" in text("101 - 120") and "{101--120}" in text("101 -- 120")


def test_one_book_by_its_isbn():
    one = paper(title="Quantum Invariants of Knots", type="book", isbn="978-3-11-013704-0", authors=[person("Turaev")], year=1994)
    two = {**one, "title": "Quantum invariants of knots and 3-manifolds", "isbn": "9783110137040", "year": 2010}
    assert same_paper(one, two)
    assert not same_paper(one, {**two, "isbn": "9783110137041"}) and not same_paper(one, {**two, "authors": [person("Roe")]})
    assert not same_paper({**one, "type": "book-chapter"}, {**two, "type": "book-chapter"}), "two chapters of one book"


# --- links to INSPIRE ---------------------------------------------------------------------------------------
@pytest.fixture
def inspire(monkeypatch):
    asked = []
    monkeypatch.setattr(citations, "http_get", lambda url, **k: asked.append(url) or json.dumps({"metadata": {"dois": [{"value": "10.1000/two"}], "arxiv_eprints": [{"value": "1207.3123"}]}}))
    return asked


def test_a_page_on_inspire(inspire):
    assert citations.numbers_of_inspire("https://inspirehep.net/literature/1122534?x=1", {"titles": []}) == {"titles": [], "doi": "10.1000/two", "arxiv": "1207.3123"}
    assert citations.numbers_of_inspire("https://inspirehep.net/authors/1", {}) == {} and len(inspire) == 1


def test_adding_a_page_on_inspire(lib, inspire, monkeypatch):
    seen = []
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: seen.append(ids["doi"]) or paper(title="Firewalls", doi="10.1000/two", arxiv="1207.3123"))
    items = lib.import_preview("- https://inspirehep.net/literature/1122534")["items"]
    assert items[0]["meta"]["title"] == "Firewalls"
    lib.add("https://inspirehep.net/literature/1122534")
    assert seen == ["10.1000/two"] * 2 and lib.records[-1]["title"] == "Firewalls"


# --- the folder ---------------------------------------------------------------------------------------------
def test_a_folder_for_a_project_that_was_a_name(library, scan, fake_meta):
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    lib = scan()
    lib.update(lib.records[0]["id"], {"projects": ["Islands"]})
    lib.db.setdefault("colors", {})["project:Islands"] = "#112233"
    lib.save()
    (library / "papers" / "islands").mkdir()
    blank_pdf(library / "papers" / "islands" / "two.pdf", keywords="2")
    lib = scan()
    assert next(r for r in lib.records if r["doi"])["projects"] == ["islands"]
    assert lib.db["colors"] == {"project:islands": "#112233"}


def test_the_names_a_pdf_had(library, scan, fake_meta):
    fake_meta.papers["10.1000/one"] = ("Byron", 2020, "Heat flow in solids")
    blank_pdf(library / "papers" / "one.pdf", doi="10.1000/one")
    f = scan().records[0]["files"][0]
    app = f["name"]
    assert f["names"] == ["one.pdf"]
    for name in ("mine.pdf", "other.pdf"):
        (library / "papers" / f["name"]).rename(library / "papers" / name)
        f = scan().records[0]["files"][0]
    assert f["name"] == "other.pdf" and f["names"] == ["one.pdf", app, "mine.pdf"]
