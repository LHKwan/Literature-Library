"""Entries typed by hand: their kinds, fields and BibTeX."""
import re

import pytest

from litlib.itemtypes import STORED, about, item_kind
from litlib.records import venue_text
from helpers import blank_pdf


@pytest.fixture
def lib(library, fake_meta, scan):
    return scan()


def entry(lib, **fields):
    out = lib.new_entry({"title": "Some title", "authors": "Jane Doe", "year": "2020", **fields})
    rec = lib.find(out["id"])
    return rec, dict(re.findall(r"^  (\w+)\s*= \{(.*)\},?$", lib.bibtex(rec), re.M)), lib.bibtex(rec).split("{")[0]


@pytest.mark.parametrize("fields, kind, bib, venue", [
    ({"kind": "article", "journal": "Physical Review B", "volume": "1", "issue": "2", "pages": "3-4"}, "@article",
     {"journal": "Phys. Rev. B", "volume": "1", "pages": "3--4"}, "Phys. Rev. B 1, 3-4"),
    ({"kind": "book", "publisher": "Springer", "edition": "2nd", "isbn": "978-3-642-32858-9"}, "@book",
     {"publisher": "Springer", "edition": "2nd", "isbn": "978-3-642-32858-9", "author": "Doe, Jane"}, "Springer (book)"),
    ({"kind": "book", "publisher": "Springer", "editors_only": True}, "@book", {"editor": "Doe, Jane"}, "Springer (book)"),
    ({"kind": "chapter", "journal": "A Book", "editors": "Ann Other\nBob Third", "publisher": "CUP", "pages": "5-9"}, "@incollection",
     {"booktitle": "A Book", "editor": "Other, Ann and Third, Bob", "publisher": "CUP", "pages": "5--9"}, "A Book, 5-9"),
    ({"kind": "conference", "journal": "Proceedings of X"}, "@inproceedings", {"booktitle": "Proceedings of X"}, None),
    ({"kind": "thesis", "degree": "phd", "institution": "ETH Zurich"}, "@phdthesis", {"school": "ETH Zurich"}, "PhD thesis, ETH Zurich"),
    ({"kind": "thesis", "degree": "bachelor", "institution": "HKU"}, "@mastersthesis", {"school": "HKU", "type": "Bachelor's thesis"}, "Bachelor's thesis, HKU"),
    ({"kind": "lecture", "institution": "Les Houches", "url": "https://x.org/a"}, "@misc",
     {"howpublished": "Lecture notes, Les Houches", "url": "https://x.org/a"}, "Lecture notes, Les Houches"),
    ({"kind": "talk", "event": "APS March Meeting", "institution": "Denver"}, "@misc",
     {"howpublished": "Talk, APS March Meeting, Denver"}, "Talk, APS March Meeting, Denver"),
    ({"kind": "dataset", "publisher": "Zenodo", "version": "v1.2", "doi": "10.5281/zenodo.1"}, "@misc",
     {"howpublished": "Dataset, Zenodo, version 1.2", "doi": "10.5281/zenodo.1"}, "Dataset, Zenodo, version 1.2"),
    ({"kind": "other"}, "@misc", {}, ""),
])
def test_kinds(lib, fields, kind, bib, venue):
    rec, got, word = entry(lib, **fields)
    assert word == kind and rec["key"] == "Doe2020" and rec["locked"] and rec["link_only"] and rec["published"]
    assert {k: got.get(k) for k in bib} == bib, got
    assert item_kind(rec) == fields["kind"] and (venue is None or venue_text(rec) == venue)
    row = next(r for r in lib.rows()["papers"] if r["id"] == rec["id"])
    assert row["form"]["kind"] == fields["kind"]
    lib.scan()
    assert rec in lib.records and rec["title"] == "Some title"


def test_a_change_of_kind_drops_what_only_the_old_one_had(lib):
    rec, _, _ = entry(lib, kind="thesis", degree="phd", institution="HKU")
    lib.edit_meta(rec["id"], {"kind": "book", "publisher": "CUP"})
    assert "institution" not in rec and "degree" not in rec and lib.bibtex(rec).startswith("@book")
    rec["type"] = "monograph"
    lib.edit_meta(rec["id"], {"kind": "book", "edition": "3rd"})
    assert rec["type"] == "monograph" and rec["edition"] == "3rd" and rec["publisher"] == "CUP"


def test_refusals_add_nothing(lib):
    for bad in ({"title": " "}, {"year": "20x"}, {"kind": "song"}, {"doi": "nonsense"}, {"url": "javascript:alert(1)"},
                {"key": "1 bad"}, {"title": "open { brace"}):
        with pytest.raises(ValueError):
            lib.new_entry({"title": "T", **bad})
    assert not lib.records
    lib.new_entry({"title": "Same title of two", "kind": "talk", "year": "2020", "authors": "Jane Doe"}, tags=["spin"], status="next")
    out = lib.new_entry({"title": "Same title of two", "kind": "thesis", "year": "2021", "authors": "Jane Doe"})
    assert out["key"] == "Doe2021" and "Doe2020 with the same title" in out["notice"]
    assert lib.records[0]["tags"] == ["spin"] and lib.records[0]["reading_status"] == "next"


def test_an_unidentified_pdf_becomes_a_thesis(library, fake_meta, scan):
    blank_pdf(library / "papers" / "thesis.pdf", "")
    lib = scan()
    rec = lib.records[0]
    lib.edit_meta(rec["id"], {"kind": "thesis", "title": "Spin liquids", "authors": "Jane Doe", "year": "2019", "institution": "HKU"})
    assert rec["state"] == "ok" and rec["key"] == "Doe2019" and rec["files"][0]["name"] == "thesis.pdf"
    assert "@phdthesis{Doe2019" in (library / "library.bib").read_text(encoding="utf-8")


def test_older_records_keep_their_kind():
    assert item_kind({"type": "journal-article", "published": True}) == "article"
    assert item_kind({"type": "", "published": True, "journal": "X"}) == "article"
    assert item_kind({"type": "preprint", "arxiv": "2001.00001"}) == "preprint"
    assert item_kind({"arxiv": "2001.00001"}) == "preprint" and item_kind({}) == "other"
    assert item_kind({"type": "report", "published": True, "doi": "10.1/x"}) == "article" and about({"type": "monograph"}) == ""
    assert all(item_kind({"type": t, "published": k != "preprint"}) == k for k, t in STORED.items())
