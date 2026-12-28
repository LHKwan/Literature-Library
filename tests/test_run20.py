"""What round 11 found: names after going back to a backup, letters that a service has lost, papers without a
number, and a paper entered by hand that an import adds again."""
import json

import pytest

from helpers import blank_pdf, text_pdf
from litlib import citations, finding, metadata
from litlib.cleanup import with_lost_letters
from litlib.library import scanning
from litlib.messages import plain_error
from litlib.records import new_record, same_paper
from litlib.settings import NetworkError, ServiceBusyError
from test_finding import web  # noqa: F401 (a fixture)

ADA = {"given": "Ada", "family": "Byron"}


# --- backups ------------------------------------------------------------------------------------------------
def test_swapped_names_after_going_back(library, scan, fake_meta):
    """Outside the app, two PDFs of different folders exchange their names after a return to a backup."""
    fake_meta.papers.update({"10.1000/one": ("Byron", 2020, "Heat flow"), "10.1000/two": ("Curie", 2021, "Spin waves in a magnet")})
    blank_pdf(library / "papers" / "1.pdf", doi="10.1000/one")
    blank_pdf(library / "papers" / "deep" / "2.pdf", doi="10.1000/two")
    lib = scan()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    lib.restore_backup(lib.backups()[0]["name"])
    a, b = (lib.pdf_path(r["files"][0]) for r in lib.records)
    right = {r["files"][0]["sha1"]: r["files"][0]["name"] for r in lib.records}
    a_new, b_new = a.with_name(b.name), b.with_name(a.name)
    a.rename(a_new)
    b.rename(b_new)
    lib.scan()
    assert {r["files"][0]["sha1"]: r["files"][0]["name"] for r in lib.records} == right


def test_the_newest_backup_is_what_you_went_back_to(library, scan):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    lib.update(lib.records[0]["id"], {"tags": ["then"]})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.update(lib.records[0]["id"], {"tags": ["since"]})
    lib.restore_backup(name)
    new = lib.backups()
    assert new[0]["same"] and not new[1]["same"] and new[1]["changed"] == 1
    newest = json.loads((lib.backup_dir / new[0]["name"]).read_text(encoding="utf-8"))
    assert newest["papers"][0]["tags"] == ["then"], "a lost library.json goes on from here"


def test_a_pdf_attached_since_the_backup_leaves_no_second_entry(library, scan):
    for n in "12":
        blank_pdf(library / "papers" / f"{n}.pdf", keywords=n)
    lib = scan()
    paper, lone = (r["id"] for r in lib.records)
    lib.edit_meta(paper, {"title": "Heat flow", "authors": [ADA], "year": 2020})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.find(paper)["files"] += lib.find(lone)["files"]
    lib.db["papers"] = [r for r in lib.records if r["id"] != lone]
    lib.save()
    lib.restore_backup(name)
    lib.scan()
    assert sum(len(r["files"]) for r in lib.records) == 2 and all(r["files"] for r in lib.records)


def test_a_conflict_copy_is_told_on_the_page(library, scan, capsys):
    lib = scan()
    lib.save()
    lib.db_path.with_name("library-LAPTOP.json").write_text("{}", encoding="utf-8")
    capsys.readouterr()
    scan()
    assert "Note: Beside library.json there is also library-LAPTOP.json" in capsys.readouterr().out


# --- letters that a service has lost ------------------------------------------------------------------------
def test_lost_letters():
    assert with_lost_letters("Superconductivity in Ba?La?Cu?O", ["Other", "Superconductivity in Ba-La-Cu-O"]) == "Superconductivity in Ba-La-Cu-O"
    assert with_lost_letters("The Schr\ufffddinger equation", ["The Schrödinger equation"]) == "The Schrödinger equation"
    assert with_lost_letters("The Schr\ufffddinger equation", ["The Dirac equation"]) == "The Schr\ufffddinger equation"
    assert with_lost_letters("Is it gauge invariant?", ["Is it gauge invariant!"]) == "Is it gauge invariant?", "a question"
    assert with_lost_letters("What is it? A review", ["What is it: A review"]) == "What is it? A review"


