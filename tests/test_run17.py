"""What the ninth round found: going back to a backup, conference papers without a DOI, books, titles of proceedings, a DOI of another paper."""
import pytest

from helpers import blank_pdf
from litlib import finding, metadata
from litlib.annotated import annotated
from litlib.bibtex import bibtex
from litlib.formulas import single_formulas
from litlib.library import checking
from litlib.library.bibimport import _same_journal
from litlib.records import new_record
from litlib.selfcheck import misprinted
from litlib.settings import NetworkError
from test_check_run import of, pdf, two  # noqa: F401
from test_run13 import FIRST, FOUND, import_bib

ADA = {"given": "Ada", "family": "Byron"}


# --- backups ------------------------------------------------------------------------------------------
def test_papers_added_since_a_backup_stay(library, scan, fake_meta):
    """They were found again as new papers, with another key and without their notes."""
    fake_meta.papers["10.1000/one"] = ("Kitaev", 2003, "Anyons")
    fake_meta.papers["10.1000/two"] = ("Toner", 1995, "Flocks")
    lib = scan()
    lib.add("10.1000/one", pdf=False)
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    blank_pdf(library / "papers" / "two.pdf", "10.1000/two")
    lib.scan()
    rec = next(r for r in lib.records if r["title"] == "Flocks")
    lib.update(rec["id"], {"notes": "mine", "tags": ["birds"]})
    lib.edit_meta(rec["id"], {"key": "MyKey"})
    lib.add("10.1000/one", pdf=False)
    lib.restore_backup(name)
    lib.scan()
    back = next(r for r in lib.records if r["title"] == "Flocks")
    assert (back["key"], back["tags"], lib.read_note(back)[0].strip()) == ("MyKey", ["birds"], "mine")
    assert len(lib.records) == 2 and "MyKey" in (library / "library.bib").read_text(encoding="utf-8")


def test_a_paper_that_the_backup_has_under_another_entry(library, scan, fake_meta):
    fake_meta.papers["10.1000/two"] = ("Toner", 1995, "Flocks")
    blank_pdf(library / "papers" / "two.pdf", "10.1000/two")
    lib = scan()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name, rec = lib.backups()[0]["name"], lib.records[0]
    rec["id"] = "other"   # deleted and found again since
    lib.restore_backup(name)
    assert len(lib.records) == 1 and lib.records[0]["files"]


# --- conferences ----------------------------------------------------------------------------------------
ARXIV = {"DOI": "10.48550/arXiv.1412.00001"}


@pytest.mark.parametrize("found, said", [
    (None, ""), ({"venue": "arXiv.org", "externalIds": ARXIV}, ""), ({"venue": "", "journal": {"name": "arXiv: Soft Matter"}, "externalIds": {}}, ""),
    ({"publicationVenue": {"name": "Conference on Learning"}, "venue": "CL", "externalIds": ARXIV}, "Conference on Learning"),
    ({"venue": "", "externalIds": {"DOI": "10.7907/ABC."}}, "doi:10.7907/ABC")])
def test_where_a_preprint_appeared(found, said):
    assert checking._appeared(found) == said


def test_a_conference_paper_is_marked(library, scan, monkeypatch):
    lib, asked = scan(), []
    lib.records.append(new_record(id="a", state="ok", key="Byron2014", title="A method", authors=[ADA], year=2014, arxiv="1412.00001", type="preprint", published=False, doubts=[]))
    monkeypatch.setattr(checking, "semantic_fields", lambda papers, fields, patient=True: asked.append(papers) or [{"venue": "Conference on Learning"}])
    lib._check_venues()
    lib._check_venues()
    rec = lib.records[0]
    assert len(asked) == 1 and lib.doubts(rec) == ["cited as a preprint (Semantic Scholar: Conference on Learning)"]
    lib.accept_details("a")
    assert lib.doubts(rec) == []


def test_a_busy_service_is_asked_again(library, scan, monkeypatch, capsys):
    lib = scan()
    lib.records.append(new_record(id="a", state="ok", key="Byron2014", title="A method", authors=[ADA], year=2014, arxiv="1412.00001", type="preprint", published=False))

    def busy(*a, **k):
        raise NetworkError("Semantic Scholar is busy")
    monkeypatch.setattr(checking, "semantic_fields", busy)
    lib._check_venues()
    assert "Not looked for in conferences yet: Byron2014" in capsys.readouterr().out and "venue_on" not in lib.records[0]


# --- entries ----------------------------------------------------------------------------------------------
def entry(**fields):
    return new_record(**{"state": "ok", "key": "Byron2009", "title": "Lectures", "authors": [ADA], "year": 2009, "published": True, "pages": "1-9", "doi": "10.1000/x", **fields})


@pytest.mark.parametrize("fields, printed", [
    ({"type": "proceedings-article"}, "Physics of the Small"), ({"type": "book-chapter", "volume": "2"}, "Physics of the Small"),
    ({"type": "proceedings-article", "volume": "12"}, "Phys. Small"), ({"type": "journal-article"}, "Phys. Small")])
