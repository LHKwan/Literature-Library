"""What the test users of 25 December 2026 found in citations."""
import pytest

from litlib.bibtex import bibtex
from litlib.cleanup import CLEANUP_VERSION, abbreviate, clean_meta, merge_authors, monthly_numbers, title_with_maths
from litlib.library.repairs import repair_record
from litlib.metadata import _merged, from_crossref


def work(**fields):
    return {"DOI": "10.1007/JHEP04(2016)114", "type": "journal-article", "title": ["Entropy"], "volume": "2016", "issue": "4",
            "container-title": ["Journal of High Energy Physics"], "short-container-title": ["J. High Energ. Phys."],
            "author": [{"given": "Yi", "family": "Ling"}], "published-print": {"date-parts": [[2016, 4]]}, **fields}


@pytest.mark.parametrize("doi, cited", [
    ("10.1007/JHEP05(2011)036", ("05", "036", 2011)), ("10.1088/1126-6708/2007/07/062", ("07", "062", 2007)),
    ("10.1088/1475-7516/2010/01/001", ("01", "001", 2010)), ("10.1007/jhep01(2015)073", ("01", "073", 2015))])
def test_journals_that_number_by_month(doi, cited):
    got = monthly_numbers(doi)
    assert (got["volume"], got["pages"], got["year"]) == cited


@pytest.mark.parametrize("doi", ["", None, "10.1103/PhysRevD.97.106015", "10.1088/1742-5468/2005/04/P04010"])
def test_other_journals_keep_their_numbers(doi):
    assert monthly_numbers(doi) == {}


def test_jhep_as_crossref_has_it():
    """The online year (2015) and the count of pages are not what is cited."""
    cr = from_crossref(work(**{"page": "1-9", "published-print": {"date-parts": [[2015, 12]]}}))
    text = bibtex({**_merged({}, {}, None, cr, False), "key": "Ling2016"})
    for line in ("journal = {JHEP}", "volume  = {04}", "pages   = {114}", "year    = {2016}"):
        assert line in text, text
    assert abbreviate("Journal of High Energy Physics") == abbreviate("Journal of High Energy Physics", "J. High Energy Phys.") == "JHEP"


@pytest.mark.parametrize("page, number, kept", [
    ("1-58", "345", "345"), ("1–9", "12", "12"), ("101-110", "345", "101-110"), ("1-9", "", "1-9"), ("", "054504", "054504")])
def test_article_number_or_pages(page, number, kept):
    assert from_crossref(work(**{"page": page, "article-number": number}))["pages"] == kept


def test_entries_already_in_a_library():
    rec = {"doi": "10.1007/JHEP05(2011)036", "title": "Entropy", "authors": [{"given": "Horacio", "family": "Casini"}], "year": 2011,
           "journal": "Journal of High Energy Physics", "journal_abbr": "J. High Energ. Phys.", "volume": "2011", "issue": "5", "pages": "36", "published": True}
    assert repair_record(rec) and rec["meta_v"] == CLEANUP_VERSION
    assert (rec["journal_abbr"], rec["volume"], rec["pages"], rec["year"]) == ("JHEP", "05", "036", 2011)
    rec["title"] = "Entropy in AdS3"
    assert repair_record(rec, [], "Entropy in AdS$_3$") and rec["title"] == "Entropy in AdS$_3$"


@pytest.mark.parametrize("given, family, kept", [
    ("Peng-Zhang 鹏璋", "He 贺", "Peng-Zhang He"), ("Hai-Qing (海青)", "Zhang (张)", "Hai-Qing Zhang"), ("鹏璋", "贺", "鹏璋 贺"),
    ("SAMIR D.", "MATHUR", "Samir D. Mathur"), ("TED", "JACOBSON", "Ted Jacobson"), ("J. D.", "WU", "J. D. WU"),
    ("Ted", "Jacobson", "Ted Jacobson"), ("Ulrich", "Schollwöck", "Ulrich Schollwöck")])
def test_names_as_a_reference_list_prints_them(given, family, kept):
    (a,) = merge_authors([{"given": given, "family": family}], [])
    assert f"{a['given']} {a['family']}" == kept


@pytest.mark.parametrize("title, other, kept", [
    ("On AdS4/CFT3", r"On AdS$_{4}$/CFT$_{3}$", True), ("In AdS 3 /CFT 2", r"In $AdS_{3}/CFT_{2}$", True),
    ("The AdS_2n gravity", r"The AdS$_{2n}$ gravity", True), ("On AdS4", r"On AdS$_5$", False),
    (r"On $\alpha$", r"On $\alpha$ ", False), ("Heat at $5", "Heat at 5", False)])
def test_formulas_of_a_title(title, other, kept):
    assert title_with_maths(title, "", other) == (other if kept else title)


def test_the_file_has_the_formula(scan, fake_meta):
    fake_meta.papers["10.1000/ads"] = ("Fonda", 2015, "Entropy in AdS4/CFT3")
    lib = scan()
    lib.bib_import(r"@article{F, title={Entropy in AdS$_{4}$/CFT$_{3}$}, author={Fonda, P}, year=2015, doi={10.1000/ads}}", {})
    lib.complete_import()
    assert lib.records[0]["title"] == r"Entropy in AdS$_{4}$/CFT$_{3}$" and lib.records[0]["volume"] == "1"


def test_a_preprint_becomes_an_article_by_hand_and_back(scan):
    lib = scan()
    lib.bib_import("@misc{pre, title={A preprint of mine}, author={Fujii, K}, year=2015, eprint={1504.01444}, archiveprefix={arXiv}}", {"own_keys": True})
    rec = lib.records[0]
    lib.edit_meta(rec["id"], {"kind": "article", "journal": "Physical Review A", "volume": "90", "pages": "062320"})
    text = lib.bibtex(rec)
    assert text.startswith("@article{pre") and "Phys. Rev. A" in text and "1504.01444" in text
    lib.edit_meta(rec["id"], {"kind": "preprint"})
    assert lib.bibtex(rec).startswith("@misc{pre")
    lib.edit_meta(rec["id"], {"kind": "thesis", "institution": "Osaka University"})
    assert lib.bibtex(rec).startswith("@phdthesis{pre")


def test_clean_meta_leaves_a_preprint_alone():
    meta = clean_meta({"title": "T", "authors": [], "doi": "10.1007/JHEP05(2011)036", "published": False, "volume": ""})
    assert meta["volume"] == ""
