"""The rules for changes made outside the app: what it follows, and what it asks instead of guessing.

Each action is one that the simulated users made in their file manager, another PDF program, an
editor or through OneDrive."""
import json
import shutil

import pytest

import build_library as b
from helpers import text_pdf
from test_outside import noted

WORDS = {
    "Anyons": "anyons braiding topological order honeycomb lattice gauge field vortices spin liquid",
    "Magnons": "magnons antiferromagnet dispersion neutron scattering linewidth temperature damping",
    "Polarons": "polarons lattice phonons coupling mobility electrons deformation self energy",
}
DOI = {"Anyons": "10.1/any", "Magnons": "10.1/mag", "Polarons": "10.1/pol"}
TITLE = {k: f"{k} in Two Dimensional Quantum Matter" for k in WORDS}


def pdf(path, what, title=None, extra=""):
    """A PDF with a title and enough text of its own."""
    words = WORDS[what].split()
    lines = [title or TITLE[what]] + [" ".join(words[i:] + words[:i]) for i in range(len(words))] + [extra]
    text_pdf(path, [lines], subject=DOI[what])
    return path


@pytest.fixture
def lib(library, fake_meta, scan):
    for n, what in enumerate(WORDS):
        fake_meta.papers[DOI[what]] = (what + "son", 2001 + n, TITLE[what])
        pdf(library / "papers" / "topo" / f"{what.lower()}.pdf", what)
    return scan()


def paper(lib, what):
    return next(r for r in lib.records if r["title"] == TITLE[what])


def place(lib, what):
    f = paper(lib, what)["files"][0]
    return lib.papers / f["folder"] / f["name"]


def asked(lib):
    return [(q["kind"], q["why"], q["paper"]) for q in lib.questions()]


# --- followed without a question -----------------------------------------------------------
def test_usual_changes_are_followed_and_counted(lib, scan):
    root = lib.papers
    anyons, magnons, polarons = (place(lib, w) for w in WORDS)
    (root / "read later").mkdir()
    anyons.rename(root / "read later" / "my anyons.pdf")          # moved and renamed at once
    magnons.write_bytes(noted(magnons.read_bytes(), "from Okular"))  # annotated in another program
    polarons.unlink()
    (root / "todo.txt").write_text("x")
    lib = scan()
    assert lib.changes == {"moved": 1, "changed": 1, "gone": 1}
    assert asked(lib) == [] and (root / "read later" / "my anyons.pdf").exists()
    assert paper(lib, "Polarons")["state"] == "missing"
    (root / "topo").rename(root / "magnetism")                     # a project's folder renamed
    pdf(root / "magnetism" / "back.pdf", "Polarons")
    lib = scan()
    assert lib.changes == {"moved": 1, "back": 1} and asked(lib) == []
    assert scan().changes == {}


def test_a_new_version_is_the_same_paper(lib, scan):
    pdf(place(lib, "Anyons"), "Anyons", extra="version 2, with one more line")
    pdf(place(lib, "Magnons"), "Magnons", title="Spin Waves Revisited")   # the title changed: the text tells
    text_pdf(place(lib, "Polarons"), [[""]])    # flattened to pictures: nothing can be told
    assert asked(scan()) == []


def test_first_scan_counts_nothing(lib):
    assert lib.changes is None


# --- PDFs in doubt -------------------------------------------------------------------------
def test_another_paper_under_an_old_name_is_asked_about(library, lib, scan):
    path, name = place(lib, "Anyons"), place(lib, "Anyons").name
    lib.write_note(paper(lib, "Anyons"), "my note")
    pdf(path, "Magnons", title="Something Else Entirely About Magnets")
    lib = scan()
    (q,) = lib.questions()
    assert (q["why"], q["paper"], q["now"]) == ("other", "Anyonsson2001", "Something Else Entirely About Magnets")
    assert path.name == name and path.exists()
    path.write_bytes(noted(path.read_bytes(), "x"))      # annotated meanwhile: still open
    lib = scan()
    assert asked(lib) == [("pdf", "other", "Anyonsson2001")]
    lib.answer_pdf(q["id"], q["folder"], q["name"], "keep")
    assert asked(lib) == [] and asked(scan()) == []


def test_answer_another_paper(library, lib, scan, fake_meta):
    fake_meta.papers["10.1/new"] = ("Newman", 2020, "Skyrmions Everywhere")
    path = place(lib, "Anyons")
    lib.write_note(paper(lib, "Anyons"), "my note")
    text_pdf(path, [["Skyrmions Everywhere"] + ["skyrmion crystal chiral magnet film current driven motion pinning"] * 6],
             subject="10.1/new")
    lib = scan()
    (q,) = lib.questions()
    out = lib.answer_pdf(q["id"], q["folder"], q["name"], "other")
    assert out["key"] == "Newman2020" and asked(lib) == []
    old = paper(lib, "Anyons")
    assert old["state"] == "missing" and lib.read_note(old)[0] == "my note"
    pdf(library / "papers" / "again.pdf", "Anyons")      # the old PDF put back
    lib = scan()
    assert paper(lib, "Anyons")["state"] == "ok" and len(paper(lib, "Anyons")["files"]) == 1


