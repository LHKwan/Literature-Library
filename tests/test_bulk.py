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


# ---------- the New tab (inbox) ----------

def row(lib, rid):
    return next(r for r in lib.rows()["papers"] if r["id"] == rid)


def test_first_scan_fills_no_inbox(lib):
    """A whole library found at once is not a pile of new papers."""
    assert not any(r.get("inbox") for r in lib.records)


@pytest.fixture
def new_paper(lib, library, fake_meta, scan):
    """``lib`` after a later scan found one more paper; returns (lib, its id)."""
    fake_meta.papers["10.1/d"] = ("Green", 2021, "Later download")
    blank_pdf(library / "papers" / "later.pdf", "10.1/d")
    lib = scan()
    rec = next(r for r in lib.records if r.get("doi") == "10.1/d")
    return lib, rec["id"]


def test_later_scan_puts_paper_in_inbox(new_paper):
    lib, rid = new_paper
    assert row(lib, rid)["new"] is True
    assert [r["id"] for r in lib.rows()["papers"] if r["new"]] == [rid]
    assert saved(lib)[rid]["inbox"] is True


def test_topic_takes_paper_out_of_inbox(new_paper):
    lib, rid = new_paper
    lib.update(rid, {"tags": ["later"]})
    assert row(lib, rid)["new"] is False and "inbox" not in saved(lib)[rid]
    lib.update(rid, {"tags": []})
    assert row(lib, rid)["new"] is False, "removing the topic again does not bring it back"


def test_status_or_star_keeps_paper_in_inbox(new_paper):
    lib, rid = new_paper
    lib.update(rid, {"reading_status": "next", "starred": True})
    assert row(lib, rid)["new"] is True


def test_done_and_back(new_paper):
    lib, rid = new_paper
    assert lib.update_many([rid], {"inbox": False}) == {"changed": 1}
    assert row(lib, rid)["new"] is False and "inbox" not in saved(lib)[rid]
    assert lib.update_many([rid], {"inbox": False}) == {"changed": 0}
    assert lib.update_many([rid], {"inbox": True}) == {"changed": 1}
    assert row(lib, rid)["new"] is True
    tagged = ids(lib)[0]  # has topic "Spin": cannot be put back
    assert lib.update_many([tagged], {"inbox": True}) == {"changed": 0}


def test_bulk_topic_takes_papers_out_of_inbox(new_paper):
    lib, rid = new_paper
    assert lib.update_many([rid], {"add_tags": ["x"]}) == {"changed": 1}
    assert row(lib, rid)["new"] is False


def test_removed_paper_is_not_new(new_paper, library, scan):
    lib, rid = new_paper
    pdf = library / "papers" / lib.find(rid)["files"][0]["name"]
    pdf.unlink()
    lib = scan()
    assert lib.find(rid)["state"] == "missing" and row(lib, rid)["new"] is False


def test_old_records_are_not_new(lib):
    """Records from before the New tab have no ``inbox`` field."""
    assert not any(r["new"] for r in lib.rows()["papers"])


def test_first_pdf_scan_after_link_only_entries_fills_no_inbox(library, fake_meta, scan):
    """Papers added by link before the first scan do not make that scan's PDFs "new"."""
    lib = scan()  # empty papers folder
    lib.records.append(b.new_record(link_only=True, url="https://example.org", title="Linked"))
    lib.save()
    fake_meta.papers.update(PAPERS)
    for i, doi in enumerate(PAPERS):
        blank_pdf(library / "papers" / f"{i}.pdf", doi)
    lib = scan()
    assert len(lib.records) == 4
    assert [r["title"] for r in lib.records if r.get("inbox")] == ["Linked"], "only the link stays new"
    assert saved_db(lib)["scanned"] is True


def test_link_only_entries_stay_new_across_restarts(library, scan):
    """Without any PDF, every start's scan is a "first scan": it must keep added links new."""
    lib = scan()
    lib.records.append(b.new_record(link_only=True, url="https://example.org", title="Linked"))
    lib.save()
    lib = scan()
    lib = scan()
    assert lib.records[0].get("inbox") is True and not lib.db.get("scanned")


def test_failed_first_scan_leaves_no_inbox(library, fake_meta, scan, monkeypatch):
    fake_meta.papers.update(PAPERS)
    for i, doi in enumerate(PAPERS):
        blank_pdf(library / "papers" / f"{i}.pdf", doi)
    lib = b.Library(library, library / "library_tools")
    real = lib._identify

    def half_way(new):  # records are added, then something goes wrong
        real(new)
        raise RuntimeError("boom")
    monkeypatch.setattr(lib, "_identify", half_way)
    with pytest.raises(RuntimeError):
        lib.scan()
    assert lib.records and not lib.db.get("scanned")
    monkeypatch.setattr(lib, "_identify", real)
    lib.scan()
    assert not any(r.get("inbox") for r in lib.records), "the retry is still the first scan"


def test_old_library_counts_as_scanned(lib):
    """A library.json from before the flag: later scans fill the inbox."""
    db = saved_db(lib)
    db.pop("scanned", None)
    lib.db_path.write_text(json.dumps(db), encoding="utf-8")
    again = b.Library(lib.root, lib.tools)
    assert again.db["scanned"] is True


def saved_db(lib):
    return json.loads(lib.db_path.read_text(encoding="utf-8"))


def test_added_pdf_before_first_scan_does_not_start_inbox(library, fake_meta, scan):
    """A paper added with its PDF before any scan: the first folder scan still fills no inbox."""
    lib = scan()  # empty folder
    fake_meta.papers["10.1/a"] = PAPERS["10.1/a"]
    blank_pdf(library / "papers" / "added.pdf", "10.1/a")
    rec = b.new_record(title="Added", files=[])
    lib.records.append(rec)
    lib.save()
    again = b.Library(library, library / "library_tools")
    assert again.db["scanned"] is False, "a record alone is no proof of a scan"
    lib = scan()  # finds the PDF nobody knew: this is the first real scan
    assert lib.db["scanned"] is True
    fake_meta.papers["10.1/b"] = PAPERS["10.1/b"]
    blank_pdf(library / "papers" / "later.pdf", "10.1/b")
    lib = scan()
    new = [r.get("doi") for r in lib.records if r.get("inbox") and r["title"] != "Added"]
    assert new == ["10.1/b"], "the first scan's PDF is not new; the later one is"
