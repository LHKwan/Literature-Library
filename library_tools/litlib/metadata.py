"""Metadata services (Crossref, arXiv, DataCite), downloads and Claude summaries."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .pdfs import pretty_doi
from .records import authors_text
from .settings import (
    ANTHROPIC_MODEL,
    APS_RE,
    ARTICLE_TYPES,
    ARXIV_API,
    ATOM_NS,
    BOOK_TYPES,
    CONTACT_EMAIL,
    CROSSREF_API,
    MATCH_THRESHOLD,
    STOPWORDS,
    SUMMARY_CHARS,
    USER_AGENT,
    NetworkError,
    State,
    pypdf,
)
from .text import (
    ascii_fold,
    clean_ws,
    first_family,
    fix_accents,
    fold_for_search,
    latex_to_plain,
    norm_title,
    similarity,
    split_name,
    strip_tags,
    title_in_text,
)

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


SUMMARY_TASK = ("two or three sentences, at most 60 words in all, for a theoretical physicist's "
                "literature list: what the paper does (the system or model and the method) and its "
                "key finding. Be "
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
