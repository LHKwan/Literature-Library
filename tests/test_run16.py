"""What the eighth round found: a supplement's arXiv number, numbers that lead nowhere, a service that refuses one question,
names with a small first part, joined letters in quotes, and files that you name or copy."""
import datetime
import os
import shutil

import pytest

from litlib import metadata, watch
from litlib.bibfile import describe, read_bib
from litlib.bibtex import bibtex
from litlib.crosscheck import disagreements
from litlib.library import bibimport
from litlib.library.bibimport import _changed, _same_journal
from litlib.messages import plain_error
from litlib.records import new_record
from litlib.settings import NetworkError, RefusedError, State
from litlib.supplements import supplement_title
from litlib.tex import NoteTex
from litlib.text import tidy_pdf_text
from test_check_run import of, pdf, two  # noqa: F401
from test_network import FakeUrlopen, net  # noqa: F401
from test_run13 import FIRST, FOUND, import_bib


# --- a supplement on arXiv -------------------------------------------------------------------------
@pytest.mark.parametrize("title, is_one", [
    ('Supplementary information for "Cold lattices"', True), ("Supplemental Material: Cold lattices", True), ("Supporting Information", True),
    ("Online supplementary material for Cold lattices", True), ("Supplementary notes on Lie algebras", False),
    ("Supplementary data in lattice models", False), ("Supplement to the theory of spin", True), ("Cold lattices", False)])
def test_titles_of_supplements(title, is_one):
    assert supplement_title(title) is is_one


PAPER = {"title": "Cold lattices", "authors": [{"given": "Ada", "family": "Byron"}], "year": 2019, "journal": "Nature", "journal_abbr": "Nature",
         "volume": "5", "issue": "", "pages": "1-9", "doi": "10.1000/cold", "type": "journal-article", "publisher": "", "arxiv": ""}
EXTRA = {"arxiv": "1910.00001", "arxiv_category": "quant-ph", "arxiv_latest": 1, "title": 'Supplementary information for "Cold lattices"',
         "authors": PAPER["authors"], "year": 2019, "abstract": "More.", "doi": "10.1000/cold", "journal_ref": "Nature 5, 1 (2019)", "revised": 2019,
         "submitted": "2019-10-01"}


@pytest.fixture
def services(monkeypatch):
    monkeypatch.setattr(metadata, "crossref_work", lambda doi: dict(PAPER) if doi == PAPER["doi"] else None)
    monkeypatch.setattr(metadata, "arxiv_entries", lambda params: [dict(EXTRA)])
    monkeypatch.setattr(metadata, "arxiv_lookup", lambda number: dict(EXTRA))
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, **how: dict(PAPER))
    monkeypatch.setattr(metadata, "is_match", lambda a, b: 3)


@pytest.mark.parametrize("ids", [{"doi": "10.1000/cold", "arxiv": ""}, {"doi": "10.1000/cold", "arxiv": "1910.00001"}])
def test_a_supplement_is_not_the_papers_arxiv_version(services, ids):
    meta = metadata.fetch_metadata({**ids, "doi_trusted": True}, {})
    assert (meta["title"], meta["doi"], meta["arxiv"]) == ("Cold lattices", "10.1000/cold", "")


def test_a_supplement_by_its_own_number(services):
    meta = metadata.fetch_metadata({"doi": "", "arxiv": "1910.00001"}, {})
    assert meta["title"].startswith("Supplementary information") and meta["arxiv"] == "1910.00001" and not meta["doi"] and not meta["published"]


# --- numbers that lead nowhere ----------------------------------------------------------------------
@pytest.mark.parametrize("exists, says", [(False, "no such DOI exists"), (True, "no service describes it")])
def test_a_mistyped_doi_is_marked(library, scan, monkeypatch, exists, says):
    lib = scan()
    monkeypatch.setattr(bibimport, "doi_exists", lambda doi: exists)
    rec, said = import_bib(lib, "@article{Mine, author={Byron, Ada}, title={The limit}, journal={Adv. Phys.}, year=1998, doi={10.1000/typo}}", monkeypatch, {})
    assert lib.doubts(rec) == [f"DOI 10.1000/typo ({says})"] and any("Mine (DOI 10.1000/typo" in s for s in said)
    lib.edit_meta(rec["id"], {"doi": "10.1000/first"})
    assert not lib.doubts(rec), "you have looked at it"


def test_whether_a_doi_exists(net):  # noqa: F811
    install, _ = net
    install(FakeUrlopen([404]))
    assert not metadata.doi_exists("10.1000/typo")
    install(FakeUrlopen([500]))
    assert metadata.doi_exists("10.1000/typo"), "not known: nothing is said against it"


# --- a service that refuses ---------------------------------------------------------------------------
def test_one_refused_question_is_not_a_lost_connection(net):  # noqa: F811
    install, _ = net
    install(FakeUrlopen([403] * 9))
    for _ in range(metadata.REFUSALS):
        with pytest.raises(RefusedError) as err:
            metadata.http_get("https://api.crossref.org/works/10.1000/x")
    assert plain_error(err.value) == "Crossref refused this question (HTTP 403)."
    with pytest.raises(NetworkError) as err:
        metadata.http_get("https://api.crossref.org/works/10.1000/x")
    assert not isinstance(err.value, RefusedError), "it refuses everything"


