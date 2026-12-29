"""Command line: find the library, then rescan, add papers or start the app."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .firststart import ask_rename, ask_yes, is_library, offer_backup, offer_library
from .library import Library
from .server import serve
from .settings import (
    BACKUP_DIR,
    BIB_NAME,
    DB_NAME,
    HTML_NAME,
    LOCATION_FILE,
    PAPERS_DIR,
    PORT,
    PROGRAM_DIR,
    TOOLS_DIR,
    NetworkError,
    State,
    pdfium,
    pypdf,
    say,
)
from .terminal import bar


def remembered_library(script_dir):
    """The library folder saved with ``--remember``, if any.

    Parameters
    ----------
    script_dir : Path
        Folder of this script (where the location file is kept).

    Returns
    -------
    Path or None
        The remembered folder (not checked for existence), or None if none is saved.
    """
    try:
        text = (script_dir / LOCATION_FILE).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    line = next((ln.strip().strip('"').strip("'") for ln in text.splitlines()
                 if ln.strip() and not ln.lstrip().startswith("#")), "")
    if not line:
        return None
    path = Path(os.path.expandvars(line)).expanduser()
    if not path.is_absolute():
        path = script_dir.parent / path
    return path.resolve()


def remember_library(script_dir, root):
    """Save ``root`` as the library to open when no folder is given.

    Parameters
    ----------
    script_dir : Path
        Folder of this script.
    root : Path
        Library folder. The folder around the program means "no remembered
        library": the location file is then removed.

    Returns
    -------
    str
        A message for the user.
    """
    target = script_dir / LOCATION_FILE
    if root == script_dir.parent:
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        return f"From now on, the app opens the library around the program ({root})."
    target.write_text("# Library opened when no folder is given (saved by --remember).\n"
                      f"{root}\n", encoding="utf-8")
    return f"From now on, the app opens {root} (saved in {target})."


def old_program_copy(root, script_dir):
    """Describe a second copy of the program inside the library folder, if there is one.

    Parameters
    ----------
    root : Path
        Library folder.
    script_dir : Path
        Folder of the program that is running.

    Returns
    -------
    str
        A warning, or "" if the library holds no other copy.
    """
    other = root / TOOLS_DIR / "build_library.py"
    try:
        if script_dir == other.parent.resolve() or not other.is_file():
            return ""
        # Sizes only: reading the file could make OneDrive download an online-only copy.
        same = other.stat().st_size == (script_dir / "build_library.py").stat().st_size
    except OSError:
        same = False
    return (f"  Note: {other.parent} holds {'a copy' if same else 'an older or different copy'} "
            f"of the program, but the app runs from {script_dir}. Your data there "
            f"({DB_NAME}, cache/, backups/, trash/) is used; the program files (build_library.py, "
            f"litlib/, ui/, library_ui.html, library_reader.html, pdfjs/, mathjax/, README files) and any "
            f'"Open library.bat" in {root} are no longer needed. Delete them to avoid '
            "starting the old copy by mistake.")


def report(lib):
    """Say what the library holds and what needs attention, after a scan.

    Parameters
    ----------
    lib : Library
        The library.
    """
    shown = lib.shown()
    removed = [r for r in lib.records if r.get("state") == "missing"]
    unidentified = [r for r in shown if r.get("state") == "unidentified" and not r.get("not_paper")]
    damaged = [r for r in shown if any(f.get("damaged") for f in r["files"])]
    unidentified = [r for r in unidentified if r not in damaged]
    auto = [r for r in shown if r.get("state") == "ok" and r.get("summary_source") == "auto"]
    say(f"\n{len(shown)} paper{'' if len(shown) == 1 else 's'} -> {HTML_NAME}, {BIB_NAME}, "
        f"{os.path.relpath(lib.db_path, lib.root)}")
    if removed:
        say(f"{len(removed)} removed (PDF gone): confirm or keep them in the app's Removed tab.")
    if unidentified:
        say(f"{len(unidentified)} unidentified: add a DOI or arXiv ID in the app.")
    if damaged:
        say(f"{len(damaged)} damaged PDF(s), marked in the app: download them again.")
    if auto:
        say(f"{len(auto)} with placeholder summaries (see 'Notes and summaries' in library_tools/README.md).")


def main(argv=None):
    """Command-line entry point.

    Parameters
    ----------
    argv : list of str, optional
        Arguments (default: ``sys.argv[1:]``).

    Returns
    -------
    int
        Exit status.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("library", nargs="?", default=None,
                        help="library folder (default: the one saved with --remember, else the "
                             "folder above this script's folder)")
    parser.add_argument("--remember", action="store_true",
                        help="open this library folder from now on when none is given")
    parser.add_argument("--serve", action="store_true", help="open the app in the browser")
    parser.add_argument("--port", type=int, default=PORT, help="port for --serve")
    parser.add_argument("--no-browser", action="store_true", help="with --serve: do not open a browser")
    parser.add_argument("--add", metavar="ID", help="add a paper by link, arXiv ID or DOI")
    parser.add_argument("--to", default="", metavar="FOLDER", help="with --add: project folder")
    parser.add_argument("--pdf", action="store_true", help="with --add: download the arXiv PDF")
    parser.add_argument("--forget", metavar="KEY", help="delete a removed paper's entry for good")
    parser.add_argument("--dry-run", action="store_true", help="change nothing on disk")
    parser.add_argument("--no-rename", action="store_true", help="keep file names as they are")
    parser.add_argument("--offline", action="store_true", help="no network access")
    parser.add_argument("--yes", action="store_true",
                        help="answer yes to the questions of a first start (make a plain folder "
                             "a library, rename its PDFs)")
    parser.add_argument("--refresh", action="store_true",
                        help="re-fetch metadata of all unlocked papers")
    parser.add_argument("--summarize", action="store_true",
                        help="summarise placeholder entries with the AI chosen in Settings (or GEMINI_API_KEY / ANTHROPIC_API_KEY)")
    args = parser.parse_args(argv)
    if (args.to or args.pdf) and not args.add:
        parser.error("--to and --pdf only say what to do with the paper of --add")

    script_dir = PROGRAM_DIR
    remembered = None if args.library else remembered_library(script_dir)
    if args.library:
        root = Path(args.library.strip().strip('"')).expanduser().resolve()
    else:
        root = remembered or script_dir.parent
    if not root.is_dir():
        if remembered:
            say(f"The library folder {root} was not found.\nIt is the folder saved in "
                f"{script_dir / LOCATION_FILE}. If it is in OneDrive or on a drive that is not "
                "connected, start OneDrive (or connect the drive) and try again. To open another "
                "library, give its folder, with --remember to make it the new default.")
            return 1
        say(f"There is no folder {root}.")
        if args.dry_run or root.exists() or not root.parent.is_dir() or not ask_yes("Create it for a new library?", args.yes):
            return 1
        (root / PAPERS_DIR).mkdir(parents=True)
    if args.remember and not args.library:
        say("--remember needs a library folder, e.g.  build_library.py \"D:\\Papers\" "
            "--remember")
        return 1
    if root != script_dir.parent and not is_library(root):
        # a plain folder of PDFs: offer to make it a library (says what moves, then asks)
        if not offer_library(root, assume_yes=args.yes, dry_run=args.dry_run):
            return 1
        if args.dry_run:
            return 0
    if args.remember:
        if args.dry_run:
            say(f"Dry run: {root} would be remembered as the default library.")
        else:
            try:
                say(remember_library(script_dir, root))
            except OSError as err:
                say(f"  ! Could not save the library location ({err}); carrying on without.")
    tools = script_dir if script_dir.parent == root else root / TOOLS_DIR
    State.offline_requested = args.offline
    if pypdf is None and pdfium is None:
        say("Note: neither pypdf nor pypdfium2 is installed (see README.md); only arXiv- "
            "and APS-style file names can be recognised.")
    say(f"Library folder: {root}")
    warning = old_program_copy(root, script_dir)
    if warning:
        say(warning)
    if not args.dry_run:
        offer_backup(tools / DB_NAME, tools / BACKUP_DIR, assume_yes=args.yes)
    lib = Library(root, tools)
    lib.ask_rename = lambda lines: ask_rename(lines, assume_yes=args.yes)

    if args.forget:
        lib.forget(lib.find(args.forget)["id"])
        return 0
    # A library that is only opened shows its page while papers are still looked up; the first
    # scan of a new one asks in the terminal before it renames, so it is finished first.
    if args.serve and lib.records and not (args.add or args.refresh or args.dry_run or args.summarize):
        def first():
            lib.scan(rename=not args.no_rename)
            report(lib)
        serve(lib, args.port, open_browser=not args.no_browser, first=first)
        return 0
    with bar.shown():
        lib.scan(refresh=args.refresh, rename=not args.no_rename, dry_run=args.dry_run,
                 summarize=args.summarize)
    if args.add:
        try:
            lib.add(args.add, folder=args.to, pdf=args.pdf)
        except (ValueError, NetworkError) as err:
            say(f"  ! {err}")
            return 1
    if args.dry_run:
        say("\nDry run: nothing written.")
        return 0
    report(lib)
    if args.serve:
        serve(lib, args.port, open_browser=not args.no_browser)
    return 0
