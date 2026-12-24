"""The literature library program, one module per job.

``build_library.py`` (one folder up) is the program to run; this package holds its code:

==================  ==========================================================
``settings``        folder names, limits, optional packages
``text``            text helpers: cleaning, names, matching titles, progress
``files``           file helpers: a free name, a file in use, safe writing
``pdfs``            reading PDFs: identifiers, text, previews
``metadata``        Crossref / arXiv / DataCite, downloads, PDF safety, summaries
``records``         library records, citation keys, file names, BibTeX
``reading_lists``   reading lists pasted into the app
``library/``        the :class:`Library` class, one file per area (scanning, notes, ...)
``server``          the app: local web server, reader and API
``cli``             command line
==================  ==========================================================
"""
from .cli import main
from .library import Library
from .metadata import (
                       SummaryError,
                       UnsafePDF,
                       check_pdf,
                       download_arxiv_pdf,
                       fetch_metadata,
                       http_get,
                       make_summary_prompt,
)
from .pdfs import find_ids
from .records import new_record, volume_pending
from .server import serve
from .settings import ANTHROPIC_MODEL, PASTE_CHARS, SUMMARY_CHARS, NetworkError, State

__all__ = ["ANTHROPIC_MODEL", "Library", "NetworkError", "PASTE_CHARS", "SUMMARY_CHARS", "State",
           "SummaryError", "UnsafePDF", "check_pdf", "download_arxiv_pdf", "fetch_metadata",
           "find_ids", "http_get", "main", "make_summary_prompt", "new_record", "serve",
           "volume_pending"]
