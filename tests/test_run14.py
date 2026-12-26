"""What the sixth round of test users found: names of PDFs that were swapped, project folders renamed outside, titles
changed for the journal, typing mistakes and other printings in a ``.bib`` file, entries that wait for a service."""
import json
import os

import pytest

from helpers import text_pdf
from litlib import metadata
from litlib.annotated import _markdown_note
from litlib.cleanup import _printed_name
from litlib.crosscheck import disagreements
from litlib.library import adding
from litlib.library.bibimport import _changed
from test_check_run import of, pdf, two  # noqa: F401
from test_outside_rules import DOI, TITLE, lib, paper, place  # noqa: F401
from test_run13 import AGAIN, FIRST, FOUND, import_bib

LETTER = {"title": "Nature of the ground state of the quantum toy model", "year": 2012, "arxiv": "1201.0001", "doi": "",
          "authors": [{"given": "S.", "family": "Alpha"}, {"given": "U.", "family": "Schollwoeck"}], "journal_ref": "Phys. Rev. Test 109, 067201 (2012)"}


# --- names of PDFs, folders -------------------------------------------------------------------
def test_swapped_pdfs_get_the_names_of_their_papers(two):  # noqa: F811
    a, b = of(two, "Alpha"), of(two, "Beta")
    pa, pb = pdf(two, a), pdf(two, b)
    os.rename(pa, pa.with_suffix(".tmp"))
    os.rename(pb, pa)
    os.rename(pa.with_suffix(".tmp"), pb)
    two.scan()
    assert pdf(two, of(two, "Alpha")) == pa and pdf(two, of(two, "Beta")) == pb and pa.exists() and pb.exists()


def test_a_pdf_saved_over_another_gets_the_name_of_its_paper(lib):  # noqa: F811
    anyons, magnons = place(lib, "Anyons"), place(lib, "Magnons")
    anyons.write_bytes(magnons.read_bytes())
    lib.scan()
    question = lib.questions()[0]
    lib.answer_pdf(question["id"], question["folder"], question["name"], "other")
    assert not anyons.exists() and all(f["name"].startswith(magnons.stem) for f in paper(lib, "Magnons")["files"])


def test_a_name_of_your_own_stays(two):  # noqa: F811
    path = pdf(two, of(two, "Alpha"))
    os.rename(path, path.with_name("mine.pdf"))
    two.scan()
    assert pdf(two, of(two, "Alpha")).name == "mine.pdf"


def test_an_old_version_keeps_its_ending_beside_a_name_of_your_own(lib):  # noqa: F811
    path = place(lib, "Anyons")
    text_pdf(path.with_name("old.pdf"), [[TITLE["Anyons"], "first version"]], subject=DOI["Anyons"])
    lib.scan()
    rec = paper(lib, "Anyons")
    for f in rec["files"]:
        f.update(version="arxiv", arxiv_v=2 if lib.pdf_path(f) == path else 1)
    lib._order_copies()
    lib._rename(False)
    assert sorted(f["name"] for f in rec["files"]) == [path.name, path.stem + "_v1.pdf"]
    lib.save()
    os.rename(path, path.with_name("mine.pdf"))
    lib.scan()
    assert sorted(f["name"] for f in paper(lib, "Anyons")["files"]) == [path.stem + "_v1.pdf", "mine.pdf"]


def test_a_project_folder_renamed_outside(two):  # noqa: F811
    a, b = of(two, "Alpha"), of(two, "Beta")
    two.move_to_project(a["id"], a["files"][0]["sha1"], "", "twist")
    for rec in (a, b):
        rec["projects"] = ["twist"]
    two.db["colors"] = {"project:twist": "#112233"}
    two.save()
    os.rename(two.papers / "twist", two.papers / "moire")
    two.scan()
    assert of(two, "Alpha")["projects"] == of(two, "Beta")["projects"] == ["moire"]
    assert two.db["colors"] == {"project:moire": "#112233"}


# --- which paper --------------------------------------------------------------------------------
@pytest.mark.parametrize("page, people, found", [
    ("067201", ["Alpha", "Schollwöck"], True), ("067202", ["Alpha", "Schollwöck"], False), ("067201", ["Alpha", "Gamma"], False)])
