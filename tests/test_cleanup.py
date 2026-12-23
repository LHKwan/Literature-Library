"""Metadata repairs: the BibTeX of the papers the simulated test users found wrong.

The Crossref and arXiv records in ``data/problem_papers.json`` are the real ones (fetched
21 Dec 2026); every error tested here is in those records, not in the app.
"""
import json
import re
import urllib.parse
from pathlib import Path

import pytest

import build_library as b
from helpers import blank_pdf
from litlib import cleanup, metadata
from litlib.pdfs import find_ids
from litlib.bibtex import bibtex
from litlib.records import make_key, new_record, venue_text, volume_pending

DATA = json.loads((Path(__file__).parent / "data" / "problem_papers.json").read_text(encoding="utf-8"))
FEED = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom" '
        'xmlns:arxiv="http://arxiv.org/schemas/atom">{}</feed>')


@pytest.fixture
def services(monkeypatch):
    """Answer Crossref and arXiv requests from the saved records; returns the URLs asked."""
    asked = []

    def fake_get(url, host_gap=0.0, retries=3, binary=False, max_bytes=None, hosts=None):
        asked.append(url)
        if url.startswith(metadata.CROSSREF_API + "/"):
            doi = urllib.parse.unquote(url[len(metadata.CROSSREF_API) + 1:]).lower()
            msg = DATA["crossref"].get(doi)
            return json.dumps({"message": msg}) if msg else None
        if url.startswith(metadata.CROSSREF_API + "?"):
            return json.dumps({"message": {"items": []}})
        if url.startswith(metadata.ARXIV_API):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            ids = query.get("id_list", [""])[0].split(",")
            return FEED.format("".join(DATA["arxiv"].get(i, "") for i in ids))
        raise AssertionError(f"unexpected request {url}")
    monkeypatch.setattr(metadata, "http_get", fake_get)
    return asked


def fetch(arxiv="", doi="", text=""):
    meta = metadata.fetch_metadata({"arxiv": arxiv, "doi": doi, "doi_trusted": True}, {"text": text})
    assert meta
    return meta


def entry(meta, full=False):
    rec = new_record(**meta)
    rec["state"] = "ok"
    rec["key"] = make_key(rec, set())
    return bibtex(rec, full)


# --- the five papers -----------------------------------------------------------------
def test_kitaev_editors_are_not_authors_and_volume_is_found(services):
    meta = fetch(arxiv="0901.2686")
    assert [a["family"] for a in meta["authors"]] == ["Kitaev"]
    assert meta["volume"] == "1134"  # from AIP's address for the paper
    assert meta["journal_abbr"] == "AIP Conf. Proc."
    bib = entry(meta)
    assert "Lebedev" not in bib and "Feigel" not in bib
    assert re.search(r"booktitle\s*=\s*\{AIP Conf. Proc.\}", bib)
    assert re.search(r"volume\s*=\s*\{1134\}", bib) and re.search(r"pages\s*=\s*\{22--30\}", bib)


def test_daley_initials_are_split_from_the_surname(services):
    meta = fetch(arxiv="cond-mat/0403313")
    assert meta["authors"][0] == {"given": "A. J.", "family": "Daley"}
    assert meta["authors"][2] == {"given": "U.", "family": "Schollwöck"}  # keeps Crossref's ö
    assert meta["doi"] == "10.1088/1742-5468/2004/04/P04005"
    assert make_key(new_record(**meta), set()) == "Daley2004"
    assert meta["journal_abbr"] == "J. Stat. Mech."


def test_navascues_gets_accents_from_the_pdf(services):
    page = "Bond dimension witnesses\nMiguel Navascu\u00b4es1,2 and Tam\u00e1s V\u00e9rtesi3\n"
    meta = fetch(arxiv="1509.04507", doi="10.22331/q-2018-01-31-50", text=page)
    assert meta["authors"] == [{"given": "Miguel", "family": "Navascués"},
                               {"given": "Tamás", "family": "Vértesi"}]
    assert meta["journal_abbr"] == "Quantum" and meta["volume"] == "2"


def test_lindblad_journal_spacing_and_doi_capitals(services):
    meta = fetch(doi="10.1007/bf01608499")
    assert meta["journal_abbr"] == "Commun. Math. Phys."
    assert meta["doi"] == "10.1007/BF01608499"
    bib = entry(meta)
    assert "Commun. Math. Phys." in bib
    assert "Communications in Mathematical Physics" in entry(meta, full=True)


def test_hasan_kane_colloquium_title(services):
    meta = fetch(arxiv="1002.3895")
    assert meta["title"] == "Colloquium: Topological insulators"
    assert meta["doi"] == "10.1103/RevModPhys.82.3045"


