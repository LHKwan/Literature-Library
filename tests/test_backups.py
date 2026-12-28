"""Backups restored from the app, PDFs filed under a project, the trash, and the version."""
import json
import os

import pytest

from helpers import blank_pdf
from litlib import ask, cli, version



def test_going_back_to_a_backup(library, scan, fake_meta):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    rid = lib.records[0]["id"]
    lib.update(rid, {"tags": ["before"]})
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    assert lib.backups()[0]["papers"] == 1
    lib.update(rid, {"tags": ["after"], "notes": "kept"})
    blank_pdf(library / "papers" / "two.pdf", keywords="2")
    n = len(lib.backups())
    lib.restore_backup(name)
    assert lib.find(rid)["tags"] == ["before"]
    assert lib.read_note(lib.find(rid))[0].strip() == "kept", "notes are files of their own"
    assert len(lib.backups()) == n + 2, "the states before and after going back are backups too"
    saved = json.loads(lib.db_path.read_text(encoding="utf-8"))
    assert saved["papers"][0]["tags"] == ["before"]
    lib.scan()
    assert len(lib.records) == 2, "a PDF added since is found again"


def names(library):
    return sorted(p.name for p in (library / "papers").rglob("*.pdf"))


def test_going_back_never_renames(library, scan, fake_meta):
    """The backup is from before the paper was identified, so it knows no name given since."""
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    fake_meta.papers["10.1000/one"] = ("Kitaev", 2003, "Anyons")
    lib.update(lib.records[0]["id"], {"doi": "10.1000/one"})
    lib.scan()
    app_name = names(library)[0]
    assert app_name.startswith("Kitaev")
    (library / "papers" / app_name).rename(library / "papers" / "my own name.pdf")
    lib.restore_backup(name)
    assert lib.records[0]["state"] == "unidentified"
    lib.update(lib.records[0]["id"], {"doi": "10.1000/one"})
    lib.scan(rename=False)
    assert names(library) == ["my own name.pdf"]
    lib.scan()
    assert names(library) == ["my own name.pdf"], "nor does a later scan"


def test_a_read_only_pdf_is_left_as_it_is(library, scan):
    path = library / "papers" / "one.pdf"
    blank_pdf(path)
    lib = scan()
    path = next((library / "papers").glob("*.pdf"))
    rec = lib.records[0]
    data, sha1 = path.read_bytes(), rec["files"][0]["sha1"]
    path.chmod(0o444)
    try:
        with pytest.raises(ValueError, match="read-only"):
            lib.save_pdf(rec["id"], sha1, "", data + b"\n% more\n")
        assert path.read_bytes() == data and not lib.db["trash"] and "original" not in rec["files"][0]
        assert list((library / "papers").iterdir()) == [path], "no temporary file is left"
    finally:
        path.chmod(0o644)
    lib.save_pdf(rec["id"], sha1, "", data + b"\n% more\n")
    assert path.read_bytes() != data


@pytest.mark.skipif(os.name == "nt", reason="Windows has no such permissions")
def test_a_saved_pdf_keeps_its_permissions(library, scan):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    path, rec = next((library / "papers").glob("*.pdf")), lib.records[0]
    path.chmod(0o640)
    lib.save_pdf(rec["id"], rec["files"][0]["sha1"], "", path.read_bytes() + b"\n% more\n")
    assert path.stat().st_mode & 0o777 == 0o640


def test_restoring_tells_a_new_name(library, scan):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    f = lib.records[0]["files"][0]
    lib.trash_file(lib.records[0]["id"], f["sha1"], "")
    blank_pdf(library / "papers" / f["name"], keywords="another")
    assert lib.restore_trash(lib.db["trash"][0]["file"]) == f["name"].replace(".pdf", "_2.pdf")


@pytest.mark.parametrize("name", ["../library.json", "library.json", "library_20200101-000000.json", ""])
def test_only_backups_can_be_restored(library, scan, name):
    with pytest.raises(ValueError):
        scan().restore_backup(name)


