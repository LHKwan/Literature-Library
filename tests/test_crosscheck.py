"""Whether the sources of a paper's details agree, and what is said when they do not."""
import pytest

from helpers import text_pdf
from litlib import citations, metadata
from litlib.citations import inspire_records
from litlib.crosscheck import disagreements
from litlib.library import bibimport, checking
from litlib.metadata import from_crossref
from litlib.records import new_record

PAGE = "Phys. Rev. B 65, 165113 (2002)  Spin chains with long tails and other words of a page"


def paper(**fields):
    rec = {"state": "ok", "key": "Byron2002", "title": "Spin chains with long tails", "authors": [{"given": "Ada", "family": "Byron"}], "year": 2002,
           "journal": "Physical Review B", "journal_abbr": "Phys. Rev. B", "volume": "65", "issue": "16", "pages": "165113", "doi": "10.1103/PhysRevB.65.165113",
           "type": "journal-article", "published": True, "journal_ref": "", **fields}
    return new_record(**rec)


def printed(volume="65", number="165113", year=2002, page="", journal="Phys.Rev.B"):
    return {"journal": journal, "volume": volume, "page": page, "number": number, "year": year}


def inspire(*prints, authors=("Byron",)):
    return {"prints": list(prints), "dois": [], "authors": [{"given": "A.", "family": f} for f in authors]}


# --- numbers ----------------------------------------------------------------------------------
def test_sources_that_agree():
    assert disagreements(paper(), inspire(printed())) == [] == disagreements(paper(), {})
    assert disagreements(paper(), inspire(printed("B65", "", page="165113"))) == []
    assert disagreements(paper(volume="2017", issue="6", pages="063101", year=2017), inspire(printed("1706", "063101", 2017))) == []   # J. Stat. Mech.
    assert disagreements(paper(volume="Lattice 2010", pages="012", year=2011), inspire(printed("LATTICE2010", "", 2010, "012"))) == []
    assert disagreements(paper(volume="45", pages="374007", year=2002), inspire(printed("45", "", page="4007"))) == []   # cut to its end


def test_another_volume_page_or_year():
    other = inspire(printed("66", "052104"))
    assert disagreements(paper(), other) == ["volume 65, page 165113 (INSPIRE: Phys. Rev. B 66, 052104 (2002))"]
    assert disagreements(paper(), inspire(printed(year=2001))) == ["year 2002 (INSPIRE: 2001)"]
    assert disagreements(paper(), inspire(printed(year=2001), printed(year=2002))) == []


@pytest.mark.parametrize("second", [{"journal_ref": "Phys.Rev.B65:165113,2002"}, {"journal_ref": "Phys. Rev. B, 65, 165113 (2002)"}, {"text": PAGE}])
def test_a_second_source_that_confirms(second):
    text = second.pop("text", "")
    for theirs in (printed("66", "052104"), printed(year=2001)):
        assert disagreements(paper(**second), inspire(theirs), text) == []


def test_the_journal_reference_on_arxiv():
    rec = paper(journal_ref="Phys. Rev. B 64, 165003 (2002)")
    assert disagreements(rec, {}) == ["volume 65, page 165113 (arXiv: Phys. Rev. B 64, 165003 (2002))"]
    assert disagreements(rec, inspire(printed())) == []
    assert disagreements(paper(journal_ref="Phys. Rev. B 65, 165113 (2001)"), {}) == ["year 2002 (arXiv: Phys. Rev. B 65, 165113 (2001))"]
    for vague in ("Physical Review B (2002)", "to appear in Phys. Rev. B", "Phys. Rev. B 65 (2002)"):
        assert disagreements(paper(journal_ref=vague), {}) == []


def test_a_preprint_that_inspire_has_in_a_journal():
    rec = paper(published=False, type="preprint", arxiv="0201001", volume="", pages="")
    assert disagreements(rec, inspire(printed())) == ["cited as a preprint (INSPIRE: Phys. Rev. B 65, 165113 (2002))"]
    assert disagreements(rec, inspire(printed("", ""))) == []


