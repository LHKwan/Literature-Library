"""First start: turning a plain folder of PDFs into a library, and questions asked once.

A library keeps its PDFs in a ``papers/`` folder (sub-folders are projects), with the app's
data next to it. Most people start with a folder of PDFs that has no ``papers/``; the app
then offers to move the PDFs and the sub-folders holding PDFs into ``papers/``, after saying
exactly what will move and what stays.
"""
from __future__ import annotations

import os
import sys

from .files import free_path
from .settings import BIB_NAME, DB_NAME, HTML_NAME, NOTES_DIR, PAPERS_DIR, TOOLS_DIR, say
from .terminal import bar

SKIP_DIRS = {PAPERS_DIR, TOOLS_DIR, NOTES_DIR}


def is_library(root):
    """Whether a folder is already a library (has ``papers/`` or the app's data).

    Parameters
    ----------
    root : Path
        The folder.

    Returns
    -------
    bool
        True for a library.
    """
    return (root / PAPERS_DIR).is_dir() or (root / TOOLS_DIR / DB_NAME).is_file()


def count_pdfs(folder, limit=100_000):
    """Number of PDFs in a folder and its sub-folders (hidden folders skipped).

    Parameters
    ----------
    folder : Path
        The folder.
    limit : int
        Stop counting there (a huge folder is not walked to the end).

    Returns
    -------
    int
        The count.
    """
    n = 0
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        n += sum(1 for f in filenames if f.lower().endswith(".pdf") and not f.startswith("."))
        if n >= limit:
            break
    return n


