"""What the fifth round of test users found: imported references and the look-up, a database from elsewhere, formulas of the handout."""
import json

import pytest

from helpers import text_pdf
from litlib import metadata
from litlib.annotated import annotated
from litlib.bibtex import bibtex
from litlib.cleanup import tidy_journal, tidy_title
from litlib.journals import abbreviate_words
from litlib.library import bibimport, checking, database, repairs
from litlib.library.bibimport import _another_work, _changed, _in_file_order
from litlib.records import new_record
from litlib.settings import MANY_AUTHORS
from litlib.tex import NoteTex
from litlib.text import split_name

ADA = {"given": "Ada", "family": "Byron"}
FIRST = {"doi": "10.1000/first", "title": "The limit", "journal": "Adv. Phys.", "volume": "2", "pages": "231-252", "year": 1998, "type": "journal-article",
         "authors": [ADA], "published": True}
AGAIN = {**FIRST, "doi": "10.1000/again", "journal": "Int. J. Phys.", "volume": "38", "pages": "1113-1133", "year": 1999}
ARXIV = {"arxiv": "9711200", "doi": "10.1000/again", "title": "The limit", "year": 1997, "authors": [ADA], "journal_ref": "Adv.Phys.2:231-252,1998"}


# --- which printing -------------------------------------------------------------------------
@pytest.fixture
def printings(monkeypatch):
    works = {w["doi"]: w for w in (FIRST, AGAIN)}
    monkeypatch.setattr(metadata, "crossref_work", works.get)
    monkeypatch.setattr(metadata, "crossref_search", lambda *a, reference="", **k: FIRST if "231" in reference else None)


def test_your_doi_comes_before_that_of_arxiv(printings):
    assert metadata._find_published({"doi": "10.1000/first"}, {}, ARXIV)["doi"] == "10.1000/first"
    assert metadata._find_published({"doi": "10.1000/again"}, {}, ARXIV)["doi"] == "10.1000/again"


def test_arxiv_names_the_doi_of_a_reprint(printings):
    assert metadata._find_published({}, {}, ARXIV)["doi"] == "10.1000/first"
    for reference in ("", "Int.J.Phys.38:1113-1133,1999", "Adv.Phys.2:231-252,1998; Int.J.Phys.38:1113-1133,1999", "unpublished 77"):
        assert metadata._find_published({}, {}, {**ARXIV, "journal_ref": reference})["doi"] == "10.1000/again"


@pytest.mark.parametrize("work, reference", [
    ({"volume": "05", "pages": "036", "year": 2009}, "JHEP 0905:036,2009"), ({"volume": "65", "pages": "165113", "year": 2002}, "Phys.Rev.B65:165113,2002"),
    ({"volume": "2004", "pages": "P06002", "year": 2004}, "J.Stat.Mech.0406:P06002,2004"), ({"volume": "", "pages": "", "year": 2004}, "To appear")])
def test_the_ways_to_write_a_reference(work, reference):
    assert metadata._in_reference(work, reference)


# --- imported entries -----------------------------------------------------------------------
def test_what_is_another_work():
    chapter = new_record(type="book-chapter", published=True, title="X")
    assert _another_work({**FIRST, "doi": "10.1000/FIRST"}, FIRST) is False and _another_work(FIRST, AGAIN)
    assert _another_work(chapter, {**chapter, "type": "book"}) and not _another_work({**FIRST, "doi": ""}, AGAIN)


def test_the_order_of_the_names_in_the_file():
    people = [{"given": g, "family": f} for g, f in (("Mark", "Gross"), ("Dominic", "Joyce"), ("Daniel", "Huybrechts"))]
    file = [{"given": "M.", "family": "Gross"}, {"given": "D.", "family": "Huybrechts"}, {"given": "D.", "family": "Joyce"}]
    assert [a["given"] for a in _in_file_order(people, file)] == ["Mark", "Daniel", "Dominic"]
    assert _in_file_order(people, file[:2]) == people


def test_the_changes_are_named():
    assert _changed(FIRST, {**FIRST, "pages": "231", "title": "The Limit"}) == []
    assert _changed(FIRST, AGAIN) == ["year 1999 (your .bib file: 1998)", "volume 38 (your .bib file: 2)", "pages 1113-1133 (your .bib file: 231-252)",
                                       "journal Int. J. Phys. (your .bib file: Adv. Phys.)"]
    preprint = {**FIRST, "published": False, "doi": "", "year": 1997, "authors": [{"given": "B.", "family": "Smith"}]}
    assert _changed(preprint, FIRST) == ["first author Byron (your .bib file: Smith)"]
    assert _changed({**preprint, "doi": FIRST["doi"]}, FIRST)[1] == "year 1998 (your .bib file: 1997)"


def import_bib(lib, text, monkeypatch, meta):
    said = []
    for module in (bibimport, checking, repairs):
        monkeypatch.setattr(module, "notice", said.append)
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: dict(meta))
    lib.bib_import(text, {"own_keys": True})
    lib.complete_import()
    return next(r for r in lib.records if r.get("key") == "Mine"), said


FOUND = {**dict.fromkeys(("abstract", "arxiv", "arxiv_category", "journal_ref", "journal_abbr", "publisher", "issue"), ""), "arxiv_latest": 0}


def test_another_printing_does_not_replace_the_file(library, scan, monkeypatch):
    lib = scan()
    text = "@article{Mine, author={Byron, Ada}, title={The limit}, journal={Adv. Phys.}, volume=2, pages={231--252}, year=1998, doi={10.1000/first}, eprint={9711200}}"
    rec, _ = import_bib(lib, text, monkeypatch, {**FOUND, **AGAIN, "abstract": "We show."})
    assert (rec["doi"], rec["volume"], rec["year"], rec["abstract"]) == ("10.1000/first", "2", 1998, "We show.")


