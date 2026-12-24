"""What the simulated users found after the code was streamlined (24 December, second run)."""
import shutil

import pytest

from litlib.bibtex import bibtex
from litlib.cleanup import keep_doi_case
from test_entries import entry
from test_outside import noted
from test_outside_rules import asked, lib, paper, place  # noqa: F401  (lib is a fixture)


def where(lib, f):  # noqa: F811
    return lib.papers / f["folder"] / f["name"]


def test_highlights_lost_under_a_copy_that_is_already_known(lib, scan):  # noqa: F811
    path = place(lib, "Anyons")
    clean = path.read_bytes()
    second = path.with_name("second download.pdf")
    path.write_bytes(noted(clean, "mine"))
    second.write_bytes(clean)
    lib = scan()
    assert asked(lib) == []
    marked = next(f for f in paper(lib, "Anyons")["files"] if f.get("marks"))
    path = where(lib, marked)
    highlighted = path.read_bytes()
    shutil.copy(next(where(lib, f) for f in paper(lib, "Anyons")["files"] if f is not marked), path)
    lib = scan()
    assert asked(lib) == [("pdf", "older", "Anyonsson2001")]
    q = lib.questions()[0]
    assert lib.papers / q["folder"] / q["name"] == path, "asked about the file that was replaced"
    lib = scan()
    assert asked(lib) == [("pdf", "older", "Anyonsson2001")], "still asked after a restart, once"
    path.write_bytes(highlighted)
    assert asked(scan()) == [], "the right file is back"
    shutil.copy(next(p for p in path.parent.glob("*.pdf") if p != path and p.read_bytes() == clean), path)
    lib = scan()
    q = lib.questions()[0]
    lib.answer_pdf(q["id"], q["folder"], q["name"], "keep")
    assert asked(scan()) == []


def test_a_clean_file_replaced_by_its_copy_is_no_question(lib, scan):  # noqa: F811
    path = place(lib, "Anyons")
    path.with_name("second.pdf").write_bytes(noted(path.read_bytes(), "from the tablet"))
    lib = scan()
    files = {bool(f.get("marks")): where(lib, f) for f in paper(lib, "Anyons")["files"]}
    shutil.copy(files[True], files[False])
    assert asked(scan()) == []


def test_a_deleted_entry_typed_again_gets_its_key_back(lib):  # noqa: F811
    fields = {"title": "Edge modes seminar", "authors": "Quill, Ada", "year": "2015", "kind": "talk"}
    rec, _, _ = entry(lib, **fields)
    assert rec["key"] == "Quill2015"
    lib.forget(rec["id"])
    other, _, _ = entry(lib, **{**fields, "title": "Another talk"})
    assert other["key"] == "Quill2015b", "never given to another paper"
    with pytest.raises(ValueError, match="was the key of another"):
        lib.edit_meta(other["id"], {"key": "Quill2015"})
    again, _, _ = entry(lib, **fields)
    assert again["key"] == "Quill2015"


def test_a_typed_key_can_be_taken_back(lib):  # noqa: F811
    rec, _, _ = entry(lib, title="Edge modes seminar", authors="Quill, Ada", year="2015")
    lib.edit_meta(rec["id"], {"key": "Edge2015"})
    twin, _, _ = entry(lib, title="Edge modes seminar", authors="Quill, Ada", year="2015")
    assert twin["key"] == "Quill2015b", "the first key still leads to the first entry"
    assert lib.edit_meta(rec["id"], {"key": "Quill2015"})["key"] == "Quill2015"


def test_a_caret_in_a_title_does_not_stop_latex():
    rec = {"key": "A2020", "title": r"The x^2 law, $x^2$ and \^{e}", "authors": [{"given": "A.", "family": "B"}], "year": 2020}
    assert r"The x\^{}2 law, $x^2$ and \^{e}" in bibtex(rec)


@pytest.mark.parametrize("registered, typed, kept", [
    ("10.1103/PhysRevX.5.041038", "10.1103/PHYSREVX.5.041038", "10.1103/PhysRevX.5.041038"),
    ("10.1038/nature23879", "10.1038/NATURE23879", "10.1038/nature23879"),
    ("10.1007/jhep04(2015)163", "10.1007/JHEP04(2015)163", "10.1007/JHEP04(2015)163")])
def test_a_doi_typed_in_capitals(registered, typed, kept):
    assert keep_doi_case(registered, typed) == kept


def test_an_arxiv_number_in_the_box_of_the_doi(lib):  # noqa: F811
    rid = paper(lib, "Anyons")["id"]
    for typed in ("1208.0928", "arXiv:1208.0928v2", "https://arxiv.org/abs/1208.0928"):
        assert lib.typed_ids(rid, typed, "") == ("", "1208.0928")
    assert lib.typed_ids(rid, "10.1103/PhysRevA.86.032324", "") == ("10.1103/PhysRevA.86.032324", "")
