"""What round 17 of the test users found: a wrong PDF in the trash, the year of a book's edition."""
import pytest

from helpers import text_pdf
from litlib import crosscheck, finding, metadata
from litlib.library import checking
from litlib.names import tidy_name
from litlib.pdfs import ids_from_text
from litlib.settings import NetworkError
from test_adding import lib  # noqa: F401


def test_a_paper_that_had_no_pdf_stays_when_a_wrong_one_goes(lib, fake_meta, tmp_path):  # noqa: F811
    fake_meta.papers["10.1111/a"] = ("Smith", 2020, "Spin chains")
    lib.add("10.1111/a")
    rec = lib.records[0]
    lib.attach_pdf(rec["id"], "main", "wrong.pdf", text_pdf(tmp_path / "wrong.pdf", [["Another paper altogether"] * 20]).read_bytes())
    f = rec["files"][0]
    assert lib.stays_without(rec)
    lib.trash_file(rec["id"], f["sha1"], f["folder"], f["name"])
    assert rec["state"] == "ok" and rec["link_only"] and rec["key"] in (lib.root / "library.bib").read_text(encoding="utf-8")
    lib.restore_trash(lib.db["trash"][0]["file"])
    assert rec["files"] and not rec["link_only"] and lib.stays_without(rec)


def test_the_year_of_the_printed_book(lib, fake_meta, monkeypatch):  # noqa: F811
    msg = {"DOI": "10.1515/1", "type": "book", "title": ["Random walks"], "author": [{"given": "A.", "family": "Doe"}], "publisher": "A Press",
           "issued": {"date-parts": [[2018]]}, "ISBN": ["9781400820023", "9780691000640"],
           "isbn-type": [{"value": "9781400820023", "type": "electronic"}, {"value": "9780691000640", "type": "print"}]}
    work = metadata.from_crossref(msg)
    assert work["isbn"] == "9780691000640"
    monkeypatch.setattr(finding, "_json", lambda url, params, **how: {params["bibkeys"]: {"publish_date": "March 1993"}})
    assert finding.printed_year("978-0-691-00064-0") == 1993
    rec = {**work, "published": True}
    assert "Open Library: 1993" in crosscheck.disagreements(rec, {"printed": 1993})[0]
    assert not crosscheck.disagreements(rec, {"printed": 2017}) and not crosscheck.disagreements(rec, {"printed": 0})
    monkeypatch.setattr(checking, "printed_year", lambda code: 1993 if code == "9780691000640" else 0)
    fake_meta.papers["10.1111/b"] = ("Doe", 2018, "Random walks")
    whole = fake_meta.fetch
    monkeypatch.setattr("litlib.library.adding.fetch_metadata", lambda ids, info: {**whole(ids, info), "type": "book", "isbn": "9780691000640"})
    lib.add("10.1111/b")
    assert any("1993" in d for d in lib.doubts(lib.records[0]))


@pytest.mark.parametrize("given, tidy", [("J.C", "J. C."), ("M.R", "M. R."), ("J.-L", "J.-L."), ("J. C", "J. C."), ("A.B.C", "A. B. C."), ("Jo.Ann", "Jo.Ann")])
def test_initials_without_the_last_dot(given, tidy):
    assert tidy_name({"given": given, "family": "Campuzano"}) == {"given": tidy, "family": "Campuzano"}


def test_a_chapter_without_a_year_does_not_get_that_of_its_preprint():
    ax = {"title": "Systems", "authors": [{"given": "A.", "family": "Doe"}], "year": 2006, "arxiv": "cond-mat/0610710", "arxiv_category": "", "journal_ref": "",
          "abstract": "", "doi": ""}
    cr = metadata.from_crossref({"DOI": "10.1007/1", "type": "book-chapter", "title": ["Systems"], "author": [{"given": "A.", "family": "Doe"}], "container-title": ["Handbook"]})
    assert metadata._merged({}, {}, ax, cr, False)["year"] == 0 and metadata._merged({}, {}, ax, None, False)["year"] == 2006


