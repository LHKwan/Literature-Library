"""What the simulated users of 24 December found: PDFs taken for a paper they cite, services that
do not answer, names and titles, and PDFs changed or renamed outside the app."""
import json

import pytest

import build_library as b
from helpers import text_pdf
from litlib import finding, metadata
from litlib.bibtex import bibtex
from litlib.cleanup import tidy_title
from litlib.library.repairs import repair_record
from litlib.names import tidy_name
from litlib.pdfs import find_ids
from litlib.settings import NetworkError, ServiceBusyError
from test_outside import noted

CITED = "[3] Author, arXiv:1407.0002."
STAMP = "arXiv:1711.03528v2 [quant-ph] 31 Jul 2018"


def info(text, **more):
    return {"text": text, "title": "", "subject": "", "doi": "", **more}


# --- whose arXiv number is it? ---------------------------------------------------------------
@pytest.mark.parametrize("text, arxiv, trusted, version", [
    (f"Weak ergodicity breaking\n{CITED}\n{STAMP}", "1711.03528", True, "arxiv"),
    (f"Weak ergodicity breaking\n{CITED}", "1407.0002", False, "unknown"),
    ("Weak ergodicity breaking\nsee arXiv:1407.0002v1 [cond-mat]", "1407.0002", False, "unknown"),
    ("arXiv:cond-mat/9707021v1  1 Jul 1997", "cond-mat/9707021", True, "arxiv")])
def test_the_stamp_counts_not_a_reference(text, arxiv, trusted, version):
    ids = find_ids("turner.pdf", info(text))
    assert (ids["arxiv"], ids["arxiv_trusted"], ids["version"]) == (arxiv, trusted, version)


@pytest.mark.parametrize("title, right", [("A cited paper about something else", False), ("Weak ergodicity breaking", True)])
def test_a_number_only_mentioned_must_fit_the_page(monkeypatch, title, right):
    entry = {"title": title, "authors": [{"given": "A.", "family": "Smith"}], "year": 2014, "arxiv": "1407.0002",
             "doi": "", "journal_ref": "", "abstract": "", "arxiv_category": "", "arxiv_v": 1}
    monkeypatch.setattr(metadata, "arxiv_by_id", lambda number: entry, raising=False)
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: [dict(entry)])
    monkeypatch.setattr(metadata, "crossref_work", lambda doi: None)
    monkeypatch.setattr(metadata, "http_get", lambda *a, **k: None)
    text = f"Weak ergodicity breaking from quantum many-body scars\n{CITED}"
    found = metadata.fetch_metadata(find_ids("turner.pdf", info(text)), info(text))
    assert bool(found and found["arxiv"] == "1407.0002") is right


def test_a_cited_number_read_offline_is_checked_later(library, scan, monkeypatch):
    text_pdf(library / "papers" / "turner.pdf", [["Weak ergodicity breaking", CITED] + ["filler text of the paper"] * 20])
    from litlib.library import scanning
    monkeypatch.setattr(scanning, "find_ids", find_ids)
    seen = []

    def fetch(ids, details):
        seen.append(ids["arxiv_trusted"])
        if len(seen) == 1:
            raise NetworkError("arXiv does not answer")
    monkeypatch.setattr(scanning, "fetch_metadata", fetch)
    rec = scan().records[0]
    assert rec["guessed"] == ["1407.0002"]
    lib = b.Library(library, library / "library_tools")
    b.State.offline = False
    lib.scan()
    assert seen[1:] and not any(seen), "still not taken for its own"
    assert lib.records[0]["arxiv"] == "" and lib.records[0]["state"] == "unidentified"


