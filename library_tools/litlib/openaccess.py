"""Free, legal PDFs of papers that are not on arXiv.

Crossref says under which licence a journal published a paper and often where its PDF is; if not, the
paper's own page does, in the ``citation_pdf_url`` tag that Google Scholar reads too. Semantic
Scholar knows copies in other archives. Nothing is tried that none of them calls free, and a
journal that lets no program in is left alone: the message then says how to save the PDF by hand.
"""
from __future__ import annotations

import datetime as _dt
import html
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path

from .citations import crossref_fields, semantic_fields
from .metadata import MAX_PDF_BYTES, UnsafePDF, check_pdf, http_get
from .pdfs import read_pdf
from .settings import BOOK_TYPES, NetworkError, State, say
from .text import first_family, fold_for_search, squash, title_in_text

_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTRIBUTE = re.compile(r"""\b(name|content)\s*=\s*(?:"([^"]*)"|'([^']*)')""", re.I)
_ARXIV_PDF = re.compile(r"https://(?:www\.)?arxiv\.org/(?:pdf|abs)/(.+?)(?:v\d+)?(?:\.pdf)?$")


DISTINCT = 6   # words from which on the title of a book is its own


def web_address(url):
    """The https form of an address on the open web; "" for anything else (this computer, a bare number)."""
    parts = urllib.parse.urlsplit(str(url or "").strip())
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or parts.username or not re.search(r"\.[a-z][a-z0-9-]+$", host) \
            or host.endswith((".local", ".localhost", ".internal")):
        return ""
    return urllib.parse.urlunsplit(("https", parts.netloc, urllib.parse.quote(parts.path, safe="/%:;,()@!$&'*+=~"), parts.query, ""))


class _OpenWebOnly(urllib.request.HTTPRedirectHandler):
    """Follows an address only to the open web."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not web_address(newurl):
            raise NetworkError(f"{req.host} sent the download to an address that is not a website")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url, **more):
    """Fetch an address as a browser would, keeping its cookies until it is there: some journals
    send every visitor around by a page that sets one."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(), _OpenWebOnly())
    gap = 3.0 if urllib.parse.urlsplit(url).hostname == "arxiv.org" else 1.0
    return http_get(url, host_gap=gap, patient=False, opener=opener.open, **more)


def is_open(work, today=None):
    """Whether Crossref's record of a paper has a Creative Commons licence that already holds.

    Parameters
    ----------
    work : dict
        The record, with ``license``.
    today : datetime.date, optional
        For tests.
    """
    now = (today or _dt.date.today()).isoformat()
    return any("creativecommons.org/" in (lic.get("URL") or "").lower() and lic.get("content-version") != "tdm"
               and ((lic.get("start") or {}).get("date-time") or "")[:10] <= now for lic in work.get("license") or [])


def pdf_links(work):
    """Where Crossref says the PDF is: the journal's version before the author's manuscript."""
    links = [k for k in work.get("link") or [] if k.get("content-type") == "application/pdf"]
    links.sort(key=lambda k: k.get("content-version") != "vor")
    return list(dict.fromkeys(filter(None, (web_address(k.get("URL")) for k in links))))


def linked_pdf(page):
    """The ``citation_pdf_url`` of a paper's web page ("" if it has none)."""
    for tag in _META.findall(page or ""):
        fields = {m[1].lower(): html.unescape(m[2] or m[3] or "") for m in _ATTRIBUTE.finditer(tag)}
        if fields.get("name", "").lower() == "citation_pdf_url":
            return web_address(fields.get("content"))
    return ""


def shows(rec, text):
    """Whether a PDF's opening text can be that of a paper: its DOI, its title, or its first author
    and most words of the title. A scan without text cannot be checked and passes."""
    if not text.strip():
        return True
    if rec.get("doi") and squash(rec["doi"]) in squash(text):
        return True
    if title_in_text(rec.get("title", ""), text) and (len(re.findall(r"\w{3,}", rec["title"])) >= DISTINCT or rec.get("type") not in BOOK_TYPES):
        return True   # of a book, "Modern Cosmology" is the title of others too
    words = set(re.findall(r"\w{4,}", fold_for_search(rec.get("title", ""))))
    there = set(re.findall(r"\w{4,}", fold_for_search(text)))
    return bool(first_family(rec)) and fold_for_search(first_family(rec)) in fold_for_search(text) and len(words & there) >= 0.6 * max(len(words), 1)


