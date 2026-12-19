#!/usr/bin/env python3
"""
Literature library: keep paper PDFs tidy, and browse, tag and cite them.

Layout (folder names can be anything; see README.md for the full guide)::

    Literature/
        Open library.bat       double-click to start the app (Windows)
        library.html           read-only copy of the library page
        library.bib            every BibTeX entry
        papers/                the PDFs; each sub-folder is a project
        library_tools/         this script, the page template, library.json, caches

Usage::

    python library_tools/build_library.py              # rescan, rename, rewrite outputs
    python library_tools/build_library.py --serve      # open the app in the browser
    python library_tools/build_library.py --add 2004.09812 --to my-project --pdf
    python library_tools/build_library.py --refresh    # re-fetch metadata of all papers

The code is in the ``litlib`` package next to this file (one module per job: see
``litlib/__init__.py``); this file only starts it.

Requires Python >= 3.8 and pypdf; pypdfium2 (recommended) adds page previews and
full-text search. Documentation: README.md in the repository, and library_tools/README.md.
"""
import sys
from pathlib import Path

# The code lives next to this file; find it even when Python leaves the script's folder
# off the import path (PYTHONSAFEPATH, python -P or -I).
sys.path.insert(0, str(Path(__file__).resolve().parent))

from litlib import *  # noqa: E402,F401,F403  (the program's API, e.g. for the tests)
from litlib import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