def outside_pdfs(root):
    """Sub-folders of a library, beside ``papers/``, that hold PDFs (not in the library).

    Parameters
    ----------
    root : Path
        Library folder.

    Returns
    -------
    list of tuple
        ``(folder name, number of PDFs)``, sorted by name.
    """
    out = []
    try:
        children = sorted(root.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return out
    for child in children:
        if child.is_dir() and not child.name.startswith(".") and child.name not in SKIP_DIRS:
            n = count_pdfs(child, limit=10_000)
            if n:
                out.append((child.name, n))
    return out


def new_library_plan(root):
    """What making a plain folder a library would move.

    Parameters
    ----------
    root : Path
        The folder.

    Returns
    -------
    dict
        ``pdfs`` (PDF files directly in it), ``folders`` (``(path, number of PDFs)`` of
        sub-folders holding PDFs: they move whole) and ``stay`` (sub-folders without PDFs).
    """
    pdfs, folders, stay = [], [], []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if child.name.startswith(".") or child.name in SKIP_DIRS:
            continue
        if child.is_file() and child.suffix.lower() == ".pdf":
            pdfs.append(child)
        elif child.is_dir():
            n = count_pdfs(child)
            (folders if n else stay).append((child, n) if n else child)
    return {"pdfs": pdfs, "folders": folders, "stay": stay}


def describe_plan(root, plan):
    """The text shown before a folder is made a library.

    Parameters
    ----------
    root : Path
        The folder.
    plan : dict
        Output of :func:`new_library_plan`.

    Returns
    -------
    str
        Several lines.
    """
    lines = [f"{root} is not a library yet: a library keeps its PDFs in a folder called "
             f"{PAPERS_DIR}/ (its sub-folders are your projects).",
             "Making this folder a library will:"]
    if plan["pdfs"]:
        lines.append(f"  - move its {len(plan['pdfs'])} PDF(s) into {PAPERS_DIR}/")
    if plan["folders"]:
        listed = ", ".join(f"{p.name} ({n} PDF{'s' if n != 1 else ''})" for p, n in plan["folders"][:12])
        more = f" and {len(plan['folders']) - 12} more" if len(plan["folders"]) > 12 else ""
        lines.append(f"  - move its sub-folders with PDFs into {PAPERS_DIR}/ whole (other files "
                     f"in them go along); each becomes a project: {listed}{more}")
    if plan["stay"]:
        names = ", ".join(p.name for p in plan["stay"][:8]) + (" ..." if len(plan["stay"]) > 8 else "")
        lines.append(f"  - leave sub-folders without PDFs where they are: {names}")
    lines.append(f"  - add {BIB_NAME}, {HTML_NAME}, {NOTES_DIR}/ (your notes) and {TOOLS_DIR}/ "
                 f"(the app's data) next to {PAPERS_DIR}/")
    lines.append("Files are moved, never changed or deleted. Later, PDFs you put in "
                 f"{PAPERS_DIR}/ (or straight into this folder) join the library.")
    return "\n".join(lines)


def make_library(root, plan):
    """Create ``papers/`` and move into it what :func:`new_library_plan` listed.

    Parameters
    ----------
    root : Path
        The folder.
    plan : dict
        Output of :func:`new_library_plan`.

    Returns
    -------
    list of str
        Names that could not be moved (open in another program?).
    """
    papers = root / PAPERS_DIR
    papers.mkdir(exist_ok=True)
    failed = []
    for path in plan["pdfs"] + [p for p, _ in plan["folders"]]:
        try:
            path.rename(papers / path.name)
        except OSError as err:
            say(f"  ! could not move {path.name}: {err}")
            failed.append(path.name)
    return failed


def ask_yes(question, assume_yes=False, default=False):
    """Ask a yes/no question in the terminal.

    Parameters
    ----------
    question : str
        The question (``[y/n]`` is added).
    assume_yes : bool
        Answer yes without asking (``--yes``).
    default : bool
        Answer for an empty reply.

    Returns
    -------
    bool or None
        The answer, or None if there is no terminal to ask in.
    """
    if assume_yes:
        say(f"{question} yes (--yes)")
        return True
    if not (sys.stdin and sys.stdin.isatty()):
        return None
    hint = "[Y/n]" if default else "[y/N]"
    try:
        with bar.hidden():
            reply = input(f"{question} {hint} ").strip().lower()
    except EOFError:
        return None
    return default if not reply else reply in ("y", "yes", "j", "ja", "o", "oui", "s", "si", "sí")


def offer_library(root, assume_yes=False, dry_run=False):
    """Make a plain folder a library, after asking.

    Parameters
    ----------
    root : Path
        The folder (not a library yet).
    assume_yes : bool
        Do it without asking.
    dry_run : bool
        Only say what would happen.

    Returns
    -------
    bool
        True if the folder is now a library (or would be, in a dry run).
    """
    if root.name == PAPERS_DIR and is_library(root.parent):
        say(f"{root} is the {PAPERS_DIR} folder of the library {root.parent}: give that folder "
            "instead.")
        return False
    plan = new_library_plan(root)
    say(describe_plan(root, plan))
    if dry_run:
        say("Dry run: nothing was moved.")
        return True
    answer = ask_yes(f"Make {root.name or root} a library?", assume_yes)
    if answer is None:
        say(f"\n{root} does not look like a library (it has no {PAPERS_DIR} folder), and there "
            "is no terminal to ask in, so nothing was changed. Run the same command again with "
            f"--yes to make it one, or create a {PAPERS_DIR} folder in it and put PDFs there. "
            "--yes also agrees to renaming the PDFs (Author2024_Short_Title.pdf); to keep "
            "their names, start it in a terminal, where you are asked.")
        return False
    if not answer:
        say(f"Nothing was changed. To use a library elsewhere, give its folder; to start an "
            f"empty one here, create a {PAPERS_DIR} folder in it.")
        return False
    failed = make_library(root, plan)
    if failed:
        say(f"  {len(failed)} item(s) stayed where they were; move them into {PAPERS_DIR}/ "
            "yourself when they are no longer open.")
    return True


def offer_backup(db_path, backup_dir, assume_yes=False):
    """Offer to go on from the newest good backup if library.json is damaged. The damaged file is kept under another name.

    Parameters
    ----------
    db_path, backup_dir : Path
        library.json, and the folder of its backups.
    assume_yes : bool
        Do it without asking.
    """
    from .library.database import DatabaseMixin, backup_date, newest_backup
    if not db_path.is_file():
        return
    try:
        DatabaseMixin._read_db(db_path.read_text(encoding="utf-8-sig"))
        return
    except (ValueError, AttributeError, TypeError) as err:
        reason = err
    backup = newest_backup(backup_dir)
    if not backup:
        return   # opening it says what can be done
    say(f"\n{db_path} is damaged ({reason}).\nThe newest good backup is of {backup_date(backup)}. Changes made after it may be missing in it; "
        "PDFs and notes are not affected. The damaged file is kept.")
    if ask_yes("Go on from this backup?", assume_yes):
        kept = free_path(db_path.parent, f"damaged-{db_path.stem}.json", ".json")
        db_path.rename(kept)
        DatabaseMixin.damaged = kept.name
        say(f"  The damaged file is now {kept}")


def ask_rename(plan_lines, assume_yes=False):
    """Ask once, at a new library's first scan, whether PDFs may be renamed.

    Parameters
    ----------
    plan_lines : list of str
        ``old -> new`` lines.
    assume_yes : bool
        Rename without asking.

    Returns
    -------
    bool or None
        The answer, or None if there is no terminal to ask in.
    """
    say(f"\nThe app names PDFs Author2024_Short_Title.pdf, so they are easy to find. "
        f"It would rename {len(plan_lines)} file(s):")
    for line in plan_lines[:25]:
        say(f"    {line}")
    if len(plan_lines) > 25:
        say(f"    ... and {len(plan_lines) - 25} more")
    say("(Settings in the app can change this later.)")
    return ask_yes("Rename them?", assume_yes, default=True)

