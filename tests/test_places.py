"""The last page and zoom of each PDF, kept in places.json."""
import json

import pytest

import build_library as b
from litlib.library import places
from helpers import blank_pdf
from litlib.library.places import clean_place


@pytest.fixture
def lib(library, fake_meta):
    blank_pdf(library / "papers" / "a.pdf")
    out = b.Library(library, library / "library_tools")
    out.scan()
    return out


def test_place_is_kept_and_read_back(lib):
    rid = lib.records[0]["id"]
    assert lib.place(rid, "pdf1") is None
    lib.set_place(rid, "pdf1", {"page": 3, "top": 700.4, "left": 0, "scale": "page-width", "junk": 1})
    again = b.Library(lib.root, lib.tools)
    assert again.place(rid, "pdf1") == {"page": 3, "top": 700, "left": 0, "scale": "page-width"}
    assert again.place(rid, "another file") is None


def test_when_a_paper_was_read_last(lib, monkeypatch):
    rec = lib.records[0]
    row = lambda: lib.rows()["papers"][0]["read"]  # noqa: E731
    assert row() is None
    for now, pdf, place in (("2026-12-20 09:00", "pdf1", {"page": 3, "pages": 12}), ("2026-12-24 16:40", "pdf2", {"page": 5}),
                            ("2026-12-24 18:05", "pdf1", {"page": 3, "pages": 12})):   # opened again, left at the same page
        monkeypatch.setattr(places.time, "strftime", lambda f, now=now: now)
        lib.set_place(rec["id"], pdf, place)
        assert row() == {"at": now, "page": place["page"], "pages": place.get("pages", 0)}
    assert '"read": ' not in lib.page("static"), "library.html can be shared"


def test_places_of_removed_papers_go(lib):
    rid = lib.records[0]["id"]
    path = lib.tools / "places.json"
    path.write_text(json.dumps({"gone": {"x": {"page": 1}}}), encoding="utf-8")
    lib.set_place(rid, "pdf1", {"page": 2})
    assert list(json.loads(path.read_text(encoding="utf-8"))) == [rid]


def test_damaged_file_is_no_obstacle(lib):
    rid = lib.records[0]["id"]
    (lib.tools / "places.json").write_text("{oops", encoding="utf-8")
    assert lib.place(rid, "pdf1") is None
    lib.set_place(rid, "pdf1", {"page": 2})
    assert lib.place(rid, "pdf1")["page"] == 2


@pytest.mark.parametrize("bad", [None, {}, {"page": 0}, {"page": "x"}, {"page": 1, "top": "nan"},
                                 {"page": 1, "scale": "<b>"}])
def test_nonsense_is_refused(lib, bad):
    assert clean_place(bad or {}) is None
    with pytest.raises(ValueError):
        lib.set_place(lib.records[0]["id"], "pdf1", bad)
    with pytest.raises(ValueError):
        lib.set_place("unknown", "pdf1", {"page": 1})
