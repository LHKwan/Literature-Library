"""Importing and keys: what the test users of 25 December found."""
import json

import pytest

from helpers import text_pdf
from litlib import bibfile
from test_bibimport import CHAINS, ZOTERO, by_key, lib, one  # noqa: F401


def described(text):
    """The entries of a file by their key, with what they inherit."""
    entries, _ = bibfile.read_bib(text)
    bibfile.inherit(entries)
    return {d["key"]: d["meta"] for d in map(bibfile.describe, entries)}


# --- keys -------------------------------------------------------------------------------------
def test_another_key_of_a_known_paper_is_told(lib):  # noqa: F811
    lib.add("10.1103/PhysRevB.91.1")
    out = lib.bib_import(ZOTERO, {"own_keys": True})
    assert out["rekeyed"] == [["smith_quantum_2020", "Smith2020"]] and by_key(lib, "Smith2020")
    assert lib.bib_import(ZOTERO, {})["rekeyed"] == [], "the file's keys were not wanted"


def test_known_papers_get_the_keys_of_the_file_if_wanted(lib):  # noqa: F811
    lib.add("10.1103/PhysRevB.91.1")
    rec = by_key(lib, "Smith2020")
    lib.write_note(rec, "Mine")
    out = lib.bib_import(ZOTERO, {"own_keys": True, "known_keys": True})
    assert out["rekeyed"] == [] and rec["key"] == "smith_quantum_2020"
    assert "Mine" in lib.read_note(rec)[0] and not (lib.root / "notes" / "Smith2020.md").exists()
    assert "smith_quantum_2020" in (lib.root / "library.bib").read_text(encoding="utf-8")
    assert lib.db["retired_keys"]["Smith2020"]["id"] == rec["id"], "never given to another paper"
    lib.scan()
    assert rec["key"] == "smith_quantum_2020"


def test_the_second_key_of_a_paper_listed_twice(lib):  # noqa: F811
    text = "@article{a, title={On the flow of gases}, author={X, A}, year=2001}\n@article{b, title={On the flow of gases}, author={X, A}, year=2001}"
    assert lib.bib_import(text, {"own_keys": True})["rekeyed"] == [["b", "a"]]


def test_two_entries_joined_after_the_look_up(lib, fake_meta, monkeypatch):  # noqa: F811
    from litlib.library import bibimport
    told = []
    monkeypatch.setattr(bibimport, "notice", told.append)
    full = {**fake_meta.fetch({"doi": "10.1103/physrevb.91.1"}, {}), "arxiv": "1407.1832"}
    monkeypatch.setattr(bibimport, "fetch_metadata", lambda ids, info: dict(full))
    lib.bib_import("@misc{p, title={Quantum dynamics of long spin chains}, author={Smith, A}, year=2014, eprint={1407.1832}, archiveprefix={arXiv}}\n"
                   "@article{q, title={%s}, author={Smith, A}, year=2020, doi={10.1103/PhysRevB.91.1}}" % CHAINS, {"own_keys": True})
    lib.complete_import()
    here = lib.records[0]["key"]
    gone = ({"p", "q"} - {here}).pop()
    assert len(told) == 1 and f"{gone} is now {here}" in told[0]


# --- what an entry says -----------------------------------------------------------------------
def test_crossref_as_bibtex_and_biber_do():
    got = described("""@inproceedings{talk, author={A, B}, title={A talk}, crossref={Proc}, pages={1--5}}
@inproceedings{own, author={A, B}, title={Another}, crossref={proc}, booktitle={Mine}, year=1999}
@inproceedings{lost, author={A, B}, title={A third}, crossref={nowhere}}
@article{loop, author={A, B}, title={A fourth}, crossref={loop}}
@proceedings{proc, title={Proceedings of the Workshop}, editor={E, F}, publisher={Springer}, year=2003, doi={10.1000/proc}}""")
    talk, own = got["talk"], got["own"]
    assert (talk["title"], talk["journal"], talk["year"], talk["publisher"]) == ("A talk", "Proceedings of the Workshop", 2003, "Springer")
    assert talk["editors"][0]["family"] == "E" and talk["doi"] == "", "the volume's own number is not the talk's"
    assert (own["journal"], own["year"]) == ("Mine", 1999) and got["lost"]["year"] == 0 and got["loop"]["title"] == "A fourth"


@pytest.mark.parametrize("title, subtitle, whole", [
    ("Heat", "A long account", "Heat: A long account"), ("Why heat?", "An account", "Why heat? An account"),
    ("Heat: a long account", "A long account", "Heat: a long account")])
def test_subtitle(title, subtitle, whole):
    assert one("@book{x, title={%s}, subtitle={%s}}" % (title, subtitle))["meta"]["title"] == whole


@pytest.mark.parametrize("field, path", [
    (r":C$\backslash$:/Users/Me/{\AA}str{\"{o}}m, S{\o}rensen.pdf:pdf", "C:/Users/Me/Åström, Sørensen.pdf"),
    (r":home/me/{\L}ukasz {\ss} {\v{S}}imon {\l}.pdf:pdf", "/home/me/Łukasz ß Šimon ł.pdf"),
    (r"PDF:E:\some\{folder}\aa.pdf:application/pdf", r"E:\some\{folder}\aa.pdf"),
    (":data/papers/a.pdf:pdf", "/data/papers/a.pdf")])
def test_letters_in_paths(field, path):
    assert path in one("@misc{x, title={T}, file = {" + field + "}}")["files"][0]["paths"]


# --- saving -----------------------------------------------------------------------------------
def test_a_backup_before_each_import(lib):  # noqa: F811
    lib.add("10.1103/PhysRevB.91.1")
    before = len(list(lib.backup_dir.glob("*.json")))
    lib.bib_import(ZOTERO, {"skip": [0, 1]})
    assert len(list(lib.backup_dir.glob("*.json"))) == before, "nothing is imported"
    lib.bib_import(ZOTERO, {})
    after = sorted(lib.backup_dir.glob("*.json"))
    assert len(after) == before + 1 and len(json.loads(after[-1].read_text(encoding="utf-8"))["papers"]) == 1


def test_a_removed_paper_is_back_with_its_pdf(lib, fake_meta, tmp_path, scan):  # noqa: F811
    data = text_pdf(tmp_path / "x.pdf", [[CHAINS, "doi:10.1103/PhysRevB.91.1"]]).read_bytes()
    lib.add("10.1103/PhysRevB.91.1")
    rec = by_key(lib, "Smith2020")
    lib.attach_pdf(rec["id"], "main", "a.pdf", data)
    bib = lib.root / "library.bib"
    lib.pdf_path(rec["files"][0]).unlink()
    lib.scan()
    assert rec["state"] == "missing" and "Smith2020" not in bib.read_text(encoding="utf-8")
    lib.attach_pdf(rec["id"], "main", "a.pdf", data)
    assert rec["state"] == "ok" and "removed_on" not in rec and "Smith2020" in bib.read_text(encoding="utf-8")
    lib.pdf_path(rec["files"][0]).unlink()
    lib.scan()
    lib.bib_import(ZOTERO, {})
    assert rec["state"] == "ok" and "Smith2020" in bib.read_text(encoding="utf-8"), "wanted again"
