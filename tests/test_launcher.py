"""Which library the program opens: a folder given, the remembered one, or its own."""
import os
import shutil
import subprocess
import sys

import pytest

from conftest import DEMO, TOOLS


@pytest.fixture
def program(tmp_path):
    """A copy of the program in ``repo/library_tools`` (the repository is a library too)."""
    repo = tmp_path / "repo"
    (repo / "library_tools").mkdir(parents=True)
    (repo / "papers").mkdir()
    for name in ("build_library.py", "library_reader.html"):
        shutil.copy(TOOLS / name, repo / "library_tools" / name)
    for name in ("litlib", "ui"):
        shutil.copytree(TOOLS / name, repo / "library_tools" / name,
                        ignore=shutil.ignore_patterns("__pycache__"))
    return repo / "library_tools"


@pytest.fixture
def onedrive(tmp_path):
    """A library elsewhere (with spaces in its path), holding data only."""
    root = tmp_path / "OneDrive - Uni" / "_Literature"
    shutil.copytree(DEMO, root, ignore=shutil.ignore_patterns("cache", "backups", "trash"))
    return root


def run(program, *args):
    """Run the copied program offline; returns (exit code, output)."""
    out = subprocess.run([sys.executable, str(program / "build_library.py"), *args, "--offline"],
                         capture_output=True, text=True, encoding="utf-8")
    return out.returncode, out.stdout + out.stderr


def opened(output):
    return next(line for line in output.splitlines() if line.startswith("Library folder:"))


def test_default_is_the_folder_around_the_program(program):
    code, out = run(program)
    assert code == 0 and opened(out) == f"Library folder: {program.parent.resolve()}"


def test_remember_then_open_without_a_folder(program, onedrive):
    code, out = run(program, str(onedrive), "--remember")
    assert code == 0 and "From now on" in out
    assert (program / "library_location.txt").exists()
    code, out = run(program)
    assert code == 0 and opened(out) == f"Library folder: {onedrive.resolve()}"
    assert (onedrive / "library_tools" / "library.json").exists()
    assert not (program / "library.json").exists(), "no data next to the program"
    assert (onedrive / "library.bib").exists() and not (program.parent / "library.bib").exists()


def test_folder_given_wins_over_remembered(program, onedrive, tmp_path):
    run(program, str(onedrive), "--remember")
    other = tmp_path / "Other"
    (other / "papers").mkdir(parents=True)
    code, out = run(program, str(other))
    assert code == 0 and opened(out) == f"Library folder: {other.resolve()}"
    code, out = run(program)
    assert opened(out) == f"Library folder: {onedrive.resolve()}", "the remembered one is kept"


def test_missing_remembered_folder_is_an_error_not_a_new_library(program, onedrive, tmp_path):
    run(program, str(onedrive), "--remember")
    shutil.move(str(onedrive.parent), str(tmp_path / "unplugged"))  # OneDrive not running
    code, out = run(program)
    assert code == 1 and "was not found" in out and "OneDrive" in out
    assert not onedrive.exists(), "nothing created in its place"
    assert not (program / "library.json").exists(), "and no empty library opened instead"


def test_remembering_the_program_folder_forgets(program, onedrive):
    run(program, str(onedrive), "--remember")
    code, out = run(program, str(program.parent), "--remember")
    assert code == 0 and not (program / "library_location.txt").exists()
    assert opened(run(program)[1]) == f"Library folder: {program.parent.resolve()}"


def test_remember_needs_a_folder(program):
    code, out = run(program, "--remember")
    assert code == 1 and "needs a library folder" in out


@pytest.mark.parametrize("line", ['"{p}"', "  {p}  ", "\ufeff{p}", "# comment\n\n{p}"])
def test_location_file_written_by_hand(program, onedrive, line):
    (program / "library_location.txt").write_text(line.format(p=onedrive) + "\n",
                                                  encoding="utf-8")
    code, out = run(program)
    assert code == 0 and opened(out) == f"Library folder: {onedrive.resolve()}"


def test_quoted_folder_argument(program, onedrive):
    code, out = run(program, f'"{onedrive}"')  # as a .bat can pass it
    assert code == 0 and opened(out) == f"Library folder: {onedrive.resolve()}"


def test_warns_about_an_old_program_copy_in_the_library(program, onedrive):
    old = onedrive / "library_tools" / "build_library.py"
    old.write_text("# an older version\n", encoding="utf-8")
    code, out = run(program, str(onedrive))
    assert code == 0 and "older or different copy" in out and "Delete them" in out
    assert old.exists(), "only a warning: nothing is deleted"
    shutil.copy(program / "build_library.py", old)
    assert "holds a copy of the program" in run(program, str(onedrive))[1]


