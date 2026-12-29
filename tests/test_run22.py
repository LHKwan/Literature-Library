"""What round 13 of the test users found: another paper saved over a PDF with highlights, a paper added on two computers, names with
"Jr.", editors of a book, a reprint on the map, and what a service that is silent is called."""
import json

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight
from pypdf.generic import ArrayObject, FloatObject

from helpers import text_pdf
from litlib import citations, crosscheck, finding, metadata
from litlib.journals import abbreviate_words
from litlib.library.backups import compared
from litlib.library.bibimport import _changed
from litlib.cleanup import tidy_title
from litlib.names import tidy_name
from litlib.settings import ServiceBusyError
from litlib.text import one_english


ASK_INSPIRE = citations.inspire_records   # the fixtures replace it


@pytest.fixture
def meta(fake_meta):
    fake_meta.papers.update({"10.1/a": ("Smith", 2020, "Quantum Dynamics of Spin Chains")})
    return fake_meta


def highlighted(path):
    writer = PdfWriter()
    writer.append(PdfReader(path))
    writer.add_annotation(0, Highlight(rect=(70, 700, 200, 712), quad_points=ArrayObject(map(FloatObject, (70, 712, 200, 712, 70, 700, 200, 700)))))
    writer.write(path)


def test_another_paper_over_a_pdf_with_highlights(library, meta, scan):
    path = library / "papers" / "a.pdf"
    text_pdf(path, [["Quantum Dynamics of Spin Chains", *["The spins of the chain move slowly in the field."] * 30]], subject="10.1/a")
    highlighted(path)
    lib = scan()
    f = lib.records[0]["files"][0]
    text_pdf(lib.pdf_path(f), [["Growth of Crystals on Glass", *["A crystal of salt grows from the melt within an hour."] * 30]])
    lib = scan()
    question = lib.questions()[0]
    assert question["why"] == "other" and question["lost"], question
    lib.answer_pdf(question["id"], question["folder"], question["name"], "other")
    assert not lib.questions() and not lib.find(question["id"])["files"]


@pytest.mark.parametrize("given, family, right", [
    ("W. Kent, Jr.", "Ford", ("W. Kent", "Ford Jr.")), ("John III", "Doe", ("John", "Doe III")), ("J.", "D.Roe", ("J. D.", "Roe")),
    ("J. D.", "Roe", ("J. D.", "Roe")), ("Jane", "Doe Jr.", ("Jane", "Doe Jr."))])
def test_parts_of_a_name_in_the_wrong_place(given, family, right):
    out = tidy_name({"given": given, "family": family})
    assert (out["given"], out["family"]) == right


def test_a_line_end_in_a_title():
    assert tidy_title("Reconstruction of Spacetime\u00b6and Renormalization") == "Reconstruction of Spacetime and Renormalization"


@pytest.mark.parametrize("name, short", [
    ("Fortschritte der Physik", "Fortschr. Phys."), ("Acta Physica Polonica B", "Acta Phys. Pol. B"), ("Zeitschrift für Naturforschung A", "Z. Naturforsch. A"),
    ("Soviet Physics Uspekhi", "Sov. Phys. Usp.")])
def test_journals_in_other_languages(name, short):
    assert abbreviate_words(name) == short


def inspire(monkeypatch, record):
    body = json.dumps({"hits": {"hits": [{"metadata": {"dois": [{"value": "10.1/b"}], **record}}]}})
    monkeypatch.setattr(citations, "http_get", lambda *a, **k: body)
    return ASK_INSPIRE([{"doi": "10.1/b"}])[0]


def test_an_edited_book_and_its_chapters(monkeypatch):
    people = [{"full_name": "Doe, Jane", "inspire_roles": ["editor"]}, *({"full_name": f"Roe{n}, A."} for n in range(9))]
    assert [a["family"] for a in inspire(monkeypatch, {"authors": people})["editors"]] == ["Doe"]
    book = finding.from_inspire({"titles": [{"title": "Dark Matter"}], "authors": people, "document_type": ["book"]})
    assert [a["family"] for a in book["authors"]] == ["Doe"] and book["editors_only"]