# --- looking for a paper ---------------------------------------------------------------------
def test_services_that_do_not_answer_are_named(library, monkeypatch):
    def busy(params):
        raise ServiceBusyError("api.crossref.org")
    monkeypatch.setattr(finding, "_crossref", busy)
    monkeypatch.setattr(finding, "_inspire", lambda *a, **k: [])
    monkeypatch.setattr(finding, "_arxiv", lambda words, text="": [])
    monkeypatch.setattr(finding, "_books_by_title", lambda text: [])
    lib = b.Library(library, library / "library_tools")
    assert lib.find_online("Bose-Einstein condensation Pethick") == {"hits": [], "missed": ["Crossref is busy"]}


def test_a_mistyped_isbn(library):
    assert finding.mistyped_isbn("978-0-691-15175-6") and finding.mistyped_isbn("ISBN 0-521-63503-8")
    assert not finding.mistyped_isbn("978-0-521-63503-5") and not finding.mistyped_isbn("Kitaev 2003")
    lib = b.Library(library, library / "library_tools")
    with pytest.raises(ValueError, match="last digit"):
        lib.find_online("9780691151756")


def test_an_author_listed_twice_by_open_library(monkeypatch):
    book = {"title": "Bose-Einstein Condensation in Dilute Gases", "publish_date": "2008",
            "authors": [{"name": n} for n in ("Christopher Pethick", "C. J. Pethick", "H. Smith")]}
    monkeypatch.setattr(finding, "_crossref", lambda params: [])
    monkeypatch.setattr(finding, "_json", lambda *a, **k: {"ISBN:9780521846516": book})
    people = finding.book_by_isbn("9780521846516")[0]["authors"]
    assert [(p["given"], p["family"]) for p in people] == [("C. J.", "Pethick"), ("H.", "Smith")]
    two = [{"given": "Maria", "family": "Garcia"}, {"given": "Manuel", "family": "Garcia"}]
    assert finding._one_each(two) == two, "two people of one name"


# --- names, titles, BibTeX -------------------------------------------------------------------
@pytest.mark.parametrize("given, family, want", [
    ("AJ", "Wakefield", ("A. J.", "Wakefield")), ("S. Das", "Sarma", ("S.", "Das Sarma")),
    ("LI", "WEI", ("LI", "WEI")), ("Bo", "Li", ("Bo", "Li"))])
def test_names(given, family, want):
    name = tidy_name({"given": given, "family": family})
    assert (name["given"], name["family"]) == want


def test_titles_of_retracted_papers():
    assert tidy_title("RETRACTED ARTICLE: Quantized Majorana conductance") == "Quantized Majorana conductance"
    assert tidy_title("Retracted: Fast spins") == "Fast spins"
    assert tidy_title("Retracted potentials in one dimension") == "Retracted potentials in one dimension"
    rec = {"title": "RETRACTED ARTICLE: Fast spins", "authors": [{"given": "H.", "family": "Zhang"}]}
    assert repair_record(rec) and rec["title"] == "Fast spins", "also in libraries made before"


def test_bibtex_of_a_chapter_and_of_a_junior():
    rec = {"key": "Waals2001", "title": "Gases", "year": 2001, "type": "book-chapter", "published": True, "journal": "A Book",
           "doi": "10.1/x", "isbn": "9780521635035", "pages": "1\u20135",
           "authors": [{"given": "Johannes D.", "family": "van der Waals Jr."}]}
    entry = bibtex(rec)
    assert "{van der Waals, Jr., Johannes D.}" in entry and "= {1--5}" in entry and "= {9780521635035}" in entry


# --- PDFs changed or renamed outside the app ---------------------------------------------------
@pytest.fixture
def one(library, fake_meta, scan):
    """A library with one paper: ``(library, its record, its PDF)``."""
    fake_meta.papers["10.1/a"] = ("Hall", 2001, "Edge states in two dimensional matter")
    text_pdf(library / "papers" / "a.pdf", [["Edge states in two dimensional matter"] + ["some text of the paper"] * 20], subject="10.1/a")
    lib = scan()
    f = lib.records[0]["files"][0]
    return lib, lib.records[0], lib.papers / f["name"]


def why(lib):
    lib.scan()
    return [q["why"] for q in lib.questions()]