def test_the_title_of_one_book_is_not_abbreviated(fields, printed):
    assert f"= {{{printed}}}" in bibtex(entry(journal="Physics of the Small", journal_abbr="Phys. Small", **fields))


def test_straight_quotation_marks():
    rec = entry(title='Model with the "Parity Anomaly" in 5" tubes', journal="Nature", type="journal-article")
    assert "``Parity Anomaly'' in 5\" tubes" in bibtex(rec) and misprinted(bibtex(rec), rec) == []


@pytest.mark.parametrize("title, kept", [
    (r"$4.2\ \ \mathrm{Tonne}\mathrm{-}\mathrm{Years}$ of data", "4.2 Tonne-Years of data"), (r"At $13\,\mathrm{TeV}$", r"At $13\,\mathrm{TeV}$"),
    (r"$\mathrm{SU}(2)$ chains", r"$\mathrm{SU}(2)$ chains"), (r"$\mathrm{Spin}(7)$ bundles", r"$\mathrm{Spin}(7)$ bundles")])
def test_words_set_as_a_formula(title, kept):
    assert single_formulas(title) == kept


def test_two_full_stops_after_et_al():
    rec = entry(authors=[{"given": "A.", "family": f"Name{chr(97 + i)}"} for i in range(30)], journal="Nature", type="journal-article")
    for form in ("markdown", "latex"):
        assert "al.." not in annotated(form, "T", "D", [{"record": rec, "notices": [], "texts": [], "note": ""}], lambda n: None, lambda n: None)


@pytest.mark.parametrize("name, short, same", [
    ("The Astrophysical Journal", "ApJL", True), ("Astronomy & Astrophysics", "A&A", True), ("Physical Review Letters", "PRL", True),
    ("Physics Reports", "PRL", False), ("Nature Physics", "Nature", False), ("Physica A", "Physica", True), ("Journal of High Energy Physics", "JHEP", True)])
def test_initials_of_a_journal(name, short, same):
    assert _same_journal({"journal": name}, {"journal": short}) is same


def test_a_doi_of_another_paper_is_marked(library, scan, monkeypatch):
    text = "@article{Mine, author={Lovelace, Ann}, title={Dark matter with interactions}, journal={Adv. Phys.}, volume=84, pages={3760}, year=2000, doi={10.1000/first}}"
    lib = scan()
    rec, said = import_bib(lib, text, monkeypatch, {**FOUND, **FIRST})
    assert any("belongs to" in s for s in said) and rec["title"].startswith("Dark matter")
    assert "belongs to “The limit”" in lib.doubts(rec)[0]


def test_a_book_from_the_catalogue_is_to_be_checked(monkeypatch):
    answers = {"openlibrary.org/api": {"ISBN:9780262035613": {"title": "Learning", "authors": [{"name": "Ada Byron"}], "publish_date": "3 January 2017"}},
               "openlibrary.org/search": {"docs": [{"first_publish_year": 2016}]}, "inspirehep.net": {}}
    monkeypatch.setattr(finding, "_crossref", lambda params: [])
    monkeypatch.setattr(finding, "_json", lambda url, params, **k: next(v for name, v in answers.items() if name in url))
    assert "2016 as the first year" in finding.book_by_isbn("9780262035613")[0]["altered"][0]


# --- the same paper, another number --------------------------------------------------------------------------
def test_the_journals_version_keeps_the_key(library, fake_meta, scan):
    fake_meta.papers.update({"10.1000/pre": ("Xia", 2008, "Large gap insulators"), "10.1000/xia": ("Xia", 2009, "Observation of an insulator"),
                             "10.1000/other": ("Smith", 2011, "Something else")})
    blank_pdf(library / "papers" / "a.pdf")
    lib = scan()
    rec = lib.records[0]
    lib.reidentify(rec["id"], doi="10.1000/pre", arxiv="")
    assert rec["key"] == "Xia2008"
    lib.reidentify(rec["id"], doi="10.1000/xia", arxiv="", merge=True)
    assert (rec["year"], rec["key"]) == (2009, "Xia2008")
    lib.reidentify(rec["id"], doi="10.1000/other", arxiv="", merge=True)
    assert rec["key"] == "Smith2011"


def test_half_looked_up_then_the_journal_reference_decides(monkeypatch):
    abstract = {**FIRST, "doi": "10.1000/abstract", "journal": "Biophys. J.", "volume": "104", "pages": "640a", "year": 2013}
    ax = {"arxiv": "1207.00001", "doi": "10.1000/abstract", "title": "The limit", "year": 2012, "authors": [ADA], "journal_ref": "Adv. Phys. 2, 231 (1998)"}
    monkeypatch.setattr(metadata, "crossref_work", {"10.1000/abstract": abstract}.get)
    monkeypatch.setattr(metadata, "_by_inspire", lambda *a, **k: None)
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, reference="", **k: FIRST if "231" in reference else None)
    ids = {"doi": "10.1000/abstract", "arxiv": "1207.00001"}
    assert metadata._find_published(ids, {}, ax)["doi"] == "10.1000/abstract"
    assert metadata._find_published({**ids, "doi_unsure": True}, {}, ax)["doi"] == FIRST["doi"]