def test_a_title_changed_for_the_journal(monkeypatch, page, people, found):
    item = {"DOI": "10.1000/letter", "type": "journal-article", "title": ["Liquid phases on a lattice"], "volume": "109", "page": page,
            "container-title": ["Physical Review Test"], "issued": {"date-parts": [[2012, 8]]}, "author": [{"given": "S.", "family": f} for f in people]}
    monkeypatch.setattr(metadata, "http_get", lambda *a, **k: json.dumps({"message": {"items": [item]}}))
    assert bool(metadata.crossref_search(LETTER, 2011)) is found


def test_a_preprint_whose_journal_was_not_found_is_flagged():
    entry = {**LETTER, "published": False}
    assert disagreements(entry, {}) == ["cited as a preprint (arXiv: Phys. Rev. Test 109, 067201 (2012))"]
    for reference in ("", "to appear in Phys. Rev. Test (2012)", "Proceedings of Lattice 2012"):
        assert disagreements({**entry, "journal_ref": reference}, {}) == []


def test_an_erratum_is_not_compared_with_its_paper():
    entry = {"type": "journal-article", "published": True, "doi": "10.1000/xe", "volume": "652", "pages": "C4", "year": 2021}
    paper = {"prints": [{"journal": "A", "volume": "641", "page": "6", "number": "A6", "year": 2020}], "authors": []}
    assert disagreements(entry, paper) and not disagreements(entry, {**paper, "about": ["10.1000/xe"]})


def test_a_dash_in_a_surname():
    assert _printed_name({"given": "Nima", "family": "Arkani\u2013Hamed"})["family"] == "Arkani-Hamed"


# --- imported entries -----------------------------------------------------------------------------
@pytest.mark.parametrize("title, other", [
    ("Particle Creation by Black Wholes", True), ("Notes on black-hole radiation", True), ("Particle creation by blackholes", False),
    ("Particle Creation by Black Holes: a review", False), ("{Particle} creation by black-holes", False)])
def test_words_of_a_title(title, other):
    here = {**FIRST, "title": "Particle creation by black holes"}
    assert bool(_changed({**here, "title": title}, here)) is other


@pytest.mark.parametrize("old, new, other", [
    ("Busso", "Bousso", True), ("Schollwoeck", "Schollwöck", False), ("Waals", "van der Waals", False), ("Aad", "ATLAS Collaboration", False)])
def test_the_first_author(old, new, other):
    a, b = ({**FIRST, "authors": [{"given": "", "family": f}]} for f in (old, new))
    assert bool(_changed(a, b)) is other


def test_british_spelling_is_no_other_title():
    assert _changed({**FIRST, "title": "Quantization of coloured analogues"}, {**FIRST, "title": "Quantisation of colored analogs"}) == []


def test_the_key_of_another_printing_stays(two, monkeypatch):  # noqa: F811
    here = of(two, "Alpha")
    here.update({k: FIRST[k] for k in ("doi", "title", "volume", "pages", "year", "authors")}, arxiv="9711200")
    text = "@article{Mine, author={Byron, Ada}, title={The limit}, journal={Int. J. Phys.}, volume=38, pages={1113--1133}, year=1999, doi={10.1000/again}}"
    rec, said = import_bib(two, text, monkeypatch, {**FOUND, **AGAIN, "arxiv": "9711200"})
    assert (rec["doi"], rec["arxiv"]) == ("10.1000/again", "") and here in two.records and any("another printing" in s for s in said)
    two.scan()
    assert "Mine" in {r.get("key") for r in two.records}


def test_a_link_that_names_no_paper(library, scan, monkeypatch):
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: None)
    seen = scan().import_preview("https://example.org/literature/451647\n[A talk](https://example.org/talk)")
    assert [i["text"] for i in seen["items"]] == ["A talk"] and seen["unused"][0]["text"].endswith("451647")


def test_bars_in_the_formulas_of_a_table():
    text = "| a | $|x\\rangle$ and $\\|y\\|$ |\n\n$|z|$"
    assert _markdown_note(text, lambda name: None) == "| a | $\\vert x\\rangle$ and $\\Vert y\\Vert $ |\n\n$|z|$"