def test_lost_highlights_are_noticed_by_what_is_in_the_file(one):
    lib, rec, path = one
    clean = path.read_bytes()
    marked = noted(noted(clean, "one"), "two")
    path.write_bytes(marked)
    assert why(lib) == []
    path.write_bytes(clean + b"\n% another copy, never seen here\n")
    assert why(lib) == ["older"]
    path.write_bytes(marked)
    assert why(lib) == [], "the highlights are back"


def test_the_annotated_file_put_back_is_no_older_version(one):
    lib, rec, path = one
    clean, marked = path.read_bytes(), noted(path.read_bytes(), "one")
    path.write_bytes(marked)
    lib.scan()
    path.write_bytes(clean)
    assert why(lib) == ["older"]
    f = rec["files"][0]
    lib.answer_pdf(rec["id"], f["folder"], f["name"], "keep")
    path.write_bytes(marked)
    assert why(lib) == []


def test_a_renamed_pdf_is_found_before_a_rescan(one):
    lib, rec, path = one
    (lib.papers / "topo").mkdir()
    path.rename(lib.papers / "topo" / "mine.pdf")
    assert lib.moved_pdf(f"papers/{path.name}") == "topo/mine.pdf"
    assert rec["files"][0]["name"] == "mine.pdf"
    (lib.papers / "topo" / "mine.pdf").unlink()
    assert lib.moved_pdf("papers/topo/mine.pdf") == "" and rec["files"], "a deleted one waits for the scan"
    assert lib.moved_pdf("papers/no such.pdf") == ""


def test_going_back_keeps_a_pdf_annotated_and_renamed_since(one):
    lib, rec, path = one
    rec["tags"] = ["edge"]
    lib.write_note(rec, "my words", "")
    lib.save()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    new = lib.papers / "renamed by me.pdf"
    path.write_bytes(noted(path.read_bytes(), "one"))
    path.rename(new)
    lib.scan()
    lib.restore_backup(name)
    lib.scan()
    assert [(r["id"], len(r["files"]), r["state"]) for r in lib.records] == [(rec["id"], 1, "ok")]
    assert lib.read_note(lib.records[0])[0] == "my words"


def test_a_second_notes_file_without_the_header_is_asked_about(one):
    lib, rec, _ = one
    lib.write_note(rec, "my words", "")
    lib.save()
    (lib.notes_dir / f"{rec['key']} (Lucia's conflicted copy).md").write_text("other words", encoding="utf-8")
    (lib.notes_dir / f"{rec['key']}5.md").write_text("no copy of these notes", encoding="utf-8")
    assert [(q["why"], q["found"]) for q in lib.questions()] == [("second", f"{rec['key']} (Lucia's conflicted copy).md")]


def test_the_supplement_is_searched_too(one, scan):
    lib, rec, _ = one
    text_pdf(lib.papers / "si.pdf", [["Supplementary material for: Edge states in two dimensional matter", "the decoder and its error budget"]])
    lib.scan()
    if len(lib.records) > 1:
        other = lib.records[1]
        lib.attach_to(other["id"], other["files"][0]["sha1"], "", rec["id"], "si")
        lib.scan()
    hits = lib.search_fulltext("error budget")
    assert list(hits) == [rec["id"]] and hits[rec["id"]].startswith("In ")
    assert not lib.search_fulltext("edge states")[rec["id"]].startswith("In ")


def test_errata_not_checked_are_said(one, monkeypatch):
    from litlib.library import notices
    lib, rec, _ = one

    def busy(dois):
        raise ServiceBusyError("api.crossref.org: HTTP 429")
    said = []
    monkeypatch.setattr(notices, "crossref_notices", busy)
    monkeypatch.setattr(notices, "notice", said.append)
    b.State.offline = False
    rec.pop("notices_on", None)
    lib._check_notices()
    assert "1 paper is not checked for errata and retractions yet" in said[0]
    assert lib.rows()["papers"][0]["unchecked"]
    json.dumps(lib.rows())