def test_editors_of_the_file_stay(library, scan, monkeypatch):
    lib = scan()
    text = ("@incollection{Mine, author={Byron, Ada}, title={The limit}, booktitle={Fields}, editor={Greene, B. and Efthimiou, C.}, "
            "year=1997, doi={10.1000/x}}")
    rec, said = import_bib(lib, text, monkeypatch, {**FOUND, **FIRST, "doi": "10.1000/x", "type": "book-chapter", "journal": "Fields"})
    assert [e["family"] for e in rec["editors"]] == ["Greene", "Efthimiou"]
    assert any("year 1998 (your .bib file: 1997)" in s for s in said)


def test_entries_that_wait_for_a_service_are_named(library, fake_meta, scan, monkeypatch):
    fake_meta.papers["10.1000/a"] = ("Kitaev", 2003, "Fault-tolerant quantum computation by anyons")
    lib = scan()
    said = []
    monkeypatch.setattr(repairs, "notice", said.append)
    lib.add("10.1000/a", pdf=False)
    assert not said
    lib.records[0]["partial"] = True
    lib._say_waiting()
    assert "Kitaev2003" in said[0] and "Rescan" in said[0]


# --- names and journals ---------------------------------------------------------------------
@pytest.mark.parametrize("typed, given, family", [("Ernst Mach, Jr.", "Ernst", "Mach Jr."), ("Mach, Jr., Ernst", "Ernst", "Mach Jr."), ("Mach, Ernst", "Ernst", "Mach")])
def test_a_suffix_after_a_comma(typed, given, family):
    assert split_name(typed) == {"given": given, "family": family}


def test_journals_without_spaces():
    assert tidy_journal("J.Geom.Phys.") == "J. Geom. Phys." and tidy_journal("Eur.Phys.J.C") == "Eur. Phys. J. C"
    assert abbreviate_words("Communications on pure and applied mathematics") == "Commun. Pure Appl. Math."
    assert abbreviate_words("npj Quantum Materials").startswith("npj")
    assert tidy_title(r"Lyman- $\alpha$ forest, spin- and $x$") == r"Lyman-$\alpha$ forest, spin- and $x$"


def test_a_collaboration_among_very_many_authors():
    many = [{"given": f"A{n}.", "family": "Name"} for n in range(MANY_AUTHORS + 1)]
    ax = {"arxiv": "1", "arxiv_category": "", "title": "The limit", "year": 2012, "abstract": "", "doi": "", "journal_ref": "",
          "authors": [{"given": "", "family": "The ATLAS Collaboration"}]}
    cr = {**FIRST, "authors": many, "journal_abbr": "", "publisher": "", "issue": "", "title_has_math": False}
    meta = metadata._merged({}, {}, ax, cr, False)
    assert meta["authors"][0] == many[0] and meta["authors"][-1]["family"] == "ATLAS Collaboration"
    assert "{ATLAS Collaboration} and Name, A0. and others" in bibtex(new_record(**{**meta, "key": "k", "state": "ok"}))


# --- files ----------------------------------------------------------------------------------
def test_a_database_from_another_computer_is_kept(library, fake_meta, scan, monkeypatch):
    fake_meta.papers["10.1000/a"] = ("Kitaev", 2003, "Fault-tolerant quantum computation by anyons")
    text_pdf(library / "papers" / "a.pdf", [["Fault-tolerant quantum computation by anyons"] * 12], subject="10.1000/a")
    lib = scan()
    said = []
    monkeypatch.setattr(database, "notice", said.append)
    other = json.loads(lib.db_path.read_text(encoding="utf-8"))
    other["papers"][0]["tags"] = ["from-the-laptop"]
    lib.db_path.write_text(json.dumps(other), encoding="utf-8")
    lib.records[0]["starred"] = True
    lib.save()
    lib.save()
    kept = list(lib.tools.glob("library-from-elsewhere-*.json"))
    assert len(kept) == 1 and "from-the-laptop" in kept[0].read_text(encoding="utf-8") and len(said) == 1
    assert [q["kind"] for q in lib.questions()] == ["database"]


# --- the handout ----------------------------------------------------------------------------
@pytest.mark.parametrize("maths, sound", [
    (r"$$\Qcircuit @C=1em { & \gate{H} & \qw }$$", False), (r"$$\begin{pmatrix} 1 & 0 \end{matrix}$$", False),
    (r"$$\begin{aligned} a &= \begin{pmatrix} 1 & 0 \end{pmatrix} \\ b &= 2 \end{aligned}$$", True), (r"$\cases{a & b \cr c & d}$", True), (r"$A \& B$", True)])
def test_formulas_that_latex_would_stop_at(maths, sound):
    assert (r"\ttfamily" in NoteTex()(maths) or r"\texttt" in NoteTex()(maths)) is not sound


def test_macros_in_the_markdown_handout():
    paper = {"record": new_record(title="T", key="K", authors=[ADA]), "notices": [], "texts": [], "note": r"In $\Hil$."}
    macros = "\\newcommand{\\Hil}{\\mathcal{H}} % mine\n\\usepackage{x}"
    text = annotated("markdown", "Reading", "1 May", [paper], lambda name: None, lambda path: None, macros)
    assert "$$\n\\newcommand{\\Hil}{\\mathcal{H}}\n$$" in text and text.index("newcommand") < text.index("In $")
    paper["note"] = r"In $\Hilbert$."
    assert "newcommand" not in annotated("markdown", "Reading", "1 May", [paper], lambda name: None, lambda path: None, macros)