def test_the_right_file_put_back_closes_the_question(lib, scan):
    path = place(lib, "Anyons")
    good = path.read_bytes()
    pdf(path, "Magnons", title="Something Else Entirely About Magnets")
    assert asked(scan())
    path.write_bytes(good)
    assert asked(scan()) == []


def test_names_swapped_and_both_edited(lib, scan):
    a, m = place(lib, "Anyons"), place(lib, "Magnons")
    x, y = noted(a.read_bytes(), "a"), noted(m.read_bytes(), "m")
    a.write_bytes(y)
    m.write_bytes(x)
    lib = scan()
    qs = lib.questions()
    assert [q["like"] for q in qs] == ["Magnonsson2002", "Anyonsson2001"]
    for q in qs:
        assert lib.answer_pdf(q["id"], q["folder"], q["name"], "other")["key"] == q["like"]
    lib = scan()
    assert asked(lib) == []
    assert place(lib, "Anyons").read_bytes() == x and place(lib, "Magnons").read_bytes() == y
    assert len(paper(lib, "Anyons")["files"]) == len(paper(lib, "Magnons")["files"]) == 1


@pytest.mark.parametrize("reader_open", [False, True])
def test_an_older_version_from_onedrive(lib, scan, reader_open):
    path, rec = place(lib, "Anyons"), paper(lib, "Anyons")
    f = rec["files"][0]
    one = noted(path.read_bytes(), "one")
    sha = lib.save_pdf(rec["id"], f["sha1"], f["folder"], one, f["name"])
    sha = lib.save_pdf(rec["id"], sha, f["folder"], noted(one, "two"), f["name"])
    path.write_bytes(one)
    if reader_open:
        assert lib.pdf_state(rec["id"], sha, f["folder"], f["name"])["doubt"] == "older"
    else:
        lib = scan()
    assert asked(lib) == [("pdf", "older", "Anyonsson2001")]
    q = lib.questions()[0]
    lib.answer_pdf(q["id"], q["folder"], q["name"], "keep")
    assert asked(scan()) == [] and path.read_bytes() == one


def test_a_cut_off_file_over_a_good_one(lib, scan):
    path = place(lib, "Anyons")
    good = path.read_bytes()
    path.write_bytes(good[:300])
    lib = scan()
    assert asked(lib) == [("pdf", "damaged", "Anyonsson2001")]
    path.write_bytes(good)
    lib = scan()
    assert asked(lib) == [] and not paper(lib, "Anyons")["files"][0].get("damaged")


def test_highlights_are_kept_when_another_paper_took_the_place(lib):
    """Unsaved highlights in the reader go beside the new file, not into it."""
    path, rec = place(lib, "Anyons"), paper(lib, "Anyons")
    f = dict(rec["files"][0])
    mine = noted(path.read_bytes(), "mine")
    pdf(path, "Magnons", title="Something Else Entirely About Magnets")
    theirs = path.read_bytes()
    sha = lib.save_pdf(rec["id"], f["sha1"], f["folder"], mine, f["name"])
    copy = next(g for g in rec["files"] if g["sha1"] == sha)
    assert path.read_bytes() == theirs and "doubt" not in copy
    assert asked(lib) == [("pdf", "other", "Anyonsson2001")]


# --- notes ---------------------------------------------------------------------------------
@pytest.fixture
def note(lib):
    rec = paper(lib, "Anyons")
    lib.write_note(rec, "about braiding")
    lib.save()
    return lib.note_path(rec)


def test_note_deleted(note, scan):
    note.unlink()
    lib = scan()
    (q,) = lib.questions()
    assert (q["why"], q["found"], q["file"]) == ("gone", "", "notes/Anyonsson2001.md")
    lib.answer_note(q["id"], "", "gone")
    assert asked(lib) == [] and asked(scan()) == []


@pytest.mark.parametrize("header", [True, False])
def test_note_renamed(note, scan, header):
    other = note.with_name("braiding ideas.md")
    note.rename(other)
    if not header:
        other.write_text("about braiding\n")
    lib = scan()
    (q,) = lib.questions()
    assert q["found"] == other.name and other.exists()
    lib.answer_note(q["id"], q["found"], "join")
    assert lib.read_note(paper(lib, "Anyons"))[0] == "about braiding" and not other.exists()
    assert asked(scan()) == []