def test_a_reprint_of_a_book_is_said(monkeypatch):
    theirs = inspire(monkeypatch, {"imprints": [{"date": "2019-05-01"}], "publication_info": [{"year": 1990}]})
    rec = {"type": "book", "published": True, "year": 2018, "title": "The Early Universe", "doi": "10.1/b"}
    assert "INSPIRE: 1990" in crosscheck.disagreements(rec, theirs)[0]
    assert not crosscheck.disagreements({**rec, "year": 1990}, theirs)


def test_a_misprint_in_a_registered_title(monkeypatch):
    theirs = inspire(monkeypatch, {"titles": [{"title": "Baryogenesis without grand unification"}]})
    rec = {"type": "journal-article", "published": True, "title": "Barygenesis without grand unification", "volume": "1", "pages": "2"}
    assert crosscheck.disagreements(rec, theirs) == ["“barygenesis” in the title (INSPIRE: baryogenesis)"]
    assert not crosscheck.disagreements({**rec, "title": "Baryogenesis Without Grand Unification"}, theirs)
    assert one_english("parameterised") == one_english("parametrized")


def test_a_book_by_isbn_from_inspire(monkeypatch):
    monkeypatch.setattr(finding, "_crossref", lambda *a, **k: [])
    monkeypatch.setattr(finding, "_json", lambda url, *a, **k: {"hits": {"hits": [{"metadata": {
        "titles": [{"title": "Fields in a Nutshell: Second Edition"}], "authors": [{"full_name": "Doe, Jane"}, {"full_name": "Roe, Max"}],
        "imprints": [{"date": "1995", "publisher": "A Press"}], "document_type": ["book"]}}]}} if "inspire" in url else pytest.fail(url))
    book = finding.book_by_isbn("9780201503975")[0]
    assert [a["family"] for a in book["authors"]] == ["Doe", "Roe"] and (book["year"], book["edition"], book["title"]) == (1995, "Second", "Fields in a Nutshell")


def test_a_reprint_under_another_name_is_the_paper_of_the_library():
    here = citations.names_of({"doi": "10.1/science", "title": "Emergence of scaling in random networks", "author": "Doe", "year": "1999"})
    ref = {"doi": "10.2/book.349", "title": "Emergence of Scaling in Random Networks", "author": "Roe", "year": "1999"}
    out = citations.network({"a": here, "b": ["doi10.1/b"]}, {"b": [ref]})
    assert out["cites"] == {"b": ["a"]} and not out["outside"]


def test_the_year_as_volume_of_a_monthly_journal():
    rec = {"published": True, "year": 2013, "volume": "2013", "issue": "5", "pages": "14", "journal": "JHEP"}
    met = {"published": True, "year": 2013, "volume": "05", "issue": "", "pages": "014", "journal": "Journal of High Energy Physics", "journal_abbr": "JHEP", "title": ""}
    assert not [s for s in _changed(rec, met) if "volume" in s]
    assert [s for s in _changed({**rec, "issue": "6"}, met) if "volume" in s]


def test_a_silent_service_is_not_called_busy():
    assert metadata.plain_reason(ServiceBusyError("export.arxiv.org", reached=False)) == "arXiv could not be reached"
    assert metadata.plain_reason(ServiceBusyError("export.arxiv.org")) == "arXiv is busy"


def test_a_paper_added_on_two_computers():
    then, here = {"1": {"id": "1", "key": "Doe2007", "doi": "10.1/A"}}, {"2": {"id": "2", "key": "Doe2007", "doi": "10.1/a"}}
    out = compared(then, here)
    assert not out["gone"] and not out["newer"]


def test_the_state_before_going_back_is_marked(library, meta, scan):
    text_pdf(library / "papers" / "a.pdf", [["A text"]], subject="10.1/a")
    lib = scan()
    lib.update_many([lib.records[0]["id"]], {"add_tags": ["x"]})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    lib.restore_backup(lib.backups()[0]["name"])
    lib.save()
    assert [b["left"] for b in lib.backups()].count(True) == 1
