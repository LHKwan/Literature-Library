"""PDFs changed by another program (or OneDrive) while the app knows them: never written over."""
import io

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Text
from pypdf.generic import NullObject

import build_library as b


def noted(data, text):
    """The PDF with one more comment, added at the end of the file as PDF programs do."""
    writer = PdfWriter(io.BytesIO(data), incremental=True)
    writer._add_object(NullObject())   # pypdf gives the first new object the number of the last xref
    writer.add_annotation(0, Text(text=text, rect=(50, 50, 70, 70)))
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def comments(path):
    """The comments in a PDF file."""
    page = PdfReader(path).pages[0]
    return [str(a.get_object().get("/Contents")) for a in page.get("/Annots") or []
            if a.get_object()["/Subtype"] == "/Text"]


@pytest.fixture
def paper(demo_library):
    """The library, a record, its first file entry and that file's path."""
    lib = b.Library(demo_library, demo_library / "library_tools")
    lib.scan()
    rec = next(r for r in lib.records if r["files"])
    f = rec["files"][0]
    return lib, rec, f, lib.papers / f["folder"] / f["name"]


@pytest.mark.parametrize("seen_by_rescan", [False, True])
def test_both_versions_are_kept_every_time(paper, seen_by_rescan):
    lib, rec, f, path = paper
    mine, sha, folder, name = path.read_bytes(), f["sha1"], f["folder"], f["name"]
    outside, outsiders = mine, []
    for n in (1, 2, 3):
        outside = noted(outside, f"laptop {n}")
        target = lib.papers / folder / name      # the file open in the reader now
        target.write_bytes(outside)
        outsiders.append(target)
        if seen_by_rescan:
            lib.scan()
        mine = noted(mine, f"reader {n}")
        sha = lib.save_pdf(rec["id"], sha, folder, mine, name)
        name = next(g["name"] for g in rec["files"] if g["sha1"] == sha)
        assert target.read_bytes() == outside, "the other program's version stays as it is"
        assert (lib.papers / folder / name).read_bytes() == mine
    assert len(rec["files"]) == 4 and not lib.db["trash"]
    assert name == path.stem + " (your highlights 3).pdf"
    lib.scan(rename=True)
    assert (lib.papers / folder / name).exists(), "a rescan keeps the name"


def test_the_usual_save_goes_on_in_the_same_file(paper):
    lib, rec, f, path = paper
    first = path.read_bytes()
    sha = lib.save_pdf(rec["id"], f["sha1"], f["folder"], noted(first, "one"), f["name"])
    sha = lib.save_pdf(rec["id"], sha, f["folder"], noted(path.read_bytes(), "two"), f["name"])
    assert len(rec["files"]) == 1 and comments(path) == ["one", "two"]
    lib.undo_edits(rec["id"], sha, f["folder"])
    assert path.read_bytes() == first


def test_state_tells_the_new_version(paper):
    lib, rec, f, path = paper
    old = dict(f)
    ask = lambda: lib.pdf_state(rec["id"], old["sha1"], old["folder"], old["name"])  # noqa: E731
    assert ask()["sha1"] == old["sha1"]
    whole = noted(path.read_bytes(), "from the laptop")
    path.write_bytes(whole[: len(whole) // 3])     # still being written by OneDrive
    assert ask()["sha1"] == old["sha1"]
    path.write_bytes(whole)
    new = ask()["sha1"]
    assert new != old["sha1"] and f["sha1"] == new
    # the reader may go on from there
    lib.save_pdf(rec["id"], new, f["folder"], noted(whole, "mine"), f["name"])
    assert comments(path) == ["from the laptop", "mine"] and len(rec["files"]) == 1
    path.unlink()
    assert ask()["sha1"] == f["sha1"], "missing for a moment: nothing changes"


def test_removing_my_annotations_spares_those_of_other_programs(paper):
    lib, rec, f, path = paper
    sha = lib.save_pdf(rec["id"], f["sha1"], f["folder"], noted(path.read_bytes(), "mine"), f["name"])
    both = noted(path.read_bytes(), "from the laptop")
    path.write_bytes(both)
    with pytest.raises(ValueError, match="changed by another program"):
        lib.undo_edits(rec["id"], sha, f["folder"])
    lib.scan()
    assert not rec["files"][0].get("original") and path.read_bytes() == both
