"""Messages and small points: what the test users of 25 December found."""
import os
import shutil
import subprocess

import pytest

from litlib import tex
from litlib.annotated import annotated
from litlib.cleanup import abbreviate
from litlib.library import database
from litlib.library.citing import _JOURNAL_DOI
from litlib.reading_lists import A_BOOK, parse_reading_list
from litlib.settings import ServiceBusyError
from litlib.text import auto_summary


# --- saving -----------------------------------------------------------------------------------
@pytest.mark.parametrize("name, other", [("library.html", "library.bib"), ("library.bib", "library.html")])
def test_a_locked_copy_does_not_stop_the_change(library, fake_meta, scan, monkeypatch, name, other):
    fake_meta.papers["10.1000/a"] = ("Smith", 2020, "Quantum dynamics of spin chains")
    lib = scan()
    lib.add("10.1000/a")
    real, tries = database.save_text, []

    def held(path, text, **more):
        if path.name == name:
            tries.append(more["tries"])
            raise PermissionError(13, "in use")
        return real(path, text, **more)
    monkeypatch.setattr(database, "save_text", held)
    before = (lib.root / other).read_text(encoding="utf-8")
    lib.new_entry({"title": "Something else", "authors": "Moore, C", "year": 2011})
    assert lib.unwritten == [name] and lib.rows()["unwritten"] == [name] and "Something else" in lib.db_path.read_text(encoding="utf-8")
    assert (lib.root / other).read_text(encoding="utf-8") != before, "the other one is written"
    lib.save()
    assert tries[0] == 6 and set(tries[1:]) == {1}, "no long wait again"
    monkeypatch.setattr(database, "save_text", real)
    lib.save()
    assert lib.unwritten == [] and "Something else" in (lib.root / name).read_text(encoding="utf-8")


def test_nothing_half_written_stays(tmp_path, monkeypatch):
    from litlib import files

    def refuse(*args):
        raise PermissionError(13, "in use")
    monkeypatch.setattr(files.os, "replace", refuse)
    with pytest.raises(PermissionError):
        files.save_text(tmp_path / "library.html", "x", tries=1)
    assert list(tmp_path.iterdir()) == []


# --- annotated bibliography -------------------------------------------------------------------
def test_automatic_summaries_are_marked(library, fake_meta, scan):
    fake_meta.papers["10.1000/a"] = ("Smith", 2020, "Quantum dynamics of spin chains")
    lib = scan()
    lib.add("10.1000/a")
    rec = lib.records[0]
    rec.update(summary="We show it.", summary_source="auto")
    for form, mark in (("markdown", "**Summary (from the abstract).** We"), ("latex", r"\textbf{Summary (from the abstract).} We")):
        assert mark in lib.annotated([rec["id"]], form, ["summary"])["text"]
    rec["summary_source"] = "you"
    assert "**Summary.** We" in lib.annotated([rec["id"]], "markdown", ["summary"])["text"]


def test_a_books_publisher_alone():
    rec = {"id": "1", "title": "T", "authors": [], "year": 2010, "published": True, "type": "book", "publisher": "Springer"}
    text = annotated("markdown", "L", "today", [{"record": rec, "notices": [], "texts": [], "note": ""}], lambda n: None, lambda p: None)
    assert "*Springer* (2010)" in text


def test_a_labelled_formula_has_a_number():
    note = tex.NoteTex("K")("$$a = b \\label{dft}$$\n\nSee \\eqref{dft}. $$c$$")
    assert "\\begin{equation}\na = b \\label{K:dft}\n\\end{equation}" in note and r"\eqref{K:dft}" in note and "\\[\nc\n\\]" in note
    assert "equation" not in tex.NoteTex("K")(r"$$a \tag{1} \label{x}$$")


# --- text -------------------------------------------------------------------------------------
@pytest.mark.parametrize("abstract, summary", [
    ("We test a mechanism proposed by G. Jackeli and G. Khaliullin. It works. Third.", "We test a mechanism proposed by G. Jackeli and G. Khaliullin. It works."),
    ("We follow Smith et al. Phys. It works. Third.", "We follow Smith et al. Phys. It works."),
    ("There is a phase B. We find it. Third.", "There is a phase B. We find it.")])
