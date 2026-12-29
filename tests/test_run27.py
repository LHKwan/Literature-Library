"""What was improved before round 18 of the test users, and what it found: searches beside a long task, papers from before arXiv,
signs that LaTeX cannot print, formulas in pieces, an unrelated erratum, a chapter typed twice."""
import shutil
import subprocess
import threading
import time

import pytest

from helpers import text_pdf
from litlib import cli, metadata
from litlib.bibtex import _ALIKE, SIGNS, _bib_text, to_latex
from litlib.cleanup import clean_meta
from litlib.formulas import mathml_to_tex
from litlib.records import same_paper
from litlib.server import Jobs
from litlib.suspicions import suspicions


def test_a_search_does_not_wait_for_a_long_task():
    jobs, go = Jobs(), threading.Event()
    long = jobs.enqueue("download", go.wait)
    after = jobs.enqueue("add", lambda: "added")
    quick = jobs.beside("find", lambda: "found")
    for _ in range(100):
        if jobs.jobs[quick]["state"] == "done":
            break
        time.sleep(0.01)
    assert jobs.jobs[quick]["result"] == "found" and jobs.jobs[after]["state"] == "waiting" and jobs.busy() == "download"
    go.set()
    for _ in range(100):
        if jobs.jobs[after]["state"] == "done":
            break
        time.sleep(0.01)
    assert jobs.jobs[long]["state"] == jobs.jobs[after]["state"] == "done" and not jobs.busy() and not jobs.calls


def test_a_paper_from_before_arxiv_is_not_searched_there(monkeypatch):
    monkeypatch.setattr(metadata, "arxiv_entries", lambda *a, **k: pytest.fail("searched"))
    assert metadata.arxiv_search({"title": "Theory of superconductivity", "authors": [{"given": "J.", "family": "Bardeen"}], "year": 1957, "doi": "10.1/a"}) is None


# --- what round 18 found --------------------------------------------------------------------
@pytest.fixture
def lib(library, fake_meta, scan):
    fake_meta.papers["10.1/a"] = ("Smith", 2020, "Spin chains at low temperature")
    text_pdf(library / "papers" / "a.pdf", [["Spin chains at low temperature", "A. Smith"]], subject="10.1/a")
    return scan()


def test_signs_that_look_like_another_print():
    assert _bib_text("CoFeB\u2215MgO\u2215CoFeB at \u2153 of 5 \u03bcm, 1\u22362") == r"CoFeB/MgO/CoFeB at 1/3 of 5 $\mu$m, 1:2"
    assert _bib_text("rate \u03b3\u0307 of \u0391 and \u0127\u03c9") == r"rate $\dot{\gamma}$ of A and $\hbar$$\omega$"
    assert to_latex("\u0419") == "\u0419", "a letter that LaTeX does not know stays as it is"


def test_a_sign_that_latex_cannot_print_is_named():
    assert suspicions({"title": "On \u2a7c\u2a81 of \u0416-functions"})[0].count("\u0416")
    for fine in ("\u03b1-RuCl\u2083 \u2013 a \u201cspin liquid\u201d", "Schr\u00f6dinger\u2019s \u210f \u2192 0 \u2297 \u2102", "\u1ec5 and \u0219"):
        assert not suspicions({"title": fine}), fine


@pytest.mark.skipif(not shutil.which("pdflatex"), reason="needs LaTeX")
def test_the_signs_compile(tmp_path):
    lines = "\n\n".join(_bib_text(f"a{c}b") for c in [*SIGNS, *_ALIKE])
    (tmp_path / "t.tex").write_text("\\documentclass{article}\\usepackage{amsmath,amssymb}\\begin{document}\n" + lines + "\n\\end{document}\n", encoding="utf-8")
    run = subprocess.run(["pdflatex", "-interaction=nonstopmode", "t.tex"], cwd=tmp_path, capture_output=True)
    assert run.returncode == 0, [line for line in run.stdout.decode(errors="replace").splitlines() if line.startswith("!")]


SCRIPT = '<mml:math xmlns:mml="m"><mml:m{0}><mml:mrow/><mml:mn>{1}</mml:mn></mml:m{0}></mml:math>'


@pytest.mark.parametrize("title, out", [
    ("insulator Cu" + SCRIPT.format("sub", 2) + "OSeO" + SCRIPT.format("sub", 3), "insulator Cu$_2$OSeO$_3$"),
    ("MgB" + SCRIPT.format("sub", 2) + "superconductors", "MgB$_2$ superconductors"),
    ("liquid" + SCRIPT.format("sup", 3) + "He", "liquid $^3$He"),
    ("SrTiO" + SCRIPT.format("sub", 3) + "(001)", "SrTiO$_3$(001)")])
def test_a_formula_in_pieces_has_no_gaps(title, out):
    assert mathml_to_tex(title) == out


def test_an_abstract_whose_dollars_are_lost():
    assert clean_meta({"title": "T", "abstract": r"the OPE φ\timesφ is \leq $a \leq b$ \unknown"})["abstract"] == r"the OPE φ×φ is ≤ $a \leq b$ \unknown"


@pytest.mark.parametrize("lines, says", [(["shopping list: milk, bread, apples"], "neither the title"), ([""], "cannot be read"),
                                         (["Erratum. A. Author, Phys. Rev. B 1, 2 (2003)"], "")])
def test_a_short_pdf_attached_as_an_erratum(lib, tmp_path, lines, says):
    rec = next(r for r in lib.records if r.get("key"))
    pdf = text_pdf(tmp_path / "other.pdf", [[line.replace("Author", rec["authors"][0]["family"]) for line in lines]])
    notice = lib.attach_pdf(rec["id"], "correction", "other.pdf", pdf.read_bytes())["notice"] or ""
    assert says in notice and bool(notice) == bool(says)


def test_a_chapter_typed_by_hand_is_the_one_with_a_doi():
    chapter = {"title": "Functionals in the New Century", "year": 2003, "pages": "1-55", "journal": "A Primer in Theory"}
    assert same_paper(chapter, {**chapter, "doi": "10.1/x"}) and not same_paper(chapter, {**chapter, "doi": "10.1/x", "journal": "Another Book"})
    assert not same_paper({**chapter, "journal": ""}, {**chapter, "journal": "", "doi": "10.1/x"}), "nothing says where it is printed"


def test_another_copy_of_the_notes_adds_only_what_is_new(lib):
    rec = next(r for r in lib.records if r.get("key"))
    lib.write_note(rec, "First line.\nSecond line.")
    note = lib.note_path(rec)
    (note.parent / f"{note.stem}-LAPTOP.md").write_text(note.read_text(encoding="utf-8").replace("Second line.", "Second line.\nThird line."), encoding="utf-8")
    lib._join_note(rec, note.parent / f"{note.stem}-LAPTOP.md")
    assert lib.read_note(rec)[0] == "First line.\nSecond line.\n\nThird line."


def test_a_library_in_a_new_folder(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "ask_yes", lambda question, yes=False: yes)
    assert cli.main([str(tmp_path / "Other"), "--offline"]) == 1 and not (tmp_path / "Other").exists()
    assert "There is no folder" in capsys.readouterr().out
    assert not cli.main([str(tmp_path / "Other"), "--offline", "--yes"]) and (tmp_path / "Other" / "papers").is_dir()
    assert cli.main([str(tmp_path / "none" / "Other"), "--yes"]) == 1 and not (tmp_path / "none").exists()