class _Search:
    """One look for the PDF of a paper, and what was learnt on the way."""

    def __init__(self, rec):
        self.rec = rec
        self.free = False     # some service calls the paper free
        self.licensed = False   # the journal does
        self.closed = ""      # the website that did not hand over the PDF
        self.busy = ""        # why a service could not be asked
        self.tried = set()

    def addresses(self):
        """Every address worth a try, the journal's first; each source is asked only if needed."""
        doi = self.rec["doi"]
        work = self._ask(lambda: crossref_fields([doi], "license,link").get(doi.lower()))
        if work and is_open(work):
            self.free = self.licensed = True
            yield from pdf_links(work)
            yield self._ask(lambda: linked_pdf(_get("https://doi.org/" + urllib.parse.quote(doi, safe="/:;,.()"),
                                                    max_bytes=5_000_000)), website=True)
        say("  asking Semantic Scholar for copies in archives ...")
        paper = self._ask(lambda: semantic_fields([{"doi": doi}], "externalIds,openAccessPdf")[0]) or {}
        arxiv = (paper.get("externalIds") or {}).get("ArXiv")
        if arxiv:
            self.free = True
            yield "https://arxiv.org/pdf/" + arxiv
        url = web_address((paper.get("openAccessPdf") or {}).get("url"))
        if url:
            self.free = True
            yield url

    def _ask(self, question, website=False):
        """The answer of a service, or None; remembers why there was none."""
        try:
            return question()
        except NetworkError as err:
            if State.offline:
                raise
            say(f"    {err}")
            if website:
                self.closed = "the journal's website"
            else:
                self.busy = self.busy or str(err)
            return None

    def pdf(self):
        """The first PDF that is there, safe and of this paper: ``(data, address)``."""
        for url in self.addresses():
            if not url or url in self.tried:
                continue
            self.tried.add(url)
            host = urllib.parse.urlsplit(url).hostname
            say(f"  trying {host} ...")
            try:
                data = _get(url, binary=True, max_bytes=MAX_PDF_BYTES)
                check_pdf(data or b"", f"The download from {host}")
            except (NetworkError, UnsafePDF) as err:
                if State.offline:
                    raise
                say(f"    {err}")
                self.closed = self.closed or host
                continue
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "download.pdf"
                path.write_bytes(data)
                if shows(self.rec, read_pdf(path)["text"]):
                    return data, url
            say("    it is the PDF of another paper: not used")
            self.free = self.licensed
        return None

    def reason(self):
        """Why there is no PDF, and what to do."""
        by_hand = "open its DOI link, save the PDF and drop it on this paper's Details"
        if self.closed:
            return f"This paper is free to read, but {self.closed} did not give its PDF to the app. To add it, {by_hand}."
        if self.busy:
            return f"No free PDF was found so far: {self.busy}."
        if self.free:
            return f"This paper is free to read, but its PDF was not found. To add it, {by_hand}."
        return f"No free PDF of this paper is known. If you have access to the journal, {by_hand}."


def free_pdf(rec):
    """Look for a free PDF of a paper and download it.

    Parameters
    ----------
    rec : dict
        The paper, with its ``doi``.

    Returns
    -------
    tuple
        The PDF as ``bytes``, and the paper's arXiv number if it is arXiv's ("" otherwise).

    Raises
    ------
    ValueError
        If there is none to have; the message says why and what to do.
    NetworkError
        If the internet cannot be reached.
    """
    search = _Search(rec)
    found = search.pdf()
    if not found:
        raise ValueError(search.reason())
    data, url = found
    on_arxiv = _ARXIV_PDF.match(url)
    return data, on_arxiv[1] if on_arxiv else ""
