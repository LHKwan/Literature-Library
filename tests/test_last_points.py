"""The points of the final test run: the page while papers are looked up, a moved library folder,
identical copies, damaged files, project names, journal names and titles."""
import os
import threading
import urllib.error
import urllib.request

import pytest

from helpers import blank_pdf, text_pdf
from litlib import metadata
from litlib.cleanup import abbreviate
from litlib.library import scanning
from litlib.metadata import scripts_to_tex
from litlib.server import AppServer


def test_the_page_opens_while_papers_are_looked_up(library, scan, fake_meta, monkeypatch):
    """The page is read between two lookups, when the first paper has no key yet."""
    fake_meta.papers["10.1111/a"] = ("Alpha", 2001, "First paper about spins")
    for name in "ab":
        blank_pdf(library / "papers" / f"{name}.pdf", f"10.1111/{name}", keywords=name)
    lib, seen, ask = scan(), [], scanning.fetch_metadata
    for rec in list(lib.records):
        lib.db["papers"].remove(rec)

    def look(ids, info):
        page = lib.page("app", "token")
        lib.save()
        seen.append([(r.get("state"), r.get("key", "")) for r in lib.records])
        assert "First paper" in page or len(seen) == 1
        return ask(ids, info)

    monkeypatch.setattr(scanning, "fetch_metadata", look)
    lib.scan()
    assert ("ok", "") in seen[1], "the case that broke the page"
    assert "@article{Alpha2001," in (library / "library.bib").read_text(encoding="utf-8")


def test_a_page_that_fails_says_so(library, scan, fake_meta):
    lib = scan()
    lib.page = lambda *args: 1 / 0
    server = AppServer(0, lib)
    threading.Thread(target=server.handle_request, daemon=True).start()
    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(urllib.request.Request(
            f"http://127.0.0.1:{server.server_address[1]}/", headers={"Cookie": server.access.set_cookie()}), timeout=20)
    server.server_close()
    assert err.value.code == 500 and b"Reload this page" in err.value.read()


def test_a_moved_library_is_not_started_again(library, scan, fake_meta):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    os.rename(library, library.with_name("moved"))
    with pytest.raises(ValueError, match="no longer there"):
        lib.update(lib.records[0]["id"], {"starred": True})
    assert not library.exists()


def test_identical_copies_are_duplicates(library, scan, fake_meta):
    fake_meta.papers["10.1111/a"] = ("Alpha", 2001, "First paper about spins")
    blank_pdf(library / "papers" / "a.pdf", "10.1111/a")
    data = (library / "papers" / "a.pdf").read_bytes()
    (library / "papers" / "a copy.pdf").write_bytes(data)
    lib = scan()
    paper = lib.rows()["papers"][0]
    assert len(paper["files"]) == 2 and paper["duplicate"]
    lib.keep_both(paper["id"])
    assert not lib.rows()["papers"][0]["duplicate"]


def test_a_damaged_pdf_is_named_by_the_scan(library, scan, fake_meta, capsys):
    fake_meta.papers["10.1103/PhysRevLett.1.2"] = ("Alpha", 2001, "First paper about spins")
    (library / "papers" / "PhysRevLett.1.2.pdf").write_text("<html>Just a moment...</html>")
    scan()
    assert "damaged" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["..", "CON", "a / b"])
def test_a_project_needs_a_name_a_folder_can_have(library, scan, fake_meta, name):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    rid = lib.records[0]["id"]
    with pytest.raises(ValueError):
        lib.update(rid, {"projects": [name]})
    lib.records[0]["projects"] = [name]   # from an earlier version: it can stay, and be removed
    lib.update(rid, {"projects": [name, "Spins"]})
    lib.update(rid, {"projects": []})


def test_annotations_can_be_removed_after_going_back(library, scan, fake_meta):
    path = library / "papers" / "one.pdf"
    text_pdf(path, ["Some text"])
    lib = scan()
    rec, clean = lib.records[0], path.read_bytes()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    lib.save_pdf(rec["id"], rec["files"][0]["sha1"], "", clean + b"\n% a highlight\n")
    lib.restore_backup(name)
    f = lib.rows()["papers"][0]["files"][0]
    assert f["edited"], "Remove my annotations is offered"
    lib.undo_edits(rec["id"], f["sha1"], "")
    assert next((library / "papers").glob("*.pdf")).read_bytes() == clean