def test_inspire_fills_in_what_crossref_lost(monkeypatch):
    monkeypatch.setattr(citations, "inspire_titles", lambda paper: (["Waves in Ba-La-Cu-O"], ["Müller, Karl A."]))
    meta = metadata._with_lost_letters({"doi": "10.1/a", "title": "Waves in Ba?La?Cu?O", "authors": [{"given": "Karl A.", "family": "M\ufffdller"}, ADA]})
    assert meta["title"] == "Waves in Ba-La-Cu-O" and meta["authors"] == [{"given": "Karl A.", "family": "Müller"}, ADA]

    def fail(paper):
        raise NetworkError("inspirehep.net: timed out")
    monkeypatch.setattr(citations, "inspire_titles", fail)
    assert metadata._with_lost_letters({"doi": "10.1/a", "title": "In Ba?La", "authors": []})["title"] == "In Ba?La"
    assert metadata._with_lost_letters({"doi": "10.1/a", "title": "Why? A review", "authors": []})["title"] == "Why? A review", "nobody is asked"


# --- a paper entered by hand --------------------------------------------------------------------------------
@pytest.mark.parametrize("change, same", [({}, True), ({"pages": "101"}, True), ({"pages": "102"}, False), ({"year": 1999}, False),
                                          ({"volume": ""}, False), ({"title": "Erratum"}, False), ({"doi": "10.1/other"}, False)])
def test_same_paper_without_a_number(change, same):
    """By title, year, volume and first page; two DOIs are two papers."""
    here = new_record(title="Heat flow in solids", authors=[ADA], year=2000, volume="12", pages="101-110", **({"doi": "10.1/this"} if "doi" in change else {}))
    assert same_paper(here, {"doi": "10.1/a", "title": "Heat Flow in Solids", "year": 2000, "volume": "12", "pages": "101\u2013110", **change}) is same


# --- PDFs without a number ----------------------------------------------------------------------------------
PAGE = ["Heat flow in very cold solids", "and its limits", "Ada Byron and Charles Babbage", "Analytical Society, London",
        "We study how heat flows when it is very cold, and find that it is slow."]


def answer(*titles, family="Byron"):
    return {"message": {"items": [{"DOI": f"10.1/{n}", "title": [t], "author": [{"given": "Ada", "family": family}], "type": "journal-article",
                                   "issued": {"date-parts": [[1990 + 9 * n]]}} for n, t in enumerate(titles)]}}


@pytest.mark.parametrize("titles, family, found", [
    (["Heat flow in very cold solids and its limits"], "Byron", True),
    (["Heat flow in very cold solids and its limits"], "Newton", False),   # another one's
    (["Comment on Heat flow in very cold solids and its limits"], "Byron", False),
    (["Heat flow in very cold solids and its limits: a sequel"], "Byron", False),
    (["Heat flow in very cold solids and its limits", "Heat flow in very cold solids and its limits"], "Byron", False),   # which one?
])
def test_a_paper_by_its_first_lines(web, titles, family, found):  # noqa: F811
    web["api.crossref.org"] = answer(*titles, family=family)
    hit = finding._by_opening("\n".join(PAGE))
    assert bool(hit) is found


def test_first_lines_while_crossref_is_busy(web):  # noqa: F811
    web["api.crossref.org"] = ServiceBusyError("api.crossref.org: HTTP 429")
    with pytest.raises(NetworkError):
        finding._by_opening("\n".join(PAGE))
    web["api.crossref.org"] = {"message": {"items": []}}
    assert finding._by_opening("\n".join(PAGE)) is None


def test_a_pdf_without_a_number_is_looked_for_again(library, scan, monkeypatch):
    text_pdf(library / "papers" / "scan12.pdf", [PAGE])
    state = {"busy": True}

    def more(path, info, ids):
        if state["busy"]:
            raise ServiceBusyError("api.crossref.org: HTTP 429")
        return {**new_record(), "title": "Heat flow in very cold solids and its limits", "authors": [ADA], "year": 1990, "published": True}
    monkeypatch.setattr(scanning, "identify_more", more)
    lib = scan()
    assert lib.records[0]["state"] == "unidentified" and lib.unfinished() == 1
    assert lib.catch_up()["unfinished"] == 1
    state["busy"] = False
    lib.catch_up()
    assert lib.records[0]["state"] == "ok" and lib.records[0]["title"].startswith("Heat flow") and "again" not in lib.records[0]


# --- small ones ---------------------------------------------------------------------------------------------
def test_a_busy_service_is_not_the_connection():
    err = ServiceBusyError("api.crossref.org: HTTP 429")
    err.host = "api.crossref.org"
    assert "in a minute" in plain_error(err) and "connection" not in plain_error(err)


def test_the_doi_of_a_reference_ends_before_the_full_stop():
    assert citations._reference(doi="10.1103/PhysRevB.1.1.")["doi"] == "10.1103/physrevb.1.1"