# --- the second round --------------------------------------------------------------------------
def rewritten(data, text):
    """The PDF with a comment, written anew from the first byte on, as some programs do."""
    import io
    from pypdf import PdfReader, PdfWriter
    from pypdf.annotations import Text
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(data)))
    writer.add_annotation(0, Text(text=text, rect=(50, 50, 70, 70)))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


@pytest.mark.parametrize("edit", [noted, rewritten])
@pytest.mark.parametrize("first", ["open", "scan"])
def test_a_pdf_moved_and_edited_at_once_keeps_its_name_and_paper(one, edit, first):
    lib, rec, path = one
    old = dict(rec["files"][0])
    new = lib.papers / "topo" / "my hall.pdf"
    new.parent.mkdir()
    new.write_bytes(edit(path.read_bytes(), "a comment"))
    path.unlink()
    if first == "open":
        assert lib.moved_pdf(f"papers/{path.name}") == "topo/my hall.pdf"
        assert lib.pdf_state(rec["id"], old["sha1"], "", old["name"])["name"] == "my hall.pdf"
    lib.scan()
    assert new.exists() and len(lib.records) == 1 and not lib.questions()
    if first == "scan":
        assert lib.changes == {"moved": 1}
    f = rec["files"][0]
    assert (f["folder"], f["name"], f["own_name"]) == ("topo", "my hall.pdf", True) and len(rec["files"]) == 1


def test_another_pdf_is_not_taken_for_a_lost_one(one, fake_meta):
    lib, rec, path = one
    path.unlink()
    fake_meta.papers["10.1/b"] = ("Berg", 2003, "Vortices in a rotating trap")
    text_pdf(lib.papers / "b.pdf", [["Vortices in a rotating trap"] + ["some text of the paper"] * 20], subject="10.1/b")
    lib.scan()
    assert rec["state"] == "missing" and len(lib.records) == 2


@pytest.mark.parametrize("typed, family, given", [
    ("Daley AJ", "Daley", "A. J."), ("AJ Daley", "Daley", "A. J."), ("von Neumann J", "von Neumann", "J."),
    ("van der Waals, J. D., Jr.", "van der Waals Jr.", "J. D."), ("Smith, Jr., John", "Smith Jr.", "John"),
    ("Daley, A. J.", "Daley", "A. J."), ("Alexei Kitaev", "Kitaev", "Alexei"), ("Ludwig van Beethoven", "van Beethoven", "Ludwig"),
    ("John Smith III", "Smith III", "John"), ("LIGO Scientific Collaboration", "LIGO Scientific Collaboration", "")])
def test_names_typed_in_other_orders(typed, family, given):
    from litlib.library.handedits import parse_authors
    assert parse_authors(typed) == [{"given": given, "family": family}]


def test_greek_letters_and_underscores_in_bibtex():
    rec = {"key": "A2020", "title": "$α$-RuCl$_3$, $αx$ and RuCl_3 at 5 $\\mu$K", "year": 2020, "type": "preprint", "arxiv": "1807.05232", "authors": []}
    assert "{$\\alpha$-RuCl$_3$, $\\alpha x$ and RuCl\\_3 at 5 $\\mu$K}" in bibtex(rec)


def test_an_aps_erratum_added_as_a_paper(library, fake_meta, monkeypatch):
    from litlib.library import adding
    said = []
    monkeypatch.setattr(adding, "notice", said.append)
    fake_meta.papers["10.1103/physrevlett.78.1396"] = ("Perdew", 1997, "Generalized Gradient Approximation Made Simple [Phys. Rev. Lett. 77, 3865 (1996)]")
    fake_meta.papers["10.1103/PhysRevLett.78.1396"] = fake_meta.papers["10.1103/physrevlett.78.1396"]
    lib = b.Library(library, library / "library_tools")
    lib.add("10.1103/PhysRevLett.78.1396")
    assert "is an erratum" in said[0] and "physrevlett.77.3865" in said[0]
