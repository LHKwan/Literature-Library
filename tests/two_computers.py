"""A library made under one operating system and opened under another.

GitHub runs the two halves on different machines (``.github/workflows/tests.yml``)::

    python tests/two_computers.py make FOLDER     # on the first
    python tests/two_computers.py open FOLDER     # on the second, with the folder from the first

:mod:`test_two_computers` runs both on one machine, changing the names in between as the way
from one system to another does.
"""
from __future__ import annotations

import json
import os
import sys
import unicodedata
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent / "library_tools")]

import build_library as b  # noqa: E402
from helpers import blank_pdf  # noqa: E402
from litlib import settings  # noqa: E402

EXPECTED = "expected.json"   # next to the library: what the first computer had
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 20


def spelled(form, text):
    return unicodedata.normalize(form, text)


def open_library(folder):
    b.State.offline_requested = b.State.offline = True
    lib = b.Library(folder / "Library", folder / "Library" / "library_tools")
    lib.scan()
    return lib


def state(lib):
    """Everything of the papers that you would miss, with names in one spelling."""
    papers = {}
    for r in lib.records:
        papers[r["title"]] = {
            "key": r.get("key"), "state": r["state"], "tags": r["tags"], "projects": r["projects"], "starred": r["starred"],
            "note": lib.read_note(r)[0].strip(), "files": sorted(spelled("NFC", f"{f['folder']}/{f['name']}") for f in r["files"])}
    return {"papers": papers, "trash": sorted(t["name"] for t in lib.db["trash"]),
            "tree": sorted(spelled("NFC", p.relative_to(lib.root).as_posix()) for d in (lib.papers, lib.notes_dir, lib.trash_dir)
                           for p in d.rglob("*") if p.is_file())}


def make(folder, form="NFC"):
    """Fill a library; ``form`` is how this system writes accents in file names."""
    papers = folder / "Library" / "papers"
    names = ["Köln Gruppe/Schrödinger 1926.pdf", "Köln Gruppe/Notizen für später.pdf", "Été/Équations.pdf", "Ångström.pdf"]
    for n, name in enumerate(names):
        path = papers / spelled(form, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        blank_pdf(path, keywords=str(n))
    (folder / "Library" / "library_tools").mkdir()
    lib = open_library(folder)
    for r in list(lib.records):
        name = r["files"][0]["name"]
        title = spelled("NFC", name)[:-4]
        lib.edit_meta(r["id"], {"title": title, "authors": [{"given": "Erwin", "family": "Schrödinger"}], "year": 1926, "type": "journal-article"})
        lib.update(r["id"], {"tags": ["first"], "notes": f"Über {title}: α → β", "starred": name.startswith("S")})
    first = lib.find(next(r["id"] for r in lib.records if r["title"].startswith("Schr")))
    lib.edit_meta(first["id"], {"key": "Schrodinger1926cats"})
    image = lib.save_note_image(first["id"], PNG)
    lib.update(first["id"], {"notes": f"With a picture: ![]({image})"})
    lib.set_color("project", first["projects"][0] if first["projects"] else "Köln Gruppe", "#112233")
    lib.scan()
    lib._backup(lib.db_path.read_text(encoding="utf-8"), force=True)
    before, name = state(lib), lib.backups()[0]["name"]
    gone = next(r for r in lib.records if r["title"].startswith("Not"))
    f = gone["files"][0]
    lib.trash_file(gone["id"], f["sha1"], f["folder"], f["name"])
    for r in lib.records:
        lib.update(r["id"], {"tags": ["later"]})
    lib.scan()
    (folder / EXPECTED).write_text(json.dumps({"backup": name, "before": before, "now": state(lib)}, ensure_ascii=False), encoding="utf-8")


def check_open(folder):
    """Open it, go back to the backup, forward again, and take a PDF out of the trash."""
    expected = json.loads((folder / EXPECTED).read_text(encoding="utf-8"))
    said = []
    hear = said.append
    settings.listeners.append(hear)
    try:
        lib = open_library(folder)
    finally:
        settings.listeners.remove(hear)
    assert state(lib) == expected["now"]
    assert not [line for line in said if "is now called" in line or "!" in line or line.startswith("  + ")], said
    assert len(lib.folders()) == len({spelled("NFC", x) for x in lib.folders()}) == 2
    made = {x["name"] for x in lib.backups()}
    old = next(x for x in lib.backups() if x["name"] == expected["backup"])
    assert (old["papers"], old["newer"]) == (4, 0)
    lib.restore_backup(old["name"])
    lib.scan()
    back = state(lib)
    tags = {t: p["tags"] for t, p in back["papers"].items()}
    assert tags == {t: p["tags"] for t, p in expected["before"]["papers"].items()}
    assert back["tree"] == expected["now"]["tree"], "no file is renamed, moved or lost"
    assert back["trash"] == expected["now"]["trash"]
    for title, paper in expected["now"]["papers"].items():
        assert back["papers"][title]["files"] == paper["files"] and back["papers"][title]["note"] == paper["note"]
        assert back["papers"][title]["projects"] == paper["projects"]
    lib.restore_trash(lib.db["trash"][0]["file"])
    lib.scan()
    assert state(lib)["papers"] == expected["before"]["papers"], "as on the first computer at the time of the backup"
    lib.restore_backup([x["name"] for x in lib.backups() if x["name"] not in made][-1])   # what was there before going back
    lib.scan()
    assert {t: p["tags"] for t, p in state(lib)["papers"].items()} == {t: p["tags"] for t, p in expected["now"]["papers"].items()}
    assert state(lib)["tree"] == expected["before"]["tree"]


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")   # the letters of a Windows terminal
    what, where = sys.argv[1], Path(sys.argv[2])
    if what == "make":
        make(where, "NFD" if sys.platform == "darwin" else "NFC")   # as the programs of a Mac write names
    else:
        found = sorted(p.parent for p in where.rglob(EXPECTED))
        assert found, f"no library in {where}"
        for each in found:
            check_open(each)
            print(f"{each.name}: fine under {sys.platform}")
