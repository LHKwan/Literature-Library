"""Rescanning the papers folder: renaming never loses a file.

Found by the simulated test users: two byte-identical copies of one paper in the same folder
(the same PDF downloaded twice) made a rescan crash with "[Errno 2] ... .renaming_...pdf", and
one copy was gone from the disk.
"""
import shutil

from helpers import blank_pdf

PAPERS = {"10.1/a": ("Smith", 2020, "Quantum dynamics of spin chains"),
          "10.1/b": ("Jones", 2019, "Classical limits of spin chains")}


def pdfs(folder):
    return sorted(p.name for p in folder.rglob("*.pdf"))


def test_two_identical_copies_in_one_folder_both_kept(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    papers = library / "papers"
    blank_pdf(papers / "paper.pdf", "10.1/a")
    shutil.copy(papers / "paper.pdf", papers / "Download (1).pdf")
    blank_pdf(papers / "other.pdf", "10.1/b")          # renamed in the same scan
    lib = scan()
    names = pdfs(papers)
    assert len(names) == 3, names
    assert not [n for n in names if n.startswith(".renaming")]
    assert "Jones2019_Classical_Limits_Spin_Chains.pdf" in names
    rec = next(r for r in lib.records if r.get("doi") == "10.1/a")
    assert len(rec["files"]) == 2
    assert all((papers / f["folder"] / f["name"]).is_file() for f in rec["files"])


def test_identical_copies_added_later(library, fake_meta, scan):
    """The second copy arrives in a later rescan, as when a paper is downloaded again."""
    fake_meta.papers.update(PAPERS)
    papers = library / "papers"
    blank_pdf(papers / "paper.pdf", "10.1/a")
    scan()
    first = pdfs(papers)
    shutil.copy(papers / first[0], papers / "PhysRev.pdf")
    shutil.copy(papers / first[0], papers / "PhysRev (2).pdf")
    lib = scan()
    names = pdfs(papers)
    assert len(names) == 3, names
    assert not [n for n in names if n.startswith(".renaming")]
    rec = lib.records[0]
    assert all((papers / f["folder"] / f["name"]).is_file() for f in rec["files"])


def test_rescan_twice_changes_nothing(library, fake_meta, scan):
    fake_meta.papers.update(PAPERS)
    papers = library / "papers"
    blank_pdf(papers / "paper.pdf", "10.1/a")
    shutil.copy(papers / "paper.pdf", papers / "copy.pdf")
    scan()
    once = pdfs(papers)
    scan()
    assert pdfs(papers) == once


def test_look_it_up_with_both_boxes_empty_keeps_the_identifiers(library, fake_meta, scan):
    """Found by a test user: a cited paper lost its DOI and arXiv ID and became a bare @misc.
    Emptying both identifiers is refused instead."""
    import pytest
    fake_meta.papers.update(PAPERS)
    blank_pdf(library / "papers" / "paper.pdf", "10.1/a")
    lib = scan()
    rec = lib.records[0]
    with pytest.raises(ValueError, match="DOI or an arXiv ID"):
        lib.update(rec["id"], {"doi": "", "arxiv": " "})
    assert lib.records[0]["doi"] == "10.1/a"
    lib.update(rec["id"], {"notes": "fine"})      # other edits still work


def test_adding_a_paper_already_in_the_library_downloads_nothing(library, fake_meta, scan, monkeypatch):
    """Found by a test user: + Add paper with a paper they had already saved a second copy."""
    fake_meta.papers["10.1234/abc"] = ("Smith", 2020, "Quantum dynamics of spin chains")
    blank_pdf(library / "papers" / "paper.pdf", "10.1234/abc")
    lib = scan()
    lib.records[0]["arxiv"] = "1234.56789"
    calls = []
    monkeypatch.setattr("litlib.library.adding.download_arxiv_pdf", lambda *a, **k: calls.append(a))
    key = lib.add("10.1234/abc", pdf=True, tags=["spin-chains"])
    assert key == lib.records[0]["key"]
    assert not calls, "no second copy downloaded"
    assert "spin-chains" in lib.records[0]["tags"], "the topic is still added"
    assert len(pdfs(library / "papers")) == 1
