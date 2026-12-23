"""Is a PDF the newest version? The arXiv version printed on it, newer versions on arXiv,
and published papers kept only as their arXiv version."""
import json

import pytest

import build_library as b
from litlib.settings import today
from helpers import text_pdf
from litlib import metadata
from litlib.library import versions as versions_mod
from litlib.pdfs import arxiv_version, find_ids

STAMP = "arXiv:2101.00001v1 [quant-ph] 4 Jan 2021"


def test_version_printed_on_the_pdf():
    assert arxiv_version("Intro ... " + STAMP) == 1
    assert arxiv_version("arXiv:2101.00001v12 [cond-mat]", "2101.00001") == 12
    assert arxiv_version("see arXiv:1999.12345v4 for details. " + STAMP, "2101.00001") == 1, "a cited paper does not count"
    assert arxiv_version("arXiv:2101.00001 [quant-ph]") == 0
    assert arxiv_version("") == 0
    # stamps as text extraction returns them from real arXiv PDFs (checked Dec 2026)
    for stamp, v in (("arXiv:2010.11929v2 [cs.CV] 3 Jun 2021", 2), ("arXiv:1512.03385v1 [cs.CV] 10 Dec 2015", 1),
                     ("arXiv:1801.00862v3 [quant-ph] 31 Jul 2018", 3)):
        assert arxiv_version("Abstract text ... " + stamp + " more text") == v


def test_find_ids_keeps_the_version():
    info = {"text": "Title\n" + STAMP, "doi": "", "subject": "", "title": ""}
    ids = find_ids("paper.pdf", info)
    assert ids["arxiv"] == "2101.00001" and ids["arxiv_v"] == 1 and ids["version"] == "arxiv"
    ids = find_ids("2101.00001v3.pdf", {"text": "", "doi": "", "subject": "", "title": ""})
    assert ids["arxiv_v"] == 3


def test_arxiv_api_gives_the_newest_version(monkeypatch):
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">'
            '<entry><id>http://arxiv.org/abs/2101.00001v3</id><title>T</title><summary>S</summary>'
            '<published>2021-01-04T00:00:00Z</published><author><name>A. Smith</name></author></entry></feed>')
    monkeypatch.setattr(metadata, "http_get", lambda url, host_gap=0: atom)
    entry = metadata.arxiv_lookup("2101.00001")
    assert entry["arxiv"] == "2101.00001" and entry["arxiv_version"] == 3


@pytest.fixture
def arxiv_paper(library, fake_meta, scan):
    """A published paper whose only PDF is arXiv v1 (its cached text carries the stamp)."""
    fake_meta.papers["10.1/pub"] = ("Smith", 2021, "Published spin paper")
    text_pdf(library / "papers" / "p.pdf", [["Published spin paper", STAMP]], subject="10.1/pub")
    lib = scan()
    rec = lib.records[0]
    rec["arxiv"] = "2101.00001"
    f = rec["files"][0]
    f["version"] = "arxiv"
    f.pop("arxiv_v", None)
    lib.save()
    return lib


def test_version_read_from_cached_text(arxiv_paper):
    lib = arxiv_paper
    assert lib._file_versions()
    assert lib.records[0]["files"][0]["arxiv_v"] == 1
    assert not lib._file_versions(), "read once"
    info = lib.version_info(lib.records[0])
    assert info == {"have": 1, "latest": 0, "newer": False, "arxiv_only": True}


def test_newer_version_found_many_papers_per_request(arxiv_paper, monkeypatch):
    lib = arxiv_paper
    lib._file_versions()
    asked = []

    def fake_entries(params, **how):
        asked.append(params)
        return [{"arxiv": "2101.00001", "arxiv_version": 3}]

    monkeypatch.setattr(versions_mod, "arxiv_entries", fake_entries)
    lib._check_versions()
    rec = lib.records[0]
    assert asked == [{"id_list": "2101.00001", "max_results": 1}]
    assert rec["arxiv_latest"] == 3 and rec["versions_checked"] == today()
    assert lib.version_info(rec)["newer"]
    row = next(r for r in lib.rows()["papers"] if r["id"] == rec["id"])
    assert row["versions"]["newer"] and row["files"][0]["arxiv_v"] == 1
    lib._check_versions()
    assert len(asked) == 1, "not asked again before RECHECK_DAYS"


def test_no_check_offline_or_for_a_published_pdf(arxiv_paper, monkeypatch):
    lib = arxiv_paper
    monkeypatch.setattr(versions_mod, "arxiv_entries", lambda params, **how: pytest.fail("must not ask"))
    monkeypatch.setattr(b.State, "offline", True)
    lib._check_versions()
    monkeypatch.setattr(b.State, "offline", False)
    lib.records[0]["files"][0]["version"] = "published"
    lib._check_versions()
    rec = {**lib.records[0], "arxiv_latest": 5}
    assert not lib.version_info(rec)["newer"] and not lib.version_info(rec)["arxiv_only"]


# ---------- on the page ----------

@pytest.mark.browser
def test_badges_and_notes(demo_library, start_app, open_page):
    db_path = demo_library / "library_tools" / "library.json"
    db = json.loads(db_path.read_text(encoding="utf-8"))
    papers = [r for r in db["papers"] if r.get("published") and r.get("files")]
    old, kept = papers[0], papers[1]
    for rec, v, latest in ((old, 1, 3), (kept, 2, 2)):
        rec["arxiv"] = rec.get("arxiv") or "2101.0000" + str(v)
        rec["arxiv_latest"] = latest
        rec["versions_checked"] = today()
        rec["files"][0].update(version="arxiv", arxiv_v=v)
    db_path.write_text(json.dumps(db, indent=2), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page
    row = page.locator("tr.paper", has_text=old["title"][:30])
    assert row.locator(".badge", has_text="newer arXiv v3").count() == 1
    row.locator("text=Details").first.click()
    details = page.locator("tr.details")
    assert "your PDF is v1" in details.inner_text()
    assert details.locator(".badge", has_text="arXiv v1 (older)").count() == 1
    assert details.locator("button", has_text="Get v3").count() == 1
    details.locator("label", has_text="and move v1 to the trash").locator("input").check()
    with page.expect_request("**/api/job") as sent:
        details.locator("button", has_text="Get v3").click()
    assert sent.value.post_data_json["replaces"] == old["files"][0]["sha1"]
    other = page.locator("tr.paper", has_text=kept["title"][:30])
    assert other.locator(".badge", has_text="arXiv PDF").count() == 1
    assert other.locator(".badge", has_text="newer arXiv").count() == 0
    assert not ui.errors