# --- the repairs one by one ----------------------------------------------------------
@pytest.mark.parametrize("given, family, expected", [
    ("", "A J Daley", ("A. J.", "Daley")),
    ("", "J.-P. Blaizot", ("J.-P.", "Blaizot")),
    ("", "C Kollath", ("C.", "Kollath")),
    ("", "A van der Berg", ("A.", "van der Berg")),
    ("Alexei", "Kitaev", ("Alexei", "Kitaev")),       # already fine
    ("", "Van Vleck", ("", "Van Vleck")),             # not initials
    ("", "Kitaev", ("", "Kitaev")),
])
def test_split_initials(given, family, expected):
    out = cleanup.tidy_name({"given": given, "family": family})
    assert (out["given"], out["family"]) == expected


def test_merge_keeps_crossref_when_arxiv_has_different_people():
    cr = [{"given": "A.", "family": "One"}, {"given": "B.", "family": "Two"}]
    ax = [{"given": "A.", "family": "One"}, {"given": "C.", "family": "Three"}]
    assert cleanup.merge_authors(cr, ax) == cr
    assert cleanup.merge_authors(cr, []) == cr and cleanup.merge_authors([], ax) == ax


def test_merge_takes_accents_from_arxiv():
    cr = [{"given": "Jose", "family": "Garre-Rubio"}, {"given": "Andras", "family": "Molnar"}]
    ax = [{"given": "José", "family": "Garre-Rubio"}, {"given": "András", "family": "Molnár"}]
    assert cleanup.merge_authors(cr, ax)[1] == {"given": "András", "family": "Molnár"}


@pytest.mark.parametrize("raw, plain", [
    (r"the {\it XXZ} chain -- exactly", "the XXZ chain \u2013 exactly"),
    (r"an \emph{exact} result---with $a -- b$ kept", "an exact result\u2014with $a -- b$ kept"),
    (r"Schr\"odinger and Erd\H{o}s, 50\% of ``cases''", "Schrödinger and Erdős, 50% of \u201ccases\u201d"),
    (r"{\bf {\it nested}} and $\{\it x\}$", "nested and $\\{\\it x\\}$"),
])
def test_tex_in_abstracts(raw, plain):
    assert cleanup.tex_to_text(raw) == plain


def test_title_and_journal_spacing():
    assert cleanup.tidy_title("Colloquium : Topological insulators") == "Colloquium: Topological insulators"
    assert cleanup.tidy_title("A ratio $a : b$ ?") == "A ratio $a : b$?"
    assert cleanup.tidy_journal("Commun.Math. Phys.") == "Commun. Math. Phys."
    assert cleanup.tidy_journal("Proc. Natl. Acad. Sci. U.S.A.") == "Proc. Natl. Acad. Sci. U.S.A."


def test_volume_from_the_arxiv_journal_reference():
    assert cleanup.find_volume("22-30", "AIP Conf. Proc. 1134, 22 (2009)") == "1134"
    assert cleanup.find_volume("22-30", "AIP Conf. Proc. 1134, 99 (2009)") == ""


def test_journals_without_volumes_are_never_pending():
    lect = {"published": True, "type": "journal-article", "doi": "10.21468/SciPostPhysLectNotes.12",
            "pages": "12"}
    assert not volume_pending(lect)
    assert volume_pending({**lect, "doi": "10.21468/SciPostPhys.5.1.012"})


# --- Quantum (an arXiv overlay journal) ----------------------------------------------
def test_quantum_pdf_counts_as_published():
    text = "arXiv:1509.04507v6 [quant-ph] 23 Apr 2017\nAccepted in Quantum 2017-05-09, click title to verify 1"
    assert find_ids("x.pdf", {"text": text, "doi": "", "subject": "", "title": ""})["version"] == "published"


def test_quantum_arxiv_version_is_not_called_arxiv_only():
    rec = {"published": True, "doi": "10.22331/q-2018-01-31-50", "arxiv_latest": 6,
           "files": [{"version": "arxiv", "arxiv_v": 6, "name": "a.pdf"}]}
    assert not b.Library.version_info(rec)["arxiv_only"]
    assert b.Library.version_info({**rec, "doi": "10.1103/PhysRevB.1.1"})["arxiv_only"]


# --- the journal-name setting ---------------------------------------------------------
def test_full_journal_names_setting(library, fake_meta):
    blank_pdf(library / "papers" / "a.pdf", doi="10.1/a")
    fake_meta.papers["10.1/a"] = ("Young", 2020, "A paper")
    lib = b.Library(library, library / "library_tools")
    lib.scan()
    rec = lib.records[0]
    assert venue_text(rec) == "Phys. Rev. T 1, 1" and "Phys. Rev. T}" in bibtex(rec, lib.full_journal())
    assert lib.set_journal_names("full") is True
    assert "{Phys. Rev. Test}" in (library / "library.bib").read_text(encoding="utf-8")
    assert venue_text(rec, True) == "Phys. Rev. Test 1, 1"
    assert lib.rows()["papers"][0]["venue"] == "Phys. Rev. Test 1, 1"
    lib.set_journal_names("abbreviated")
    assert "{Phys. Rev. T}" in (library / "library.bib").read_text(encoding="utf-8")
