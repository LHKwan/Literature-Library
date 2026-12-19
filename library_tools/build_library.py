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

Requires Python >= 3.8 and pypdf; pypdfium2 (recommended) adds page previews and
full-text search. Documentation: README.md in the repository, and library_tools/README.md.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import difflib
import hashlib
import html
import json
import logging
import os
import re
import secrets
import shutil
import socketserver
import struct
import sys
import threading
import time
import traceback
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
import webbrowser
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import pypdf
    logging.getLogger("pypdf").setLevel(logging.ERROR)
except ImportError:  # reported at run time
    pypdf = None
try:
    import pypdfium2 as pdfium
except ImportError:  # optional
    pdfium = None

# ---------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------
PAPERS_DIR = "papers"             # PDFs, inside the library folder; sub-folders = projects
TOOLS_DIR = "library_tools"       # used only when the library folder is given explicitly
LOCATION_FILE = "library_location.txt"  # next to this script: the library to open by default
DB_NAME = "library.json"
HTML_NAME = "library.html"
BIB_NAME = "library.bib"
UI_TEMPLATE = "library_ui.html"   # page template, next to this script
READER_TEMPLATE = "library_reader.html"  # PDF reader page, next to this script
PDFJS_DIR = "pdfjs"               # PDF.js (the PDF viewer), next to this script
NOTES_DIR = "notes"               # one Markdown file of notes per paper, in the library folder
CACHE_DIR = "cache"               # first-page images and extracted text
TRASH_DIR = "trash"               # PDFs removed from the app, until you confirm
BACKUP_DIR = "backups"            # earlier copies of library.json
KEEP_BACKUPS = 30                 # number of backups kept
BACKUP_EVERY = 3600               # seconds between backups
LIBRARY_TITLE = None              # page heading; None -> from the folder name
TITLE_CHARS = 45                  # longest title part of a file name
QUIT_GRACE = 20                   # seconds after the last page closed before the app stops
PAGE_TIMEOUT = 150                # a page silent this long counts as closed (background tabs
                                  # are throttled by browsers to about one message a minute)
THUMB_WIDTH = 1500                # width of hover previews in pixels (sharp at 760 px on 2x screens)
THUMB_ASPECT = 0.8                # height / width of the part of page 1 shown (title to abstract)
COVER_PAGE_MARKERS = (            # publishers' download cover sheets: the preview shows page 2
    "view the article online for updates and enhancements",      # IOP
    "your use of the jstor archive",                             # JSTOR
    "full terms & conditions of access and use",                 # Taylor & Francis
    "this content was downloaded from ip address")
PORT = 8765                       # first port tried by --serve
CONTACT_EMAIL = ""                # optional: lets Crossref put you in its faster pool
ANTHROPIC_MODEL = "claude-haiku-5-5"   # writes summaries (well under 1 US cent per paper)
SUMMARY_CHARS = 180_000           # at most this much of a paper's text is sent (< 100k tokens)
PASTE_CHARS = 60_000              # ... or pasted into a claude.ai chat (saves the plan's usage)
NO_KEY_MESSAGE = ("Claude can write summaries once an Anthropic API key is set up: see "
                  "'Summaries' in library_tools/README.md (set ANTHROPIC_API_KEY, then "
                  "restart the app).")
MATCH_THRESHOLD = 0.9             # title similarity needed to accept a search hit
USER_AGENT = "build_library.py/2.0"
STATUSES = ("someday", "next", "reading", "read")
RECHECK_DAYS = 30                 # preprints are checked for a published version this often
PENDING_RECHECK_DAYS = 7          # published papers still without volume/pages, this often

ARXIV_API = "https://export.arxiv.org/api/query"
CROSSREF_API = "https://api.crossref.org/works"
ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "via", "by", "at",
    "from", "into", "its", "as", "or", "using", "is", "are", "be",
}
NAME_PARTICLES = {
    "van", "von", "de", "der", "den", "del", "della", "di", "da", "dos", "du", "la",
    "le", "ter", "ten", "zu", "op", "het", "mac", "st.",
}
ARTICLE_TYPES = {"journal-article", "proceedings-article", "book-chapter"}
BOOK_TYPES = {"book", "monograph", "edited-book", "reference-book"}
APS_JOURNALS = {  # short names in APS download file names -> DOI journal code
    "PRA": "PhysRevA", "PRB": "PhysRevB", "PRC": "PhysRevC", "PRD": "PhysRevD",
    "PRE": "PhysRevE", "PRL": "PhysRevLett", "PRX": "PhysRevX", "PRR": "PhysRevResearch",
    "PRResearch": "PhysRevResearch", "PRApplied": "PhysRevApplied", "RMP": "RevModPhys",
    "PRXQ": "PRXQuantum",
}
STATUS_WORDS = {  # reading-list section names -> reading status
    "now": "next", "next": "next", "current": "next", "soon": "next",
    "someday": "someday", "later": "someday", "maybe": "someday",
    "reading": "reading", "read": "read", "done": "read",
}
NO_TAG_HEADINGS = {"others", "other", "misc", "miscellaneous", "arxiv paper", "arxiv papers",
                   "papers", "paper", "general"}

