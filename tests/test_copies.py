"""Several PDFs of one paper: the best copy comes first and gets the plain name, copies can
be told apart, and an old version can make way for the new one.

Found by the simulated test users: the old v1 got the plain name and opened first while the
copy with their highlights was called ``_arXiv``, and Duplicates did not say which was which.
"""
import json
import shutil

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Highlight, Text
from pypdf.generic import ArrayObject, FloatObject

import litlib.settings as settings
from helpers import blank_pdf, text_pdf
from litlib.library.copies import copy_suffix, has_annotations
from litlib.pdfs import count_annotations

DOI = "10.1234/abc"
PAPER = {DOI: ("Smith", 2021, "Published spin paper")}
STEM = "Smith2021_Published_Spin_Paper"


def annotate(path):
    """Add a highlight and a comment, as another PDF program does."""
    writer, reader = PdfWriter(), PdfReader(path)
    writer.append(reader)
    writer.add_metadata(dict(reader.metadata or {}))   # append() leaves it out
    quad = ArrayObject([FloatObject(v) for v in (10, 30, 60, 30, 10, 20, 60, 20)])
    writer.add_annotation(0, Highlight(rect=(10, 20, 60, 30), quad_points=quad))
    writer.add_annotation(0, Text(text="check", rect=(70, 20, 80, 30)))
    with open(path, "wb") as fh:
        writer.write(fh)
    return path


@pytest.fixture
def versions(monkeypatch, fake_meta):
    """Files named v<n>... are arXiv version n; others are the journal's PDF."""
    fake_meta.papers.update(PAPER)
    fake = fake_meta.find_ids

    def find_ids(name, info):
        ids = fake(name, info)
        key = info["title"] if info["title"].startswith("v") else ""
        return {**ids, "version": "arxiv", "arxiv_v": int(key[1:])} if key else ids
    monkeypatch.setattr("litlib.library.scanning.find_ids", find_ids)


def version_pdf(path, v):
    """A PDF of the paper, as arXiv version ``v``."""
    writer = PdfWriter()
    writer.append(PdfReader(blank_pdf(path, DOI)))
    writer.add_metadata({"/Title": f"v{v}", "/Subject": DOI})
    with open(path, "wb") as fh:
        writer.write(fh)
    return path


def names(lib):
    return [f["name"] for f in lib.records[0]["files"]]


def test_count_annotations(tmp_path):
    path = blank_pdf(tmp_path / "a.pdf")
    assert count_annotations(path) == 0
    assert count_annotations(annotate(path)) == 2
    (tmp_path / "b.pdf").write_text("<html>")
    assert count_annotations(tmp_path / "b.pdf") == 0


def test_newest_arxiv_version_gets_the_plain_name(library, versions, scan):
    version_pdf(library / "papers" / "a.pdf", 1)
    version_pdf(library / "papers" / "b.pdf", 3)
    lib = scan()
    assert names(lib) == [f"{STEM}.pdf", f"{STEM}_v1.pdf"]
    assert [f["arxiv_v"] for f in lib.records[0]["files"]] == [3, 1]
    assert names(scan()) == names(lib), "a second scan changes nothing"


def test_annotated_copy_comes_first(library, versions, scan):
    annotate(version_pdf(library / "papers" / "z mine.pdf", 1))
    version_pdf(library / "papers" / "b.pdf", 3)
    lib = scan()
    first = lib.records[0]["files"][0]
    assert first["name"] == f"{STEM}.pdf" and first["arxiv_v"] == 1 and has_annotations(first)
    assert names(lib)[1] == f"{STEM}_v3.pdf"
    row = lib.rows()["papers"][0]
    assert [f["marks"] for f in row["files"]] == [2, 0]
    assert row["files"][0]["size"] and row["files"][0]["mtime"]


def test_old_names_are_corrected(library, versions, scan):
    """A library from before: v1 has the plain name, the newer one is called _arXiv."""
    version_pdf(library / "papers" / f"{STEM}.pdf", 1)
    version_pdf(library / "papers" / f"{STEM}_arXiv.pdf", 2)
    lib = scan()
    assert [f["arxiv_v"] for f in lib.records[0]["files"]] == [2, 1]
    assert names(lib) == [f"{STEM}.pdf", f"{STEM}_v1.pdf"]


def test_names_you_chose_are_kept(library, versions, scan):
    version_pdf(library / "papers" / "a.pdf", 1)
    lib = scan()
    (library / "papers" / names(lib)[0]).rename(library / "papers" / "My copy.pdf")
    version_pdf(library / "papers" / "b.pdf", 2)
    assert names(scan()) == [f"{STEM}.pdf", "My copy.pdf"]