def test_the_other_papers_of_the_file_are_looked_up(library, scan, monkeypatch):
    lib = scan()
    text = "".join(f"@article{{{key}, author={{Byron, Ada}}, title={{The limit}}, journal={{Adv. Phys.}}, year=1998, doi={{10.1000/{doi}}}}}\n"
                   for key, doi in (("No", "refused"), ("Mine", "first")))

    def fetch(ids, info):
        if ids["doi"] == "10.1000/refused":
            raise RefusedError("api.crossref.org: HTTP 403")
        return {**FOUND, **FIRST}
    lib.bib_import(text.replace("The limit", "Another", 1), {"own_keys": True})
    monkeypatch.setattr(bibimport, "fetch_metadata", fetch)
    lib.complete_import()
    waits = {r["key"]: bool(r.get("imported")) for r in lib.records}
    assert waits == {"No": True, "Mine": False} and not State.offline


# --- names and titles -----------------------------------------------------------------------------------
@pytest.mark.parametrize("family, written", [
    ("al-Rashid", "{al-Rashid}, F."), ("van el-Baz", "van {el-Baz}, F."), ("Garc\u00eda-Patr\u00f3n", "Garc\u00eda-Patr\u00f3n, F."), ("Ben-Or", "Ben-Or, F.")])
def test_a_small_first_part_of_a_name(family, written):
    text = bibtex(new_record(key="K", title="On it", authors=[{"given": "F.", "family": family}], year=2000, type="journal-article", published=True))
    assert f"author = {{{written}}}" in text.replace("  ", " ")
    assert describe(read_bib(text)[0][0])["meta"]["authors"] == [{"given": "F.", "family": family}]


def test_a_title_typed_as_in_a_bib_file(two):  # noqa: F811
    rec = of(two, "Alpha")
    two.edit_meta(rec["id"], {"title": "Theory of {Bose--Einstein} condensation in $T_{0}=0$ traps"})
    assert rec["title"] == "Theory of Bose\u2013Einstein condensation in $T_{0}=0$ traps"


# --- comparing ----------------------------------------------------------------------------------------------
def test_a_volume_with_its_word():
    rec = new_record(title="On it", authors=[{"given": "A.", "family": "Byron"}], year=1992, journal="Proc. R. Soc. A", volume="439", pages="553-558",
                     doi="10.1000/x", type="journal-article", published=True)
    there = {"prints": [{"journal": "Proc.Roy.Soc.Lond.A", "volume": "Volume 439", "page": "553", "number": "", "year": 1992}], "authors": rec["authors"]}
    assert disagreements(rec, there) == []
    assert disagreements(rec, {**there, "prints": [{**there["prints"][0], "volume": "Volume 440"}]})


@pytest.mark.parametrize("one, two, same", [
    ("Proceedings of the 29th annual ACM symposium on Theory of computing - STOC '97",
     "Proceedings of the 29th Annual ACM Symposium on the Theory of Computing, El Paso, Texas, USA", True),
    ("Proceedings of the annual ACM symposium on Theory of computing", "Proceedings of the workshop on Lattice fields", False)])
def test_proceedings(one, two, same):  # noqa: F811
    assert _same_journal({"journal": one}, {"journal": two}) is same
    assert _changed({"journal": one, "published": True}, {"journal": one, "published": True, "title": ""}) == []


def test_a_key_that_the_file_has_twice(library, scan):
    lib = scan()
    res = lib.bib_import("@article{K, title={One paper of them}, author={A. B}, year=2001}\n@article{K, title={Quite another}, author={C. D}, year=2002}", {"own_keys": True})
    assert len(res["rekeyed"]) == 1 and res["rekeyed"][0][1].endswith("(the file has this key twice)")


# --- joined letters --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("read, meant", [
    ("identi\x1ccation of e\x1bective \x1dow", "identification of effective flow"), ("o\x0eces, di\x0bers", "offices, differs"),
    ("a \x1b b\x01c", "a  bc"), ("one\r\ntwo\tthree", "one\ntwo\tthree")])
def test_joined_letters_of_old_fonts(read, meant):
    assert tidy_pdf_text(read) == meant


def test_a_quote_copied_before_compiles():
    tex = NoteTex()("> \u201cidenti\x1ccation\u201d of $a\x02b$")
    assert "identification" in tex and not any(ord(c) < 32 and c != "\n" for c in tex)


# --- the arXiv watch -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("words", ["\u51b7\u539f\u5b50", "\u0444\u0438\u0437\u0438\u043a\u0430"])
def test_keywords_that_arxiv_cannot_search(monkeypatch, words):
    with pytest.raises(ValueError, match="Latin letters"):
        watch.lines(f"spin chain\n{words}", "keywords")
    monkeypatch.setattr(watch, "arxiv_entries", lambda params: pytest.fail("this asks for every paper"))
    assert watch.new_papers({"categories": [], "words": [words], "authors": []}, *[datetime.date(2026, 1, 1)] * 2) == ([], False)


# --- files ------------------------------------------------------------------------------------------------------
def test_other_capitals_are_a_name_of_yours(two):  # noqa: F811
    path = pdf(two, of(two, "Alpha"))
    other = path.with_name(path.name.lower())
    os.rename(path, path.with_suffix(".tmp"))
    os.rename(path.with_suffix(".tmp"), other)
    two.scan()
    assert of(two, "Alpha")["files"][0]["name"] == other.name


def test_a_copy_does_not_take_the_name(two):  # noqa: F811
    path = pdf(two, of(two, "Alpha"))
    stamp = path.stat().st_mtime_ns
    shutil.copy2(path, path.with_name("A [copy].pdf"))
    two.scan()
    names = {f["name"] for f in of(two, "Alpha")["files"]}
    assert path.name in names and len(names) == 2 and path.stat().st_mtime_ns == stamp
