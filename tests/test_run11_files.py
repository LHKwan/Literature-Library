"""Files, notes and export: what the third round of test users and the review after it found."""
import json
import os
import shutil
from pathlib import Path

import pytest

import build_library as b
from helpers import text_pdf
from litlib import cli
from litlib.annotated import annotated
from litlib.library import adding, scanning
from litlib.library.notes import header_lines, note_body

PAPERS = {"10.1000/a": ("Kitaev", 2003, "Fault-tolerant quantum computation by anyons"),
          "10.1000/b": ("Haldane", 1988, "Model for a quantum Hall effect without Landau levels"),
          "10.1000/c": ("Berry", 1984, "Quantal phase factors")}


@pytest.fixture
def lib(library, fake_meta, scan):
    """A library with two papers, Kitaev2003 and Haldane1988."""
    fake_meta.papers.update(PAPERS)
    for doi in ("10.1000/a", "10.1000/b"):
        title = PAPERS[doi][2]
        text_pdf(library / "papers" / f"{doi[-1]}.pdf", [[title, *[title] * 12]], subject=doi)
    return scan()


def paper(lib, key):
    return next(r for r in lib.records if r.get("key") == key)


def told(monkeypatch, module=adding):
    said = []
    monkeypatch.setattr(module, "notice", said.append)
    return said


# --- PDFs in the folder ---------------------------------------------------------------------
def test_a_pdf_saved_over_another_paper(lib, scan):
    one, two = (lib.pdf_path(paper(lib, k)["files"][0]) for k in ("Kitaev2003", "Haldane1988"))
    shutil.copy2(one, two)
    lib = scan()
    f = paper(lib, "Haldane1988")["files"][0]
    assert f["doubt"]["why"] == "other" and f["doubt"]["like"] == paper(lib, "Kitaev2003")["id"]
    assert len(paper(lib, "Kitaev2003")["files"]) == 1 and len(lib.records) == 2


def test_two_papers_keep_the_same_pdf(lib, scan):
    one, two = (lib.pdf_path(paper(lib, k)["files"][0]) for k in ("Kitaev2003", "Haldane1988"))
    shutil.copy2(one, two)
    lib = scan()
    rec = paper(lib, "Haldane1988")
    lib.answer_pdf(rec["id"], "", rec["files"][0]["name"], "keep")
    for _ in range(2):
        lib = scan()
        assert [len(r["files"]) for r in lib.records] == [1, 1] and not lib.questions()
    lib.pdf_path(paper(lib, "Haldane1988")["files"][0]).unlink()
    lib = scan()
    assert paper(lib, "Haldane1988")["state"] == "missing" and len(paper(lib, "Kitaev2003")["files"]) == 1