# --- authors and the PDF ----------------------------------------------------------------------
def test_authors_that_differ():
    two = paper(authors=[{"given": "M.", "family": "Gaberdie"}, {"given": "K.", "family": "Göddard"}])
    assert disagreements(two, inspire(printed(), authors=("Gaberdiel", "Goeddard"))) == ["author Gaberdie (INSPIRE: Gaberdiel)"]
    assert disagreements(two, inspire(printed(), authors=("Gaberdiel", "Goeddard")), "by M. Gaberdie and K. Goddard") == []
    assert disagreements(two, inspire(printed(), authors=("Gaberdie",))) == ["2 authors (INSPIRE: 1)"]
    many = [{"given": "A.", "family": f"Name{n}"} for n in range(60)]
    assert disagreements(paper(authors=many), inspire(printed(), authors=("Name0",))) == []


def test_a_pdf_of_another_paper():
    other = "On the growth of tomato plants in greenhouses during winter " * 20
    assert disagreements(paper(), {}, other) == ["the PDF, which names neither its first author nor its title"]
    assert disagreements(paper(), {}, other + " A. Byron") == [] == disagreements(paper(), {}, "a scan")
    assert disagreements(paper(), {}, other + "Long tails of spin chains") == []


# --- INSPIRE and Crossref ---------------------------------------------------------------------
RECORD = {"arxiv_eprints": [{"value": "hep-th/9711200"}], "authors": [{"full_name": "Byron, Ada"}],
          "dois": [{"value": "10.1/again", "material": "reprint"}, {"value": "10.1/erratum", "material": "erratum"}, {"value": "10.1/first"}],
          "publication_info": [{"journal_title": "Int.J.Phys.", "journal_volume": "38", "page_start": "1113", "year": 1999, "material": "reprint"},
                               {"journal_title": "Adv.Phys.", "journal_volume": "2", "page_start": "231", "year": 1998, "material": "publication"}]}


def test_the_original_comes_before_its_reprint(monkeypatch):
    monkeypatch.setattr(citations, "_inspire", lambda papers, fields, patient=True: [RECORD])
    found, none = inspire_records([{"arxiv": "hep-th/9711200"}, {"doi": "10.1/unknown"}])
    assert found["dois"] == ["10.1/first", "10.1/again"] and [p["volume"] for p in found["prints"]] == ["2", "38"] and none == {}


def test_arxiv_names_the_doi_of_an_erratum(monkeypatch):
    ax = {"arxiv": "9711200", "doi": "10.1/erratum", "title": "The limit", "year": 1997, "authors": [{"given": "Ada", "family": "Byron"}], "journal_ref": ""}
    work = {"title": "The limit", "journal": "Adv. Phys.", "volume": "2", "pages": "231", "year": 1998, "type": "journal-article", "authors": ax["authors"]}
    works = {"10.1/erratum": {**work, "doi": "10.1/erratum", "title": "Erratum to “The limit”", "volume": "9"}, "10.1/first": {**work, "doi": "10.1/first"}}
    monkeypatch.setattr(metadata, "crossref_work", works.get)
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, **k: None)
    assert metadata._find_published({}, {}, ax)["doi"] == "10.1/erratum"   # nobody knows better
    monkeypatch.setattr(citations, "inspire_records", lambda papers, patient=True: [{"dois": ["10.1/erratum", "10.1/first"]}])
    assert metadata._find_published({}, {}, ax)["doi"] == "10.1/first"
    assert metadata._find_published({}, {}, {**ax, "doi": ""})["doi"] == "10.1/first"   # not found by its title
    other = {**ax, "doi": "", "title": "Quite another subject", "authors": [{"given": "", "family": "Else"}]}
    assert metadata._find_published({}, {}, other) is None