def test_what_a_service_says_is_not_said_twice():
    assert metadata.plain_reason(NetworkError("arXiv is busy. Crossref could not be reached")) == "arXiv is busy"
    assert metadata.plain_reason(NetworkError("arXiv could not be reached")) == "arXiv could not be reached"


def test_a_name_given_before_the_paper_is_identified_stays(lib, fake_meta):  # noqa: F811
    text_pdf(lib.papers / "download.pdf", [["Something without a number"] * 20])
    lib.scan()
    rec = lib.records[0]
    assert rec["state"] == "unidentified"
    (lib.papers / "download.pdf").rename(lib.papers / "Billy localization.pdf")
    lib.scan()
    fake_meta.papers["10.1111/a"] = ("Billy", 2008, "Something without a number")
    lib.reidentify(rec["id"], "10.1111/a", "")
    assert rec["state"] == "ok" and (lib.papers / "Billy localization.pdf").is_file()


def test_a_folder_renamed_while_the_app_asks_which_paper_it_is(lib, fake_meta):  # noqa: F811
    text_pdf(lib.papers / "one" / "download.pdf", [["Something without a number"] * 20])
    lib.scan()
    rec = lib.records[0]
    (lib.papers / "one").rename(lib.papers / "two")
    fake_meta.papers["10.1111/a"] = ("Billy", 2008, "Something without a number")
    lib.reidentify(rec["id"], "10.1111/a", "")
    assert rec["files"][0]["folder"] == "two" and lib.pdf_path(rec["files"][0]).is_file() and rec["files"][0]["name"].startswith("Billy2008")


def test_the_published_paper_beside_its_preprint_is_said(lib, fake_meta, monkeypatch):  # noqa: F811
    fake_meta.papers["10.1111/a"] = ("Doe", 2012, "Soft active matter")
    lib.add("10.1111/a")
    lib.records[0]["altered"] = ["cited as a preprint, but the same authors have “Hydrodynamics” in Rev. 85 (2013), doi:10.1111/B"]
    fake_meta.papers["10.1111/b"] = ("Doe", 2013, "Hydrodynamics of soft active matter")
    said = []
    monkeypatch.setattr("litlib.library.adding.notice", said.append)
    lib.add("10.1111/b")
    assert any("may be the same paper" in s for s in said)


def test_the_address_of_a_page_of_the_royal_society_of_chemistry(lib):  # noqa: F811
    for page in ("articlelanding", "articlehtml", "articlepdf"):
        assert ids_from_text(f"https://pubs.rsc.org/en/content/{page}/2012/sm/c2sm25453f")["doi"] == "10.1039/c2sm25453f"
    with pytest.raises(ValueError, match="does not contain a DOI"):
        lib.add("https://pubs.rsc.org/en/journals/journalissues/sm")


def test_one_lecture_in_two_places_is_listed_twice(monkeypatch):
    hit = {"title": "Life at low Reynolds number", "authors": [{"given": "E. M.", "family": "Purcell"}], "type": "journal-article", "published": True, "arxiv": ""}
    places = [{**hit, "doi": "10.1/a", "journal": "AIP Conf. Proc.", "year": 1976}, {**hit, "doi": "10.1/b", "journal": "American Journal of Physics", "year": 1977},
              {**hit, "doi": "", "arxiv": "7601.00001", "type": "preprint", "journal": "", "year": 1976}]
    monkeypatch.setattr(finding, "_crossref", lambda params: places)
    monkeypatch.setattr(finding, "_inspire", lambda *a, **k: [])
    monkeypatch.setattr(finding, "_books_by_title", lambda text: [])
    monkeypatch.setattr(finding, "arxiv_entries", lambda *a, **k: [], raising=False)
    assert [h["doi"] for h in finding.find_papers("Life at low Reynolds number Purcell")] == ["10.1/a", "10.1/b"]