def test_no_warning_when_running_the_library_own_copy(program):
    assert "copy of the program" not in run(program)[1]


def test_dry_run_does_not_remember(program, onedrive):
    code, out = run(program, str(onedrive), "--remember", "--dry-run")
    assert code == 0 and "would be remembered" in out
    assert not (program / "library_location.txt").exists()


@pytest.mark.parametrize("wrong", ["papers", "elsewhere"])
def test_remember_refuses_a_folder_that_is_not_a_library(program, onedrive, tmp_path, wrong):
    folder = onedrive / "papers" if wrong == "papers" else tmp_path / "Downloads"
    folder.mkdir(exist_ok=True)
    code, out = run(program, str(folder), "--remember")
    assert code == 1
    assert ("give that folder instead" if wrong == "papers" else "does not look like a library") in out
    assert not (program / "library_location.txt").exists()
    assert not (folder / "library_tools").exists(), "nothing written into the wrong folder"


def test_remember_accepts_a_new_library_with_empty_papers(program, tmp_path):
    new = tmp_path / "New library"
    (new / "papers").mkdir(parents=True)
    code, out = run(program, str(new), "--remember")
    assert code == 0 and opened(run(program)[1]) == f"Library folder: {new.resolve()}"


def test_starts_with_safe_import_path(program, onedrive):
    """PYTHONSAFEPATH leaves the script's folder off the path: the code is still found."""
    env = {**os.environ, "PYTHONSAFEPATH": "1"}
    proc = subprocess.run([sys.executable, str(program / "build_library.py"), str(onedrive),
                           "--offline", "--dry-run"], capture_output=True, text=True, env=env,
                          timeout=120)
    assert proc.returncode == 0, proc.stderr


def test_page_scripts_skip_stray_files_and_missing_folder_is_reported(program, onedrive):
    js = program / "ui" / "js"
    (js / "._06-table.js").write_bytes(b"\x00\x05\x16\x07binary")  # macOS AppleDouble file
    (js / "06-table.js~").write_text("not a script")
    code, out = run(program, str(onedrive))
    assert code == 0, out
    shutil.rmtree(js)
    code, out = run(program, str(onedrive))
    assert code != 0 and "scripts are missing" in out


# --- a plain folder of PDFs (no papers/ yet) ---------------------------------------------
@pytest.fixture
def messy(tmp_path):
    """A folder of PDFs as people have it: loose files, sub-folders, a folder without PDFs."""
    from helpers import blank_pdf
    root = tmp_path / "papers to read"
    blank_pdf(root / "loose one.pdf", keywords="1")
    blank_pdf(root / "tn" / "mps.pdf", keywords="2")
    blank_pdf(root / "tn" / "deeper" / "peps.pdf", keywords="3")
    (root / "tn" / "draft.tex").write_text("x", encoding="utf-8")
    (root / "figures").mkdir()
    (root / "figures" / "plot.png").write_bytes(b"png")
    return root


def test_plain_folder_without_terminal_is_left_alone(program, messy):
    code, out = run(program, str(messy), "--remember")
    assert code == 1
    assert "move its 1 PDF(s) into papers/" in out and "tn (2 PDFs)" in out and "figures" in out
    assert "--yes" in out
    assert not (messy / "papers").exists() and not (messy / "library_tools").exists()
    assert not (program / "library_location.txt").exists()


def test_plain_folder_dry_run_moves_nothing(program, messy):
    code, out = run(program, str(messy), "--dry-run")
    assert code == 0 and "Dry run" in out and not (messy / "papers").exists()


def test_plain_folder_becomes_a_library_with_yes(program, messy):
    code, out = run(program, str(messy), "--remember", "--yes")
    assert code == 0, out
    assert (messy / "papers" / "tn" / "deeper").is_dir() and (messy / "papers" / "tn" / "draft.tex").exists()
    assert len(list((messy / "papers").rglob("*.pdf"))) == 3, "every PDF, sub-folders included"
    assert (messy / "figures" / "plot.png").exists(), "folders without PDFs stay"
    assert (program / "library_location.txt").exists()
    assert "3 papers" in out


def test_library_says_which_pdfs_are_outside_papers(program, onedrive):
    from helpers import blank_pdf
    blank_pdf(onedrive / "old stuff" / "a.pdf")
    code, out = run(program, str(onedrive))
    assert code == 0 and "1 PDF(s) in old stuff/ are outside papers/" in out
