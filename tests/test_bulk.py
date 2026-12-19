"""Changing several papers at once: ``Library.update_many`` and ``/api/update_many``."""
import json

import pytest

import build_library as b
from helpers import blank_pdf

PAPERS = {"10.1/a": ("Smith", 2020, "Quantum dynamics of spin chains"),
          "10.1/b": ("Jones", 2019, "Classical limits"),
          "10.1/c": ("Brown", 2018, "Open systems")}


@pytest.fixture
def lib(library, fake_meta, scan):
    """A library of three identified papers, all with topic "Spin"."""
    fake_meta.papers.update(PAPERS)
    for i, doi in enumerate(PAPERS):
        blank_pdf(library / "papers" / f"{i}.pdf", doi)
    lib = scan()
    for rec in lib.records:
        lib.update(rec["id"], {"tags": ["Spin"]})
    return lib


def ids(lib):
    return [r["id"] for r in lib.records]


def saved(lib):
    """Records as written to library.json, by id."""
    return {r["id"]: r for r in json.loads(lib.db_path.read_text(encoding="utf-8"))["papers"]}


def count_saves(lib, monkeypatch):
    calls = []
    real = lib.save
    monkeypatch.setattr(lib, "save", lambda *a, **k: (calls.append(1), real(*a, **k)))
    return calls


def test_add_and_remove_topics_and_status(lib, monkeypatch):
    saves = count_saves(lib, monkeypatch)
    out = lib.update_many(ids(lib)[:2], {"add_tags": ["new topic", "Spin"], "remove_tags": ["spin"],
                                         "reading_status": "next", "starred": True})
    assert out == {"changed": 2}
    assert len(saves) == 1, "one save for all papers"
    on_disk = saved(lib)
    for rid in ids(lib)[:2]:
        rec = on_disk[rid]
        # removal ignores case; spaces in a topic become dashes, as for one paper
        # removing happens first, so a topic both removed and added stays
        assert rec["tags"] == ["new-topic", "Spin"]
        assert rec["reading_status"] == "next" and rec["starred"] is True
    third = on_disk[ids(lib)[2]]
    assert third["tags"] == ["Spin"] and not third.get("reading_status") and not third.get("starred")


def test_remove_ignores_case(lib):
    lib.update_many(ids(lib), {"remove_tags": ["SPIN"]})
    assert all(r["tags"] == [] for r in lib.records)


def test_adding_existing_topic_in_other_case_keeps_one(lib):
    out = lib.update_many(ids(lib), {"add_tags": ["spin"]})
    assert out == {"changed": 0}
    assert all(r["tags"] == ["Spin"] for r in lib.records)


def test_no_change_means_no_save(lib, monkeypatch):
    saves = count_saves(lib, monkeypatch)
    assert lib.update_many(ids(lib), {"remove_tags": ["absent"]}) == {"changed": 0}
    assert saves == []


def test_clear_status(lib):
    lib.update_many(ids(lib), {"reading_status": "read"})
    assert lib.update_many(ids(lib), {"reading_status": ""}) == {"changed": 3}
    assert all(r["reading_status"] == "" for r in lib.records)


def test_duplicate_ids_count_once(lib):
    rid = ids(lib)[0]
    assert lib.update_many([rid, rid, rid], {"starred": True}) == {"changed": 1}


def test_key_accepted_like_id(lib):
    rec = lib.records[0]
    assert lib.update_many([rec["key"]], {"starred": True}) == {"changed": 1}
    assert rec["starred"]


@pytest.mark.parametrize("bad_ids, changes", [
    (None, {"starred": True}),
    ([], {"starred": True}),
    ("abc", {"starred": True}),
    ([1, 2], {"starred": True}),
    ("ALL", {}),
    ("ALL", None),
    ("ALL", {"notes": "x"}),            # only topics, status and star in bulk
    ("ALL", {"doi": "10.1/x"}),
    ("ALL", {"reading_status": "done"}),
    ("ALL", {"starred": "false"}),      # a string would be truthy: refuse it
    ("ALL", {"add_tags": "a,b"}),
    ("ALL", {"remove_tags": [1]}),
])
def test_bad_requests_change_nothing(lib, monkeypatch, bad_ids, changes):
    saves = count_saves(lib, monkeypatch)
    before = json.dumps(lib.records, sort_keys=True)
    with pytest.raises(ValueError):
        lib.update_many(ids(lib) if bad_ids == "ALL" else bad_ids, changes)
    assert json.dumps(lib.records, sort_keys=True) == before and saves == []


def test_unknown_id_changes_nothing(lib, monkeypatch):
    """A paper removed in another tab: none of the others is changed either."""
    saves = count_saves(lib, monkeypatch)
    with pytest.raises(ValueError, match="reload"):
        lib.update_many([ids(lib)[0], "nope"], {"starred": True})
    assert not lib.records[0].get("starred") and saves == []


def test_bib_file_follows(lib):
    """The .bib and page are rewritten on save, as for a single edit."""
    lib.update_many(ids(lib), {"add_tags": ["bulk-topic"]})
    page = (lib.root / "library.html").read_text(encoding="utf-8")
    assert "bulk-topic" in page


# ---------- through the web server ----------

@pytest.fixture
def app(demo_library, start_app):
    return start_app(demo_library)


def papers(app):
    return {p["key"]: p for p in app.call("/api/library")[1]["papers"]}


def test_api_update_many(app):
    before = papers(app)
    pick = [before["Mock2022"]["id"], before["Instance2021"]["id"]]
    status, out = app.call("/api/update_many", {"ids": pick, "changes": {
        "add_tags": ["bulk"], "remove_tags": ["reviews"], "reading_status": "reading"}})
    assert status == 200 and out == {"ok": True, "changed": 2}
    after = papers(app)
    assert after["Mock2022"]["tags"] == ["phase-space-methods", "bulk"]
    assert after["Instance2021"]["tags"] == ["open-systems", "bulk"]
    assert {after[k]["reading_status"] for k in ("Mock2022", "Instance2021")} == {"reading"}
    assert after["Dummy2025"]["tags"] == before["Dummy2025"]["tags"], "others untouched"


@pytest.mark.parametrize("body", [
    {"ids": ["615e7b92"], "changes": {"reading_status": "bogus"}},
    {"ids": ["615e7b92", "missing-id"], "changes": {"starred": True}},
    {"ids": [], "changes": {"starred": True}},
    {"changes": {"starred": True}},
    {"ids": ["615e7b92"]},
])
def test_api_update_many_refused(app, body):
    before = papers(app)
    status, out = app.call("/api/update_many", body)
    assert status == 400 and out.get("error")
    assert papers(app) == before
