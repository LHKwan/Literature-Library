"""Another program saves a file at the very moment at which the app writes it."""
import os

import pytest

from helpers import blank_pdf
from litlib import files
from litlib.settings import ConflictError


@pytest.fixture
def meanwhile(monkeypatch):
    """The next replacement of ``path`` is refused, as on Windows while another program holds
    the file; before the app tries again, that program has saved ``content``."""
    real = os.replace

    def arrange(path, content):
        def replace(tmp, target):
            if target == path:
                monkeypatch.setattr(files.os, "replace", real)
                path.write_bytes(content)
                raise PermissionError("in use")
            real(tmp, target)
        monkeypatch.setattr(files.os, "replace", replace)
        monkeypatch.setattr(files.time, "sleep", lambda seconds: None)
    return arrange


@pytest.fixture
def paper(library, scan, fake_meta):
    fake_meta.papers["10.1000/a"] = ("Alpha", 2001, "A paper")
    blank_pdf(library / "papers" / "a.pdf", doi="10.1000/a")
    lib = scan()
    return lib, lib.records[0]


def test_a_note_saved_in_an_editor_is_not_written_over(paper, meanwhile):
    lib, rec = paper
    base = lib.write_note(rec, "first")
    path = lib.note_path(rec)
    meanwhile(path, b"first, longer, from the editor")
    with pytest.raises(ConflictError):   # the page then joins both texts
        lib.write_note(rec, "first and mine", base)
    assert lib.read_note(rec)[0] == "first, longer, from the editor"
    assert not list(path.parent.glob("*.tmp"))
    lib.write_note(rec, "both", lib.read_note(rec)[1])
    assert lib.read_note(rec)[0] == "both"


def test_both_versions_of_a_pdf_stay(paper, meanwhile):
    lib, rec = paper
    (f,) = rec["files"]
    path = lib.pdf_path(f)
    old = path.read_bytes()
    end = old[old.rindex(b"startxref"):]
    mine, theirs = old + b"\n% mine\n" + end, old + b"\n% from the other program\n" + end
    meanwhile(path, theirs)
    lib.save_pdf(rec["id"], f["sha1"], f["folder"], mine)
    assert path.read_bytes() == theirs
    (beside,) = [p for p in path.parent.glob("*.pdf") if p != path]
    assert "your highlights" in beside.name and beside.read_bytes() == mine


def test_a_file_only_held_for_a_moment_is_written(paper, monkeypatch):
    lib, rec = paper
    base = lib.write_note(rec, "first")
    path, tries = lib.note_path(rec), []

    def replace(tmp, target, real=os.replace):
        tries.append(target)
        if len(tries) == 1:
            raise PermissionError("in use")
        real(tmp, target)
    monkeypatch.setattr(files.os, "replace", replace)
    monkeypatch.setattr(files.time, "sleep", lambda seconds: None)
    lib.write_note(rec, "second", base)
    assert tries == [path, path] and lib.read_note(rec)[0] == "second"
