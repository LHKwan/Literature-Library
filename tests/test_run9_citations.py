"""Citations: what the second round of test users of 25 December 2026 found."""
import pytest

from litlib import bibfile
from litlib.annotated import _people
from litlib.bibtex import bibtex
from litlib.cleanup import CLEANUP_VERSION, better_title
from litlib.library.repairs import repair_record
from litlib.metadata import from_crossref
from litlib.names import tidy_name
from litlib.records import authors_text
from litlib.text import split_name

LIGO = """@article{LIGO:2016, author = "Abbott, B. P. and others", collaboration = "LIGO Scientific, Virgo", year = "2016",
 title = "{Tests of general relativity with GW150914}", journal = "Phys. Rev. Lett.", volume = "116", doi = "10.1103/PhysRevLett.116.221101"}"""


def authors_of(entry):
    return bibfile.describe(bibfile.read_bib(entry)[0][0])["meta"]["authors"]


def cited(authors):
    return bibtex({"key": "K", "title": "T", "authors": authors, "year": 2016}).split("\n")[1].strip(" ,").partition("= ")[2]


# --- HTML in a name ---------------------------------------------------------------------------
@pytest.mark.parametrize("name, kept", [
    ('LIGO Scientific and Virgo Collaboration  <a href="#n1">1, </a><a href="#n2">2, </a><a href="#n3">3</a>', "LIGO Scientific and Virgo Collaboration"),
    ("The <i>Fermi</i> Collaboration<sup>*</sup>", "The Fermi Collaboration"), ("Belle Collaboration", "Belle Collaboration")])
def test_footnote_links_are_not_part_of_a_name(name, kept):
    paper = from_crossref({"DOI": "10.1/x", "title": ["Erratum"], "type": "journal-article",
                           "author": [{"given": "B.\u2009P.", "family": "Abbott<sup>1</sup>"}, {"name": name}]})
    assert paper["authors"] == [{"given": "B. P.", "family": "Abbott"}, {"given": "", "family": kept}]
    old = {"title": "Erratum", "authors": [{"given": "B. P.", "family": "Abbott"}, {"given": "", "family": name}], "published": True}
    repair_record(old)   # entries already in a library
    assert old["authors"][1]["family"] == kept and old["meta_v"] == CLEANUP_VERSION


# --- "and others", collaborations ---------------------------------------------------------------
@pytest.mark.parametrize("fields, wanted", [
    ('author="Abbott, B. P. and others", collaboration="LIGO Scientific, Virgo"', "{Abbott, B. P. and {LIGO Scientific and Virgo Collaborations} and others}"),
    ('author="Aad, Georges and others", collaboration="ATLAS"', "{Aad, Georges and {ATLAS Collaboration} and others}"),
    ('author="Aad, Georges", collaboration="the ATLAS Collaboration"', "{Aad, Georges and {ATLAS Collaboration}}"),
    ('author="Aad, Georges and {ATLAS Collaboration}", collaboration="ATLAS"', "{Aad, Georges and {ATLAS Collaboration}}"),
    ('author="A, B. and C, D. and others"', "{A, B. and C, D. and others}"),
    ('author="A, B.", collaboration="LIGO Scientific, Virgo, KAGRA"', "{A, B. and {LIGO Scientific and Virgo and KAGRA Collaborations}}"),
    ('author="A, B."', "{A, B.}")])
def test_authors_of_a_bib_entry(fields, wanted):
    assert cited(authors_of("@article{K, title={T}, " + fields + "}")) == wanted


def test_et_al_on_the_page():
    rec = {"authors": authors_of(LIGO)}
    assert authors_text(rec) == ("Abbott, LIGO Scientific and Virgo Collaborations et al.",
                                 "B. P. Abbott, LIGO Scientific and Virgo Collaborations et al.")
    assert _people(rec) == authors_text(rec)[1]
    assert authors_text({"authors": [{"given": "A.", "family": n} for n in "ABCD"]})[0] == "A, B, C et al."
    assert authors_text({"authors": [{"given": "A.", "family": n} for n in "ABC"]})[0] == "A, B, C"


def test_a_short_list_stays_after_the_look_up(scan, fake_meta, monkeypatch):
    from litlib.library import bibimport
    everybody = [{"given": "B. P.", "family": "Abbott"}] + [{"given": "A.", "family": f"Name{i}"} for i in range(900)]
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: {
        "title": "Tests of General Relativity with GW150914", "authors": everybody, "year": 2016, "journal": "Physical Review Letters",
        "journal_abbr": "Phys. Rev. Lett.", "volume": "116", "pages": "221101", "doi": "10.1103/PhysRevLett.116.221101",
        "type": "journal-article", "arxiv": "1602.03841", "published": True, "abstract": ""})
    lib = scan()
    lib.bib_import(LIGO, {"own_keys": True})
    lib.complete_import()
    text = lib.bibtex(lib.records[0])
    assert "Abbott, B. P. and {LIGO Scientific and Virgo Collaborations} and others" in text and "221101" in text, "the pages were looked up"
    # corrected by hand: the form gives "others" back as it is
    lib.edit_meta(lib.records[0]["id"], {"authors": "Abbott, B. P.\n{LIGO Collaboration}\nothers"})
    assert "Abbott, B. P. and {LIGO Collaboration} and others" in lib.bibtex(lib.records[0])


def test_another_paper_brings_its_own_authors():
    from litlib.records import apply_meta
    rec = {"state": "ok", "doi": "10.1/a", "authors": authors_of(LIGO)}
    many = [{"given": "", "family": n} for n in "ABCDE"]
    apply_meta(rec, {"doi": "10.1/b", "authors": many})
    assert rec["authors"] == many


# --- capitals ---------------------------------------------------------------------------------
@pytest.mark.parametrize("title, other, kept", [
    ("Higher spin realization of the DS/CFT correspondence", "Higher Spin Realization of the dS/CFT Correspondence", "Higher spin realization of the dS/CFT correspondence"),
    ("Entropy in Ads space", "Entropy in AdS space", "Entropy in AdS space"),
    ("Entropy in AdS space", "Entropy in ads space", "Entropy in AdS space"),
    ("A note on spin", "A NOTE ON SPIN", "A note on spin"), ("On spin chains", "On Spin Chains", "On spin chains"),
    ("The DS case", "The dS and AdS case", "The DS case"), ("On AdS4", r"On AdS$_4$", r"On AdS$_4$")])
def test_capitals_inside_words(title, other, kept):
    assert better_title(title, "", other) == kept


# --- names ------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["G. 't Hooft", "G. \u2019t Hooft", "Gerard 't Hooft"])
def test_t_hooft(name):
    given, _, family = name.partition(" ")
    assert split_name(name) == {"given": given, "family": family}
    assert tidy_name({"given": name.rpartition(" ")[0], "family": "Hooft"}) == {"given": given, "family": family}


@pytest.mark.parametrize("name, kept", [("D\u00b4\u0131az", "Díaz"), ("Gergely\u00b4", "Gergely"), ("\u00b4Angel", "Ángel"), ("Yıldız", "Yıldız")])
def test_loose_accents(name, kept):
    assert tidy_name({"given": "M.", "family": name})["family"] == kept