def test_note_renamed_and_left_alone(note, scan):
    note.rename(note.with_name("mine.md"))
    lib = scan()
    q = lib.questions()[0]
    lib.answer_note(q["id"], "mine.md", "leave")
    assert asked(scan()) == [] and note.with_name("mine.md").exists()


def test_new_note_typed_while_the_old_one_was_renamed(note, scan):
    other = note.with_name("mine.md")
    note.rename(other)
    lib = scan()
    rec = paper(lib, "Anyons")
    lib.write_note(rec, "typed anew")
    (q,) = lib.questions()
    assert q["why"] == "second" and q["found"] == "mine.md"
    lib.answer_note(q["id"], "mine.md", "join")
    assert lib.read_note(rec)[0] == "typed anew\n\nabout braiding"
    assert (lib.trash_dir / "notes_mine.md").exists() and asked(scan()) == []


def test_conflict_copies_of_onedrive(note, scan):
    copy = note.with_name("Anyonsson2001-OFFICE.md")
    copy.write_text(note.read_text().replace("braiding", "fusion"))
    lib = scan()
    shutil.copy(lib.db_path, lib.tools / "library-OFFICE.json")
    assert asked(lib) == [("note", "second", "Anyonsson2001"), ("database", "conflict", "")]
    lib.answer_note(paper(lib, "Anyons")["id"], copy.name, "leave")
    assert asked(scan()) == [("database", "conflict", "")]


def test_what_the_app_does_to_notes_is_no_question(note, scan):
    lib = scan()
    rec = paper(lib, "Anyons")
    lib.edit_meta(rec["id"], {"key": "Any2001x"})
    assert asked(lib) == [] and lib.note_path(rec).name == "Any2001x.md"
    note.with_name("Any2001x.md").write_text("")         # emptied in an editor
    assert asked(scan()) == []
    lib = scan()
    rec = paper(lib, "Anyons")
    lib.write_note(rec, "again")
    lib.write_note(rec, "")                               # deleted in the app
    lib.save()
    assert asked(lib) == [] and asked(scan()) == []


def test_key_changed_while_the_note_is_gone(note, scan):
    note.rename(note.with_name("mine.md"))
    lib = scan()
    rec = paper(lib, "Anyons")
    lib.edit_meta(rec["id"], {"key": "Any2001x"})
    (q,) = lib.questions()
    assert (q["paper"], q["found"]) == ("Any2001x", "mine.md")


def test_going_back_to_a_backup_misses_no_note(note, scan):
    lib = scan()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    lib.write_note(paper(lib, "Anyons"), "")
    lib.save()
    lib.restore_backup(lib.backups()[0]["name"])
    assert asked(lib) == []


def test_a_name_you_gave_stays_when_you_type_the_title(library, lib, scan):
    text_pdf(library / "papers" / "my notes on edges.pdf", [["notes"]])
    lib = scan()
    rec = next(r for r in lib.records if r["state"] == "unidentified")
    lib.edit_meta(rec["id"], {"title": "Edge Modes", "key": "Me2026"})
    scan()
    assert (library / "papers" / "my notes on edges.pdf").exists()


def test_doubts_survive_in_the_file(lib, scan):
    pdf(place(lib, "Anyons"), "Magnons", title="Something Else Entirely About Magnets")
    lib = scan()
    db = json.loads(lib.db_path.read_text(encoding="utf-8"))
    assert sum("doubt" in f for r in db["papers"] for f in r["files"]) == 1
    again = b.Library(lib.root, lib.tools)
    assert len(again.questions()) == 1


def test_an_older_version_of_a_file_annotated_elsewhere(lib, scan):
    """Known also when only other programs annotated the file."""
    path = place(lib, "Anyons")
    first = path.read_bytes()
    path.write_bytes(noted(first, "from the tablet"))
    assert asked(scan()) == []
    path.write_bytes(first)
    assert asked(scan()) == [("pdf", "older", "Anyonsson2001")]


def test_a_known_note_that_cannot_be_read_now_is_not_written_over(note, scan, monkeypatch):
    """The note was read before; then another program changed it and still holds it."""
    lib = scan()
    rec = paper(lib, "Anyons")
    assert lib.read_note(rec)[0] == "about braiding"
    note.write_text("their new text", encoding="utf-8")
    real = type(note).read_bytes

    def held(path):
        if path == note:
            raise PermissionError(13, "Permission denied")
        return real(path)
    monkeypatch.setattr(type(note), "read_bytes", held)
    version = lib.read_note(rec)[1]
    with pytest.raises(ValueError, match="cannot be read now"):
        lib.write_note(rec, "mine", version)
    monkeypatch.undo()
    assert lib.read_note(rec)[0] == "their new text" and asked(lib) == []
