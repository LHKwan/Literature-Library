"""Projects: names as typed, and renaming one."""
import pytest

import build_library as b
from helpers import blank_pdf


@pytest.fixture
def lib(library, fake_meta):
    fake_meta.papers.update({"10.1/a": ("Aa", 2001, "First"), "10.1/b": ("Bb", 2002, "Second")})
    blank_pdf(library / "papers" / "open systems" / "sub" / "a.pdf", doi="10.1/a")
    blank_pdf(library / "papers" / "b.pdf", doi="10.1/b")
    out = b.Library(library, library / "library_tools")
    out.scan()
    return out


def rec(lib, title):
    return next(r for r in lib.records if r["title"] == title)


def test_names_keep_their_spaces(lib):
    lib.update(rec(lib, "Second")["id"], {"projects": [" open  systems ", "Open Systems"], "tags": ["open systems"]})
    assert rec(lib, "Second")["projects"] == ["open systems"], "the same name as the folder's"
    assert rec(lib, "Second")["tags"] == ["open-systems"]


def test_rename(lib):
    first, second = rec(lib, "First"), rec(lib, "Second")
    lib.update(second["id"], {"projects": ["open systems", "other"]})
    lib.set_color("project", "open systems", "#112233")
    lib.keep_both(first["id"])
    assert lib.rename_project("open systems", "Lindblad") == "Lindblad"
    f = first["files"][0]
    assert f["folder"] == "Lindblad/sub" and (lib.papers / "Lindblad" / "sub" / f["name"]).is_file()
    assert first["keep_both"] == [f"{f['sha1']}:Lindblad/sub"]
    assert second["projects"] == ["Lindblad", "other"]
    again = b.Library(lib.root, lib.tools)
    again.scan()
    assert rec(again, "First")["files"][0]["folder"] == "Lindblad/sub" and len(again.records) == 2
    assert again.db["colors"] == {"project:Lindblad": "#112233"}
    assert again.folders() == ["Lindblad", "Lindblad/sub"]


def test_rename_capitals_only(lib):
    lib.rename_project("open systems", "Open Systems")
    assert lib.folders()[0] == "Open Systems"


@pytest.mark.parametrize("new", ["", "a/b", "..", "x:y", "CON", "nul.txt", "end.", "one, two", "OTHER"])
def test_refused_names_change_nothing(lib, new):
    lib.update(rec(lib, "Second")["id"], {"projects": ["other"]})
    with pytest.raises(ValueError):
        lib.rename_project("open systems", new)
    assert lib.folders()[0] == "open systems" and rec(lib, "First")["files"][0]["folder"] == "open systems/sub"


def test_unknown_project(lib):
    for name in ("nothing", "", "..", "open systems/sub"):
        with pytest.raises(ValueError):
            lib.rename_project(name, "new")