def test_a_damaged_backup_changes_nothing(library, scan):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    lib.backup_dir.mkdir(exist_ok=True)
    (lib.backup_dir / "library_20250101-120000.json").write_text('{"papers": [', encoding="utf-8")
    assert lib.backups()[-1]["papers"] is None
    before = lib.db_path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="nothing was changed"):
        lib.restore_backup("library_20250101-120000.json")
    assert lib.db_path.read_text(encoding="utf-8") == before and lib.records


def test_moving_a_pdf_into_its_project(library, scan):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    rec = lib.records[0]
    lib.update(rec["id"], {"projects": ["Spin chains"]})
    f = rec["files"][0]
    where = lib.move_to_project(rec["id"], f["sha1"], "", "Spin chains")
    assert (library / "papers" / where).is_file() and where.startswith("Spin chains/")
    assert not (library / "papers" / "one.pdf").exists()
    assert rec["projects"] == [] and lib.rows()["papers"][0]["folder_projects"] == ["Spin chains"]
    with pytest.raises(ValueError):
        lib.move_to_project(rec["id"], f["sha1"], "Spin chains", "../out")


def test_a_paper_kept_without_its_pdf_keeps_its_project(library, scan):
    (library / "papers" / "2D").mkdir()
    blank_pdf(library / "papers" / "2D" / "one.pdf")
    blank_pdf(library / "papers" / "2D" / "two.pdf", keywords="2")
    lib = scan()
    first, second = lib.records
    f = first["files"][0]
    lib.trash_file(first["id"], f["sha1"], "2D")
    lib.keep_as_link(first["id"])
    assert first["projects"] == ["2D"]
    (library / "papers" / "2D" / second["files"][0]["name"]).unlink()  # deleted outside the app
    lib.scan()
    lib.keep_as_link(second["id"])
    assert second["projects"] == ["2D"]


def test_emptying_the_trash_deletes_only_what_was_listed(library, scan):
    for i in range(3):
        blank_pdf(library / "papers" / f"p{i}.pdf", keywords=str(i))
    lib = scan()
    for rec in list(lib.records):
        lib.trash_file(rec["id"], rec["files"][0]["sha1"], "")
    names = [t["file"] for t in lib.db["trash"]]
    lib.purge_trash(*names[:2])
    assert [t["file"] for t in lib.db["trash"]] == names[2:]
    assert [p.name for p in lib.trash_dir.glob("*.pdf")] == names[2:]


def test_the_terminal_is_as_clear_as_the_page(library, monkeypatch, capsys):
    (library / "papers" / "web.pdf").write_text("<html>are you human?</html>", encoding="utf-8")
    blank_pdf(library / "papers" / "notes.pdf")
    args = [str(library), "--offline"]
    cli.main(args)
    out = capsys.readouterr().out
    assert "perhaps a web page saved with a .pdf name" in out and "1 damaged PDF(s)" in out
    assert "1 unidentified" in out
    assert "PDFium" not in out and "Stream has ended" not in out and "extract text" not in out
    db_path = next(library.rglob("library.json"))
    db = json.loads(db_path.read_text(encoding="utf-8"))
    for rec in db["papers"]:
        if rec["files"][0]["name"] == "notes.pdf":
            rec["not_paper"] = True
    db_path.write_text(json.dumps(db), encoding="utf-8")
    cli.main(args)
    assert "unidentified" not in capsys.readouterr().out


def test_pages_of_a_long_paper():
    pages = [c * 50_000 for c in "abcde"]
    out = ask.copy_pages("Why?", {"title": "Long"}, pages)
    assert (out["first"], out["last"], out["pages"]) == (1, 2, 5)
    assert "(pages 1 to 2 of 5)" in out["text"] and "ccc" not in out["text"]
    out = ask.copy_pages("Why?", {"title": "Long"}, pages, 5)
    assert (out["first"], out["last"]) == (5, 5) and "eee" in out["text"]
    assert ask.copy_pages("", {}, ["x" * 200_000, "y"])["last"] == 1


def test_version(tmp_path, monkeypatch):
    monkeypatch.setattr(version, "PROGRAM_DIR", tmp_path / "library_tools")
    assert version.program_version() == version.VERSION
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (tmp_path / ".git" / "packed-refs").write_text("# pack\n" + "a1" * 20 + " refs/heads/main\n")
    assert version.program_version().endswith("(a1a1a1a)")
