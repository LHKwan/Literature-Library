"""Saving annotations, undoing them, and PDFs changed by other programs."""
import hashlib
import shutil
import time

import pytest

import build_library as b
from helpers import blank_pdf

PAPERS = {"10.1/a": ("Smith", 2020, "Quantum dynamics of spin chains"),
          "10.1/z": ("Jones", 2019, "Classical limits")}


def sha(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()


def edited(path, mark):
    """Bytes of ``path`` with an incremental-save-like appendix."""
    return path.read_bytes() + f"\n% edit {mark}\n".encode()


def row(lib, rid):
    return next(r for r in lib.rows()["papers"] if r["id"] == rid)


def file_in(rec, folder):
    return next(f for f in rec["files"] if f["folder"] == folder)


def touch_later(path, data):
    """Write ``data`` with a modification time the stat cache cannot mistake."""
    time.sleep(1.1)
    path.write_bytes(data)


@pytest.fixture
def two_copies(library, fake_meta, scan):
    """One paper with identical PDFs in two folders; returns (lib, id, path A, path B)."""
    fake_meta.papers.update(PAPERS)
    blank_pdf(library / "papers" / "dTWA" / "a.pdf", "10.1/a")
    (library / "papers" / "to-learn").mkdir()
    shutil.copy(library / "papers" / "dTWA" / "a.pdf", library / "papers" / "to-learn" / "a.pdf")
    lib = scan()
    rec = lib.records[0]
    pa = library / "papers" / "dTWA" / file_in(rec, "dTWA")["name"]
    pb = library / "papers" / "to-learn" / file_in(rec, "to-learn")["name"]
    return lib, rec["id"], pa, pb


def test_edit_one_of_two_copies_then_undo(two_copies, scan):
    lib, rid, pa, pb = two_copies
    orig, orig_sha = pa.read_bytes(), sha(pa)
    lib.keep_both(rid)
    lib.update(rid, {"notes": "shared notes"})

    lib.save_pdf(rid, file_in(lib.find(rid), "dTWA")["sha1"], "dTWA", edited(pa, "dTWA"))
    assert b"% edit dTWA" in pa.read_bytes()
    assert pb.read_bytes() == orig, "the other copy is untouched"
    assert not lib.db["trash"], "no trash copy: the original is a prefix of the saved file"
    assert file_in(row(lib, rid), "dTWA")["edited"]
    assert not row(lib, rid)["duplicate"], "Keep both still holds"

    lib.save_pdf(rid, file_in(lib.find(rid), "dTWA")["sha1"], "dTWA", edited(pa, "second"))
    lib = scan()
    rec = lib.find(rid)
    assert len(rec["files"]) == 2 and rec.get("state") == "ok"
    assert pb.read_bytes() == orig and b"% edit second" in pa.read_bytes()
    assert not row(lib, rid)["duplicate"]
    assert lib.read_note(rec)[0] == "shared notes"

    lib.undo_edits(rid, file_in(rec, "dTWA")["sha1"], "dTWA")
    assert pa.read_bytes() == orig, "Remove my annotations restores the exact original"
    assert all(f["sha1"] == orig_sha for f in lib.find(rid)["files"])
    assert not row(lib, rid)["duplicate"]
    lib = scan()
    assert len(lib.records) == 1 and len(lib.find(rid)["files"]) == 2
    with pytest.raises(ValueError):
        lib.undo_edits(rid, orig_sha, "dTWA")


def test_rewriting_save_keeps_previous_version_in_trash(two_copies):
    lib, rid, pa, _ = two_copies
    orig = pa.read_bytes()
    rewritten = (b"%PDF-1.7\n" + orig[9:] + b"\n% rewritten\n").replace(b"/Producer", b"/Producex")
    lib.save_pdf(rid, file_in(lib.find(rid), "dTWA")["sha1"], "dTWA", rewritten)
    assert len(lib.db["trash"]) == 1
    assert (lib.trash_dir / lib.db["trash"][0]["file"]).read_bytes() == orig
    assert not file_in(lib.find(rid), "dTWA").get("original"), "no undo offered"


def test_annotated_then_rewritten_by_another_program(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    blank_pdf(library / "papers" / "C" / "c.pdf", "10.1/z")
    lib = scan()
    rec = lib.records[0]
    path = library / "papers" / "C" / rec["files"][0]["name"]
    lib.save_pdf(rec["id"], rec["files"][0]["sha1"], "C", edited(path, "app"))
    touch_later(path, b"%PDF-1.4\n% totally rewritten by Foxit\n" + path.read_bytes()[40:])
    lib = scan()
    f = lib.find(rec["id"])["files"][0]
    with pytest.raises(ValueError, match="no annotations saved by the app"):
        lib.undo_edits(rec["id"], f["sha1"], "C")
    assert not row(lib, rec["id"])["files"][0]["edited"]


@pytest.mark.parametrize("offline", [True, False])
def test_copy_edited_in_place_keeps_one_entry(two_copies, library, offline):
    lib, rid, pa, pb = two_copies
    data = pb.read_bytes() + b"\n% foxit edit\n"
    touch_later(pb, data)
    b.State.offline = offline
    lib = b.Library(library, library / "library_tools")
    lib.scan()
    assert len(lib.records) == 1
    assert sorted(f["folder"] for f in lib.records[0]["files"]) == ["dTWA", "to-learn"]
    assert pb.read_bytes() == data, "edited file left as it is"


@pytest.mark.parametrize("offline", [True, False])
def test_hand_identified_paper_survives_outside_edit(library, fake_meta, scan, offline):
    fake_meta.papers.update(PAPERS)
    blank_pdf(library / "papers" / "P" / "scan.pdf", "")  # no DOI anywhere
    lib = scan()
    rid = lib.records[0]["id"]
    lib.update(rid, {"doi": "10.1/a"})
    lib = scan()
    lib.update(rid, {"notes": "my notes", "tags": ["dtwa"]})
    path = library / "papers" / "P" / lib.find(rid)["files"][0]["name"]
    touch_later(path, path.read_bytes().replace(b"/Title", b"/Titlx") + b"\n% foxit\n")
    b.State.offline = offline
    lib = b.Library(library, library / "library_tools")
    lib.scan()
    assert len(lib.records) == 1 and lib.records[0]["state"] == "ok"
    assert len(lib.records[0]["files"]) == 1
    assert lib.read_note(lib.records[0])[0] == "my notes"
    assert lib.records[0]["tags"] == ["dtwa"]


@pytest.fixture
def one_paper(library, fake_meta, scan):
    """One identified paper in papers/dTWA; returns (lib, id, path)."""
    fake_meta.papers.update(PAPERS)
    blank_pdf(library / "papers" / "dTWA" / "a.pdf", "10.1/a")
    lib = scan()
    rec = lib.records[0]
    return lib, rec["id"], library / "papers" / "dTWA" / rec["files"][0]["name"]


def test_save_after_the_pdf_was_renamed_outside(one_paper, library):
    """Found by a test user: renaming the open PDF in the file manager, then Ctrl+S, gave a
    raw "[Errno 2]" and the highlights were lost."""
    lib, rid, path = one_paper
    sha1 = lib.find(rid)["files"][0]["sha1"]
    data = edited(path, "after rename")
    moved = library / "papers" / "elsewhere" / "my name.pdf"
    moved.parent.mkdir()
    path.rename(moved)
    lib.save_pdf(rid, sha1, "dTWA", data)
    assert b"% edit after rename" in moved.read_bytes()
    f = lib.find(rid)["files"][0]
    assert (f["folder"], f["name"]) == ("elsewhere", "my name.pdf")


def test_save_after_a_rescan_moved_the_file(one_paper, library, scan):
    lib, rid, path = one_paper
    sha1 = lib.find(rid)["files"][0]["sha1"]
    (library / "papers" / "spin").mkdir()
    shutil.move(path, library / "papers" / "spin" / path.name)
    lib = scan()                       # the page still thinks the file is in dTWA
    new = library / "papers" / "spin" / path.name
    lib.save_pdf(rid, sha1, "dTWA", edited(new, "x"))
    assert b"% edit x" in new.read_bytes()


def test_save_after_the_pdf_was_deleted_says_so(one_paper):
    lib, rid, path = one_paper
    sha1 = lib.find(rid)["files"][0]["sha1"]
    data = edited(path, "gone")
    path.unlink()
    with pytest.raises(ValueError, match="still on the page"):
        lib.save_pdf(rid, sha1, "dTWA", data)