def test_sentences_with_initials(abstract, summary):
    assert auto_summary(abstract) == summary


def test_mnras():
    assert abbreviate("Monthly Notices of the Royal Astronomical Society", "Monthly Notices of the Royal Astronomical Society") == "Mon. Not. R. Astron. Soc."


# --- reading lists ----------------------------------------------------------------------------
@pytest.mark.parametrize("line", ["ISBN 9783642105883", "- ISBN-13: 978-3-642-10588-3", "Sekimoto, Stochastic Energetics, ISBN 3642105882", "978-3-642-10588-3"])
def test_a_book_is_no_heading(line):
    items, unused = parse_reading_list(f"# Heat\n{line}\n- 10.1000/a")
    assert [it["headings"] for it in items] == [["Heat"]] and [u["reason"] for u in unused] == [A_BOOK]


def test_a_number_nobody_has_stays_so(library, fake_meta, scan, monkeypatch):
    lib = scan()
    first = lib.import_preview("10.1000/none")["items"][0]
    assert first["unknown"] and not first["failed"]
    from litlib.library import adding

    def busy(ids, info):
        raise ServiceBusyError("api.crossref.org: busy")
    monkeypatch.setattr(adding, "fetch_metadata", busy)
    again = lib.import_preview("10.1000/none\n10.1000/other", {first["url"]: None})["items"]
    assert [(it["unknown"], bool(it["failed"])) for it in again] == [(True, False), (False, True)]


# --- citations --------------------------------------------------------------------------------
def test_a_journals_own_number():
    assert _JOURNAL_DOI.fullmatch("10.1146/conmatphys")
    assert not any(map(_JOURNAL_DOI.fullmatch, ("10.1103/physrevb.91.1", "10.5555/x1", "10.1038/nature12345")))


def test_what_is_known_of_the_reference_lists(library, fake_meta, scan):
    fake_meta.papers.update({f"10.1000/{x}": ("Smith", 2000 + n, f"Paper number {x} on chains") for n, x in enumerate("abcd")})
    lib = scan()
    for x in "abcd":
        lib.add(f"10.1000/{x}")
    ids = {r["doi"][-1]: r["id"] for r in lib.records}
    for x, refs, sure in (("a", [{"doi": "10.1000/b"}], True), ("b", [{"doi": "10.1000/a"}], False), ("c", [], True)):
        lib._keep_references(ids[x], {"doi": f"10.1000/{x}", "arxiv": "", "asked": "2026-12-25", "sure": sure, "refs": refs})
    assert lib.reference_state() == {ids["b"]: "partial", ids["c"]: "none", ids["d"]: "unasked"}
    out = lib.map()
    assert (out["partial"], out["unlisted"], out["unasked"]) == ([ids["b"]], [ids["c"]], [ids["d"]])
    assert {r["id"]: r["refs"] for r in lib.rows()["papers"]}[ids["a"]] == ""


# --- start ------------------------------------------------------------------------------------
@pytest.mark.skipif(os.name == "nt" or not shutil.which("sh"), reason="for macOS and Linux")
def test_the_folder_is_meant_from_where_you_are(tmp_path):
    from pathlib import Path
    program = tmp_path / "program"
    program.mkdir()
    shutil.copy(Path(__file__).parents[1] / "open-library.sh", program)
    bin_ = tmp_path / "home" / "miniconda3" / "envs" / "literature" / "bin"
    bin_.mkdir(parents=True)
    (bin_ / "python").write_text('#!/bin/sh\nfor a in "$@"; do echo "$a"; done\n')
    (bin_ / "python").chmod(0o755)
    (tmp_path / "my papers").mkdir()

    def said(*args):
        run = subprocess.run(["sh", str(program / "open-library.sh"), *args], cwd=tmp_path, capture_output=True, text=True,
                             env={**os.environ, "HOME": str(tmp_path / "home")})
        return run.stdout.splitlines()[1:]
    assert [os.path.realpath(said("my papers", "--remember")[0]), *said("my papers", "--remember")[1:]] == [
        os.path.realpath(tmp_path / "my papers"), "--remember", "--serve"]
    assert said() == ["--serve"] and said("/nowhere") == ["/nowhere", "--serve"]
