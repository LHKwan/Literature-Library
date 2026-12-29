"""Folder names, limits and other settings shared by the whole program; optional packages."""
from __future__ import annotations

import datetime as _dt
import logging
import os
import re
import threading
from pathlib import Path

from .terminal import bar

try:
    import pypdf
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)   # its "Object 835 0 not defined." helps nobody
except ImportError:  # reported at run time
    pypdf = None
try:
    import pypdfium2 as pdfium
except ImportError:  # optional
    pdfium = None


# library_tools: the folder of build_library.py, holding the page templates and pdf.js
PROGRAM_DIR = Path(__file__).resolve().parent.parent
PAPERS_DIR = "papers"             # PDFs, inside the library folder; sub-folders = projects
TOOLS_DIR = "library_tools"       # used only when the library folder is given explicitly
LOCATION_FILE = "library_location.txt"  # next to this script: the library to open by default
DB_NAME = "library.json"
HTML_NAME = "library.html"
BIB_NAME = "library.bib"
UI_DIR = "ui"                     # the library page: page.html, style.css and js/, next to this script
READER_TEMPLATE = "library_reader.html"  # PDF reader page, next to this script
READER_SCRIPTS = "ui/reader"          # further scripts of the reader, one per job
PDFJS_DIR = "pdfjs"               # PDF.js (the PDF viewer), next to this script
MATHJAX_DIR = "mathjax"           # MathJax (draws maths), next to this script
MATHJAX_WEB = "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5"  # the same, for library.html
NOTES_DIR = "notes"               # one Markdown file of notes per paper, in the library folder
CACHE_DIR = "cache"               # first-page images and extracted text
TRASH_DIR = "trash"               # PDFs removed from the app, until you confirm
PLACES_NAME = "places.json"       # last page and zoom of each PDF
BACKUP_DIR = "backups"            # earlier copies of library.json
KEEP_BACKUPS = 30                 # number of backups kept, the newest
KEEP_DAILY, KEEP_MONTHLY = 30, 12 # and the last one of each of so many days and months (0, 0: only the newest)
MANY_AUTHORS = 50   # a longer list is cut in its BibTeX entry (not in the library)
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
START_HINT = ('double-click "Open library" in the program folder' if os.name == "nt"
              else "run ./open-library.sh in the program folder")   # how to open the app
CONTACT_EMAIL = ""                # optional: lets Crossref put you in its faster pool
ANTHROPIC_MODEL = "claude-haiku-5-5"   # writes summaries (well under 1 US cent per paper)
SUMMARY_CHARS = 180_000           # at most this much of a paper's text is sent (< 100k tokens)
PASTE_CHARS = 60_000              # ... or pasted into a claude.ai chat (saves the plan's usage)
NO_KEY_MESSAGE = ("Summaries need an AI with an API key: choose Gemini (free key) or Claude "
                  "(Anthropic API key) in Settings. See 'Summaries' in library_tools/README.md.")
MATCH_THRESHOLD = 0.9             # title similarity needed to accept a search hit
USER_AGENT = "build_library.py/2.0"
LARGE_PDF_MB = 20                 # a download larger than this shows how far it is
STATUSES = ("someday", "next", "reading", "read")
RECHECK_DAYS = 30                 # preprints are checked for a published version this often
PENDING_RECHECK_DAYS = 7          # published papers still without volume/pages, this often

ARXIV_API = "https://export.arxiv.org/api/query"
CROSSREF_API = "https://api.crossref.org/works"
DATACITE_API = "https://api.datacite.org/dois"   # data sets, software and theses
DOI_API = "https://doi.org/api/handles"   # whether a DOI exists at all
INSPIRE_API = "https://inspirehep.net/api/literature"
SEMANTIC_API = "https://api.semanticscholar.org/graph/v1/paper/batch"   # reference lists, no key needed
ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom"}

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "for", "to", "with", "and", "via", "by", "at",
    "from", "into", "its", "as", "or", "using", "is", "are", "be",
}
NAME_PARTICLES = {
    "van", "von", "de", "der", "den", "del", "della", "di", "da", "dos", "du", "la",
    "le", "ter", "ten", "zu", "op", "het", "mac", "st.", "'t", "\u2019t",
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
                   "papers", "paper", "general", "reading list", "my reading list", "to read"}

# arXiv's archives with IDs such as cond-mat/0403310 (before April 2007)
OLD_ARCHIVES = ("acc-phys", "adap-org", "alg-geom", "ao-sci", "astro-ph", "atom-ph", "bayes-an",
                "chao-dyn", "chem-ph", "cmp-lg", "comp-gas", "cond-mat", "cs", "dg-ga", "funct-an",
                "gr-qc", "hep-ex", "hep-lat", "hep-ph", "hep-th", "math-ph", "math", "mtrl-th",
                "nlin", "nucl-ex", "nucl-th", "patt-sol", "physics", "plasm-ph", "q-alg", "q-bio",
                "quant-ph", "solv-int", "supr-con")
