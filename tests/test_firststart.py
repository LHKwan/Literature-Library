"""First start and file names: asked once before renaming, names you give PDFs are kept."""
import pytest

import build_library as b
from helpers import blank_pdf
from litlib import firststart, settings


@pytest.fixture
def papers(library, fake_meta):
    blank_pdf(library / "papers" / "first download.pdf", doi="10.1/a")
    blank_pdf(library / "papers" / "tn" / "x.pdf", doi="10.1/b")
    fake_meta.papers.update({"10.1/a": ("Young", 2020, "A paper"), "10.1/b": ("Old", 2019, "B paper")})
    return library


def names(library):
    return sorted(p.relative_to(library / "papers").as_posix() for p in (library / "papers").rglob("*.pdf"))


def new_lib(library, answer=None):
    lib = b.Library(library, library / "library_tools")
    asked = []
    if answer is not None:
        lib.ask_rename = lambda lines: asked.append(lines) or answer
    return lib, asked


def test_first_scan_asks_once_and_no_keeps_names(papers):
    lib, asked = new_lib(papers, answer=False)
    lib.scan()
    assert len(asked) == 1 and "first download.pdf  ->  Young2020_Paper.pdf" in asked[0]
    assert names(papers) == ["first download.pdf", "tn/x.pdf"]
    assert lib.db["renaming"] == "off"
    lib, asked = new_lib(papers, answer=True)
    lib.scan()
    assert not asked and names(papers) == ["first download.pdf", "tn/x.pdf"], "asked only once"


def test_first_scan_yes_renames(papers):
    lib, asked = new_lib(papers, answer=True)
    lib.scan()
    assert asked and names(papers) == ["Young2020_Paper.pdf", "tn/Old2019_B_Paper.pdf"]
    assert lib.db["renaming"] == "keep_mine"


def test_existing_library_is_not_asked(papers):
    new_lib(papers)[0].scan()          # first scan without a terminal: renamed as before
    blank_pdf(papers / "papers" / "new.pdf", doi="10.1/c")
    lib, asked = new_lib(papers, answer=False)
    lib.scan()
    assert not asked


def test_a_name_you_give_is_kept(papers, fake_meta):
    new_lib(papers)[0].scan()
    (papers / "papers" / "Young2020_Paper.pdf").rename(papers / "papers" / "TI review (mine).pdf")
    lib, _ = new_lib(papers)
    lib.scan()
    assert "TI review (mine).pdf" in names(papers)
    rec = next(r for r in lib.records if r["key"] == "Young2020")
    assert rec["files"][0]["own_name"]
    lib.set_renaming("all")
    lib.scan()
    assert "Young2020_Paper.pdf" in names(papers)
    assert "own_name" not in lib.records[0]["files"][0] and "own_name" not in lib.records[1]["files"][0]


def test_renaming_off(papers):
    lib, _ = new_lib(papers)
    lib.set_renaming("off")
    lib.scan()
    assert names(papers) == ["first download.pdf", "tn/x.pdf"]
    with pytest.raises(ValueError):
        lib.set_renaming("sometimes")


def test_progress_is_reported_to_the_task(papers):
    job = {"progress": None}
    settings._job_local.job = job
    try:
        seen = []
        real = settings.progress

        def spy(done, total, what):
            real(done, total, what)
            seen.append(dict(job["progress"]))
        import litlib.library.scanning as scanning
        scanning.progress = spy
        try:
            new_lib(papers)[0].scan()
        finally:
            scanning.progress = real
    finally:
        settings._job_local.job = None
    assert {"done": 2, "total": 2, "what": "identifying new PDFs"} in seen


def test_pdfs_outside_papers_are_reported(papers):
    blank_pdf(papers / "old stuff" / "deep" / "a.pdf")
    blank_pdf(papers / ".hidden" / "b.pdf")
    lib, _ = new_lib(papers)
    lib.scan()
    assert lib.rows()["outside"] == [("old stuff", 1)]


def test_plan_lists_what_moves(tmp_path):
    root = tmp_path / "mess"
    blank_pdf(root / "a.pdf")
    blank_pdf(root / "sub" / "b.pdf")
    (root / "empty").mkdir()
    (root / "notes.txt").write_text("x", encoding="utf-8")
    plan = firststart.new_library_plan(root)
    assert [p.name for p in plan["pdfs"]] == ["a.pdf"]
    assert [(p.name, n) for p, n in plan["folders"]] == [("sub", 1)]
    assert [p.name for p in plan["stay"]] == ["empty"]
    assert firststart.make_library(root, plan) == []
    assert (root / "papers" / "sub" / "b.pdf").exists() and (root / "notes.txt").exists()
    assert firststart.is_library(root)