_NEW_ID = r"\d{4}\.\d{4,5}"
_OLD_ID = r"[a-z][a-z\-]+(?:\.[A-Z]{2})?/\d{7}"
ARXIV_STAMP_RE = re.compile(r"arXiv:\s*(" + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?", re.I)
ARXIV_NEW_NAME_RE = re.compile(r"^(" + _NEW_ID + r")(v\d+)?$")
ARXIV_OLD_NAME_RE = re.compile(r"^([a-z][a-z\-]+(?:\.[A-Z]{2})?)[_\-](\d{7})(v\d+)?$")
ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf|html)/(" + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?", re.I)
ARXIV_ID_RE = re.compile(r"^(?:arxiv:\s*)?(" + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?$", re.I)
APS_RE = re.compile(
    r"(?<![A-Za-z])(PhysRev(?:Lett|Research|Applied|Materials|Fluids|[A-EX])|PRXQuantum"
    r"|RevModPhys|PRResearch|PRApplied|PRXQ|PR[A-EXLR]|RMP)\.(\d+)\.(\d+)(?!\d)"
)
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)")
LINK_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\((https?://[^\s)]+)\)")
URL_RE = re.compile(r"https?://[^\s)\]>]+")
BULLET_RE = re.compile(r"^(\s*)(?:[*+\-]|\d+[.)])\s+(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


class NetworkError(RuntimeError):
    """Raised when a metadata service cannot be reached."""


class BusyError(RuntimeError):
    """Raised when the app is already running a long task."""


class ConflictError(RuntimeError):
    """Raised when a file was changed by another program since the app read it."""


class State:
    """Run-wide switches."""

    offline = False
    offline_requested = False


_job_local = threading.local()


def say(message=""):
    """Print a progress message, and add it to the log of the running app task.

    Parameters
    ----------
    message : str
        Text to show.
    """
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        print(message.encode("ascii", "replace").decode("ascii"), flush=True)
    log = getattr(_job_local, "log", None)
    if log is not None:
        log.append(message)


def today():
    """Today's date as ``YYYY-MM-DD``."""
    return _dt.date.today().isoformat()


# ---------------------------------------------------------------------------------------
# Text helpers
# ---------------------------------------------------------------------------------------
def clean_ws(text):
    """Collapse runs of white space.

    Parameters
    ----------
    text : str or None
        Input text.

    Returns
    -------
    str
        Text with single spaces and no leading/trailing white space.
    """
    return re.sub(r"\s+", " ", text or "").strip()


def strip_tags(text):
    """Remove HTML/XML tags (e.g. JATS or MathML from Crossref) and unescape entities.

    Parameters
    ----------
    text : str or None
        Input text.

    Returns
    -------
    str
        Plain text.
    """
    return clean_ws(html.unescape(re.sub(r"<[^>]+>", " ", text or "")))


def ascii_fold(text):
    """Transliterate to ASCII (``Šmíd`` -> ``Smid``, ``ß`` -> ``ss``).

    Parameters
    ----------
    text : str
        Input text.

    Returns
    -------
    str
        ASCII-only text.
    """
    text = (text or "").translate(str.maketrans(
        {"ß": "ss", "ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "æ": "ae", "Æ": "AE",
         "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE", "ı": "i"}))
    text = unicodedata.normalize("NFKD", text)
    return text.encode("ascii", "ignore").decode("ascii")


_NON_ASCII_RE = re.compile(r"[^\x00-\x7f]+")
_FOLD_CACHE = {}


def _fold_run(match):
    """Fold one run of non-ASCII characters (cached: papers reuse the same few)."""
    run = match.group()
    out = _FOLD_CACHE.get(run)
    if out is None:
        out = "".join(ascii_fold(ch).lower() or ("" if unicodedata.combining(ch) else " ")
                      for ch in run)
        if len(_FOLD_CACHE) < 100_000:
            _FOLD_CACHE[run] = out
    return out


_PDF_HYPHEN_RE = re.compile("[\ufffe\u00ad\x02]\\s*")


def join_hyphens(text):
    """Undo the line-end hyphenation marks in text read from a PDF.

    pdfium marks a word split across lines with U+FFFE ("map\\ufffeping"); soft hyphens
    (U+00AD) do the same. The word is joined again ("mapping"), except before a capital
    letter, where the hyphen is likely real ("Kardar-Parisi").

    Parameters
    ----------
    text : str
        Text extracted from a PDF.

    Returns
    -------
    str
        Text with the marks removed.
    """
    if "\ufffe" not in text and "\u00ad" not in text and "\x02" not in text:
        return text
    return _PDF_HYPHEN_RE.sub(lambda m: "-" if text[m.end():m.end() + 1].isupper() else "", text)


def fast_fold(text):
    """Lower-case, accent-free form of a long text, for full-text search.

    Like :func:`ascii_fold` followed by ``lower``, but only the (rare) non-ASCII
    characters are processed one by one, so it is fast on the text of thousands of
    PDFs. Characters without a Latin equivalent (Greek, maths symbols) become spaces.

    Parameters
    ----------
    text : str
        Text to fold.

    Returns
    -------
    str
        Folded text.
    """
    return _NON_ASCII_RE.sub(_fold_run, text.lower())


def latex_to_plain(text):
    """Drop LaTeX markup but keep its letters (``$\\mathbb{Z}_2$`` -> ``Z2``).

    Parameters
    ----------
    text : str
        Text that may contain inline LaTeX.

    Returns
    -------
    str
        Text without commands, braces, ``$``, ``_`` or ``^``.
    """
    text = re.sub(r"\\[A-Za-z]+\*?", "", text or "")
    return re.sub(r"[{}$_^\\]", "", text)


def fold_for_search(text):
    """Lower-case ASCII text used for searching and sorting.

    Parameters
    ----------
    text : str
        Input text.

    Returns
    -------
    str
        Folded text.
    """
    return clean_ws(ascii_fold(latex_to_plain(strip_tags(text)))).lower()


def norm_title(text):
    """Normalise a title for comparison: plain, ASCII, lower case, alphanumerics only.

    Parameters
    ----------
    text : str
        A title.

    Returns
    -------
    str
        Words separated by single spaces.
    """
    return clean_ws(re.sub(r"[^a-z0-9]+", " ", fold_for_search(text)))


def similarity(a, b):
    """Similarity of two titles in [0, 1].

    Parameters
    ----------
    a, b : str
        Titles.

    Returns
    -------
    float
        ``difflib`` ratio of the normalised titles.
    """
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def title_in_text(title, text):
    """Whether a title appears (ignoring spacing and punctuation) in a page's text.

    Parameters
    ----------
    title : str
        Candidate title.
    text : str
        Text extracted from the PDF.

    Returns
    -------
    bool
        True if the squashed title is a substring of the squashed text.
    """
    squash = lambda s: re.sub(r"[^a-z0-9]", "", fold_for_search(s))  # noqa: E731
    t = squash(title)
    return len(t) > 15 and t in squash(text)


_LOOSE_ACCENTS = {"\u00b4": "\u0301", "\u00a8": "\u0308", "\u02dc": "\u0303", "\u02c6": "\u0302"}


def fix_accents(name):
    """Repair accents stored as separate characters (``´Angel`` -> ``Ángel``).

    Parameters
    ----------
    name : str
        A name as some databases return it.

    Returns
    -------
    str
        The name with proper accented letters.
    """
    name = re.sub("([\u00b4\u00a8\u02dc\u02c6])\\s?([A-Za-z])",
                  lambda m: m.group(2) + _LOOSE_ACCENTS[m.group(1)], name or "")
    return unicodedata.normalize("NFC", name)


def split_name(full):
    """Split a full name into given and family names.

    Parameters
    ----------
    full : str
        ``"Given Names Family"`` or ``"Family, Given"``.

    Returns
    -------
    dict
        ``{"given": ..., "family": ...}``; particles such as "van" go with the family name.
    """
    full = clean_ws(full)
    if "," in full:
        family, given = [clean_ws(p) for p in full.split(",", 1)]
        return {"given": given, "family": family}
    parts = full.split(" ")
    suffix = ""
    if len(parts) > 2 and parts[-1].rstrip(".").lower() in {"jr", "sr", "ii", "iii"}:
        suffix = " " + parts.pop()
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in NAME_PARTICLES:
        i -= 1
    return {"given": " ".join(parts[:i]), "family": " ".join(parts[i:]) + suffix}


def first_family(meta):
    """Family name of the first author, or ``""``.

    Parameters
    ----------
    meta : dict
        Record with an ``authors`` list.

    Returns
    -------
    str
        Family name.
    """
    authors = meta.get("authors") or []
    return authors[0].get("family", "") if authors else ""


def name_token(family):
    """File-name/key form of a family name (``van der Berg`` -> ``VanDerBerg``).

    Parameters
    ----------
    family : str
        Family name.

    Returns
    -------
    str
        Alphanumeric token, each part capitalised.
    """
    parts = re.findall(r"[A-Za-z0-9]+", ascii_fold(family))
    return "".join(p[:1].upper() + p[1:] for p in parts) or "Unknown"


def short_title(title, limit=TITLE_CHARS):
    """Title part of a file name: capitalised words, stop words dropped, length-capped.

    Parameters
    ----------
    title : str
        Paper title (may contain LaTeX or tags).
    limit : int
        Maximum number of characters.

    Returns
    -------
    str
        Words joined by underscores.
    """
    plain = ascii_fold(latex_to_plain(strip_tags(title)))
    words = re.findall(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*", plain)
    if any(w.lower() not in STOPWORDS for w in words):
        words = [w for w in words if w.lower() not in STOPWORDS]
    keep = []
    for word in words:
        word = "-".join(p[:1].upper() + p[1:] for p in word.split("-"))
        if keep and len("_".join(keep + [word])) > limit:
            break
        keep.append(word)
    return "_".join(keep)[:limit] or "Untitled"


def slug(text, limit=32):
    """Tag-style form of a heading (``Thermalization in MPS`` -> ``thermalization-in-mps``).

    Parameters
    ----------
    text : str
        Heading text.
    limit : int
        Maximum length.

    Returns
    -------
    str
        Lower-case words joined by hyphens.
    """
    out = re.sub(r"[^a-z0-9]+", "-", ascii_fold(text).lower()).strip("-")
    if len(out) > limit:
        out = out[:limit + 1].rsplit("-", 1)[0] if "-" in out[:limit + 1] else out[:limit]
    return out.rstrip("-")


def clean_tags(tags):
    """Tidy a list of tags: strip, drop empties and duplicates, keep the order.

    Parameters
    ----------
    tags : list of str or str
        Tags (a comma-separated string is accepted).

    Returns
    -------
    list of str
        Cleaned tags.
    """
    if isinstance(tags, str):
        tags = tags.split(",")
    out, seen = [], set()
    for tag in tags or []:
        tag = re.sub(r"\s+", "-", str(tag).strip())
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def auto_summary(abstract, max_chars=400):
    """Placeholder summary: the first one or two sentences of the abstract.

    Parameters
    ----------
    abstract : str
        The paper's abstract.
    max_chars : int
        Soft cap on the length.

    Returns
    -------
    str
        Excerpt of the abstract.
    """
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", clean_ws(abstract))
    out = ""
    for count, sentence in enumerate(sentences):
        if out and (count >= 2 or len(out) + len(sentence) > max_chars):
            break
        out = (out + " " + sentence).strip()
    return out


# ---------------------------------------------------------------------------------------
# Reading PDFs
# ---------------------------------------------------------------------------------------
def file_sha1(path):
    """SHA-1 of a file's content.

    Parameters
    ----------
    path : Path
        File to hash.

    Returns
    -------
    str
        Hex digest.
    """
    digest = hashlib.sha1()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_pdf(path, pages=2):
    """Metadata and first-page text of a PDF.

    Parameters
    ----------
    path : Path
        PDF file.
    pages : int
        Number of pages of text to extract.

    Returns
    -------
    dict
        ``title``, ``subject``, ``doi`` (from the PDF metadata) and ``text``.
    """
    info = {"title": "", "subject": "", "doi": "", "text": ""}
    try:
        if pypdf is not None:
            reader = pypdf.PdfReader(str(path))
            meta = reader.metadata or {}
            info["title"] = clean_ws(str(meta.get("/Title") or ""))
            info["subject"] = clean_ws(str(meta.get("/Subject") or ""))
            info["doi"] = clean_ws(str(meta.get("/doi") or meta.get("/DOI") or ""))
            if pdfium is None:
                chunks = []
                for page in reader.pages[:pages]:
                    try:
                        chunks.append(page.extract_text() or "")
                    except Exception:  # damaged page: skip it
                        pass
                info["text"] = "\n".join(chunks)
        if pdfium is not None:
            doc = pdfium.PdfDocument(str(path))
            try:
                if pypdf is None:
                    meta = doc.get_metadata_dict()
                    info["title"] = clean_ws(meta.get("Title", ""))
                    info["subject"] = clean_ws(meta.get("Subject", ""))
                info["text"] = join_hyphens("\n".join(doc[i].get_textpage().get_text_range()
                                                      for i in range(min(pages, len(doc)))))
            finally:
                doc.close()
    except Exception as err:
        say(f"    ! could not read {Path(path).name}: {err}")
    return info


def full_text(path):
    """All text of a PDF, for full-text search.

    Parameters
    ----------
    path : Path
        PDF file.

    Returns
    -------
    str
        Text with normalised characters and white space ("" if none can be read).
    """
    text = ""
    try:
        if pdfium is not None:
            doc = pdfium.PdfDocument(str(path))
            try:
                text = " ".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
            finally:
                doc.close()
        elif pypdf is not None:
            reader = pypdf.PdfReader(str(path))
            parts = []
            for page in reader.pages:
                try:
                    parts.append(page.extract_text() or "")
                except Exception:
                    pass
            text = " ".join(parts)
    except Exception as err:
        say(f"    ! could not extract text from {Path(path).name}: {err}")
    return clean_ws(unicodedata.normalize("NFKC", join_hyphens(text)))


def _text_block(page, width, height):
    """Where the ink of a page is, with the margins trimmed (in PDF points).

    The page is looked at at low resolution; narrow strips beside the text (an arXiv stamp
    in the margin, line numbers) are ignored.

    Parameters
    ----------
    page : pypdfium2 page
        The page.
    width, height : float
        Its size in points.

    Returns
    -------
    tuple of float or None
        ``(left, right, top)``, top measured from the top edge; None for a blank page.
    """
    scale = 300 / width
    bitmap = page.render(scale=scale, grayscale=True)
    w, h, stride = bitmap.width, bitmap.height, bitmap.stride
    buf = bytes(bitmap.buffer)
    step = max(1, stride // max(w, 1))
    ink_of = bytes(255 - v if v < 200 else 0 for v in range(256))  # ignore faint background
    rows = [buf[y * stride:y * stride + w * step:step].translate(ink_of) for y in range(h)]
    cols = [0] * w
    for row in rows:
        if row.count(0) < w:
            for x, v in enumerate(row):
                cols[x] += v
    total = sum(cols)
    if not total:
        return None
    runs, gap = [], max(2, int(0.015 * w))  # columns with ink, small gaps (a gutter) bridged
    for x, v in enumerate(cols):
        if v:
            if runs and x - runs[-1][1] <= gap:
                runs[-1][1] = x
            else:
                runs.append([x, x])
    # keep blocks of text; drop faint or narrow strips (a stamp in the margin, line numbers)
    keep = [r for r in runs if sum(cols[r[0]:r[1] + 1]) >= 0.04 * total
            and r[1] - r[0] >= 0.08 * w] or runs
    left, right = min(r[0] for r in keep), max(r[1] for r in keep)
    top = next((y for y, row in enumerate(rows) if any(row[left:right + 1])), 0)
    return left / scale, (right + 1) / scale, top / scale


def png_gray4(width, height, rows):
    """Encode a 16-shade grayscale PNG (plain Python, no imaging library needed).

    Parameters
    ----------
    width, height : int
        Image size in pixels.
    rows : list of bytes
        ``height`` rows of ``width`` 8-bit gray values.

    Returns
    -------
    bytes
        The PNG file.
    """
    hi = bytes((v >> 4) << 4 for v in range(256))
    lo = bytes(v >> 4 for v in range(256))
    packed = []
    for row in rows:
        if len(row) % 2:
            row += b"\xff"
        a, b = row[0::2].translate(hi), row[1::2].translate(lo)
        # two 4-bit pixels per byte; adding the big integers never carries between bytes
        packed.append(b"\x00" + (int.from_bytes(a, "big") + int.from_bytes(b, "big")).to_bytes(len(a), "big"))

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 4, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(packed), 9)) + chunk(b"IEND", b""))


def make_thumbnail(path, out):
    """Save a preview of the top of a PDF's first page (title, authors, abstract).

    The margins are trimmed so the text is as large as possible; the image is a 16-shade
    grayscale PNG, sharp on high-resolution screens (needs pypdfium2, nothing else).

    Parameters
    ----------
    path : Path
        PDF file.
    out : Path
        Destination ``.png``.

    Returns
    -------
    bool
        True if the image was written.
    """
    if pdfium is None:
        return False
    try:
        doc = pdfium.PdfDocument(str(path))
        try:
            page = doc[0]
            if len(doc) > 1:
                first = page.get_textpage().get_text_range().lower()
                if any(m in first for m in COVER_PAGE_MARKERS):
                    page = doc[1]
            width, height = max(page.get_width(), 1.0), max(page.get_height(), 1.0)
            left, right, top = 0.0, width, 0.0
            block = _text_block(page, width, height)
            if block and block[1] - block[0] > 0.45 * width:
                pad = 0.02 * width
                left, right = max(0.0, block[0] - pad), min(width, block[1] + pad)
                top = max(0.0, block[2] - pad)
            scale = THUMB_WIDTH / (right - left)
            keep = min(height - top, (right - left) * THUMB_ASPECT)  # points shown, from the top
            bitmap = page.render(scale=scale, grayscale=True,
                                 crop=(left, height - top - keep, width - right, top))
            w, h, stride = bitmap.width, bitmap.height, bitmap.stride
            buf = bytes(bitmap.buffer)
        finally:
            doc.close()
        step = max(1, stride // max(w, 1))  # bytes per pixel: 1 if gray, else take one channel
        rows = [buf[y * stride:y * stride + w * step:step] for y in range(h)]
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_bytes(png_gray4(w, h, rows))
        os.replace(tmp, out)
        return True
    except Exception as err:
        say(f"    ! could not make a preview of {Path(path).name}: {err}")
        return False


def _clean_doi(doi):
    """Strip trailing punctuation picked up with a DOI."""
    doi = doi.strip()
    while doi and doi[-1] in ".,;:)]}>":
        doi = doi[:-1]
    return doi


def is_arxiv_doi(doi):
    """Whether a DOI is arXiv's own (``10.48550/arXiv.xxxx``) rather than a journal's."""
    return doi.lower().startswith("10.48550/")


def pretty_doi(doi):
    """Restore the usual capitalisation of APS DOIs, which Crossref returns in lower case.

    Parameters
    ----------
    doi : str
        DOI as returned by Crossref.

    Returns
    -------
    str
        E.g. ``10.1103/PhysRevB.102.014303`` for ``10.1103/physrevb.102.014303``.
    """
    m = re.match(r"(10\.1103/)(physrev(?:lett|research|applied|materials|fluids|[a-ex])"
                 r"|prxquantum|revmodphys)(\..*)$", doi, re.I)
    if not m:
        return doi
    code = m.group(2).lower()
    fixed = {"prxquantum": "PRXQuantum", "revmodphys": "RevModPhys"}.get(code)
    if not fixed:
        rest = code[len("physrev"):]
        fixed = "PhysRev" + (rest.upper() if len(rest) == 1 else rest.capitalize())
    return m.group(1) + fixed + m.group(3)


def find_ids(filename, info):
    """Find the arXiv ID and DOI of a PDF.

    Parameters
    ----------
    filename : str
        Current file name.
    info : dict
        Output of :func:`read_pdf`.

    Returns
    -------
    dict
        ``arxiv``, ``doi``, ``doi_trusted`` (DOI came from metadata or an APS-style name
        rather than free text) and ``version`` ("arxiv", "published" or "unknown").
    """
    stem = Path(filename).stem
    ids = {"arxiv": "", "doi": "", "doi_trusted": False, "version": "unknown"}

    stamp = ARXIV_STAMP_RE.search(info["text"])
    if stamp:
        ids["arxiv"] = stamp.group(1)
    else:
        m = ARXIV_NEW_NAME_RE.match(stem)
        if m:
            ids["arxiv"] = m.group(1)
        m = ARXIV_OLD_NAME_RE.match(stem)
        if m:
            ids["arxiv"] = m.group(1) + "/" + m.group(2)

    for source in (info["doi"], info["subject"]):
        m = DOI_RE.search(source)
        if m and not is_arxiv_doi(m.group(1)):
            ids["doi"], ids["doi_trusted"] = _clean_doi(m.group(1)), True
            break
        if m and not ids["arxiv"]:
            ids["arxiv"] = _clean_doi(m.group(1)).split("arXiv.", 1)[-1]
    if not ids["doi"]:
        for source in (stem, info["title"]):
            m = APS_RE.search(source)
            if m:
                code = APS_JOURNALS.get(m.group(1), m.group(1))
                ids["doi"] = f"10.1103/{code}.{m.group(2)}.{m.group(3)}"
                ids["doi_trusted"] = True
                break
    if not ids["doi"]:
        for m in DOI_RE.finditer(info["text"]):
            if not is_arxiv_doi(m.group(1)):
                ids["doi"] = _clean_doi(m.group(1))
                break

    if ids["arxiv"] and not ids["doi_trusted"]:
        ids["version"] = "arxiv"
    elif ids["doi"]:
        ids["version"] = "published"
    return ids


def title_hints(text):
    """Candidate titles from the text of a pasted link.

    Parameters
    ----------
    text : str
        Link text, e.g. ``"[2511.01822] Some title"`` or ``"Some title | Phys. Rev. B"``.

    Returns
    -------
    list of str
        Candidates, most likely first.
    """
    text = clean_ws(re.sub(r"^\[[^\]]*\]\s*", "", text or ""))
    out = []
    for cand in (text.split(" | ")[0], text):
        cand = clean_ws(cand)
        if cand and cand not in out:
            out.append(cand)
        short = clean_ws(re.split(r"\s[-\u2013\u2014]\s", cand)[0])
        if short and short not in out:
            out.append(short)
    return out


def ids_from_text(text, link_text=""):
    """Identifiers in a pasted link, arXiv ID, DOI or title.

    Parameters
    ----------
    text : str
        URL, ID, DOI or title.
    link_text : str
        Text shown for the link, used as a title if there is no identifier.

    Returns
    -------
    dict
        ``arxiv``, ``doi``, ``doi_trusted`` and ``titles`` (title candidates).
    """
    text = clean_ws(text)
    ids = {"arxiv": "", "doi": "", "doi_trusted": True, "titles": []}
    m = ARXIV_URL_RE.search(text) or ARXIV_ID_RE.match(text)
    if m:
        ids["arxiv"] = m.group(1)
        return ids
    url = urllib.parse.urlsplit(text) if text.lower().startswith("http") else None
    where = urllib.parse.unquote(url.path) if url else text
    m = re.search(r"nature\.com/articles/([A-Za-z0-9.\-]+)", text)
    if m:
        ids["doi"] = "10.1038/" + m.group(1)
        return ids
    m = DOI_RE.search(where)
    if m and not is_arxiv_doi(m.group(1)):
        ids["doi"] = _clean_doi(m.group(1))
        return ids
    m = APS_RE.search(where)
    if m:
        ids["doi"] = f"10.1103/{APS_JOURNALS.get(m.group(1), m.group(1))}.{m.group(2)}.{m.group(3)}"
        return ids
    ids["titles"] = title_hints(link_text or ("" if url else text))
    return ids


# ---------------------------------------------------------------------------------------
# Metadata services
# ---------------------------------------------------------------------------------------
_last_call = {}


def http_get(url, host_gap=0.0, retries=3, binary=False, max_bytes=None, hosts=None):
    """GET a URL politely, with retries.

    Parameters
    ----------
    url : str
        Address to fetch.
    host_gap : float
        Minimum seconds between calls to the same host (arXiv asks for 3 s).
    retries : int
        Attempts before giving up.
    binary : bool
        Return bytes instead of text.
    max_bytes : int, optional
        Refuse a response larger than this.
    hosts : tuple of str, optional
        Refuse a response that, after redirects, comes from another host (domain suffixes).

    Returns
    -------
    str, bytes or None
        Response body, or None for HTTP 404.

    Raises
    ------
    NetworkError
        If the host cannot be reached after all retries.
    """
    if State.offline:
        raise NetworkError("offline")
    host = urllib.parse.urlparse(url).netloc
    agent = USER_AGENT + (f" (mailto:{CONTACT_EMAIL})" if CONTACT_EMAIL else "")
    last_error = None
    for attempt in range(retries):
        wait = _last_call.get(host, 0.0) + host_gap - time.time()
        if wait > 0:
            time.sleep(wait)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": agent})
            with urllib.request.urlopen(request, timeout=60) as response:
                final = urllib.parse.urlparse(response.geturl()).hostname or ""
                if hosts and not any(final == h or final.endswith("." + h) for h in hosts):
                    raise NetworkError(f"{url} was redirected to {final}, which is not trusted")
                body = response.read(max_bytes + 1 if max_bytes else -1)
                if max_bytes and len(body) > max_bytes:
                    raise NetworkError(f"{url} is larger than {max_bytes // 1_000_000} MB")
            _last_call[host] = time.time()
            if body.strip():
                return body if binary else body.decode("utf-8", errors="replace")
            last_error = "empty response"
        except urllib.error.HTTPError as err:
            _last_call[host] = time.time()
            if err.code == 404:
                return None
            last_error = f"HTTP {err.code}"
            if err.code not in (408, 429, 500, 502, 503, 504):
                break
        except (urllib.error.URLError, OSError) as err:
            _last_call[host] = time.time()
            last_error = str(getattr(err, "reason", err))
        time.sleep(2 * (attempt + 1))
    raise NetworkError(f"{host}: {last_error}")


def arxiv_entries(params):
    """Query the arXiv API.

    Parameters
    ----------
    params : dict
        Query parameters (``id_list`` or ``search_query``...).

    Returns
    -------
    list of dict
        One normalised record per entry.
    """
    body = http_get(ARXIV_API + "?" + urllib.parse.urlencode(params), host_gap=3.0)
    if not body:
        return []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return []
    out = []
    for entry in root.findall("a:entry", ATOM_NS):
        get = lambda tag: clean_ws(entry.findtext(tag, default="", namespaces=ATOM_NS))  # noqa: E731
        m = re.search(r"arxiv\.org/abs/(.+?)(v\d+)?$", get("a:id"))
        if not m:  # error entries have an id under arxiv.org/api/errors
            continue
        category = entry.find("x:primary_category", ATOM_NS)
        out.append({
            "arxiv": m.group(1),
            "title": get("a:title"),
            "abstract": get("a:summary"),
            "authors": [split_name(a.findtext("a:name", default="", namespaces=ATOM_NS))
                        for a in entry.findall("a:author", ATOM_NS)],
            "year": int(get("a:published")[:4] or 0),
            "doi": get("x:doi"),
            "journal_ref": get("x:journal_ref"),
            "arxiv_category": category.get("term", "") if category is not None else "",
        })
    return out


def arxiv_lookup(arxiv_id):
    """Fetch one arXiv record by ID.

    Parameters
    ----------
    arxiv_id : str
        ``2004.09812`` or ``quant-ph/0401155`` (no version).

    Returns
    -------
    dict or None
        Normalised record.
    """
    entries = arxiv_entries({"id_list": arxiv_id})
    return entries[0] if entries else None


def same_authors(a, b):
    """Whether two records have the same (two or more) authors, by family name.

    Parameters
    ----------
    a, b : dict
        Records with ``authors`` lists.

    Returns
    -------
    bool
        True if the sets of folded family names agree and have at least two members.
    """
    names = lambda r: {fold_for_search(x.get("family", "")).split(" ")[-1]  # noqa: E731
                       for x in r.get("authors", [])}
    na, nb = names(a), names(b)
    return len(na) >= 2 and na == nb


def is_match(hit, target):
    """Decide whether a search hit is the same paper as ``target``.

    A near-identical title is enough; titles often change a little on publication, so
    a looser title match is accepted when the whole author list agrees.

    Parameters
    ----------
    hit, target : dict
        Normalised records (``title``, ``authors``, optional ``doi``).

    Returns
    -------
    float
        Match score (0 if not a match).
    """
    if hit.get("doi") and target.get("doi") and hit["doi"].lower() == target["doi"].lower():
        return 2.0
    score = similarity(hit["title"], target["title"])
    if score >= MATCH_THRESHOLD or (score >= 0.7 and same_authors(hit, target)):
        return score
    return 0.0


def _surname(family):
    """Last alphabetic word of a family name, for arXiv ``au:`` queries."""
    parts = re.findall(r"[A-Za-z]+", ascii_fold(family))
    return parts[-1] if parts else ""


def arxiv_search(target):
    """Find the arXiv version of a published paper.

    Parameters
    ----------
    target : dict
        Normalised published record (``title``, ``authors``, ``doi``, ``year``).

    Returns
    -------
    dict or None
        Best matching arXiv record.
    """
    words = [w for w in norm_title(target["title"]).split()
             if w not in STOPWORDS and len(w) > 2][:8]
    surnames = [_surname(a.get("family", "")) for a in target.get("authors", [])[:2]]
    surnames = [s for s in surnames if s]
    queries = []
    if words:
        queries.append(" AND ".join([f"ti:{w}" for w in words] +
                                    [f"au:{s}" for s in surnames[:1]]))
    if len(surnames) == 2:
        queries.append(f"au:{surnames[0]} AND au:{surnames[1]}")
    for query in queries:
        best, best_score = None, 0.0
        for entry in arxiv_entries({"search_query": query, "max_results": 25}):
            if target.get("year") and entry["year"] > target["year"] + 1:
                continue
            score = is_match(entry, target)
            if score > best_score:
                best, best_score = entry, score
        if best:
            return best
    return None


def from_crossref(msg):
    """Normalise a Crossref ``work`` message.

    Parameters
    ----------
    msg : dict
        The ``message`` field of a Crossref response.

    Returns
    -------
    dict
        Normalised record.
    """
    raw_title = (msg.get("title") or [""])[0]
    subtitle = (msg.get("subtitle") or [""])[0]
    kind = msg.get("type", "")
    if subtitle and kind in BOOK_TYPES:
        raw_title = f"{raw_title}: {subtitle}"
    year = 0
    for field in ("published-print", "published-online", "issued", "published"):
        parts = (msg.get(field) or {}).get("date-parts") or [[None]]
        if parts[0] and parts[0][0]:
            year = int(parts[0][0])
            break
    people = msg.get("author") or msg.get("editor") or []
    abstract = re.sub(r"^\s*Abstract\s*", "", strip_tags(msg.get("abstract", "")))
    return {
        "doi": pretty_doi(msg.get("DOI", "")),
        "title": strip_tags(raw_title),
        "title_has_math": "<mml:" in raw_title or "<math" in raw_title,
        "authors": [{"given": fix_accents(clean_ws(a.get("given", ""))),
                     "family": fix_accents(clean_ws(a.get("family") or a.get("name", "")))}
                    for a in people],
        "editors_only": not msg.get("author") and bool(msg.get("editor")),
        "journal": strip_tags((msg.get("container-title") or [""])[0]),
        "journal_abbr": strip_tags((msg.get("short-container-title") or [""])[0]),
        "publisher": clean_ws(msg.get("publisher", "")),
        "volume": msg.get("volume", ""),
        "issue": msg.get("issue", ""),
        "pages": msg.get("page") or msg.get("article-number", ""),
        "year": year,
        "type": kind,
        "abstract": abstract,
    }


def crossref_work(doi):
    """Fetch one Crossref record by DOI.

    Parameters
    ----------
    doi : str
        The DOI.

    Returns
    -------
    dict or None
        Normalised record, or None if Crossref does not know the DOI.
    """
    body = http_get(f"{CROSSREF_API}/{urllib.parse.quote(doi, safe='/:;()')}", host_gap=0.3)
    try:
        return from_crossref(json.loads(body)["message"]) if body else None
    except (ValueError, KeyError):
        return None


def crossref_search(target, min_year=0, types=ARTICLE_TYPES):
    """Find the published version of a paper (or a book) by title and authors.

    Parameters
    ----------
    target : dict
        Record with ``title`` and (optionally) ``authors``.
    min_year : int
        Ignore hits published before this year.
    types : set of str
        Crossref record types to accept.

    Returns
    -------
    dict or None
        Best hit (see :func:`is_match`).
    """
    title, family = target["title"], first_family(target)
    params = {"query.bibliographic": latex_to_plain(title), "rows": 10}
    if family:
        params["query.author"] = " ".join(a.get("family", "")
                                          for a in target.get("authors", [])[:3])
    body = http_get(CROSSREF_API + "?" + urllib.parse.urlencode(params), host_gap=0.3)
    try:
        items = json.loads(body)["message"]["items"] if body else []
    except (ValueError, KeyError):
        return None
    best, best_score = None, 0.0
    for item in items:
        hit = from_crossref(item)
        if hit["type"] not in types or (min_year and hit["year"] < min_year):
            continue
        if re.match(r"(erratum|publisher|reply|comment on|corrigendum)", hit["title"], re.I):
            continue
        if family and fold_for_search(family) not in fold_for_search(first_family(hit)):
            continue
        score = is_match(hit, target)
        if score > best_score:
            best, best_score = hit, score
    if best is None and types & BOOK_TYPES:
        # Some books are indexed only through their chapters, whose DOIs extend the book's.
        for item in items:
            hit = from_crossref(item)
            if hit["type"] == "book-chapter" and "." in hit["doi"].split("/", 1)[-1] \
                    and similarity(hit["journal"], title) >= MATCH_THRESHOLD:
                book = crossref_work(hit["doi"].rsplit(".", 1)[0])
                if book and book["type"] in BOOK_TYPES:
                    return book
    return best


def fetch_metadata(ids, info):
    """Identify a paper and merge its arXiv and published metadata.

    Bibliographic fields (authors, journal, year...) come from the published version
    whenever one exists; the abstract and arXiv link come from arXiv.

    Parameters
    ----------
    ids : dict
        ``arxiv``, ``doi``, ``doi_trusted`` and optionally ``titles`` (title guesses).
    info : dict
        Output of :func:`read_pdf` (used to check DOIs found in free text), or ``{}``.

    Returns
    -------
    dict or None
        Merged metadata, or None if the paper could not be identified.

    Raises
    ------
    NetworkError
        If a service cannot be reached.
    """
    ax = arxiv_lookup(ids["arxiv"]) if ids.get("arxiv") else None
    cr = None
    candidates = []
    if ax and ax["doi"]:
        candidates.append((ax["doi"], True))
    if ids.get("doi"):
        candidates.append((ids["doi"], ids.get("doi_trusted", True)))
    for doi, trusted in candidates:
        work = crossref_work(doi)
        if not work:
            continue
        if not trusted:  # DOI read from page text: make sure it is this paper's
            reference = ax["title"] if ax else info.get("title", "")
            ok = (similarity(work["title"], reference) >= 0.8 if reference else False) \
                or title_in_text(work["title"], info.get("text", ""))
            if not ok:
                continue
        cr = work
        break
    if ax and not cr:
        cr = crossref_search(ax, ax["year"] - 1)
    if cr and not ax and cr["type"] in ARTICLE_TYPES:
        ax = arxiv_search(cr)
    if not ax and not cr:
        guesses = list(ids.get("titles") or [])
        if info.get("title") and info["title"] not in guesses:
            guesses.append(info["title"])
        for guess in guesses:
            if len(guess.split()) >= 3 and not APS_RE.search(guess):
                cr = crossref_search({"title": guess, "authors": []},
                                     types=ARTICLE_TYPES | BOOK_TYPES)
                if cr:
                    break
        if cr and cr["type"] in ARTICLE_TYPES:
            ax = arxiv_search(cr)
    if not ax and not cr:
        return None

    use_cr_title = cr and cr["title"] and not cr["title_has_math"]
    return {
        "title": cr["title"] if use_cr_title else (ax or cr)["title"],
        "authors": (cr["authors"] if cr and cr["authors"] else ax["authors"]),
        "editors_only": bool(cr and cr.get("editors_only")),
        "year": (cr["year"] if cr and cr["year"] else (ax["year"] if ax else 0)),
        "journal": cr["journal"] if cr else "",
        "journal_abbr": cr["journal_abbr"] if cr else "",
        "publisher": cr["publisher"] if cr else "",
        "volume": cr["volume"] if cr else "",
        "issue": cr["issue"] if cr else "",
        "pages": cr["pages"] if cr else "",
        "doi": cr["doi"] if cr else "",
        "type": cr["type"] if cr else "preprint",
        "arxiv": ax["arxiv"] if ax else "",
        "arxiv_category": ax["arxiv_category"] if ax else "",
        "journal_ref": ax["journal_ref"] if ax else "",
        "abstract": (ax["abstract"] if ax and ax["abstract"] else (cr or {}).get("abstract", "")),
        "published": bool(cr),
    }


class UnsafePDF(ValueError):
    """A file that is not a plain PDF (the message says why)."""


MAX_PDF_BYTES = 200_000_000       # larger downloads are refused
_ACTIVE_CONTENT = ("/JavaScript", "/JS", "/Launch", "/RichMedia", "/XFA", "/SubmitForm",
                   "/ImportData")


def check_pdf(data, what="The file", active=True):
    """Make sure bytes are a complete, readable PDF without active content.

    Checked: the PDF signature at the start and the end marker near the end; that it
    opens and has pages; and that it has no JavaScript, launch actions, embedded files,
    rich media or form submission (which some PDF readers would run or open).

    Parameters
    ----------
    data : bytes
        The file.
    what : str
        Name used in error messages.
    active : bool
        Also refuse active content (for downloads). False checks only that it is a PDF
        (for your own files saved from the reader).

    Raises
    ------
    UnsafePDF
        If any check fails.
    """
    if not data.startswith(b"%PDF-"):
        raise UnsafePDF(f"{what} is not a PDF.")
    if len(data) > MAX_PDF_BYTES:
        raise UnsafePDF(f"{what} is larger than {MAX_PDF_BYTES // 1_000_000} MB.")
    if b"%%EOF" not in data[-4096:]:
        raise UnsafePDF(f"{what} is incomplete (no end-of-file marker).")
    found = set()
    if pypdf is not None:
        import io
        try:
            reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted:
                reader.decrypt("")
            if len(reader.pages) < 1:
                raise UnsafePDF(f"{what} has no pages.")
            seen = set()

            def walk(obj, depth=0):
                if depth > 60:
                    return
                if isinstance(obj, pypdf.generic.IndirectObject):
                    key = (obj.idnum, obj.generation)
                    if key in seen:
                        return
                    seen.add(key)
                    obj = obj.get_object()
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if k in _ACTIVE_CONTENT:
                            found.add(k)
                        if k == "/S" and v in ("/JavaScript", "/Launch", "/SubmitForm", "/ImportData"):
                            found.add(str(v))
                        if k == "/Subtype" and v == "/FileAttachment":
                            found.add("attached file")
                        if k != "/Parent":
                            walk(v, depth + 1)
                elif isinstance(obj, list):
                    for v in obj:
                        walk(v, depth + 1)

            if active:
                walk(reader.trailer["/Root"])
                if reader.attachments:
                    found.add("attached file")
        except UnsafePDF:
            raise
        except Exception as err:
            raise UnsafePDF(f"{what} cannot be read as a PDF ({err.__class__.__name__}).")
    elif active:  # no PDF library: look for the markers in the raw bytes
        found = {k for k in _ACTIVE_CONTENT if k.encode() + b" " in data or k.encode() + b"(" in data}
    if found:
        raise UnsafePDF(f"{what} contains active content ({', '.join(sorted(found))}), "
                        "which a plain paper does not need; it was not saved.")


def download_arxiv_pdf(arxiv_id, dest):
    """Download a paper's PDF from arXiv.

    Parameters
    ----------
    arxiv_id : str
        arXiv identifier (no version).
    dest : Path
        Destination file.

    Raises
    ------
    NetworkError
        If the download fails or is not a PDF.
    """
    if not re.fullmatch(r"(\d{4}\.\d{4,5}|[a-z][a-z.-]*/\d{7})(v\d+)?", arxiv_id or ""):
        raise ValueError(f"'{arxiv_id}' is not an arXiv identifier")
    body = http_get(f"https://arxiv.org/pdf/{arxiv_id}", host_gap=3.0, binary=True,
                    max_bytes=MAX_PDF_BYTES, hosts=("arxiv.org",))
    if not body:
        raise NetworkError(f"arXiv did not return a PDF for {arxiv_id}")
    check_pdf(body, f"The download for arXiv:{arxiv_id}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(body)
    os.replace(tmp, dest)


class SummaryError(ValueError):
    """A summary could not be written (the message says why, for the page)."""


SUMMARY_TASK = ("two or three sentences for a theoretical physicist's literature list: what "
                "the paper does (the system or model and the method) and its key finding. Be "
                "specific: name the model and method and state the main result. Plain prose, no "
                "preamble, no lists or headings; write any maths inline in LaTeX between $...$.")


def excerpt(text, limit):
    """At most ``limit`` characters of a paper: its beginning and its end (the conclusions).

    Parameters
    ----------
    text : str
        Full text.
    limit : int
        Maximum length.

    Returns
    -------
    str
        The text, shortened in the middle if needed.
    """
    if len(text) <= limit:
        return text
    head = int(limit * 0.75)
    return text[:head] + "\n[...]\n" + text[-(limit - head):]


def paper_details(record, text, limit):
    """Title, authors, venue, abstract and (part of) the text of a paper, for a prompt.

    Parameters
    ----------
    record : dict
        Library record.
    text : str
        The paper's text ("" if it has no PDF).
    limit : int
        Maximum number of characters of text.

    Returns
    -------
    str
        The details, one per line.
    """
    short, full = authors_text(record, limit=8)
    where = " ".join(str(x) for x in (record.get("journal_abbr") or record.get("journal") or
                                       ("arXiv " + record["arxiv"] if record.get("arxiv") else ""),
                                       record.get("year") or "") if x)
    body = (f"Text of the paper{' (shortened)' if len(text) > limit else ''}:\n{excerpt(text, limit)}"
            if text.strip() else "(No PDF is available: base the summary on the abstract.)")
    return (f"Title: {record.get('title', '')}\nAuthors: {full}\nPublished: {where}\n"
            f"Abstract: {record.get('abstract', '') or '(none)'}\n{body}")


def make_summary_prompt(record, text, limit=SUMMARY_CHARS):
    """Prompt asking Claude to summarise one paper (for the API or a claude.ai chat)."""
    return f"Summarise this paper in {SUMMARY_TASK} Reply with the summary only.\n\n" + \
        paper_details(record, text, limit)


def make_summaries_prompt(items):
    """Prompt asking Claude to summarise several papers at once (for a claude.ai chat).

    Parameters
    ----------
    items : list of (str, dict, str)
        Key, record and text of each paper.

    Returns
    -------
    str
        The prompt; the reply has a line ``=== key`` before each summary.
    """
    limit = max(3000, min(12_000, 200_000 // max(len(items), 1)))
    parts = [f"Below are {len(items)} papers. For each, write {SUMMARY_TASK}\n\n"
             "Reply with one block per paper and nothing else: a line '=== ' followed by the "
             "paper's key, then the summary on the next line(s). For example:\n\n"
             "=== Smith2020\nThe paper ...\n\nThe papers:"]
    for key, record, text in items:
        parts.append(f"=== {key}\n" + paper_details(record, text, limit))
    return "\n\n".join(parts)


def claude_summary(record, text, api_key):
    """Ask Claude (the Anthropic API) for a two- or three-sentence summary of a paper.

    Parameters
    ----------
    record : dict
        Library record (title, authors, year, journal and abstract are used).
    text : str
        The paper's text from its PDF ("" if there is none: the abstract is used).
    api_key : str
        Anthropic API key.

    Returns
    -------
    str
        The summary.

    Raises
    ------
    SummaryError
        With a readable reason (bad key, no credit, no connection...).
    """
    prompt = make_summary_prompt(record, text)
    body = json.dumps({"model": ANTHROPIC_MODEL, "max_tokens": 500,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    request = urllib.request.Request(
        os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/") + "/v1/messages",
        data=body,
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            reply = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            detail = ""
        reasons = {401: "The Anthropic API key was not accepted (check ANTHROPIC_API_KEY).",
                   403: "This API key may not use the Anthropic API.",
                   429: "Too many requests to the Anthropic API: wait a minute and try again.",
                   529: "Claude is busy right now: try again in a minute."}
        raise SummaryError(reasons.get(err.code) or detail or f"Anthropic API error {err.code}.")
    except (urllib.error.URLError, OSError) as err:
        raise SummaryError(f"Could not reach the Anthropic API (no internet connection?): {err}")
    summary = clean_ws("".join(b.get("text", "") for b in reply.get("content", [])
                               if b.get("type") == "text"))
    if not summary:
        raise SummaryError("Claude returned no summary.")
    return summary


# ---------------------------------------------------------------------------------------
# Records, keys, names, BibTeX
# ---------------------------------------------------------------------------------------
META_FIELDS = ("title", "authors", "editors_only", "year", "journal", "journal_abbr",
               "publisher", "volume", "issue", "pages", "doi", "type", "arxiv",
               "arxiv_category", "journal_ref", "abstract", "published")
FIELD_ORDER = ("id", "key", "state", "title", "authors", "year", "journal", "journal_abbr",
               "publisher", "volume", "issue", "pages", "doi", "arxiv", "arxiv_category",
               "journal_ref", "url", "type", "published", "projects", "tags",
               "reading_status", "starred", "summary", "summary_source", "notes", "abstract",
               "link_only", "locked", "added", "inbox", "checked", "removed_on", "keep_both", "files",
               "removed_files")


def ordered(record):
    """Return a record with its fields in a readable order (unknown fields last).

    Parameters
    ----------
    record : dict
        Library record.

    Returns
    -------
    dict
        Same content, ordered.
    """
    out = {k: record[k] for k in FIELD_ORDER if k in record}
    out.update({k: v for k, v in record.items() if k not in out})
    return out


def new_record(**fields):
    """A new library record with every field present.

    Parameters
    ----------
    **fields
        Initial values.

    Returns
    -------
    dict
        The record.
    """
    rec = {"id": secrets.token_hex(4), "state": "unidentified", "title": "", "authors": [],
           "year": 0, "arxiv": "", "doi": "", "projects": [], "tags": [],
           "reading_status": "", "starred": False, "summary": "", "summary_source": "auto",
           "notes": "", "link_only": False, "locked": False, "added": today(), "inbox": True,
           "files": []}
    rec.update(fields)
    if not rec["inbox"]:
        del rec["inbox"]  # only papers in the New tab carry the field
    return rec


def normalise_record(rec):
    """Bring a record from an older library.json up to date (in place).

    Parameters
    ----------
    rec : dict
        Library record.
    """
    if "state" not in rec and rec.get("status") in ("ok", "unidentified", "missing"):
        rec["state"] = rec.pop("status")
    defaults = new_record()
    for field in ("projects", "tags", "reading_status", "starred", "notes", "link_only",
                  "locked", "files", "summary", "summary_source", "state"):
        rec.setdefault(field, defaults[field])
    rec.setdefault("id", secrets.token_hex(4))
    for f in rec["files"] + rec.get("removed_files", []):
        f.setdefault("folder", "")


def make_key(record, taken):
    """BibTeX key ``FamilyYear`` (``b``, ``c``... appended on collisions).

    Parameters
    ----------
    record : dict
        Identified record.
    taken : set of str
        Keys already in use (lower case); the new key is added.

    Returns
    -------
    str
        The key.
    """
    base = name_token(first_family(record)) + str(record.get("year") or "")
    key, letter = base, ord("b")
    while key.lower() in taken:
        key, letter = base + chr(letter), letter + 1
    taken.add(key.lower())
    return key


def file_stem(record):
    """Standard file-name stem ``FamilyYear_Short_Title``.

    Parameters
    ----------
    record : dict
        Identified record.

    Returns
    -------
    str
        The stem.
    """
    return f"{name_token(first_family(record))}{record.get('year') or ''}_" \
           f"{short_title(record.get('title', ''))}"


def _bib_text(text):
    """Escape characters that break BibTeX/LaTeX outside maths."""
    return re.sub(r"(?<!\\)([&%#])", r"\\\1", text)


def bibtex(record):
    """BibTeX entry with the essential fields only.

    Published papers give ``@article`` (author, title, journal, volume, pages, year,
    doi), books ``@book``, preprints arXiv's own ``@misc`` form with ``eprint``.

    Parameters
    ----------
    record : dict
        Identified record.

    Returns
    -------
    str
        The entry.
    """
    names = []
    for a in record.get("authors", []):
        family, given = a.get("family", ""), a.get("given", "")
        names.append(f"{family}, {given}" if given else "{" + family + "}")
    people = "editor" if record.get("editors_only") else "author"
    fields = [(people, " and ".join(names)),
              ("title", "{" + _bib_text(record.get("title", "")) + "}")]
    kind_of = record.get("type", "")
    if record.get("published") and kind_of in BOOK_TYPES:
        kind = "book"
        fields += [("publisher", _bib_text(record.get("publisher", ""))),
                   ("year", str(record.get("year") or "")), ("doi", record.get("doi", ""))]
    elif record.get("published") and record.get("doi"):
        kind = {"proceedings-article": "inproceedings",
                "book-chapter": "incollection"}.get(kind_of, "article")
        venue = record.get("journal_abbr") or record.get("journal", "")
        fields.append(("journal" if kind == "article" else "booktitle", _bib_text(venue)))
        pages = record.get("pages", "")
        if re.fullmatch(r"\w+-\w+", pages):
            pages = pages.replace("-", "--")
        fields += [("volume", record.get("volume", "")), ("pages", pages),
                   ("year", str(record.get("year") or "")), ("doi", record["doi"])]
    elif record.get("arxiv"):
        kind = "misc"
        fields += [("year", str(record.get("year") or "")), ("eprint", record["arxiv"]),
                   ("archivePrefix", "arXiv"),
                   ("primaryClass", record.get("arxiv_category", ""))]
    else:
        kind = "misc"
        fields += [("year", str(record.get("year") or "")), ("doi", record.get("doi", "")),
                   ("url", record.get("url", ""))]
    fields = [(k, v) for k, v in fields if v]
    width = max(len(k) for k, _ in fields)
    body = ",\n".join(f"  {k.ljust(width)} = {{{v}}}" for k, v in fields)
    return f"@{kind}{{{record['key']},\n{body}\n}}"


def venue_text(record):
    """Short citation shown in the Journal column.

    Parameters
    ----------
    record : dict
        Library record.

    Returns
    -------
    str
        E.g. ``Phys. Rev. X 5, 011022``, ``Springer (book)`` or ``arXiv:2603.29196``.
    """
    if record.get("published") and record.get("type") in BOOK_TYPES:
        return f"{record.get('publisher') or 'Book'} (book)"
    if record.get("published"):
        text = record.get("journal_abbr") or record.get("journal", "")
        if record.get("volume"):
            text += f" {record['volume']}"
        if record.get("pages"):
            text += f", {record['pages']}"
        return text
    if record.get("arxiv"):
        cat = f" [{record['arxiv_category']}]" if record.get("arxiv_category") else ""
        return f"arXiv:{record['arxiv']}{cat}"
    return ""


def authors_text(record, limit=3):
    """Short and full author strings.

    Parameters
    ----------
    record : dict
        Library record.
    limit : int
        Number of family names before "et al.".

    Returns
    -------
    tuple of str
        ``(short, full)``.
    """
    authors = record.get("authors", [])
    families = [a.get("family", "") for a in authors]
    short = ", ".join(families[:limit]) + (" et al." if len(families) > limit else "")
    full = ", ".join(clean_ws(f"{a.get('given', '')} {a.get('family', '')}") for a in authors)
    if record.get("editors_only") and short:
        short += " (eds.)"
    return short, full


def apply_meta(record, meta):
    """Copy fetched metadata into a record and mark it identified.

    Parameters
    ----------
    record : dict
        Record to update in place.
    meta : dict
        Output of :func:`fetch_metadata`.
    """
    for field in META_FIELDS:
        record[field] = meta.get(field, record.get(field))
    record["state"] = "ok"


def volume_pending(rec):
    """Whether a published journal article still lacks its volume or pages.

    Journals (e.g. APS) register a paper's DOI when it is published online, often before
    it is in an issue; Crossref then has no volume or article number yet.

    Parameters
    ----------
    rec : dict
        Library record.

    Returns
    -------
    bool
        True if the citation is still incomplete.
    """
    return bool(rec.get("published") and rec.get("type") == "journal-article" and rec.get("doi")
                and not (rec.get("volume") and rec.get("pages")))


def same_paper(rec, meta):
    """Whether a record and fetched metadata describe the same paper (DOI or arXiv ID).

    Parameters
    ----------
    rec : dict
        Library record.
    meta : dict
        Fetched metadata.

    Returns
    -------
    bool
        True if they share a DOI or an arXiv ID.
    """
    doi, ax = (meta.get("doi") or "").lower(), meta.get("arxiv") or ""
    return bool((doi and (rec.get("doi") or "").lower() == doi) or
                (ax and rec.get("arxiv") == ax))


def merge_into(keep, other):
    """Merge a record into another one describing the same paper (in place).

    Parameters
    ----------
    keep : dict
        Record that stays.
    other : dict
        Record merged into it (its PDFs, tags, notes, star and status are kept).
    """
    keep["files"] += other["files"]
    keep["projects"] = clean_tags(keep["projects"] + other["projects"])
    keep["tags"] = clean_tags(keep["tags"] + other["tags"])
    if other.get("summary_source", "auto") != "auto" and keep.get("summary_source", "auto") == "auto":
        keep["summary"], keep["summary_source"] = other["summary"], other["summary_source"]
    keep["starred"] = bool(keep.get("starred") or other.get("starred"))
    keep["reading_status"] = keep.get("reading_status") or other.get("reading_status", "")
    if keep["files"]:
        keep["link_only"] = False
        if keep.get("state") == "missing":
            keep["state"] = "ok"
            keep.pop("removed_on", None)


def save_text(path, text):
    """Write a text file atomically (temporary file, then replace).

    Parameters
    ----------
    path : Path
        Destination.
    text : str
        Content.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    for attempt in range(6):  # OneDrive or an editor may hold the file for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.5)


# ---------------------------------------------------------------------------------------
# Reading lists
# ---------------------------------------------------------------------------------------
def parse_reading_list(text):
    """Find the links in a pasted reading list (e.g. an Obsidian note) and their headings.

    Lines that are reading-order words ("Now", "Someday"...) set the reading status of
    the links below them; other headings and link-less bullet points become tags.

    Parameters
    ----------
    text : str
        Markdown or plain text.

    Returns
    -------
    tuple
        ``(items, skipped)``: one dict per link (``text``, ``url``, ``headings``,
        ``section``), and the link-less topics that had no links under them.
    """
    items, topics = [], []
    section, group, bullets = "", "", []  # bullets: [(indent, topic dict)]
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        links = [(clean_ws(t), u) for t, u in LINK_RE.findall(line)]
        links += [("", u) for u in URL_RE.findall(LINK_RE.sub(" ", line))]
        bullet = BULLET_RE.match(line)
        if bullet:
            indent = len(bullet.group(1).expandtabs(4))
            while bullets and bullets[-1][0] >= indent:
                bullets.pop()
            if not links:
                topic = {"name": clean_ws(LINK_RE.sub(" ", bullet.group(2))).strip(":"),
                         "count": 0, "section": section, "group": group}
                topics.append(topic)
                bullets.append((indent, topic))
                continue
        elif not links:
            heading = HEADING_RE.match(line)
            name = clean_ws(heading.group(2) if heading else line).strip(":")
            bullets = []
            if name.lower() in STATUS_WORDS:
                section, group = name, ""
            else:
                group = name
            continue
        context = ([group] if group else []) + [b[1]["name"] for b in bullets]
        for b in bullets:
            b[1]["count"] += len(links)
        for link_text, url in links:
            items.append({"text": link_text, "url": url.rstrip(".,;"),
                          "headings": context, "section": section})
    skipped = [t["name"] for t in topics if t["count"] == 0]
    return items, skipped


# ---------------------------------------------------------------------------------------
# The library
# ---------------------------------------------------------------------------------------
class Library:
    """One library folder: its PDFs, database, caches and outputs.

    Parameters
    ----------
    root : Path
        Library folder (holds ``papers/``).
    tools : Path
        Folder holding this script, ``library.json`` and the caches.
    """

    def __init__(self, root, tools):
        self.root = Path(root)
        self.tools = Path(tools)
        self.papers = self.root / PAPERS_DIR
        self.db_path = self.tools / DB_NAME
        self.text_dir = self.tools / CACHE_DIR / "text"
        self.thumb_dir = self.tools / CACHE_DIR / "previews-hd"
        self.trash_dir = self.tools / TRASH_DIR
        self.backup_dir = self.tools / BACKUP_DIR
        self.notes_dir = self.root / NOTES_DIR
        self.lock = threading.RLock()
        self._fulltext = None
        self.serving = False
        self._note_cache = {}
        self.db = self._load()
        self._migrate_notes()

    # --- database --------------------------------------------------------------------
    def _load(self):
        """Read library.json (an empty library if it does not exist)."""
        if self.db_path.exists():
            try:
                with open(self.db_path, encoding="utf-8-sig") as fh:
                    db = json.load(fh)
                if not isinstance(db, dict) or not isinstance(db.get("papers", []), list):
                    raise ValueError("unexpected structure")
            except ValueError as err:
                raise SystemExit(
                    f"\n{self.db_path} is damaged ({err}).\nNothing was changed. Fix the file "
                    f"(e.g. a missing comma after a hand edit), or replace it with the newest "
                    f"copy in {self.backup_dir}, then start again.")
        else:
            db = {}
        db.setdefault("papers", [])
        db.setdefault("trash", [])
        for rec in db["papers"]:
            normalise_record(rec)
        if "scanned" not in db:
            # Has a scan ever found PDFs nobody knew? Written from the first save on, so
            # a library.json without it predates the New tab: it has been scanned.
            db["scanned"] = bool(db["papers"])
        conflicts = [p.name for p in self.tools.glob("library*.json")
                     if p.name != DB_NAME and p.is_file()]
        if conflicts:
            say(f"  ! Found {', '.join(conflicts)} next to {DB_NAME}: probably a OneDrive "
                "conflict copy (the library was used on two computers at once). Compare "
                f"it with {DB_NAME}, keep the right one and delete the other.")
        return db

    @property
    def records(self):
        """List of all records."""
        return self.db["papers"]

    def find(self, rid):
        """Record with a given ``id`` (or key)."""
        for rec in self.records:
            if rec.get("id") == rid or (rec.get("key") and rec.get("key") == rid):
                return rec
        raise ValueError(f"No paper {rid!r} in the library (reload the page).")

    def save(self, outputs=True):
        """Write library.json (keeping backups) and, by default, the page and .bib.

        Parameters
        ----------
        outputs : bool
            Also rewrite library.html and library.bib.
        """
        with self.lock:
            for rec in self.records:  # a paper given a topic has been looked at
                if rec.get("inbox") and rec.get("tags"):
                    del rec["inbox"]
            # Reorder in place: code elsewhere may hold references to these records.
            self.records.sort(key=lambda r: (r.get("added", ""), r.get("key") or r.get("title", "")))
            text = json.dumps({**self.db, "papers": [ordered(r) for r in self.records]},
                              indent=2, ensure_ascii=False) + "\n"
            old = self.db_path.read_text(encoding="utf-8") if self.db_path.exists() else None
            if text != old:
                if old:
                    self._backup(old)
                save_text(self.db_path, text)
            if outputs:
                save_text(self.root / HTML_NAME, self.page("static"))
                entries = [bibtex(r) for r in sorted(self.shown(), key=lambda r: r.get("key", ""))
                           if r.get("state") == "ok"]
                save_text(self.root / BIB_NAME, "\n\n".join(entries) + "\n")

    def _backup(self, old_text):
        """Keep a dated copy of the previous library.json (at most one per hour)."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        backups = sorted(self.backup_dir.glob("library_*.json"))
        if backups and time.time() - backups[-1].stat().st_mtime < BACKUP_EVERY:
            return
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        save_text(self.backup_dir / f"library_{stamp}.json", old_text)
        backups = sorted(self.backup_dir.glob("library_*.json"))
        for old in backups[:-KEEP_BACKUPS]:
            try:
                old.unlink()
            except OSError:
                pass

    def shown(self):
        """Records shown in the library (not removed)."""
        return [r for r in self.records if r.get("state") != "missing"]

    # --- notes (one Markdown file per paper) -------------------------------------------
    def note_path(self, rec):
        """File holding a paper's notes: ``notes/<key>.md``.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        Path
            The file (which may not exist yet).
        """
        return self.notes_dir / f"{rec.get('key') or '_unidentified-' + rec['id']}.md"

    @staticmethod
    def _front_matter(rec):
        """Header written at the top of a note file (for reading it outside the app)."""
        short, full = authors_text(rec, limit=99)
        return ("---\n"
                f"paper: {rec.get('key') or rec['id']}\n"
                f"title: {json.dumps(rec.get('title', ''), ensure_ascii=False)}\n"
                f"authors: {json.dumps(full, ensure_ascii=False)}\n"
                f"year: {rec.get('year') or ''}\n"
                "---\n\n")

    def read_note(self, rec):
        """A paper's notes and the version of its file.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        tuple of (str, str)
            The notes (without the header) and a version tag ("" if there is no file).
        """
        path = self.note_path(rec)
        try:
            st = path.stat()
        except OSError:
            return "", ""
        version = f"{int(st.st_mtime * 1000)}-{st.st_size}"
        cached = self._note_cache.get(path)
        if cached and cached[0] == version:
            return cached[1], version
        try:
            text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        except (OSError, UnicodeDecodeError):
            return "", version
        m = re.match(r"---\n.*?\n---[ \t]*\n", text, re.S)
        body = (text[m.end():] if m else text).strip("\n")
        self._note_cache[path] = (version, body)
        return body, version

    def write_note(self, rec, body, base=None):
        """Save a paper's notes (an empty text deletes the file).

        Parameters
        ----------
        rec : dict
            Library record.
        body : str
            The notes.
        base : str, optional
            Version the editor started from; if the file has changed since (e.g. it
            was edited in VS Code), nothing is written.

        Returns
        -------
        str
            The new version tag.

        Raises
        ------
        ConflictError
            If the file changed after ``base``.
        """
        with self.lock:
            path = self.note_path(rec)
            current = self.read_note(rec)[1]
            if base is not None and current != base:
                raise ConflictError("These notes were changed in another program since you "
                                    "opened them. Reload them first (your text is kept in "
                                    "the editor).")
            body = str(body).replace("\r\n", "\n").strip("\n")
            if not body.strip():
                if path.exists():
                    path.unlink()
                return ""
            save_text(path, self._front_matter(rec) + body + "\n")
            return self.read_note(rec)[1]

    def ensure_note_file(self, rec):
        """Create a paper's note file (header only) if it does not exist; return its path."""
        path = self.note_path(rec)
        if not path.exists():
            save_text(path, self._front_matter(rec))
        return path

    def _migrate_notes(self):
        """Move notes kept in library.json by earlier versions into note files."""
        moved = False
        for rec in self.records:
            text = rec.pop("notes", None)
            if text:
                moved = True
                if not self.note_path(rec).exists():
                    save_text(self.note_path(rec), self._front_matter(rec) + text.strip() + "\n")
        if moved:
            say(f"  moved notes into {NOTES_DIR}/")

    def _merge_notes(self, keep, other):
        """Append the notes of ``other`` to those of ``keep`` and remove its file."""
        body, _ = self.read_note(other)
        if body:
            mine, _ = self.read_note(keep)
            if body not in mine:
                self.write_note(keep, "\n\n".join(t for t in (mine, body) if t))
        path = self.note_path(other)
        if path.exists() and path != self.note_path(keep):
            path.unlink()

    # --- scanning --------------------------------------------------------------------
    def folders(self):
        """Sub-folders of ``papers/`` (posix paths, relative), sorted."""
        out = []
        if self.papers.is_dir():
            for dirpath, dirnames, _ in os.walk(self.papers):
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                rel = Path(dirpath).relative_to(self.papers).as_posix()
                if rel != ".":
                    out.append(rel)
        return sorted(out, key=str.lower)

    def _gather_strays(self, dry_run):
        """Move PDFs dropped straight into the library folder into ``papers/``."""
        strays = sorted(p for p in self.root.iterdir()
                        if p.is_file() and p.suffix.lower() == ".pdf")
        if not dry_run:
            self.papers.mkdir(exist_ok=True)
        for path in strays:
            target, n = self.papers / path.name, 2
            while target.exists():
                target, n = self.papers / f"{path.stem}_{n}{path.suffix}", n + 1
            say(f"  moving {path.name} into {PAPERS_DIR}/")
            if not dry_run:
                try:
                    path.rename(target)
                except OSError as err:
                    say(f"    ! could not move {path.name} (open elsewhere?): {err}")

    def _walk(self):
        """All PDFs under ``papers/``, hashing only new or changed files.

        Unchanged files (same size and modification time as last time) are not read, so
        OneDrive "online-only" files stay online-only.

        Returns
        -------
        list of dict
            ``folder``, ``name``, ``sha1``, ``size``, ``mtime`` per file.
        """
        out = []
        if not self.papers.is_dir():
            return out
        index = {(f["folder"], f["name"]): f for r in self.records for f in r["files"]}
        for dirpath, dirnames, filenames in os.walk(self.papers):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            rel = Path(dirpath).relative_to(self.papers).as_posix()
            folder = "" if rel == "." else rel
            for name in sorted(filenames):
                if not name.lower().endswith(".pdf") or name.endswith(".part"):
                    continue
                path = Path(dirpath) / name
                try:
                    st = path.stat()
                except OSError:
                    continue
                size, mtime = st.st_size, int(st.st_mtime)
                known = index.get((folder, name))
                if known and known.get("size") == size and known.get("mtime") == mtime \
                        and known.get("sha1"):
                    sha1 = known["sha1"]
                else:
                    try:
                        sha1 = file_sha1(path)
                    except OSError as err:
                        say(f"  ! could not read {folder}/{name}: {err}")
                        continue
                out.append({"folder": folder, "name": name, "sha1": sha1,
                            "size": size, "mtime": mtime})
        return out

    def _match(self, found):
        """Attach found PDFs to records by content; return the PDFs nobody knows.

        Parameters
        ----------
        found : list of dict
            Output of :meth:`_walk`.

        Returns
        -------
        list of list of dict
            Locations of each new file content (identical copies grouped together).
        """
        by_sha = {}
        for loc in found:
            by_sha.setdefault(loc["sha1"], []).append(loc)
        pending = []
        for rec in self.records:
            entries = {}
            for e in rec["files"] + rec.get("removed_files", []):
                entries.setdefault(e["sha1"], e)
            before = {(f["folder"], f["name"]) for f in rec["files"]}
            files, gone = [], []
            for sha1, e in entries.items():
                locs = by_sha.pop(sha1, [])
                if locs:
                    base = {k: v for k, v in e.items() if k != "removed_on"}
                    files += [{**base, **loc} for loc in locs]
                else:
                    gone.append((e, (e["folder"], e["name"]) in before))
            pending.append((rec, files, gone))
        # A file whose content changed where it was (edited in another program) is the
        # same file: it keeps its paper, even if the new content cannot be identified.
        unknown = {(loc["folder"], loc["name"].lower()): loc for locs in by_sha.values() for loc in locs}
        for rec, files, gone in pending:
            removed = []
            for e, was_there in gone:
                loc = unknown.pop((e["folder"], e["name"].lower()), None) if was_there else None
                if loc is not None:
                    by_sha[loc["sha1"]].remove(loc)
                    if not by_sha[loc["sha1"]]:
                        del by_sha[loc["sha1"]]
                    files.append({**{k: v for k, v in e.items() if k != "removed_on"}, **loc})
                    where = f"{e['folder']}/" if e["folder"] else ""
                    say(f"  ~ {where}{e['name']} has changed (edited in another program?)")
                    continue
                if was_there:
                    where = f"{e['folder']}/" if e["folder"] else ""
                    say(f"  - {where}{e['name']} is no longer in {PAPERS_DIR}/")
                    e = {**e, "removed_on": today()}
                removed.append(e)
            rec["files"] = files
            if removed:
                rec["removed_files"] = removed
            else:
                rec.pop("removed_files", None)
            if files:
                if rec.get("state") == "missing":
                    rec["state"] = "ok" if rec.get("key") else "unidentified"
                    rec.pop("removed_on", None)
                    say(f"  + {files[0]['name']} is back ({rec.get('key') or rec['title'][:50]})")
                rec["link_only"] = False
            elif not rec.get("link_only") and rec.get("state") != "missing":
                rec["state"] = "missing"
                rec["removed_on"] = today()
        return list(by_sha.values())

    def _identify(self, groups):
        """Identify new PDFs and file them under new or existing records.

        Parameters
        ----------
        groups : list of list of dict
            Output of :meth:`_match`.
        """
        for locs in groups:
            loc = locs[0]
            path = self.papers / loc["folder"] / loc["name"]
            where = f"{loc['folder']}/" if loc["folder"] else ""
            say(f"  + {where}{loc['name']}")
            info = read_pdf(path)
            ids = find_ids(loc["name"], info)
            meta = self._try_fetch(ids, info, loc["name"])
            entries = [{**l, "version": ids["version"], "original_name": l["name"]} for l in locs]
            twin = next((r for r in self.records if r.get("state") in ("ok", "missing")
                         and meta and same_paper(r, meta)), None)
            if twin is not None:
                twin["files"] += entries
                twin["link_only"] = False
                if twin.get("state") == "missing":
                    twin["state"] = "ok"
                    twin.pop("removed_on", None)
                say(f"    belongs to {twin.get('key') or twin['title'][:60]}")
                continue
            # The first scan that finds PDFs finds a whole library, not "new papers"
            # to look at (also when that scan failed half-way and runs again).
            rec = new_record(title=info["title"] or Path(loc["name"]).stem,
                             arxiv=ids["arxiv"], doi=ids["doi"], files=entries,
                             inbox=bool(self.db.get("scanned")))
            if meta:
                apply_meta(rec, meta)
                say(f"    {first_family(rec)} {rec['year']}: {rec['title'][:70]}"
                    + ("" if rec["published"] else "  [preprint]"))
            else:
                say("    ! not identified: add its DOI or arXiv ID in the app (or in "
                    f"{DB_NAME}) and run again")
            self.records.append(rec)

    def _try_fetch(self, ids, info, label):
        """:func:`fetch_metadata` that switches to offline mode if the network is down."""
        if State.offline:
            return None
        try:
            return fetch_metadata(ids, info)
        except NetworkError as err:
            say(f"    ! network unavailable ({err}); continuing offline. "
                f"{label} stays unidentified until the next online run.")
            State.offline = True
            return None

    def _retry(self, refresh):
        """Identify records given an ID by hand, check old preprints for a published
        version, check published papers still missing their volume or pages (journals
        often register a paper before it is in an issue), and with ``refresh`` re-fetch
        all metadata."""
        now = _dt.date.today()
        for rec in list(self.records):
            if State.offline:
                return
            retry = rec.get("state") == "unidentified" and (rec.get("doi") or rec.get("arxiv"))
            again = refresh and rec.get("state") == "ok" and not rec.get("locked")
            try:
                last = _dt.date.fromisoformat(rec.get("checked") or rec.get("added") or "2000-01-01")
            except ValueError:
                last = _dt.date(2000, 1, 1)
            stale = (rec.get("state") == "ok" and not rec.get("published") and not rec.get("locked")
                     and rec.get("arxiv") and (now - last).days >= RECHECK_DAYS)
            pending = (rec.get("state") == "ok" and volume_pending(rec) and not rec.get("locked")
                       and (now - last).days >= PENDING_RECHECK_DAYS)
            if not (retry or again or stale or pending):
                continue
            if stale and not (retry or again):
                say(f"  checking whether {rec.get('key')} has been published ...")
            elif pending and not (retry or again):
                say(f"  checking whether {rec.get('key')} has its volume and pages yet ...")
            stale = stale or pending
            ids = {"arxiv": rec.get("arxiv", ""), "doi": rec.get("doi", ""), "doi_trusted": True}
            meta = self._try_fetch(ids, {}, rec.get("key") or rec.get("title", ""))
            if not meta:
                if stale and not State.offline:
                    rec["checked"] = today()
                continue
            twin = next((r for r in self.records if r is not rec and
                         r.get("state") in ("ok", "missing") and same_paper(r, meta)), None)
            if twin is not None and retry:
                self._merge_notes(twin, rec)
                merge_into(twin, rec)
                self._retire_key(rec.get("key"), rec.get("rekey") or rec)
                self.records.remove(rec)
                say(f"  ~ merged into {twin.get('key')} (same paper)")
                continue
            was_published, was_pending = rec.get("published"), volume_pending(rec)
            apply_meta(rec, meta)
            rec["checked"] = today()
            note = "  (now published!)" if rec["published"] and not was_published else \
                "  (volume and pages added)" if was_pending and not volume_pending(rec) else ""
            if retry or again or note:
                say(f"  ~ updated {rec.get('key') or rec['title'][:60]}{note}")

    def _retire_key(self, key, ids):
        """Keep a key that no longer belongs to any entry from being given to another paper.

        Parameters
        ----------
        key : str
            The key (may be cited in your papers).
        ids : dict
            ``doi`` and ``arxiv`` of the paper it stood for (re-adding that paper gives
            the key back).
        """
        if key:
            self.db.setdefault("retired_keys", {})[key] = {
                "doi": (ids.get("doi") or "").lower(), "arxiv": ids.get("arxiv") or ""}

    def _move_note(self, rec, old_key):
        """Move a paper's notes from the file of ``old_key`` to the file of its key."""
        old = {"id": rec["id"], "key": old_key}
        old_path, new_path = self.note_path(old), self.note_path(rec)
        if old_path == new_path or not old_path.exists():
            return
        body = self.read_note(old)[0]
        mine = self.read_note(rec)[0] if new_path.exists() else ""
        if body and body not in mine:
            self.write_note(rec, "\n\n".join(t for t in (mine, body) if t))
        old_path.unlink()

    def _finalise(self):
        """Assign keys, placeholder summaries and states.

        A key is never given to a different paper: keys of deleted or re-identified
        entries stay reserved (re-adding the same paper gives its key back), and so do
        names of existing notes files.
        """
        retired = self.db.setdefault("retired_keys", {})
        taken = {r["key"].lower() for r in self.records if r.get("key")}
        taken |= {k.lower() for k in retired}
        if self.notes_dir.is_dir():
            taken |= {p.stem.lower() for p in self.notes_dir.glob("*.md")}
        for rec in self.records:
            if rec.get("state") == "ok" and rec.get("rekey"):
                old = rec.pop("rekey")
                base = name_token(first_family(rec)) + str(rec.get("year") or "")
                key = rec.get("key") or ""
                if key.lower() != base.lower() and not (
                        key[:-1].lower() == base.lower() and key[-1:] in "bcdefghijklmnopqrstuvwxyz"):
                    self._retire_key(key, old)  # it named another paper: keep it reserved
                    rec["key"] = ""
                    rec["_old_key"] = key
            if rec.get("state") == "ok" and not rec.get("key"):
                old_key = rec.pop("_old_key", "")
                doi, ax = (rec.get("doi") or "").lower(), rec.get("arxiv") or ""
                back = next((k for k, v in retired.items()
                             if (doi and v.get("doi") == doi) or (ax and v.get("arxiv") == ax)), None)
                if back is not None:
                    del retired[back]
                    rec["key"] = back
                    taken.add(back.lower())
                else:
                    rec["key"] = make_key(rec, taken)
                self._move_note(rec, old_key)
            if rec.get("state") == "ok" and rec.get("summary_source", "auto") == "auto":
                rec["summary"] = auto_summary(rec.get("abstract", ""))
                rec["summary_source"] = "auto"
            if not rec["files"] and rec.get("link_only") and rec.get("state") == "missing":
                rec["state"] = "ok" if rec.get("key") else "unidentified"

    def _caches(self):
        """Make missing first-page images and search text (once per PDF)."""
        for name in ("thumbs", "previews"):  # lower-resolution previews of earlier versions
            old = self.tools / CACHE_DIR / name
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
        todo = {}
        for rec in self.records:
            for f in rec["files"]:
                need_text = (pypdf is not None or pdfium is not None) and \
                    not (self.text_dir / f"{f['sha1']}.txt").exists()
                need_thumb = pdfium is not None and not (self.thumb_dir / f"{f['sha1']}.png").exists() \
                    and not (self.thumb_dir / f"{f['sha1']}.none").exists()
                if need_text or need_thumb:
                    todo.setdefault(f["sha1"], (f, need_text, need_thumb))
        if not todo:
            return
        say(f"  preparing previews and search text for {len(todo)} file(s)")
        for sha1, (f, need_text, need_thumb) in todo.items():
            path = self.papers / f["folder"] / f["name"]
            if need_text:
                save_text(self.text_dir / f"{sha1}.txt", full_text(path))
            if need_thumb and not make_thumbnail(path, self.thumb_dir / f"{sha1}.png"):
                save_text(self.thumb_dir / f"{sha1}.none", "")  # do not retry every run
        self._fulltext = None

    def _rename(self, dry_run):
        """Rename every PDF of an identified paper to its standard name."""
        plan, used = [], {}

        def take(folder, name):
            used.setdefault(folder, set()).add(name.lower())

        for rec in self.records:
            if rec.get("state") != "ok":
                for f in rec["files"]:
                    take(f["folder"], f["name"])
        rank = {"published": 0, "unknown": 1, "arxiv": 2}
        for rec in self.records:
            if rec.get("state") != "ok" or not rec["files"]:
                continue
            stem = file_stem(rec)
            files = sorted(rec["files"], key=lambda f: (
                rank.get(f.get("version"), 1) if rec.get("published") else 0, f["name"]))
            count = {}
            for f in files:
                i = count.get(f["folder"], 0)
                count[f["folder"]] = i + 1
                suffix = "" if i == 0 else ("_arXiv" if f.get("version") == "arxiv"
                                            and rec.get("published") else f"_{i + 1}")
                name, n = f"{stem}{suffix}.pdf", 2
                while name.lower() in used.get(f["folder"], set()):
                    name, n = f"{stem}{suffix}_{n}.pdf", n + 1
                take(f["folder"], name)
                if name != f["name"]:
                    plan.append((f, name))
        if not plan:
            return
        say(f"\nRenaming {len(plan)} file(s):")
        staged = []
        for f, name in plan:
            where = f"{f['folder']}/" if f["folder"] else ""
            say(f"    {where}{f['name']}  ->  {name}")
            if dry_run:
                continue
            folder = self.papers / f["folder"]
            tmp = folder / f".renaming_{f['sha1'][:12]}.pdf"
            try:
                (folder / f["name"]).rename(tmp)
                staged.append((f, name, tmp))
            except OSError as err:
                say(f"    ! could not rename {f['name']} (open elsewhere?): {err}")
        for f, name, tmp in staged:
            target, n = tmp.parent / name, 2
            while target.exists():
                target, n = tmp.parent / f"{Path(name).stem}_{n}.pdf", n + 1
            tmp.rename(target)
            f["name"] = target.name
            f["mtime"] = int(target.stat().st_mtime)

    def scan(self, refresh=False, rename=True, dry_run=False, summarize=False):
        """Bring the database in line with the folder.

        Parameters
        ----------
        refresh : bool
            Re-fetch metadata of every unlocked paper.
        rename : bool
            Rename PDFs to the standard names.
        dry_run : bool
            Report only; change nothing on disk.
        summarize : bool
            Replace placeholder summaries using the Anthropic API.
        """
        with self.lock:
            State.offline = State.offline_requested
            self._gather_strays(dry_run)
            new = self._match(self._walk())
            self._identify(new)
            if new and not dry_run:
                self.db["scanned"] = True  # from now on, PDFs found are new papers
            self._retry(refresh)
            self._finalise()
            if summarize and not dry_run:
                self.summarize("placeholders")
            if rename:
                self._rename(dry_run)
            if not dry_run:
                self._caches()
                self.save()
            self._fulltext = None
            if self.serving:
                self.warm_up()

    def quick_sync(self):
        """Re-read the folder without identifying new PDFs or renaming (fast)."""
        with self.lock:
            new = self._match(self._walk())
            if new:
                say(f"  {len(new)} new PDF(s) found: press Rescan to add them")
            self._finalise()

    def _paper_text(self, rec):
        """A paper's full text from the search cache (or its PDF), or "" if it has none."""
        for f in rec["files"]:
            cached = self.text_dir / f"{f['sha1']}.txt"
            if cached.exists():
                return join_hyphens(cached.read_text(encoding="utf-8"))
            path = self.papers / f["folder"] / f["name"]
            if path.exists():
                return full_text(path)
        return ""

    def _summary_targets(self, ids):
        """Records named by ids, or every paper whose summary is still a placeholder."""
        if ids == "placeholders":
            return [r for r in self.records if r.get("state") == "ok"
                    and r.get("summary_source", "auto") == "auto"]
        if not isinstance(ids, list) or not ids:
            raise ValueError("No papers given.")
        return [self.find(rid) for rid in ids]

    def chat_prompt(self, ids):
        """A prompt to paste into a claude.ai chat, which then writes the summaries.

        Parameters
        ----------
        ids : list of str or "placeholders"
            Record ids, or every paper whose summary is still the start of its abstract.

        Returns
        -------
        dict
            ``prompt`` and ``papers`` (id, key and title of each paper in it).
        """
        with self.lock:
            recs = self._summary_targets(ids)
            if not recs:
                raise ValueError("No paper needs a summary.")
            items = [(rec.get("key") or rec["id"], rec, self._paper_text(rec)) for rec in recs]
        if len(items) == 1:
            prompt = make_summary_prompt(items[0][1], items[0][2], PASTE_CHARS)
        else:
            prompt = make_summaries_prompt(items)
        return {"prompt": prompt,
                "papers": [{"id": r["id"], "key": k, "title": r["title"]} for k, r, _ in items]}

    def set_summaries(self, items):
        """Save summaries written by Claude in a chat (pasted into the page).

        Parameters
        ----------
        items : list of dict
            ``id`` and ``summary`` of each paper.

        Returns
        -------
        int
            Number of summaries saved.
        """
        with self.lock:
            done = 0
            for item in items:
                text = str(item.get("summary", "")).replace("\r\n", "\n").strip()
                if not text:
                    continue
                rec = self.find(str(item.get("id", "")))
                rec["summary"], rec["summary_source"] = text, "claude"
                done += 1
            if done:
                self.save()
            return done

    def summarize(self, ids):
        """Have Claude write the summaries of some papers (needs ANTHROPIC_API_KEY).

        Parameters
        ----------
        ids : list of str or "placeholders"
            Record ids, or "placeholders" for every paper whose summary is still the
            start of its abstract.

        Returns
        -------
        dict
            ``done``: number of summaries written.

        Raises
        ------
        SummaryError
            If there is no API key, or a request fails (summaries written before it stay).
        """
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise SummaryError(NO_KEY_MESSAGE)
        with self.lock:
            todo = []
            for rec in self._summary_targets(ids):
                rid = rec["id"]
                todo.append((rid, {k: rec.get(k) for k in ("title", "authors", "editors_only", "year",
                                                         "journal", "journal_abbr", "arxiv", "abstract")},
                             self._paper_text(rec), rec.get("key") or rec["title"][:50]))
        done = 0
        for rid, info, text, label in todo:
            say(f"  asking Claude to summarise {label} ...")
            summary = claude_summary(info, text, api_key)  # slow: the library stays usable
            with self.lock:
                rec = self.find(rid)
                rec["summary"], rec["summary_source"] = summary, "claude-api"
                self.save()
            done += 1
        say(f"  {done} summar{'y' if done == 1 else 'ies'} written by Claude")
        return {"done": done}

    # --- page data -------------------------------------------------------------------
    def rows(self):
        """Data for the page: one dict per record, plus the trash and the folders.

        Returns
        -------
        dict
            ``papers``, ``trash``, ``folders``.
        """
        rows = []
        for rec in self.records:
            notes, notes_version = self.read_note(rec)
            short, full = authors_text(rec)
            files = [{"folder": f["folder"], "name": f["name"], "sha1": f["sha1"],
                      "version": f.get("version", ""), "edited": bool(f.get("original"))}
                     for f in rec["files"]]
            folder_projects = sorted({f["folder"].split("/")[0] for f in files if f["folder"]},
                                     key=str.lower)
            file_ids = sorted(f"{f['sha1']}:{f['folder']}" for f in rec["files"])
            thumb = ""
            if files and (self.thumb_dir / f"{files[0]['sha1']}.png").exists():
                thumb = files[0]["sha1"]
            rows.append({
                "id": rec["id"], "key": rec.get("key", ""), "state": rec.get("state", ""),
                "title": rec.get("title", ""), "authors": short, "authors_full": full,
                "year": rec.get("year") or "", "journal": rec.get("journal", ""),
                "venue": venue_text(rec), "published": bool(rec.get("published")),
                "doi": rec.get("doi", ""), "arxiv": rec.get("arxiv", ""),
                "url": rec.get("url", ""),
                "summary": rec.get("summary", ""),
                "summary_auto": rec.get("summary_source", "auto") == "auto",
                "summary_by_claude": rec.get("summary_source") in ("claude", "claude-api"),
                "abstract": rec.get("abstract", ""), "notes": notes,
                "notes_version": notes_version,
                "tags": rec.get("tags", []), "projects": rec.get("projects", []),
                "folder_projects": folder_projects,
                "reading_status": rec.get("reading_status", ""),
                "starred": bool(rec.get("starred")), "link_only": bool(rec.get("link_only")),
                "locked": bool(rec.get("locked")),
                "added": rec.get("added", ""), "removed_on": rec.get("removed_on", ""),
                "new": bool(rec.get("inbox")) and rec.get("state") != "missing",
                "files": files, "thumb": thumb,
                "duplicate": len(files) > 1 and file_ids != sorted(rec.get("keep_both") or []),
                "volume_pending": volume_pending(rec),
                "bibtex": bibtex(rec) if rec.get("state") == "ok" else "",
                "first_author": first_family(rec),
                "journal_abbr": rec.get("journal_abbr", ""),
            })
        trash = []
        for t in self.db["trash"]:
            if (self.trash_dir / t["file"]).exists():
                trash.append(t)
        return {"papers": rows, "trash": trash, "folders": self.folders()}

    def page(self, mode, token=""):
        """The library page.

        Parameters
        ----------
        mode : str
            ``"static"`` (read-only file) or ``"app"`` (served by :func:`serve`).
        token : str
            Secret the page sends with every request in app mode.

        Returns
        -------
        str
            Complete HTML document.
        """
        template = (Path(__file__).resolve().parent / UI_TEMPLATE).read_text(encoding="utf-8")
        title = LIBRARY_TITLE or (self.root.name.strip("_ .") or "Literature")
        tools_rel = os.path.relpath(self.tools, self.root).replace(os.sep, "/")
        config = {
            "mode": mode, "token": token, "title": title,
            "papersDir": PAPERS_DIR, "thumbDir": f"{tools_rel}/{CACHE_DIR}/previews-hd",
            "generated": _dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "statuses": list(STATUSES), "previews": pdfium is not None,
            "claudeKey": mode == "app" and bool(os.environ.get("ANTHROPIC_API_KEY", "").strip()),
        }
        safe = lambda obj: json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731
        return (template.replace("__TITLE__", html.escape(title))
                .replace("__CONFIG__", safe(config)).replace("__DATA__", safe(self.rows())))

    # --- edits from the app ----------------------------------------------------------
    def update(self, rid, fields):
        """Edit a record's own fields.

        Parameters
        ----------
        rid : str
            Record id.
        fields : dict
            Any of ``tags``, ``projects``, ``notes``, ``reading_status``, ``starred``,
            ``summary``, ``doi``, ``arxiv``, ``locked``.

        Returns
        -------
        dict
            ``needs_id`` (a DOI or arXiv ID was added, so the paper must be looked up)
            and ``notes_version`` (version of the note file after saving notes).
        """
        with self.lock:
            rec = self.find(rid)
            old_ids = (rec.get("doi", ""), rec.get("arxiv", ""))
            out = {"needs_id": False}
            for field, value in fields.items():
                if field == "notes_version":
                    continue
                if field in ("tags", "projects"):
                    rec[field] = clean_tags(value)
                elif field == "notes":
                    out["notes_version"] = self.write_note(rec, value, fields.get("notes_version"))
                elif field == "reading_status":
                    if value not in STATUSES and value not in ("", None):
                        raise ValueError(f"unknown reading status {value!r}")
                    rec["reading_status"] = value or ""
                elif field in ("starred", "locked"):
                    rec[field] = bool(value)
                elif field == "summary":
                    text = clean_ws(str(value))
                    rec["summary"] = text
                    rec["summary_source"] = "manual" if text else "auto"
                elif field in ("doi", "arxiv"):
                    value = clean_ws(str(value))
                    if field == "doi":
                        value = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", value, flags=re.I)
                    else:
                        m = ARXIV_URL_RE.search(value) or ARXIV_ID_RE.match(value)
                        value = m.group(1) if m else value
                    rec[field] = value
                else:
                    raise ValueError(f"cannot edit {field}")
            new_ids = (rec.get("doi", ""), rec.get("arxiv", ""))
            if new_ids != old_ids:
                # An identifier left unchanged belonged to the old match: drop it.
                if new_ids[0] != old_ids[0] and new_ids[1] == old_ids[1]:
                    rec["arxiv"] = ""
                elif new_ids[1] != old_ids[1] and new_ids[0] == old_ids[0]:
                    rec["doi"] = ""
                if rec.get("doi") or rec.get("arxiv"):
                    rec["state"] = "unidentified"  # look it up again
                    if rec.get("key"):  # its key may name the wrong paper: check it then
                        rec.setdefault("rekey", {"doi": old_ids[0], "arxiv": old_ids[1]})
            self._finalise()
            self.save()
            out["needs_id"] = rec.get("state") == "unidentified" and bool(rec.get("doi") or rec.get("arxiv"))
            return out

    def update_many(self, ids, changes):
        """Apply the same change to several records at once (one save).

        Parameters
        ----------
        ids : list of str
            Record ids.
        changes : dict
            Any of ``add_tags`` and ``remove_tags`` (lists of topics; removing compares
            without case), ``reading_status`` ("" for none), ``starred`` (bool) and
            ``inbox`` (bool: false takes papers out of the *New* tab, true puts back
            those without a topic).

        Returns
        -------
        dict
            ``changed``: number of records that changed.

        Raises
        ------
        ValueError
            For an unknown change, a bad value, no ids or an unknown id (nothing is
            changed then).
        """
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise ValueError("no papers given")
        if not isinstance(changes, dict) or not changes:
            raise ValueError("no change given")
        unknown = set(changes) - {"add_tags", "remove_tags", "reading_status", "starred", "inbox"}
        if unknown:
            raise ValueError(f"cannot change {', '.join(sorted(unknown))} for several papers")
        status = changes.get("reading_status")
        if "reading_status" in changes and status not in STATUSES and status not in ("", None):
            raise ValueError(f"unknown reading status {status!r}")
        for field in ("starred", "inbox"):
            if field in changes and not isinstance(changes[field], bool):
                raise ValueError(f"{field} must be true or false")
        for field in ("add_tags", "remove_tags"):
            value = changes.get(field)
            if value is not None and not (isinstance(value, list)
                                          and all(isinstance(t, str) for t in value)):
                raise ValueError(f"{field} must be a list of topics")
        add = clean_tags(changes.get("add_tags") or [])
        remove = {t.lower() for t in clean_tags(changes.get("remove_tags") or [])}
        with self.lock:
            by_id = {r.get("id"): r for r in self.records}
            # all found, or nothing done (find also accepts keys and words the error)
            recs = [by_id.get(rid) or self.find(rid) for rid in dict.fromkeys(ids)]
            changed = 0
            for rec in recs:
                before = (list(rec.get("tags", [])), rec.get("reading_status", ""),
                          bool(rec.get("starred")), bool(rec.get("inbox")))
                tags = [t for t in rec.get("tags", []) if t.lower() not in remove]
                rec["tags"] = clean_tags(tags + add)
                if "reading_status" in changes:
                    rec["reading_status"] = status or ""
                if "starred" in changes:
                    rec["starred"] = bool(changes["starred"])
                if changes.get("inbox") is True and not rec["tags"]:
                    rec["inbox"] = True
                elif changes.get("inbox") is False or rec["tags"]:
                    rec.pop("inbox", None)  # a paper given a topic has been looked at
                after = (rec["tags"], rec.get("reading_status", ""), bool(rec.get("starred")),
                         bool(rec.get("inbox")))
                changed += before != after
            if changed:
                self.save()
            return {"changed": changed}

    def trash_file(self, rid, sha1, folder):
        """Move one PDF of a record into the trash folder.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the file.
        folder : str
            Its folder under ``papers/``.
        """
        with self.lock:
            rec = self.find(rid)
            f = next((f for f in rec["files"] if f["sha1"] == sha1 and f["folder"] == folder), None)
            if f is None:
                raise ValueError("That PDF is no longer there. Reload the page.")
            self.trash_dir.mkdir(parents=True, exist_ok=True)
            target = self.trash_dir / f"{sha1[:12]}_{f['name']}"
            shutil.move(str(self.papers / folder / f["name"]), str(target))
            self.db["trash"].append({"file": target.name, "name": f["name"], "folder": folder,
                                     "sha1": sha1, "record": rec["id"], "title": rec["title"],
                                     "key": rec.get("key", ""), "date": today()})
            say(f"  moved {f['name']} to the trash")
            self.quick_sync()
            self.save()

    def restore_trash(self, name):
        """Put a trashed PDF back where it was.

        Parameters
        ----------
        name : str
            File name inside the trash folder.
        """
        with self.lock:
            t = next((t for t in self.db["trash"] if t["file"] == name), None)
            if t is None or not (self.trash_dir / name).exists():
                raise ValueError("That file is no longer in the trash. Reload the page.")
            folder = self.papers / t["folder"]
            folder.mkdir(parents=True, exist_ok=True)
            target, n = folder / t["name"], 2
            while target.exists():
                target, n = folder / f"{Path(t['name']).stem}_{n}.pdf", n + 1
            shutil.move(str(self.trash_dir / name), str(target))
            self.db["trash"].remove(t)
            say(f"  restored {target.name}")
            self.quick_sync()
            self.save()

    def purge_trash(self, name):
        """Delete a trashed PDF for good.

        Parameters
        ----------
        name : str
            File name inside the trash folder.
        """
        with self.lock:
            t = next((t for t in self.db["trash"] if t["file"] == name), None)
            if t is None:
                raise ValueError("That file is no longer in the trash. Reload the page.")
            path = self.trash_dir / name
            if path.exists():
                path.unlink()
            self.db["trash"].remove(t)
            self.save()

    def forget(self, rid):
        """Delete a removed paper's entry (and any of its PDFs in the trash) for good.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            if rec["files"]:
                raise ValueError("This paper still has a PDF in the papers folder; move it to "
                                 "the trash first.")
            hashes = {f["sha1"] for f in rec.get("removed_files", [])}
            for t in [t for t in self.db["trash"] if t["record"] == rid or t["sha1"] in hashes]:
                path = self.trash_dir / t["file"]
                if path.exists():
                    path.unlink()
                self.db["trash"].remove(t)
            note = self.note_path(rec)
            if note.exists():
                self.trash_dir.mkdir(parents=True, exist_ok=True)
                target, n = self.trash_dir / f"notes_{note.name}", 2
                while target.exists():
                    target, n = self.trash_dir / f"notes_{note.stem}_{n}.md", n + 1
                shutil.move(str(note), str(target))
            self._retire_key(rec.get("key"), rec)
            self.records.remove(rec)
            say(f"  forgot {rec.get('key') or rec['title'][:60]}")
            self.save()

    def keep_as_link(self, rid):
        """Keep a removed paper's entry without a PDF.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            rec["link_only"] = True
            rec["state"] = "ok" if rec.get("key") else "unidentified"
            rec.pop("removed_on", None)
            self.save()

    def keep_both(self, rid):
        """Accept a record's current PDFs as intended duplicates.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            rec["keep_both"] = sorted(f"{f['sha1']}:{f['folder']}" for f in rec["files"])
            self.save()

    def _write_pdf(self, path, data):
        """Replace a PDF's content safely (temporary file, then rename; retries while locked)."""
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(data)
        for attempt in range(6):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 5:
                    tmp.unlink()
                    raise ValueError("Could not save: the PDF is open in another program.")
                time.sleep(0.5)

    def _file_changed(self, rec, f, folder, old_sha1):
        """Record a PDF's new content after the app changed it."""
        path = self.papers / folder / f["name"]
        st = path.stat()
        new_sha1 = file_sha1(path)
        if rec.get("keep_both"):  # the choice "keep both" still holds for this file
            rec["keep_both"] = sorted(f"{new_sha1}:{folder}" if x == f"{old_sha1}:{folder}" else x
                                      for x in rec["keep_both"])
        f.update({"sha1": new_sha1, "size": st.st_size, "mtime": int(st.st_mtime)})
        return new_sha1

    @staticmethod
    def _find_file(rec, sha1, folder):
        """The file entry of ``rec`` with this content hash in this folder (ValueError if none)."""
        f = next((f for f in rec["files"] if f["sha1"] == sha1 and f["folder"] == folder), None)
        if f is None:
            raise ValueError("This PDF has changed since it was opened. Close the reader "
                             "and open the paper again.")
        return f

    def save_pdf(self, rid, sha1, folder, data):
        """Replace a PDF with an edited version (e.g. with highlights added in the reader).

        The reader saves by appending the changes to the end of the file, so the original
        stays inside it: its size and hash are recorded and :meth:`undo_edits` restores it
        exactly, with no extra copy. Only if a save rewrites the file (rare) does the
        previous version go to the trash, once per file per day.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the version being replaced.
        folder : str
            Its folder under ``papers/``.
        data : bytes
            The new PDF.

        Returns
        -------
        str
            Content hash of the new version.
        """
        check_pdf(data, "The edited PDF", active=False)
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            path = self.papers / folder / f["name"]

            def starts_with(o):
                return bool(o) and len(data) >= o["size"] and \
                    hashlib.sha1(data[:o["size"]]).hexdigest() == o["sha1"]

            original = f.get("original")
            if not starts_with(original):  # first edit, or the file changed outside the app
                current = {"size": path.stat().st_size, "sha1": file_sha1(path)}
                original = current if starts_with(current) else None
            if original is None:  # the save rewrote the file: keep the old version in the trash
                self.trash_dir.mkdir(parents=True, exist_ok=True)
                backup = self.trash_dir / f"{sha1[:12]}_{f['name']}"
                done = any(
                    (self.trash_dir / t["file"]).exists() and (
                        t.get("sha1") == sha1 or (
                            t.get("record") == rec["id"] and t.get("date") == today()
                            and t.get("note") == "version before your edits"
                            and t.get("folder") == folder and t.get("name") == f["name"]))
                    for t in self.db["trash"])
                if not done:
                    shutil.copy2(str(path), str(backup))
                    self.db["trash"].append({"file": backup.name, "name": f["name"], "folder": folder,
                                             "sha1": sha1, "record": rec["id"], "title": rec["title"],
                                             "key": rec.get("key", ""), "date": today(),
                                             "note": "version before your edits"})
                    rec.setdefault("removed_files", []).append({**f, "removed_on": today()})
                f.pop("original", None)
            else:
                f["original"] = original
            self._write_pdf(path, data)
            new_sha1 = self._file_changed(rec, f, folder, sha1)
            say(f"  saved your edits to {f['name']}"
                + ("" if original else " (previous version in the trash)"))
            self._caches()
            self.save()
            return new_sha1

    def undo_edits(self, rid, sha1, folder):
        """Remove every annotation saved in the reader: restore the PDF's original bytes.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the edited version.
        folder : str
            Its folder under ``papers/``.

        Returns
        -------
        str
            Content hash of the restored original.
        """
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            original = f.get("original")
            if not original:
                raise ValueError("This PDF has no annotations saved by the app.")
            path = self.papers / folder / f["name"]
            data = path.read_bytes()
            head = data[:original["size"]]
            if len(data) < original["size"] or hashlib.sha1(head).hexdigest() != original["sha1"]:
                f.pop("original", None)
                self.save()
                raise ValueError("The original can no longer be recovered from this file (another "
                                 "program has rewritten it). OneDrive's version history may still "
                                 "have it.")
            self._write_pdf(path, head)
            f.pop("original", None)
            new_sha1 = self._file_changed(rec, f, folder, sha1)
            say(f"  removed your annotations from {f['name']}")
            self._caches()
            self.save()
            return new_sha1

    # --- adding ----------------------------------------------------------------------
    def _new_entry(self, meta, url="", title=""):
        """A record for a paper without a PDF (link-only)."""
        rec = new_record(link_only=True, url=url, title=title or url)
        if meta:
            apply_meta(rec, meta)
        return rec

    def add(self, text, folder="", pdf=False, tags=(), projects=(), status=""):
        """Add a paper from a link, arXiv ID or DOI.

        Parameters
        ----------
        text : str
            Link, arXiv ID, DOI or title.
        folder : str
            Project folder for the PDF (``""`` = ``papers/`` itself).
        pdf : bool
            Download the arXiv PDF.
        tags, projects : sequence of str
            Topic and project tags.
        status : str
            Reading status.

        Returns
        -------
        str
            Key of the new or existing entry.
        """
        ids = ids_from_text(text)
        say(f"Looking up {text} ...")
        State.offline = State.offline_requested
        meta = fetch_metadata(ids, {})
        if not meta:
            raise ValueError("could not identify that paper; check the link or ID")
        with self.lock:
            rec = next((r for r in self.records if r.get("state") in ("ok", "missing")
                        and same_paper(r, meta)), None)
            if rec is None:
                rec = self._new_entry(meta, url=text if text.startswith("http") else "")
                self.records.append(rec)
                say(f"  added {first_family(rec)} {rec['year']}: {rec['title'][:70]}")
            else:
                say(f"  already in the library as {rec.get('key')}")
            rec["tags"] = clean_tags(rec["tags"] + list(tags))
            rec["projects"] = clean_tags(rec["projects"] + list(projects))
            if status in STATUSES:
                rec["reading_status"] = status
            self._finalise()
            self.save()
        if pdf:
            self.get_pdf(rec["id"], folder)
        return rec.get("key", "")

    def get_pdf(self, rid, folder=""):
        """Download a paper's arXiv PDF into a project folder and attach it.

        Parameters
        ----------
        rid : str
            Record id.
        folder : str
            Folder under ``papers/``.
        """
        rec = self.find(rid)
        if not rec.get("arxiv"):
            raise ValueError("this paper has no arXiv version to download")
        folder = "/".join(p for p in re.split(r"[\\/]+", folder.strip()) if p not in ("", ".", ".."))
        stem = file_stem(rec) if rec.get("key") else re.sub(r"[^A-Za-z0-9.\-]+", "_", rec["arxiv"])
        dest, n = self.papers / folder / f"{stem}.pdf", 2
        while dest.exists():
            dest, n = self.papers / folder / f"{stem}_{n}.pdf", n + 1
        say(f"Downloading arXiv:{rec['arxiv']} ...")
        State.offline = State.offline_requested
        download_arxiv_pdf(rec["arxiv"], dest)
        with self.lock:
            rec = self.find(rid)  # the record may have been edited during the download
            st = dest.stat()
            rec["files"].append({"name": dest.name, "folder": folder, "sha1": file_sha1(dest),
                                 "size": st.st_size, "mtime": int(st.st_mtime),
                                 "version": "arxiv", "original_name": dest.name})
            rec["link_only"] = False
            if rec.get("state") == "missing":
                rec["state"] = "ok"
                rec.pop("removed_on", None)
            say(f"  saved {PAPERS_DIR}/{folder + '/' if folder else ''}{dest.name}")
            self._rename(False)
            self._caches()
            self.save()

    def import_preview(self, text):
        """Look up every link of a pasted reading list (nothing is saved).

        Parameters
        ----------
        text : str
            The reading list.

        Returns
        -------
        dict
            ``items`` (one per paper, with metadata and the existing entry if any),
            ``headings``, ``sections`` and ``skipped`` (topics without links).
        """
        raw, skipped = parse_reading_list(text)
        say(f"Found {len(raw)} link(s); looking them up (arXiv asks for a few seconds "
            "between requests) ...")
        State.offline = State.offline_requested
        items = []
        for n, item in enumerate(raw, 1):
            ids = ids_from_text(item["url"], item["text"])
            label = item["text"] or item["url"]
            say(f"  {n}/{len(raw)}: {label[:80]}")
            try:
                meta = fetch_metadata(ids, {})
            except NetworkError as err:
                say(f"    ! network problem: {err}")
                meta = None
            if not meta:
                say("    not identified (it will be added from its title and link)")
            items.append({**item, "meta": meta})
        merged, index = [], {}
        rank = {"next": 0, "reading": 1, "someday": 2, "read": 3}
        for item in items:
            meta = item["meta"]
            ident = ((meta.get("doi") or "").lower() or meta.get("arxiv")) if meta else item["url"]
            if ident in index:
                other = index[ident]
                other["headings"] = list(dict.fromkeys(other["headings"] + item["headings"]))
                other["urls"].append(item["url"])
                a = rank.get(STATUS_WORDS.get(other["section"].lower(), ""), 9)
                b = rank.get(STATUS_WORDS.get(item["section"].lower(), ""), 9)
                if b < a:
                    other["section"] = item["section"]
                continue
            item["urls"] = [item["url"]]
            existing = next((r for r in self.records if meta and r.get("state") in
                             ("ok", "missing") and same_paper(r, meta)), None)
            item["existing"] = ({"id": existing["id"], "key": existing.get("key", ""),
                                 "tags": existing["tags"], "projects": existing["projects"]}
                                if existing else None)
            index[ident] = item
            merged.append(item)
        headings = list(dict.fromkeys(h for it in merged for h in it["headings"]))
        sections = list(dict.fromkeys(it["section"] for it in merged if it["section"]))
        return {
            "items": merged, "skipped": skipped,
            "headings": [{"name": h, "tag": "" if h.lower() in NO_TAG_HEADINGS else slug(h),
                          "kind": "topic"} for h in headings],
            "sections": [{"name": s, "status": STATUS_WORDS.get(s.lower(), "")} for s in sections],
        }

    def import_commit(self, items):
        """Add the papers chosen in the import preview.

        Parameters
        ----------
        items : list of dict
            Preview items with ``include``, ``tags``, ``projects`` and ``status`` set.

        Returns
        -------
        dict
            Counts of ``added`` and ``updated`` entries.
        """
        added = updated = 0
        with self.lock:
            for item in items:
                if not item.get("include", True):
                    continue
                meta = item.get("meta")
                rec = None
                if item.get("existing"):
                    rec = next((r for r in self.records if r["id"] == item["existing"]["id"]), None)
                if rec is None and meta:
                    rec = next((r for r in self.records if r.get("state") in ("ok", "missing")
                                and same_paper(r, meta)), None)
                if rec is None:
                    title = (title_hints(item.get("text", "")) or [item["url"]])[0]
                    rec = self._new_entry(meta, url=item["url"], title=title)
                    self.records.append(rec)
                    added += 1
                else:
                    updated += 1
                rec["tags"] = clean_tags(rec["tags"] + list(item.get("tags", [])))
                rec["projects"] = clean_tags(rec["projects"] + list(item.get("projects", [])))
                if item.get("status") in STATUSES:
                    rec["reading_status"] = item["status"]
            self._finalise()
            self.save()
        say(f"Imported: {added} new, {updated} already in the library.")
        return {"added": added, "updated": updated}

    def _load_fulltext(self):
        """Read the search text of every PDF into memory (folded for searching)."""
        texts = {}
        for rec in list(self.records):
            for f in list(rec["files"]):
                path = self.text_dir / f"{f['sha1']}.txt"
                if rec["id"] in texts:
                    break
                try:
                    texts[rec["id"]] = (fast_fold(join_hyphens(path.read_text(encoding="utf-8"))), f["sha1"])
                except OSError:
                    continue
        return texts

    def warm_up(self):
        """Load the full-text index in the background (called when the app starts)."""
        def run():
            texts = self._load_fulltext()
            with self.lock:
                if self._fulltext is None:
                    self._fulltext = texts
        threading.Thread(target=run, daemon=True).start()

    def search_fulltext(self, query, limit=500, snippets=80):
        """Search the text of every PDF.

        Parameters
        ----------
        query : str
            Words that must all appear.
        limit : int
            Maximum number of hits.
        snippets : int
            Number of hits that get a snippet of text around the match.

        Returns
        -------
        dict
            Record id -> snippet around the first match ("" beyond ``snippets`` hits).
        """
        words = fold_for_search(query).split()
        if not words:
            return {}
        with self.lock:
            texts = self._fulltext
        if texts is None:
            texts = self._load_fulltext()
            with self.lock:
                self._fulltext = texts
        hits = {}
        for rid, (folded, sha1) in texts.items():
            if all(w in folded for w in words):
                snippet = ""
                if len(hits) < snippets:
                    try:
                        raw = join_hyphens((self.text_dir / f"{sha1}.txt").read_text(encoding="utf-8"))
                    except OSError:
                        raw = ""
                    i = max(fast_fold(raw).find(words[0]), 0)
                    start, end = max(0, i - 90), min(len(raw), i + len(words[0]) + 140)
                    snippet = ("…" if start else "") + raw[start:end] + ("…" if end < len(raw) else "")
                hits[rid] = snippet
                if len(hits) >= limit:
                    break
        return hits


# ---------------------------------------------------------------------------------------
# The app (local web server)
# ---------------------------------------------------------------------------------------
class Jobs:
    """Long tasks run one at a time in the background, with a log the page can show."""

    def __init__(self):
        self.jobs = {}
        self.lock = threading.Lock()
        self.current = None

    def start(self, label, fn, *args, **kwargs):
        """Run ``fn(*args, **kwargs)`` in a thread.

        Parameters
        ----------
        label : str
            Description shown in the page.
        fn : callable
            The task.

        Returns
        -------
        str
            Job id.

        Raises
        ------
        BusyError
            If another task is still running.
        """
        with self.lock:
            if self.current and self.jobs[self.current]["state"] == "running":
                raise BusyError(f"busy with: {self.jobs[self.current]['label']}")
            jid = secrets.token_hex(4)
            job = {"id": jid, "label": label, "state": "running", "log": [],
                   "result": None, "error": ""}
            self.jobs[jid] = job
            self.current = jid

        def run():
            _job_local.log = job["log"]
            try:
                job["result"] = fn(*args, **kwargs)
                job["state"] = "done"
            except Exception as err:  # reported to the page
                job["error"] = str(err) or err.__class__.__name__
                job["state"] = "error"
                say(f"  ! {job['error']}")
                if not isinstance(err, ValueError):  # ValueError: a reason meant for the user
                    traceback.print_exc()
            finally:
                _job_local.log = None

        threading.Thread(target=run, daemon=True).start()
        return jid


class AppServer(ThreadingHTTPServer):
    """HTTP server for one library, reachable only from this computer.

    Open pages report every few seconds that they are alive and say goodbye when they
    are closed; once the last page has closed (and no task is running), the app stops.
    """

    daemon_threads = True

    def __init__(self, port, lib):
        super().__init__(("127.0.0.1", port), AppHandler)
        self.lib = lib
        self.token = secrets.token_urlsafe(24)
        self.jobs = Jobs()
        self.pages = {}          # page id -> time it was last heard from
        self.closed_at = None    # when a page last said goodbye
        self.pages_lock = threading.Lock()

    def server_bind(self):
        """Bind without the reverse DNS lookup of ``HTTPServer.server_bind``.

        ``socket.getfqdn`` can take half a minute on some Macs, and the name is not used.
        """
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def page_alive(self, page):
        """Note that a page is open."""
        with self.pages_lock:
            self.pages[page] = time.monotonic()

    def page_closed(self, page):
        """Note that a page was closed (or reloaded)."""
        with self.pages_lock:
            self.pages.pop(page, None)
            self.closed_at = time.monotonic()

    def watch_pages(self):
        """Stop the app once no page has been open for a while (runs in its own thread)."""
        while True:
            time.sleep(2)
            with self.pages_lock:
                if self.closed_at is None:
                    continue
                now = time.monotonic()
                if any(now - t < PAGE_TIMEOUT for t in self.pages.values()):
                    self.closed_at = None  # another page is still open
                    continue
                if now - self.closed_at < QUIT_GRACE:
                    continue
            cur = self.jobs.current
            if cur and self.jobs.jobs[cur]["state"] == "running":
                continue  # finish the task first
            say("\nThe library page was closed, so the app has stopped.")
            self.shutdown()
            return

    def handle_error(self, request, client_address):
        """Ignore browsers closing a connection early (e.g. a cancelled PDF download)."""
        err = sys.exc_info()[1]
        if isinstance(err, (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


class AppHandler(BaseHTTPRequestHandler):
    """Requests from the library page."""

    server_version = "LiteratureLibrary/2.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def _host_ok(self):
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "").lower() in (f"127.0.0.1:{port}",
                                                            f"localhost:{port}")

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _file(self, rel):
        lib = self.server.lib
        allowed = [lib.papers.resolve(), lib.thumb_dir.resolve()]
        try:
            target = (lib.root / rel).resolve()
            inside = any(os.path.commonpath([str(target), str(a)]) == str(a) for a in allowed)
        except (OSError, ValueError):
            return self._send(404, b"Not found", "text/plain")
        if not inside or not target.is_file():
            return self._send(404, b"Not found", "text/plain")
        ctype = {".pdf": "application/pdf", ".png": "image/png"}.get(target.suffix.lower())
        if not ctype:
            return self._send(404, b"Not found", "text/plain")
        self._send(200, target.read_bytes(), ctype)

    def do_GET(self):  # noqa: N802 (http.server naming)
        if not self._host_ok():
            return self._send(403, b"Forbidden", "text/plain")
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)
        lib, srv = self.server.lib, self.server
        if path == "/ping":
            return self._ping()
        if path == "/api/alive":
            if self.headers.get("X-Token") != srv.token:
                return self._send(403, b"Forbidden", "text/plain")
            page = urllib.parse.parse_qs(url.query).get("page", [""])[0][:64]
            if page:
                srv.page_alive(page)
            return self._json({"ok": True})
        if path == "/reader":
            return self._send(200, reader_page().encode("utf-8"), "text/html; charset=utf-8")
        if path in ("/reader-extra.css", "/reader-extra.js"):
            kind = path.rsplit(".", 1)[1]
            return self._send(200, reader_extra(kind).encode("utf-8"),
                              "text/css; charset=utf-8" if kind == "css" else "text/javascript; charset=utf-8")
        if path.startswith("/pdfjs/"):
            return self._pdfjs(path[len("/pdfjs/"):])
        if path in ("/", "/index.html"):
            with lib.lock:
                page = lib.page("app", srv.token)
            return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        if path.startswith("/api/"):
            if self.headers.get("X-Token") != srv.token:
                return self._send(403, b"Forbidden", "text/plain")
            try:
                return self._api_get(path, url)
            except Exception as err:
                traceback.print_exc()
                return self._json({"error": f"unexpected error: {err}"}, 500)
        return self._file(path.lstrip("/"))

    def _pdfjs(self, rel):
        base = (Path(__file__).resolve().parent / PDFJS_DIR).resolve()
        try:
            target = (base / rel).resolve()
            inside = os.path.commonpath([str(target), str(base)]) == str(base)
        except (OSError, ValueError):
            inside = False
        types = {".mjs": "text/javascript", ".js": "text/javascript", ".css": "text/css",
                 ".svg": "image/svg+xml", ".png": "image/png", ".gif": "image/gif",
                 ".wasm": "application/wasm", ".bcmap": "application/octet-stream",
                 ".pfb": "application/octet-stream", ".ttf": "font/ttf", ".icc": "application/octet-stream",
                 ".ftl": "text/plain; charset=utf-8", ".json": "application/json"}
        if not inside or not target.is_file() or target.suffix.lower() not in types:
            return self._send(404, b"Not found", "text/plain")
        self.send_response(200)
        body = target.read_bytes()
        self.send_header("Content-Type", types[target.suffix.lower()])
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        self.wfile.write(body)

    def _ping(self):
        body = json.dumps({"library": str(self.server.lib.root)}).encode("utf-8")
        self._send(200, body, "application/json")

    def _api_get(self, path, url):
        lib, srv = self.server.lib, self.server
        if path == "/api/library":
            with lib.lock:
                return self._json(lib.rows())
        if path.startswith("/api/job/"):
            job = srv.jobs.jobs.get(path.rsplit("/", 1)[-1])
            return self._json(job) if job else self._json({"error": "unknown job"}, 404)
        if path == "/api/search":
            query = urllib.parse.parse_qs(url.query).get("q", [""])[0]
            return self._json(lib.search_fulltext(query))
        if path == "/api/note":
            rid = urllib.parse.parse_qs(url.query).get("id", [""])[0]
            with lib.lock:
                try:
                    rec = lib.find(rid)
                except ValueError as err:
                    return self._json({"error": str(err)}, 400)
                body, version = lib.read_note(rec)
                return self._json({"body": body, "version": version})
        return self._json({"error": "unknown request"}, 404)

    def do_POST(self):  # noqa: N802
        if not self._host_ok() or self.headers.get("X-Token") != self.server.token:
            return self._send(403, b"Forbidden", "text/plain")
        length = int(self.headers.get("Content-Length") or 0)
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/api/save_pdf":
            if length > 500_000_000:
                return self._json({"error": "file too large"}, 413)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            lib = self.server.lib
            try:
                body = self.rfile.read(length)
                new = lib.save_pdf(q.get("id", ""), q.get("sha1", ""), q.get("folder", ""), body)
                return self._json({"ok": True, "sha1": new})
            except (ValueError, OSError) as err:
                return self._json({"error": str(err)}, 400)
            except Exception as err:
                traceback.print_exc()
                return self._json({"error": f"unexpected error: {err}"}, 500)
        if length > 50_000_000:
            return self._json({"error": "request too large"}, 413)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return self._json({"error": "bad request"}, 400)
        lib, jobs = self.server.lib, self.server.jobs
        path = urllib.parse.urlsplit(self.path).path
        if path == "/api/bye":
            self.server.page_closed(str(data.get("page", ""))[:64])
            return self._json({"ok": True})
        if path not in ("/api/job", "/api/quit"):
            if not lib.lock.acquire(timeout=5):
                return self._json({"error": "Please wait: the app is busy with "
                                   f"{jobs.jobs[jobs.current]['label'] if jobs.current else 'a task'}; "
                                   "try again when it has finished."}, 409)
            try:
                return self._dispatch(path, data, lib, jobs)
            finally:
                lib.lock.release()
        return self._dispatch(path, data, lib, jobs)

    def _dispatch(self, path, data, lib, jobs):
        try:
            if path == "/api/update":
                out = lib.update(data["id"], data.get("fields", {}))
                if out.pop("needs_id"):
                    out["job"] = jobs.start("identify", lib.scan, rename=True)
                return self._json({"ok": True, **out})
            if path == "/api/update_many":
                return self._json({"ok": True, **lib.update_many(data.get("ids"),
                                                                  data.get("changes"))})
            if path in ("/api/note_file", "/api/open_note"):
                rec = lib.find(data["id"])
                note = lib.ensure_note_file(rec)
                if path == "/api/open_note":
                    open_with_default_app(note)
                url_path = urllib.parse.quote(note.resolve().as_posix(), safe="/:")
                return self._json({"ok": True, "path": str(note),
                                   "vscode": "vscode://file/" + url_path})
            if path == "/api/forget":
                lib.forget(data["id"])
            elif path == "/api/keep_link":
                lib.keep_as_link(data["id"])
            elif path == "/api/keep_both":
                lib.keep_both(data["id"])
            elif path == "/api/trash":
                lib.trash_file(data["id"], data["sha1"], data.get("folder", ""))
            elif path == "/api/summary_prompt":
                return self._json({"ok": True, **lib.chat_prompt(data.get("ids"))})
            elif path == "/api/set_summaries":
                items = data.get("items")
                if not isinstance(items, list):
                    return self._json({"error": "bad request"}, 400)
                return self._json({"ok": True, "saved": lib.set_summaries(items)})
            elif path == "/api/undo_edits":
                lib.undo_edits(data["id"], data["sha1"], data.get("folder", ""))
            elif path == "/api/restore":
                lib.restore_trash(data["file"])
            elif path == "/api/purge":
                lib.purge_trash(data["file"])
            elif path == "/api/job":
                kind = data.get("type")
                if kind == "rescan":
                    jid = jobs.start("rescan", lib.scan, refresh=bool(data.get("refresh")))
                elif kind == "add":
                    jid = jobs.start("add", lib.add, data["text"], folder=data.get("folder", ""),
                                     pdf=bool(data.get("pdf")), tags=data.get("tags", []),
                                     projects=data.get("projects", []),
                                     status=data.get("status", ""))
                elif kind == "get_pdf":
                    jid = jobs.start("download", lib.get_pdf, data["id"], data.get("folder", ""))
                elif kind == "import_preview":
                    jid = jobs.start("import", lib.import_preview, data["text"])
                elif kind == "import_commit":
                    jid = jobs.start("import", lib.import_commit, data["items"])
                elif kind == "summarize":
                    ids = data.get("ids")
                    if ids != "placeholders" and not (isinstance(ids, list) and ids):
                        return self._json({"error": "no papers given"}, 400)
                    jid = jobs.start("summarize", lib.summarize, ids)
                else:
                    return self._json({"error": "unknown task"}, 400)
                return self._json({"ok": True, "job": jid})
            elif path == "/api/quit":
                self._json({"ok": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return None
            else:
                return self._json({"error": "unknown request"}, 404)
            return self._json({"ok": True})
        except BusyError as err:
            return self._json({"error": f"Please wait: the app is {err}."}, 409)
        except ConflictError as err:
            return self._json({"error": str(err), "conflict": True}, 409)
        except KeyError as err:
            return self._json({"error": f"missing field {err}"}, 400)
        except (ValueError, OSError) as err:
            return self._json({"error": str(err)}, 400)
        except Exception as err:  # never drop the connection without an answer
            traceback.print_exc()
            return self._json({"error": f"unexpected error: {err}"}, 500)


def open_with_default_app(path):
    """Open a file with the program the computer uses for its type.

    Parameters
    ----------
    path : Path
        File to open.
    """
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # noqa: S606 (opening the user's own file)
    else:
        import subprocess
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def reader_page():
    """The PDF reader: pdf.js's viewer with the library's additions (comments, saving).

    The viewer only runs scripts and styles from files (its security policy forbids
    inline ones), so the additions in ``library_reader.html`` are linked as
    ``/reader-extra.css`` and ``/reader-extra.js`` (see :func:`reader_extra`).

    Returns
    -------
    str
        HTML of ``pdfjs/web/viewer.html``, its relative links pointed at ``/pdfjs/web/``.
    """
    page = (Path(__file__).resolve().parent / PDFJS_DIR / "web" / "viewer.html").read_text(encoding="utf-8")
    page = re.sub(r"<head>", '<head>\n<base href="/pdfjs/web/">', page, count=1)
    links = '<link rel="stylesheet" href="/reader-extra.css">\n<script src="/reader-extra.js"></script>\n'
    return page.replace("</head>", links + "</head>", 1)


def reader_extra(kind):
    """The ``<style>`` (kind "css") or ``<script>`` (kind "js") part of ``library_reader.html``."""
    text = (Path(__file__).resolve().parent / READER_TEMPLATE).read_text(encoding="utf-8")
    tag = "style" if kind == "css" else "script"
    m = re.search(rf"<{tag}>(.*?)</{tag}>", text, re.S)
    return m.group(1) if m else ""


def serve(lib, port=PORT, open_browser=True):
    """Start the app and (by default) open it in the browser.

    Parameters
    ----------
    lib : Library
        The library to serve.
    port : int
        First port to try; the next free one is used if it is taken.
    open_browser : bool
        Open the page in the default browser.
    """
    marker = lib.tools / ".app_port"
    try:  # already running for this library? Then just open it.
        old_port = int(marker.read_text().strip())
        with urllib.request.urlopen(f"http://127.0.0.1:{old_port}/ping", timeout=2) as r:
            if json.loads(r.read()).get("library") == str(lib.root):
                url = f"http://127.0.0.1:{old_port}/"
                say(f"The library app is already running at {url}; opening it.")
                if open_browser:
                    webbrowser.open(url)
                return
    except (OSError, ValueError):
        pass
    server = None
    for p in range(port, port + 20):
        try:
            server = AppServer(p, lib)
            break
        except OSError:
            continue
    if server is None:
        say(f"No free port between {port} and {port + 19}.")
        return
    lib.serving = True
    lib.warm_up()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    say(f"\nLibrary app running at {url}")
    say("Keep this window open while you use the library. It closes by itself when you "
        "close the library page in your browser (or press Quit, or Ctrl+C here).")
    try:
        marker.write_text(str(server.server_address[1]))
    except OSError:
        pass
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    threading.Thread(target=server.watch_pages, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        try:
            marker.unlink()
        except OSError:
            pass
        say("Library app stopped.")


# ---------------------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------------------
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
            f"library_ui.html, library_reader.html, pdfjs/, README files) and any "
            f'"Open library.bat" in {root} are no longer needed. Delete them to avoid '
            "starting the old copy by mistake.")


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
    parser.add_argument("--refresh", action="store_true",
                        help="re-fetch metadata of all unlocked papers")
    parser.add_argument("--summarize", action="store_true",
                        help="summarise placeholder entries with Claude (needs ANTHROPIC_API_KEY)")
    args = parser.parse_args(argv)

    script_dir = Path(__file__).resolve().parent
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
        else:
            say(f"Not a folder: {root}")
        return 1
    if args.remember:
        if not args.library:
            say("--remember needs a library folder, e.g.  build_library.py \"D:\\Papers\" "
                "--remember")
            return 1
        if root != script_dir.parent and not ((root / PAPERS_DIR).is_dir()
                                              or (root / TOOLS_DIR / DB_NAME).is_file()):
            say(f"{root} does not look like a library (it has no {PAPERS_DIR} folder), so it "
                f"was not remembered. Give the folder that contains {PAPERS_DIR}; for a new "
                f"library, create an empty {PAPERS_DIR} folder in it first.")
            return 1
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
    lib = Library(root, tools)

    if args.forget:
        lib.forget(lib.find(args.forget)["id"])
        return 0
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
    shown = lib.shown()
    removed = [r for r in lib.records if r.get("state") == "missing"]
    unidentified = [r for r in shown if r.get("state") == "unidentified"]
    auto = [r for r in shown if r.get("state") == "ok" and r.get("summary_source") == "auto"]
    say(f"\n{len(shown)} papers -> {HTML_NAME}, {BIB_NAME}, "
        f"{os.path.relpath(lib.db_path, root)}")
    if removed:
        say(f"{len(removed)} removed (PDF gone): confirm or keep them in the app's Removed tab.")
    if unidentified:
        say(f"{len(unidentified)} unidentified: add a DOI or arXiv ID in the app.")
    if auto:
        say(f"{len(auto)} with placeholder summaries (see 'Summaries' in README.md).")
    if args.serve:
        serve(lib, args.port, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