_NEW_ID = r"\d{4}\.\d{4,5}"
_OLD_ID = r"[a-z][a-z\-]+(?:\.[A-Z]{2})?/\d{7}"
ARXIV_STAMP_RE = re.compile(r"arXiv:\s*(" + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?", re.I)
# what follows the number in the stamp arXiv prints in the margin: "[quant-ph] 31 Jul 2018", or the date only
ARXIV_STAMP_END_RE = re.compile(r"\s*(?:\[[\w.\-]+\]\s*)?\d{1,2}\s+[A-Z][a-z]{2}\w*\s+\d{4}")
ARXIV_NEW_NAME_RE = re.compile(r"^(" + _NEW_ID + r")(v\d+)?$")
ARXIV_OLD_NAME_RE = re.compile(r"^([a-z][a-z\-]+(?:\.[A-Z]{2})?)[_\-](\d{7})(v\d+)?$")
# a page of arXiv, or the DOI that arXiv gives each paper: 10.48550/arXiv.2101.00001
ARXIV_URL_RE = re.compile(r"(?:(?:ar|alpha)xiv\.org/(?:abs|pdf|html|format|e-print|src)/|\b10\.48550/arxiv\.)("
                          + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?", re.I)
ARXIV_ID_RE = re.compile(r"^(?:arxiv:\s*)?(" + _OLD_ID + "|" + _NEW_ID + r")(v\d+)?$", re.I)
APS_RE = re.compile(
    r"(?<![A-Za-z])(PhysRev(?:Lett|Research|Applied|Materials|Fluids|[A-EX])|PRXQuantum"
    r"|RevModPhys|PRResearch|PRApplied|PRXQ|PR[A-EXLR]|RMP)\.(\d+)\.(\d+)(?!\d)"
)
# Older DOIs of Wiley and others end in "<3::AID-PROP3>3.0.CO;2-0"
_SICI_END = r"\d\.\d\.[A-Z]{2};\d(?:-[\w#])?"
DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+(?:<[^\s\"'<>]+>" + _SICI_END + ")?)")
LINK_RE = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\((https?://(?:[^\s()]|\([^\s()]*\))+)\)")
URL_RE = re.compile(r"https?://(?:[^\s()\]>]|\([^\s()]*\)|>(?=" + _SICI_END + "))+")   # brackets in pairs: 0550-3213(84)90052-X
BULLET_RE = re.compile(r"^(\s*)(?:[*+\-]|\d+[.)])\s+(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


SERVICE_NAMES = {"export.arxiv.org": "arXiv", "arxiv.org": "arXiv", "api.crossref.org": "Crossref",
                 "api.datacite.org": "DataCite", "inspirehep.net": "INSPIRE", "openlibrary.org": "Open Library",
                 "api.semanticscholar.org": "Semantic Scholar",
                 "doi.org": "doi.org",
                 "generativelanguage.googleapis.com": "Gemini", "api.anthropic.com": "Claude"}


def service_name(host):
    """A service's usual name (``arXiv`` for ``export.arxiv.org``)."""
    return SERVICE_NAMES.get(host, host)


class NetworkError(RuntimeError):
    """Raised when a metadata service cannot be reached."""


class ServiceBusyError(NetworkError):
    """Raised when a service answers but asks us to slow down (HTTP 429 or 503): the
    network works, so the app stays online and tries that service again later."""

    def __init__(self, host, message=None, reached=True):
        super().__init__(message or (f"{service_name(host)} is busy just now (too many requests); try again in a minute" if reached
                                     else f"{service_name(host)} could not be reached just now; it is asked again in a few minutes"))
        self.host, self.reached = host, reached   # not reached: no answer a moment ago, so not asked again yet


class RefusedError(NetworkError):
    """Raised when a service refuses one question (HTTP 403, say): the network works, so other papers can be asked about."""


class BusyError(RuntimeError):
    """Raised when the app is already running a long task."""


class ConflictError(RuntimeError):
    """Raised when a file was changed by another program since the app read it."""


class State:
    """Run-wide switches."""

    offline = False
    offline_requested = False


_job_local = threading.local()


listeners = []   # called with every message: the library that is served keeps those that matter (see telling.py)


def say(message=""):
    """Print a progress message, and add it to the log of the running app task.

    Parameters
    ----------
    message : str
        Text to show.
    """
    with bar.hidden():
        try:
            print(message, flush=True)
        except UnicodeEncodeError:
            print(message.encode("ascii", "replace").decode("ascii"), flush=True)
    for listener in listeners:
        listener(message)
    log = getattr(_job_local, "log", None)
    if log is not None:
        log.append(message)


def progress(done, total, what):
    """Report how far a long step of the running app task is (shown as "12 of 40").

    Parameters
    ----------
    done, total : int
        Items done (counting the current one) and in all.
    what : str
        The step, e.g. "identifying new PDFs".
    """
    job = getattr(_job_local, "job", None)
    if job is not None:
        job["progress"] = {"done": done, "total": total, "what": what}
    else:
        bar.at(done, total, what)


def notice(message):
    """Say something the user should read even though the task worked (shown on the page
    until closed, e.g. "Added, but there is no arXiv PDF to download").

    Parameters
    ----------
    message : str
        Text to show.
    """
    say(f"  Note: {message}")
    job = getattr(_job_local, "job", None)
    if job is not None:
        job["notice"] = " ".join(filter(None, (job.get("notice"), message)))


def today():
    """Today's date as ``YYYY-MM-DD``."""
    return _dt.date.today().isoformat()