@pytest.mark.parametrize("issue_online, year", [([2014, 12, 17], 2014), ([2015, 1], 2015), (None, 2015)])
def test_a_december_paper_in_issue_one(issue_online, year):
    """Some journals call every issue of a year "1", in others the first issue of the next year is out in December."""
    msg = {"title": ["T"], "type": "journal-article", "issue": "1", "published-online": {"date-parts": [[2014, 12, 1]]},
           "journal-issue": {"issue": "1", **({"published-online": {"date-parts": [issue_online]}} if issue_online else {})}}
    assert from_crossref(msg)["year"] == year


# --- in the library -----------------------------------------------------------------------------
@pytest.fixture
def lib(library, fake_meta, scan, monkeypatch):
    fake_meta.papers["10.1000/a"] = ("Kitaev", 2003, "Fault-tolerant quantum computation by anyons")
    lib = scan()
    lib.said, lib.theirs = [], {"prints": [], "dois": [], "authors": [{"given": "A.", "family": "Someone"}, {"given": "J.", "family": "Else"}]}
    monkeypatch.setattr(checking, "notice", lib.said.append)
    monkeypatch.setattr(checking, "inspire_records", lambda papers, patient=True: [lib.theirs for _ in papers])
    return lib


def test_a_new_paper_is_flagged_when_it_is_added(lib):
    lib.add("10.1000/a")
    rec = lib.records[0]
    assert len(lib.said) == 1 and "Kitaev2003 (1 author (INSPIRE: 2))" in lib.said[0]
    assert lib.rows()["papers"][0]["doubts"] == ["1 author (INSPIRE: 2)"]
    lib._check_new()
    assert len(lib.said) == 1   # said once
    lib.accept_details(rec["id"])
    lib._check_new()
    assert lib.doubts(rec) == [] and len(lib.said) == 1
    rec["year"] = 2004   # looked up again, with something new
    lib.theirs = {**lib.theirs, "authors": lib.theirs["authors"] * 2}
    lib._check_new()
    assert lib.doubts(rec) == ["1 author (INSPIRE: 4)"] and len(lib.said) == 2


def test_an_entry_corrected_by_hand_is_yours(lib):
    lib.add("10.1000/a")
    lib.edit_meta(lib.records[0]["id"], {"authors": "A. Kitaev\nJ. Else"})
    assert lib.doubts(lib.records[0]) == []


def test_inspire_that_does_not_answer_is_asked_again(lib, monkeypatch):
    def down(papers, patient=True):
        raise metadata.NetworkError("inspirehep.net: no route")
    real = checking.inspire_records
    monkeypatch.setattr(checking, "inspire_records", down)
    lib.add("10.1000/a")
    assert not lib.said and "sources_for" not in lib.records[0]
    monkeypatch.setattr(checking, "inspire_records", real)
    lib._check_new()
    assert len(lib.said) == 1


def test_a_wrong_pdf_is_flagged_by_a_rescan(lib, scan, fake_meta):
    lib.theirs = {}
    path = text_pdf(lib.papers / "a.pdf", [["On the growth of tomato plants in greenhouses during winter"] * 30], subject="10.1000/a")
    again = scan()
    assert again.doubts(again.records[0]) == ["the PDF, which names neither its first author nor its title"], path


def test_a_file_imported_again_that_says_otherwise(lib, monkeypatch):
    lib.theirs = {}
    text = "@article{Mine, author={Kitaev, A.}, title={Fault-tolerant quantum computation by anyons}, journal={Phys. Rev. Test}, volume=303, year=%d, doi={10.1000/a}}"
    monkeypatch.setattr(bibimport, "notice", lib.said.append)
    lib.add("10.1000/a")
    lib.records[0].update(published=True, volume="303")
    assert lib.bib_import(text % 2003, {})["differ"] == []
    assert lib.bib_import(text % 2002, {})["differ"] == ["Kitaev2003: year 2003 (your .bib file: 2002)"]
    assert lib.doubts(lib.records[0]) == ["year 2003 (your .bib file: 2002)"]
    lib.accept_details(lib.records[0]["id"])
    assert lib.bib_import(text % 2002, {})["differ"] == []