def test_a_pdf_that_was_still_being_copied(lib, library, scan):
    whole = lib.pdf_path(paper(lib, "Kitaev2003")["files"][0]).read_bytes()
    copy = library / "papers" / "new.pdf"
    copy.write_bytes(whole[:len(whole) // 2])
    assert len(scan().records) == 3
    copy.write_bytes(whole)
    lib = scan()
    assert len(lib.records) == 2 and len(paper(lib, "Kitaev2003")["files"]) == 2


def test_a_pdf_that_cannot_be_read_now_is_not_gone(lib, monkeypatch, scan):
    path = lib.pdf_path(paper(lib, "Kitaev2003")["files"][0])
    os.utime(path, (1, 1))   # so that it is read again
    read = scanning.file_sha1

    def locked(p):
        if Path(p) == path:
            raise PermissionError(13, "used by another program", str(p))
        return read(p)
    monkeypatch.setattr("litlib.library.scanning.file_sha1", locked)
    lib = scan()
    assert paper(lib, "Kitaev2003")["state"] == "ok" and lib.changes == {}


def test_a_folder_that_cannot_be_read_now_is_not_gone(lib, library, monkeypatch, scan):
    rec = paper(lib, "Kitaev2003")
    (library / "papers" / "anyons").mkdir()
    lib.pdf_path(rec["files"][0]).rename(library / "papers" / "anyons" / rec["files"][0]["name"])
    lib = scan()
    assert paper(lib, "Kitaev2003")["files"][0]["folder"] == "anyons"
    walk = os.walk

    def closed(top, onerror=None, **more):
        for place, folders, files in walk(top, onerror=onerror, **more):
            if Path(place).name == "anyons" and onerror:
                onerror(PermissionError(13, "Access is denied", place))
            else:
                yield place, folders, files
    monkeypatch.setattr("litlib.library.scanning.os.walk", closed)
    assert paper(scan(), "Kitaev2003")["state"] == "ok"
    monkeypatch.undo()


def test_files_that_macos_leaves_on_other_disks(lib, library, scan):
    (library / "papers" / "._a.pdf").write_bytes(b"\0\5\x16\7")
    assert len(scan().records) == 2


def test_a_dry_run_writes_nothing(library, fake_meta):
    fake_meta.papers.update(PAPERS)
    text_pdf(library / "papers" / "a.pdf", [["Anyons"]], subject="10.1000/a")
    before = {p for p in library.rglob("*")}
    b.Library(library, library / "library_tools").scan(dry_run=True)
    assert {p for p in library.rglob("*")} == before


def test_the_trash_keeps_a_pdf_of_another_paper(lib, library, scan):
    """Two papers had the same PDF; one of them is deleted for good."""
    kitaev, haldane = paper(lib, "Kitaev2003"), paper(lib, "Haldane1988")
    shutil.copy2(lib.pdf_path(kitaev["files"][0]), lib.pdf_path(haldane["files"][0]))
    lib = scan()
    haldane = paper(lib, "Haldane1988")
    lib.answer_pdf(haldane["id"], "", haldane["files"][0]["name"], "keep")
    for key in ("Kitaev2003", "Haldane1988"):
        rec = paper(lib, key)
        lib.trash_file(rec["id"], rec["files"][0]["sha1"], "")
    lib.forget(haldane["id"])
    left = [t for t in lib.db["trash"] if t["record"] == kitaev["id"]]
    assert left and all((lib.trash_dir / t["file"]).exists() for t in left)


# --- adding -----------------------------------------------------------------------------------
def test_the_project_stays_without_a_pdf(lib):
    lib.add("10.1000/c", folder="berry", pdf=True)
    assert paper(lib, "Berry1984")["projects"] == ["berry"]


def test_an_older_arxiv_version_was_given(lib, monkeypatch):
    said = told(monkeypatch)
    meta = {"title": "Spin chains", "authors": [{"given": "A.", "family": "Doe"}], "year": 2020, "arxiv": "2001.00001", "arxiv_latest": 3,
            "type": "preprint", "published": False}
    monkeypatch.setattr(adding, "fetch_metadata", lambda ids, info: dict(meta))
    monkeypatch.setattr(lib, "get_pdf", lambda rid, folder: None)
    lib.add("https://arxiv.org/abs/2001.00001v1", pdf=True)
    assert any("version 1" in s and "newest one, version 3" in s for s in said)


def test_what_is_missing_is_said_once(lib, monkeypatch):
    from litlib.library import repairs
    said = told(monkeypatch, repairs)
    paper(lib, "Kitaev2003")["year"] = 0
    lib._say_faults()
    lib._say_faults()
    assert len(said) == 1 and "Kitaev2003 (no year)" in said[0]
    paper(lib, "Haldane1988")["title"] = "The -adic -functions of a curve"
    lib._say_faults()
    assert len(said) == 2 and "Haldane1988 (a formula of its title is missing)" in said[1] and "Kitaev" not in said[1]


def test_to_without_add(library, capsys):
    with pytest.raises(SystemExit):
        cli.main([str(library), "--to", "x"])
    assert "--add" in capsys.readouterr().err


# --- notes ------------------------------------------------------------------------------------
def test_lines_added_to_the_header_of_a_note_stay(lib):
    rec = paper(lib, "Kitaev2003")
    lib.write_note(rec, "Read section 3.")
    path = lib.note_path(rec)
    path.write_text(path.read_text(encoding="utf-8").replace("\nyear: 2003\n", "\nyear: 2003\ntags:\n  - anyons\naliases: [toric]\n"), encoding="utf-8")
    body, version = lib.read_note(rec)
    assert body == "Read section 3."
    lib.write_note(rec, "Read section 4.", version)
    assert "year: 2003\ntags:\n  - anyons\naliases: [toric]\n---\n\nRead section 4.\n" in path.read_text(encoding="utf-8")
    lib.edit_meta(rec["id"], {"key": "Kit"})
    assert lib.note_path(rec).name == "Kit.md" and "aliases: [toric]" in lib.note_path(rec).read_text(encoding="utf-8")
    lib.write_note(rec, "")
    assert "aliases: [toric]" in lib.note_path(rec).read_text(encoding="utf-8") and lib.read_note(rec)[0] == ""


@pytest.mark.parametrize("text, body, lines", [
    ("---\npaper: K\ntitle: \"x\"\nyear: \n---\n\nmine\n", "mine", []),
    ("---\ntags: [a]\n---\nmine", "mine", ["tags: [a]"]),
    ("---\nA line of text between two rules.\n---\nmine", "---\nA line of text between two rules.\n---\nmine", []),
    ("---\n\nmine\n", "---\n\nmine", []), ("mine", "mine", [])])
def test_header_of_a_note(text, body, lines):
    assert note_body(text) == body and header_lines(text) == lines


def test_a_note_that_cannot_be_read_is_never_deleted(lib, monkeypatch):
    """Two entries join, or a key changes, while OneDrive has not downloaded the notes."""
    keep, other = paper(lib, "Kitaev2003"), paper(lib, "Haldane1988")
    lib.write_note(other, "precious")
    path = lib.note_path(other)
    lib._note_cache.clear()
    read = Path.read_bytes

    def away(self):
        if self.name.startswith("Haldane1988"):
            raise OSError("not downloaded")
        return read(self)
    monkeypatch.setattr(Path, "read_bytes", away)
    lib._merge_notes(keep, other)
    lib.edit_meta(other["id"], {"key": "Hal"})
    monkeypatch.undo()
    assert "precious" in path.read_text(encoding="utf-8")
    assert any(q["kind"] == "note" and q["found"] == path.name for q in lib.questions())


# --- export -----------------------------------------------------------------------------------
def tex(note, **rec):
    record = {"id": "a", "key": "K", "title": "T", "authors": [], **rec}
    return annotated("latex", "T", "today", [{"record": record, "notices": [], "texts": [], "note": note}], lambda name: None, lambda path: None)


@pytest.mark.parametrize("note, shown", [
    ("$$\\begin{CD}A @>>> B\\end{CD}$$", "\\begin{CD}A @>>> B\\end{CD}"),
    ("$$\\begin{tikzcd}A \\arrow[r] & B\\end{tikzcd}$$", "\\textbackslash{}begin\\{tikzcd\\}"),
    ("$x^$", "\\texttt{\\$x\\textasciicircum{}\\$}"), ("$a__b$", "\\texttt{\\$a\\_\\_b\\$}"), ("$x\\tag{1}$", "$x$"), ("$x_{i}^2$", "$x_{i}^2$")])
def test_maths_that_latex_does_not_know(note, shown):
    assert shown in tex(note)


def test_a_paper_without_a_journal_in_the_bibliography():
    text = annotated("markdown", "T", "today", [{"record": {"id": "a", "key": "S", "title": "T", "year": 1996, "authors": [{"given": "P.", "family": "Shor"}]},
                                                 "notices": [], "texts": [], "note": ""}], lambda name: None, lambda path: None)
    assert "P. Shor (1996)" in text
