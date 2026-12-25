"""BibTeX details: names, abbreviations, DOIs, arXiv numbers, LaTeX accents, and repairs of
entries already in the library. The records of the papers are the real ones (test_cleanup)."""
import re

import pytest

import build_library as b
from helpers import blank_pdf
from litlib.bibtex import bibtex, to_latex
from litlib.cleanup import CLEANUP_VERSION, abbreviate, merge_authors
from litlib.names import fuller_given, tidy_name
from litlib.pdfs import pretty_doi
from test_cleanup import entry, fetch, services  # noqa: F401  (a fixture)


@pytest.mark.parametrize("arxiv, doi, name, journal", [
    ("0803.1447", "10.1038/nphys1342", "Cirac, J. Ignacio", "Nat. Phys."),
    ("1703.00911", "", "Po, Hoi Chun", "Nat. Commun."),
    ("cond-mat/0506438", "", "Kitaev, Alexei", "Ann. Phys."),
    ("cond-mat/0010440", "", "Kitaev, A. Yu.", "Phys.-Usp."),
    ("2007.14822", "10.21468/SciPostPhysCodeb.4", "White, Steven R.", "SciPost Phys. Codebases"),
])
def test_papers_of_the_second_study(services, arxiv, doi, name, journal):  # noqa: F811
    bib = entry(fetch(arxiv=arxiv, doi=doi))
    assert name in bib and f"{{{journal}}}" in bib
    assert re.search(r"eprint\s*= \{" + re.escape(arxiv), bib)


@pytest.mark.parametrize("given, family, expected", [
    ("A Yu", "Kitaev", "A. Yu.|Kitaev"), ("", "A Yu Kitaev", "A. Yu.|Kitaev"),
    ("J.", "Ignacio Cirac", "J. Ignacio|Cirac"), ("J-P", "Eckmann", "J.-P.|Eckmann"),
    ("Michael M", "Wolf", "Michael M.|Wolf"),
    # left alone: double surnames, whole names that look like initials
    ("J.", "García Ripoll", "J.|García Ripoll"), ("Yu", "Chen", "Yu|Chen"), ("L. Yu", "Li", "L. Yu|Li"),
    ("", "Li Yu", "|Li Yu"), ("Hoi Chun", "Po", "Hoi Chun|Po"), ("M.", "van der Berg", "M.|van der Berg"),
])
def test_names(given, family, expected):
    out = tidy_name({"given": given, "family": family})
    assert f"{out['given']}|{out['family']}" == expected
    assert tidy_name(out) == out, "a second repair changes nothing"


def test_middle_initials_come_from_the_same_person():
    assert fuller_given("Steven", "Steven R") == "Steven R."
    assert fuller_given("S.", "Steven") == "S." and fuller_given("Steven R.", "Steven") == "Steven R."
    wang = lambda *names: [{"given": n, "family": "Wang"} for n in names]  # noqa: E731
    assert merge_authors(wang("X.", "Y."), wang("X. Q.", "Y. Z.")) == wang("X. Q.", "Y. Z.")
    # another order or number of authors: only a name that occurs once is taken over
    other = [{"given": "A.", "family": "Li"}]
    assert merge_authors(other + wang("X."), wang("X. Q.", "X. Z.")) == other + wang("X.")


@pytest.mark.parametrize("journal, crossref, expected", [
    ("Nature Communications", "Nat Commun", "Nat. Commun."), ("Annals of Physics", "Annals of Physics", "Ann. Phys."),
    ("Scientific Reports", "Sci Rep", "Sci. Rep."), ("npj Quantum Materials", "npj Quantum Mater", "npj Quantum Mater."),
    ("Nature", "Nature", "Nature"), ("Physical Review B", "Phys. Rev. B", "Phys. Rev. B"),
    ("Europhysics Letters", "EPL", "EPL"), ("Journal of Nothing", "", "J. Nothing"), ("Nothing", "", ""),
])
def test_abbreviations(journal, crossref, expected):
    assert abbreviate(journal, crossref) == expected


def test_scipost_doi_capitals():
    assert pretty_doi("10.21468/scipostphyslectnotes.7") == "10.21468/SciPostPhysLectNotes.7"
    assert pretty_doi("10.21468/scipostphys.7.2.024") == "10.21468/SciPostPhys.7.2.024"


def test_latex_accents():
    assert to_latex("Schollwöck, Diósi, Martín, Šmíd, Łuczka") == \
        r"""Schollw{\"o}ck, Di{\'o}si, Mart{\'\i}n, {\v{S}}m{\'\i}d, {\L}uczka"""
    assert to_latex("bulk–boundary “x” of $ö$ and γ") == r"bulk--boundary ``x'' of $ö$ and $\gamma$"
    rec = {"key": "K", "title": "Größe", "authors": [{"given": "U.", "family": "Schollwöck"}], "published": True,
           "journal": "Ann. Henri Poincaré", "doi": "10.1/ö", "arxiv": "1.2", "type": "journal-article"}
    bib = bibtex(rec, latex=True)
    assert r'Schollw{\"o}ck, U.' in bib and r"Gr{\"o}{\ss}e" in bib and r"Poincar{\'e}" in bib
    assert "10.1/ö" in bib, "addresses are not text"
    assert "Schollwöck" in bibtex(rec)