def test_suffixes():
    ax1, ax2, ax2b = ({"version": "arxiv", "arxiv_v": v} for v in (1, 2, 2))
    pub, unknown = {"version": "published"}, {"version": "unknown"}
    assert copy_suffix(ax1, ax2, [ax2, ax1], 2) == "_v1"
    assert copy_suffix(ax2b, ax2, [ax2, ax2b], 2) == "_2"
    assert copy_suffix(ax2, pub, [pub, ax2], 2) == "_arXiv"
    assert copy_suffix(ax1, pub, [pub, ax2, ax1], 3) == "_arXiv_v1"
    assert copy_suffix(pub, ax2, [ax2, pub], 2) == "_Journal"
    assert copy_suffix(unknown, pub, [pub, unknown], 2) == "_2"


@pytest.mark.parametrize("marked", [False, True])
def test_get_new_version_in_place_of_the_old(library, versions, scan, monkeypatch, marked):
    path = version_pdf(library / "papers" / "a.pdf", 1)
    if marked:
        annotate(path)
    lib = scan()
    rec = lib.records[0]
    rec["arxiv"] = "2101.00001"
    monkeypatch.setattr("litlib.library.adding.download_arxiv_pdf", lambda ax, dest: text_pdf(
        dest, [["Published spin paper", "arXiv:2101.00001v3 [quant-ph] 4 Jan 2021"]]))
    job = {"notice": ""}
    monkeypatch.setattr(settings._job_local, "job", job, raising=False)
    lib.get_pdf(rec["id"], replaces=rec["files"][0]["sha1"])
    if marked:
        assert "has annotations" in job["notice"] and not lib.db["trash"]
        assert names(lib) == [f"{STEM}.pdf", f"{STEM}_v3.pdf"]
    else:
        assert names(lib) == [f"{STEM}.pdf"] and rec["files"][0]["arxiv_v"] == 3
        assert len(lib.db["trash"]) == 1 and rec["state"] == "ok"


@pytest.mark.parametrize("known", [False, True])
def test_damaged_label_goes_once_the_file_is_replaced(library, fake_meta, scan, known):
    fake_meta.papers.update(PAPER)
    path = library / "papers" / "paper.pdf"
    path.write_text("<!DOCTYPE html><html>Just a moment...</html>")
    lib = scan()
    rec = lib.records[0]
    assert rec["files"][0]["damaged"]
    if known:
        lib.update(rec["id"], {"doi": DOI})
    path = library / "papers" / lib.records[0]["files"][0]["name"]
    blank_pdf(path, DOI)
    lib = scan()
    assert len(lib.records) == 1 and "damaged" not in lib.records[0]["files"][0]
    assert lib.records[0]["state"] == "ok" and lib.records[0]["key"] == "Smith2021"


def test_moved_and_renamed_outside_the_app(library, fake_meta, scan):
    """Found again at the next start, not listed as gone."""
    fake_meta.papers.update(PAPER)
    blank_pdf(library / "papers" / "open" / "a.pdf", DOI)
    lib = scan()
    (library / "papers" / "talk").mkdir()
    shutil.move(library / "papers" / "open" / names(lib)[0], library / "papers" / "talk" / "mine.pdf")
    lib = scan()
    rec, = lib.records
    assert rec["state"] == "ok" and (rec["files"][0]["folder"], names(lib)[0]) == ("talk", "mine.pdf")


# ---------- on the page ----------

@pytest.mark.browser
def test_duplicates_tell_copies_apart(demo_library, start_app, open_page):
    folder = demo_library / "papers" / "spin-dynamics"
    old = next(folder.glob("Example2024_Diffusive*.pdf"))
    annotate(shutil.copy(old, folder / "old copy.pdf"))
    db_path = demo_library / "library_tools" / "library.json"
    from litlib.pdfs import file_sha1
    db = json.loads(db_path.read_text(encoding="utf-8"))
    rec = next(r for r in db["papers"] if r.get("key") == "Example2024")
    rec["files"][0].update(version="arxiv", arxiv_v=2)
    st = (folder / "old copy.pdf").stat()
    rec["files"].append({"name": "old copy.pdf", "folder": "spin-dynamics", "size": st.st_size,
                         "mtime": int(st.st_mtime), "sha1": file_sha1(folder / "old copy.pdf"),
                         "version": "arxiv", "arxiv_v": 1})
    db_path.write_text(json.dumps(db), encoding="utf-8")
    ui = open_page(start_app(demo_library))
    page = ui.page
    page.locator(".tab", has_text="Duplicates").click()
    copies = page.locator(".card .file")
    first, second = copies.nth(0).inner_text(), copies.nth(1).inner_text()
    assert "opens first" in first and "has annotations (2)" in first and "arXiv v1" in first
    assert "opens first" not in second and "annotations" not in second and "arXiv v2" in second
    assert "kB" in first or "MB" in first
    ui.accept_dialogs = False
    copies.nth(0).locator("button", has_text="Move to trash").click()
    copies.nth(1).locator("button", has_text="Move to trash").click()
    page.wait_for_timeout(300)
    assert "This copy has 2 annotations" in ui.dialogs[0] and "papers/spin-dynamics/" in ui.dialogs[0]
    assert "annotation" not in ui.dialogs[1]
    assert not ui.errors
