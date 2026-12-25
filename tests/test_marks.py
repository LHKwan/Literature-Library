"""Highlights and comments copied into the notes: what the library remembers of them."""
import pytest

import build_library as b
from litlib.settings import ConflictError


def mark(page=1, x=50.0, note=""):
    return {"page": page, "rect": [x, 700, 300, 712], "note": note}


@pytest.fixture
def lib(demo_library):
    lib = b.Library(demo_library, demo_library / "library_tools")
    lib.scan()
    return lib


def test_a_mark_is_remembered_by_its_place(lib):
    rec = next(r for r in lib.records if r["files"])
    lib.add_noted(rec["id"], [mark(), mark(page=2)])
    lib.add_noted(rec["id"], [mark(x=50.4, note="abc")])       # the same one, its comment is new
    assert [(m["page"], m["note"]) for m in rec["noted"]] == [(2, ""), (1, "abc")]
    again = b.Library(lib.root, lib.tools)
    assert again.find(rec["id"])["noted"] == rec["noted"], "kept in library.json"
    row = next(p for p in lib.rows()["papers"] if p["id"] == rec["id"])
    assert row["noted"] == rec["noted"]


@pytest.mark.parametrize("bad", [{}, {"page": 0, "rect": [1, 2, 3, 4]}, {"page": 1, "rect": [1, 2]},
                                 {"page": 1, "rect": [1, 2, 3, "nan"]}, {"page": 1, "rect": "abcd"}])
def test_something_else_than_a_mark_is_refused(lib, bad):
    with pytest.raises(ValueError):
        lib.add_noted(lib.records[0]["id"], [mark(), bad])
    assert "noted" not in lib.records[0]


def test_two_entries_made_one_keep_what_both_copied(lib):
    keep, other = lib.records[:2]
    lib.add_noted(keep["id"], [mark(note="mine")])
    lib.add_noted(other["id"], [mark(note="theirs"), mark(page=3)])
    lib._merge_notes(keep, other)
    assert sorted((m["page"], m["note"]) for m in keep["noted"]) == [(1, "mine"), (3, "")]


def test_going_back_to_a_backup_keeps_what_was_copied(lib):
    rec = lib.records[0]
    lib.save()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.add_noted(rec["id"], [mark()])
    lib.restore_backup(name)
    assert [m["page"] for m in lib.find(rec["id"])["noted"]] == [1], "the notes still have it"


def test_saved_elsewhere_right_after_the_app_saved(lib, monkeypatch):
    """The version returned is the one of the app's own text, so the next save notices the other."""
    from litlib.library import notes
    rec, save = lib.records[0], notes.save_text
    path = lib.note_path(rec)

    def and_vs_code(target, text, **how):
        out = save(target, text, **how)
        target.write_text(text + "\nfrom VS Code\n", encoding="utf-8")
        return out

    monkeypatch.setattr(notes, "save_text", and_vs_code)
    version = lib.write_note(rec, "mine")
    monkeypatch.undo()
    with pytest.raises(ConflictError):
        lib.write_note(rec, "mine, more", version)
    assert "from VS Code" in path.read_text(encoding="utf-8")
    body, version = lib.read_note(rec)
    assert lib.write_note(rec, body + "\nmine", version) == lib.read_note(rec)[1], "no false alarm"