# --- in a library ---------------------------------------------------------------------
@pytest.fixture
def lib(library, fake_meta, scan):
    blank_pdf(library / "papers" / "a.pdf", doi="10.1/a")
    blank_pdf(library / "papers" / "b.pdf", doi="10.1/b")
    fake_meta.papers.update({"10.1/a": ("Young", 2020, "A paper"), "10.1/b": ("Old", 2019, "B paper")})
    return scan()


def rec_of(lib, family):
    return next(r for r in lib.records if r["authors"][0]["family"] == family)


def test_style_is_a_setting(lib):
    rec = rec_of(lib, "Young")
    rec["arxiv"] = "2001.00001"
    assert lib.bibtex_style() == {"eprint": True, "latex": False}
    assert "eprint" in lib.bibtex(rec)
    lib.set_bibtex_style({"eprint": False})
    assert "2001.00001" not in (lib.root / "library.bib").read_text(encoding="utf-8")
    assert lib.set_bibtex_style({"latex": True}) == {"eprint": False, "latex": True}
    assert b.Library(lib.root, lib.tools).bibtex_style() == {"eprint": False, "latex": True}
    for bad in (None, {"eprint": "yes"}, {"colour": True}):
        with pytest.raises(ValueError):
            lib.set_bibtex_style(bad)


def test_doi_by_hand(lib):
    rec = rec_of(lib, "Young")
    lib.edit_meta(rec["id"], {"doi": " https://doi.org/10.1103/PhysRevB.1.1 "})
    assert rec["doi"] == "10.1103/PhysRevB.1.1" and rec["locked"] and rec["title"] == "A paper"
    for bad, words in (("nonsense", "is not a DOI"), ("10.1/B", "Old2019 already has")):
        rec_of(lib, "Old")["doi"] = "10.1000/B"
        with pytest.raises(ValueError, match=words):
            lib.edit_meta(rec["id"], {"doi": bad if words[0] == "i" else "10.1000/b", "volume": "99"})
    assert rec["doi"] == "10.1103/PhysRevB.1.1" and rec.get("volume") != "99"


def test_pdf_name_follows_a_new_key(lib, scan):
    rec = rec_of(lib, "Young")
    assert rec["files"][0]["name"] == "Young2020_Paper.pdf"
    lib.edit_meta(rec["id"], {"key": "Young:tn+1"})
    assert rec["files"][0]["name"] == "Young-tn-1_Paper.pdf"
    assert (lib.papers / "Young-tn-1_Paper.pdf").is_file()
    again = scan()
    assert rec_of(again, "Young")["files"][0]["name"] == "Young-tn-1_Paper.pdf"


@pytest.mark.parametrize("policy", ["keep_mine", "off"])
def test_your_own_pdf_name_stays(lib, scan, policy):
    (lib.papers / "Young2020_Paper.pdf").rename(lib.papers / "my copy.pdf")
    lib = scan()
    lib.set_renaming(policy)
    lib.edit_meta(rec_of(lib, "Young")["id"], {"key": "Young2020tn"})
    assert (lib.papers / "my copy.pdf").is_file()


def test_older_entries_are_repaired_without_looking_them_up(lib, fake_meta, scan, monkeypatch):
    asked = []
    monkeypatch.setattr("litlib.library.repairs.arxiv_entries", lambda params, **how: asked.append(params["id_list"]) or [
        {"arxiv": "2001.00001", "authors": [{"given": "A. B.", "family": "Young"}]}])
    old = {"authors": [{"given": "A.", "family": "Young"}], "journal": "Nature Physics",
           "journal_abbr": "Nature Phys", "arxiv": "2001.00001", "meta_v": CLEANUP_VERSION - 1}
    rec_of(lib, "Young").update(old)
    rec_of(lib, "Old").update({**old, "authors": [{"given": "A", "family": "Old"}], "arxiv": "", "locked": True})
    lib.save()
    fake_meta.calls.clear()
    lib = scan()
    young, locked = rec_of(lib, "Young"), rec_of(lib, "Old")
    assert young["authors"] == [{"given": "A. B.", "family": "Young"}] and young["journal_abbr"] == "Nat. Phys."
    assert young["key"] == "Young2020" and young["meta_v"] == CLEANUP_VERSION
    assert locked["journal_abbr"] == "Nature Phys", "what you corrected by hand stays"
    assert asked == ["2001.00001"] and not fake_meta.calls
    scan()
    assert len(asked) == 1, "once only"