@pytest.mark.parametrize("journal, abbr, right", [
    ("Quantum Information and Computation", "QIC", "Quantum Inf. Comput."),
    ("Quantum Information and Computation", "QIC.", "Quantum Inf. Comput."),
    ("The Astrophysical Journal", "ApJ", "Astrophys. J."),
    ("Europhysics Letters", "EPL", "EPL"),
    ("Physical Review B", "Phys. Rev. B", "Phys. Rev. B")])
def test_journals_known_by_their_letters(journal, abbr, right):
    assert abbreviate(journal, abbr) == right


@pytest.mark.parametrize("title, right", [
    ("State in La\n  <sub>2</sub>\n  CuO\n  <sub>4</sub>\n  and Superconductivity",
     "State in La$_2$CuO$_4$ and Superconductivity"),
    ("YBa\n <sub>2</sub>\n Cu\n <sub>3</sub>\n O films", "YBa$_2$Cu$_3$O films")])
def test_a_word_after_a_formula(title, right):
    assert scripts_to_tex(title) == right


def test_a_title_in_capitals_gives_way_to_arxiv():
    common = {"authors": [{"given": "A", "family": "Alpha"}], "year": 2015, "doi": "10.1/x", "arxiv": "1501.00001",
              "abstract": "", "arxiv_category": "", "journal_ref": "", "journal": "ApJ", "journal_abbr": "", "publisher": "", "volume": "1",
              "issue": "", "pages": "2", "type": "journal-article", "title_has_math": False, "version": 1, "url": ""}
    ax, cr = {**common, "title": "A Machine Learning Approach"}, {**common, "title": "A MACHINE LEARNING APPROACH"}
    assert metadata._merged({}, {}, ax, cr, False)["title"] == "A Machine Learning Approach"
    assert metadata._merged({}, {}, ax, {**cr, "title": "A machine"}, False)["title"] == "A machine"


def note_files(library):
    return sorted(p.name for p in (library / "notes").glob("*.md"))


def test_a_note_follows_a_key_given_by_hand(library, scan, fake_meta):
    blank_pdf(library / "papers" / "one.pdf")
    lib = scan()
    rec = lib.records[0]
    lib.update(rec["id"], {"notes": "written before it had a key"})
    lib.edit_meta(rec["id"], {"key": "Mine"})
    assert lib.read_note(rec)[0] == "written before it had a key" and note_files(library) == ["Mine.md"]
    # one left behind by an earlier version comes back
    os.rename(library / "notes" / "Mine.md", library / "notes" / f"_unidentified-{rec['id']}.md")
    lib = scan()
    assert lib.read_note(lib.records[0])[0] == "written before it had a key" and note_files(library) == ["Mine.md"]


def two_noted(library, fake_meta, scan):
    for name, family in (("a", "Alpha"), ("b", "Beta")):
        fake_meta.papers[f"10.1111/{name}"] = (family, 2001, f"Paper of {family} about spins")
        blank_pdf(library / "papers" / f"{name}.pdf", f"10.1111/{name}")
    lib = scan()
    for rec in lib.records:
        lib.update(rec["id"], {"notes": f"note of {rec['key']}"})
    return lib, {r["id"]: f"note of {r['key']}" for r in lib.records}


def test_notes_follow_their_papers_back_to_a_backup(library, scan, fake_meta):
    lib, notes = two_noted(library, fake_meta, scan)
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    name = lib.backups()[0]["name"]
    first, second = lib.records
    lib.edit_meta(first["id"], {"key": "Other"})
    first["key"], second["key"] = second["key"], "Zeta2001"   # keys that changed hands
    os.replace(library / "notes" / "Beta2001.md", library / "notes" / "Zeta2001.md")
    os.replace(library / "notes" / "Other.md", library / "notes" / "Beta2001.md")
    lib.restore_backup(name)
    assert {r["id"]: lib.read_note(r)[0] for r in lib.records} == notes
    assert note_files(library) == ["Alpha2001.md", "Beta2001.md"]


def test_a_note_survives_a_stop_before_the_new_key_is_saved(library, scan, fake_meta, monkeypatch):
    lib, notes = two_noted(library, fake_meta, scan)
    monkeypatch.setattr(lib, "save", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        lib.edit_meta(lib.records[0]["id"], {"key": "Other"})
    lib = scan()
    assert {r["id"]: lib.read_note(r)[0] for r in lib.records} == notes
