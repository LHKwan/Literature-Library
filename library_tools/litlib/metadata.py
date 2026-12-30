"""Metadata services (Crossref, arXiv, DataCite), downloads and Claude summaries."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from .cleanup import LOST_LETTER, better_title, clean_meta, merge_authors, recased, same_letters, surname_key, with_lost_letters
from .formulas import mathml_to_tex, single_formulas
from .itemtypes import EXTRA_FIELDS, item_kind
from .names import is_doubtful, tidy_name, whole_surnames
from .pdfs import can_open, pretty_doi
from .records import authors_text
from .settings import (
    MANY_AUTHORS,
    APS_RE,
    ARTICLE_TYPES,
    ARXIV_API,
    ATOM_NS,
    BOOK_TYPES,
    CONTACT_EMAIL,
    CROSSREF_API,
    DATACITE_API,
    DOI_API,
    LARGE_PDF_MB,
    MATCH_THRESHOLD,
    STOPWORDS,
    SUMMARY_CHARS,
    USER_AGENT,
    NetworkError,
    RefusedError,
    ServiceBusyError,
    State,
    progress,
    pypdf,
    say,
    service_name,
)
from .selfcheck import altered, raw_crossref
from .supplements import supplement_title
from .suspicions import in_capitals
from .text import (
    SUFFIX_RE,
    ascii_fold,
    clean_ws,
    first_family,
    fix_accents,
    fold_for_search,
    is_group,
    latex_to_plain,
    norm_title,
    other_script,
    real_tags,
    similarity,
    split_name,
    split_whole,
    strip_tags,
    title_in_text,
    without_marks,
    without_suffix,
)

_turns = threading.Lock()
_last_call = {}
_silent = set()       # hosts in _busy_until that gave no answer at all
_busy_until = {}      # host -> time before which it is not asked again (it answered 429/503)
NUMBERED_UNTIL = 1925   # the old Transactions number their papers in the title: "XXIX. An experimental investigation"
BUSY_PAUSE = 300      # seconds a busy host is left alone after the last retry failed
SLOW_PAUSE = 60       # the same after a question that does not wait
# Waits before each retry of a busy host, unless it says Retry-After. A whole campus can share one address, for which
# Crossref then refuses every second question: a short wait is mostly enough.
BUSY_WAITS = (1.5, 4, 10, 25, 45)
HASTY_WAITS = 2       # how many of them a question makes that does not wait
MAX_RETRY_AFTER = 120


def _retry_after(err):
    """Seconds asked for in a ``Retry-After`` header (None if absent or a date)."""
    value = (err.headers.get("Retry-After") if getattr(err, "headers", None) else None) or ""
    return min(int(value), MAX_RETRY_AFTER) if value.strip().isdigit() else None


def _read_body(response, max_bytes=None):
    """Read a download piece by piece, telling the page how far a large one is.

    Parameters
    ----------
    response : http.client.HTTPResponse
        The open response.
    max_bytes : int, optional
        Stop just past this size.

    Returns
    -------
    bytes
        The body.
    """
    megabyte = 1_000_000
    try:
        total = int(response.headers.get("Content-Length") or 0)
    except (AttributeError, ValueError):
        total = 0
    if total > LARGE_PDF_MB * megabyte:
        say(f"  this PDF is large ({total / megabyte:.0f} MB): it can take a few minutes")
    parts, size = [], 0
    while not max_bytes or size <= max_bytes:
        part = response.read(megabyte)
        if not part:
            break
        parts.append(part)
        size += len(part)
        if total > LARGE_PDF_MB * megabyte:
            progress(size // megabyte, total // megabyte, "MB downloaded")
    if total > LARGE_PDF_MB * megabyte:
        progress(0, 0, "")
    if total and size < total and not (max_bytes and size > max_bytes):
        raise OSError("the download was cut off")
    return b"".join(parts)


REFUSALS = 3        # questions in a row that a service may refuse before it counts as out of reach
_refusals = {}      # host -> how many it refused in a row


def http_get(url, host_gap=0.0, retries=3, binary=False, max_bytes=None, hosts=None, patient=True, data=None, opener=None):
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
    patient : bool
        False for what can wait for another day: one try (two more if the host is busy), and at most 20 seconds.
    data : object, optional
        Sent as JSON in a POST request instead (Semantic Scholar takes a list of papers so).
    opener : callable, optional
        Opens the address instead of ``urllib.request.urlopen``.

    Returns
    -------
    str, bytes or None
        Response body, or None for HTTP 404.

    Raises
    ------
    ServiceBusyError
        If the host kept answering "too many requests" (HTTP 429 or 503); it is then left
        alone for ``BUSY_PAUSE`` seconds (``SLOW_PAUSE`` if not ``patient``).
    NetworkError
        If the host cannot be reached after all retries.
    """
    if State.offline:
        raise NetworkError("offline")
    host = urllib.parse.urlparse(url).netloc
    if _busy_until.get(host, 0.0) > time.time():
        raise ServiceBusyError(host, reached=host not in _silent)
    busy = 0
    agent = USER_AGENT + (f" (mailto:{CONTACT_EMAIL})" if CONTACT_EMAIL else "")
    last_error = None
    attempt = 0
    if not patient:
        retries = 1
    while attempt < retries + busy:  # each "busy" answer earns one more, longer-spaced try
        attempt += 1
        with _turns:   # a search can run beside another task: each question takes its own turn
            now = time.time()
            turn = max(now, _last_call.get(host, 0.0) + host_gap)
            if host_gap:
                _last_call[host] = turn
        if turn > now:
            time.sleep(turn - now)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": agent})
            if data is not None:
                request.data = json.dumps(data).encode("utf-8")
                request.add_header("Content-Type", "application/json")
            with (opener or urllib.request.urlopen)(request, timeout=60 if patient else 20) as response:
                final = urllib.parse.urlparse(response.geturl()).hostname or ""
                if hosts and not any(final == h or final.endswith("." + h) for h in hosts):
                    raise NetworkError(f"{url} was redirected to {final}, which is not trusted")
                body = _read_body(response, max_bytes) if binary else \
                    response.read(max_bytes + 1 if max_bytes else -1)
                if max_bytes and len(body) > max_bytes:
                    raise NetworkError(f"{url} is larger than {max_bytes // 1_000_000} MB")
            _last_call[host] = time.time()
            _refusals.pop(host, None)
            if body.strip():
                return body if binary else body.decode("utf-8", errors="replace")
            last_error = "empty response"
        except urllib.error.HTTPError as err:
            _last_call[host] = time.time()
            if err.code == 404:
                _refusals.pop(host, None)
                return None
            last_error = f"HTTP {err.code}"
            if err.code in (429, 503):
                # "too many requests": wait as asked (or longer each time), then try again
                busy += 1
                if busy > (len(BUSY_WAITS) if patient else HASTY_WAITS):
                    break
                wait = _retry_after(err) or BUSY_WAITS[busy - 1]
                if patient and wait >= 5:
                    say(f"  {host} is busy: asking again in {wait:.0f} seconds")
                time.sleep(wait)
                continue
            if err.code not in (408, 500, 502, 504):
                _refusals[host] = _refusals.get(host, 0) + 1
                if _refusals[host] <= REFUSALS:   # after that, it is not the question
                    raise RefusedError(f"{host}: {last_error}") from None
                _refusals.pop(host)
                break
        except (urllib.error.URLError, OSError) as err:
            _last_call[host] = time.time()
            last_error = str(getattr(err, "reason", err))
            if patient and time.time() - turn > 20 and attempt < retries:
                say(f"  {host} has not answered so far: asking again")
        if attempt < retries:
            time.sleep(2 * attempt)
    if busy:
        _busy_until[host] = time.time() + (BUSY_PAUSE if patient else SLOW_PAUSE)
        _silent.discard(host)
        raise ServiceBusyError(host)
    if not patient:   # not waited for again and again in a list of many
        _busy_until[host] = time.time() + SLOW_PAUSE
        _silent.add(host)
    raise NetworkError(f"{host}: {last_error}")


def arxiv_entries(params, patient=True):
    """Query the arXiv API.

    Parameters
    ----------
    params : dict
        Query parameters (``id_list`` or ``search_query``...).
    patient : bool
        See :func:`http_get`.

    Returns
    -------
    list of dict
        One normalised record per entry.
    """
    body = http_get(ARXIV_API + "?" + urllib.parse.urlencode(params), host_gap=3.0,
                    **({} if patient else {"patient": False}))
    if not body:
        return []
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        raise NetworkError("export.arxiv.org: its answer could not be read") from None
    out = []
    for entry in root.findall("a:entry", ATOM_NS):
        get = lambda tag: clean_ws(entry.findtext(tag, default="", namespaces=ATOM_NS))  # noqa: E731
        m = re.search(r"arxiv\.org/abs/(.+?)(v\d+)?$", get("a:id"))  # the newest version
        if not m:  # error entries have an id under arxiv.org/api/errors
            continue
        category = entry.find("x:primary_category", ATOM_NS)
        out.append({
            "arxiv": m.group(1),
            "arxiv_version": int(m.group(2)[1:]) if m.group(2) else 0,
            "title": get("a:title"),
            "abstract": get("a:summary"),
            "authors": [split_name(a.findtext("a:name", default="", namespaces=ATOM_NS))
                        for a in entry.findall("a:author", ATOM_NS)],
            "year": int(get("a:published")[:4] or 0),
            "submitted": get("a:published")[:10],
            "revised": int(get("a:updated")[:4] or 0),
            "doi": re.sub(r"^(10\.\d+)/{2,}", r"\1/", get("x:doi")),   # typed by the authors: "10.1103//RevModPhys.80.517"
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
    month = re.search(r"(?:^|/)\d\d(\d\d)", arxiv_id)
    if month and not 1 <= int(month[1]) <= 12:   # arXiv refuses the question instead of saying that there is none
        return None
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
    names = lambda r: {surname_key(_surname(x.get("family", ""))) for x in r.get("authors", [])}  # noqa: E731
    na, nb = names(a), names(b)
    return len(na) >= 2 and na == nb


def same_people(hit, target):
    """Whether two author lists name the same people, in any order (by the last word of each surname)."""
    mine, theirs = (sorted(surname_key(_surname(a.get("family", ""))) for a in r.get("authors", [])) for r in (hit, target))
    return bool(mine) and mine == theirs


def _one_title_in_the_other(a, b):
    """Whether all words of one title (at least two long ones) are in the other: "Soft matter", "The flow of soft matter"."""
    one, two = ({w for w in fold_for_search(latex_to_plain(t)).split() if len(w) > 3} for t in (a, b))
    return min(len(one), len(two)) > 1 and (one <= two or two <= one)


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
    parts = re.findall(r"[A-Za-z]+", ascii_fold(without_suffix(family)))
    return parts[-1] if parts else ""


def _same_by_title(entry, target):
    """Whether an arXiv entry found by its title alone is the paper (many share a title)."""
    if entry.get("doi") and target.get("doi"):  # arXiv knows another DOI for it
        return entry["doi"].lower() == target["doi"].lower()
    names = {fold_for_search(a.get("family", "")) for a in target.get("authors", [])}
    shared = any(fold_for_search(a.get("family", "")) in names for a in entry.get("authors", []))
    group = any(is_group(a.get("family", "")) for a in entry.get("authors", []))
    return (shared or group) and similarity(entry["title"], target["title"]) >= 0.97


def _numbered_by_inspire(target):
    """arXiv's record by the number that INSPIRE has for a DOI, which it tells at once: a search on arXiv takes ten seconds
    and more. None if INSPIRE has none or does not answer, or if it is another paper."""
    from .citations import inspire_records   # it needs this module
    if State.offline or not target.get("doi"):
        return None
    try:
        number = inspire_records([{"doi": target["doi"].lower()}], patient=False)[0].get("arxiv")
    except NetworkError:
        return None
    entry = arxiv_lookup(number) if number else None
    return entry if entry and (is_match(entry, target) or same_authors(entry, target) or len(entry["authors"]) == len(target["authors"])
                               and fold_for_search(first_family(entry)) == fold_for_search(first_family(target))) else None   # a review with a new title


def _another_edition(entry, target):
    """Whether arXiv says that an entry was printed in another volume, years before or after: another edition of the same review."""
    years = [int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", entry.get("journal_ref") or "")]
    numbers = {n.lstrip("0") for n in re.findall(r"\d+", entry.get("journal_ref") or "")}
    return bool(years and target.get("year") and target.get("volume")) and min(abs(y - target["year"]) for y in years) > 1 \
        and re.sub(r"\D", "", target["volume"]).lstrip("0") not in numbers


def _other_people(entry, target):
    """Whether most authors of an arXiv entry are missing in a published record that has several: another work of the same title."""
    names, theirs = ({surname_key(_surname(a.get("family", ""))) for a in r.get("authors", [])} for r in (entry, target))
    groups = any(is_group(a.get("family", "")) for r in (entry, target) for a in r.get("authors", []))
    return not groups and len(names) > 1 and len(theirs) > 1 and 2 * len(names & theirs) < len(names)


ARXIV_FROM = 1990   # arXiv began in 1991: an earlier paper is there only if somebody put it there later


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
    known = _numbered_by_inspire(target)
    if known or target.get("year") and target["year"] < ARXIV_FROM:
        return known
    words = [w for w in norm_title(target["title"]).split()
             if w not in STOPWORDS and len(w) > 2][:8]
    surnames = [_surname(a.get("family", "")) for a in target.get("authors", [])[:2]]
    surnames = [s for s in surnames if s]
    queries, by_title = [], ""
    if words:
        queries.append(" AND ".join([f"ti:{w}" for w in words] +
                                    [f"au:{s}" for s in surnames[:1]]))
    if len(surnames) == 2:
        queries.append(f"au:{surnames[0]} AND au:{surnames[1]}")
    if len(words) >= 3:  # arXiv may list a collaboration where the journal lists its members
        by_title = " AND ".join(f"ti:{w}" for w in words)
        queries.append(by_title)
    if not surnames:   # nothing but a title, which other works have too ("Modern Cosmology")
        by_title = queries[0] if queries else ""
    for query in queries:
        best, best_score = None, 0.0
        for entry in arxiv_entries({"search_query": query, "max_results": 25}):
            if target.get("year") and entry["year"] > target["year"] + 1 or supplement_title(entry["title"]) or _another_edition(entry, target) \
                    or _other_people(entry, target):
                continue
            score = is_match(entry, target)
            if query == by_title and score < 2 and not _same_by_title(entry, target):
                continue
            if score > best_score:
                best, best_score = entry, score
        if best:
            return best
    return None


def _person(a):
    """An author or editor as Crossref has them; an organisation has only a ``name``."""
    given, family, name, suffix = (fix_accents(clean_ws(without_marks(a.get(k)))) for k in ("given", "family", "name", "suffix"))
    if not family:   # "(LIGO Scientific Collaboration"
        name = name.strip("() ") if name.count("(") != name.count(")") or re.fullmatch(r"\([^()]*\)", name) else name
        return tidy_name({"given": "", "family": name}) if is_group(name) else {"given": "", "family": name}
    person = split_whole({"given": given, "family": family})
    if SUFFIX_RE.fullmatch(suffix) and person["given"] and without_suffix(person["family"]) == person["family"]:
        person["family"] += " " + suffix
    return person


def _pages(msg):
    """Pages of a Crossref record. Beside an article number, "1-9" only counts the pages."""
    pages, number = msg.get("page") or "", msg.get("article-number") or ""
    in_doi = re.search(r"/(?:19|20)\d\d/(\d{5,})$", msg.get("DOI") or "")   # 10.1155/2020/3967605
    if re.fullmatch(r"1\s*[-\u2013]\s*\d+", pages):
        pages = number or (in_doi[1] if in_doi else pages)
    pages = re.sub(r"^(\S+)-\1$", r"\1", pages or number)   # P06013-P06013
    return re.sub(rf"^{re.escape(msg.get('volume') or '-')}_(?=\d)", "", pages)   # 100_60008


def issue_year(msg):
    """The year on a paper's issue: that of the print date, or of the day the issue went online. Where only
    the day of the paper is known, one of November or December in the first two issues of a volume is of the next year."""
    issue = (msg.get("journal-issue") or {}).get("published-online")
    for field in ("published-print", "journal-issue", "published-online", "issued", "published"):
        parts = (((issue if field == "journal-issue" else msg.get(field)) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            early = field == "published-online" and len(parts) > 1 and int(parts[1]) >= 11 and str(msg.get("issue") or "") in ("1", "2")
            return int(parts[0]) + early
    # no date at all: that of the meeting, or a year in the DOI (10.1109/SFCS.1994.365700) or in the book's title
    held = (((msg.get("event") or {}).get("start") or {}).get("date-parts") or [[None]])[0]
    if held and held[0]:
        return int(held[0])
    m = re.search(r"(?<=[./(_-])(?:19|20)\d\d(?=[./)_-])", msg.get("DOI") or "") or re.search(
        r"\b(?:19|20)\d\d\b", " ".join(msg.get("container-title") or []))
    return int(m[0]) if m and int(m[0]) <= time.localtime().tm_year + 1 else 0


def _series(venue, msg):
    """``(journal, volume, pages)`` of a paper in a series of proceedings named at the end of the book's
    title (``... Lattice Field Theory \u2014 PoS(Lattice 2010)``), else None."""
    m = re.search(r"\s[\u2014\u2013-]\s*([A-Z][A-Za-z]+)\s*\(([^()]+)\)$", venue)
    pages = str(msg.get("page") or "")
    return (m[1], m[2], pages.zfill(3) if pages.isdigit() else pages) if m and not msg.get("volume") else None


def _without_none(value):
    """A record of a service without its empty (``null``) entries."""
    if isinstance(value, dict):
        return {k: _without_none(v) for k, v in value.items() if v is not None}
    return [_without_none(v) for v in value if v is not None] if isinstance(value, list) else value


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
    msg = _without_none(msg)
    raw_title = (msg.get("title") or [""])[0]
    if (issue_year(msg) or 9999) <= NUMBERED_UNTIL:
        raw_title = re.sub(r"^[IVXLC]+\. (?=[A-Z])", "", raw_title)
    subtitle = (msg.get("subtitle") or [""])[0]
    kind = msg.get("type", "")
    if kind == "other" and msg.get("container-title") and msg.get("page"):   # Wiley's old volumes of reviews
        kind = "journal-article" if msg.get("ISSN") and not msg.get("ISBN") else "book-chapter"
    if subtitle and kind in BOOK_TYPES:
        raw_title = f"{raw_title}: {subtitle}"
    elif subtitle and subtitle[0] != "(" and norm_title(strip_tags(subtitle)) not in norm_title(strip_tags(raw_title)):
        # "Planck 2018 results" + "VI. Cosmological parameters"
        raw_title = raw_title.rstrip(" .:") + (". " if re.match(r"[IVXLC]+\.", subtitle) else ": ") + subtitle
    venues, short = msg.get("container-title") or [""], msg.get("short-container-title") or [""]
    if kind == "proceedings-article" and len(venues) > 1 and msg.get("volume"):   # "AIP Conf. Proc. 2127": the volume is one of the series
        venues, short = venues[:1], short[:1]
    elif kind in ("book-chapter", "proceedings-article") and len(venues) > 1:   # the series, then the book
        venues, short = venues[-1:], short[-1:] if len(short) == len(venues) else [""]
    series = _series(strip_tags(venues[0]), msg)
    people = msg.get("author") or msg.get("editor") or []
    abstract = re.sub(r"^\s*Abstract\s*", "", strip_tags(msg.get("abstract", "")))
    return {
        "doi": pretty_doi(msg.get("DOI", "")),
        "raw": raw_crossref(msg),   # to compare with what is saved
        "title": single_formulas(strip_tags(scripts_to_tex(mathml_to_tex(raw_title)))),
        "title_has_math": "<mml:" in raw_title or "<math" in raw_title,
        "authors": [_person(a) for a in people],
        "editors_only": not msg.get("author") and bool(msg.get("editor")),
        "journal": series[0] if series else strip_tags(venues[0]),
        "journal_abbr": series[0] if series else strip_tags(short[0]),
        "publisher": clean_ws(msg.get("publisher", "")),
        "volume": series[1] if series else re.sub(r"^0+(?=\d)", "", msg.get("volume") or ""),
        "issue": msg.get("issue", ""),
        "pages": series[2] if series else _pages(msg),
        "year": issue_year(msg),
        "type": kind,
        "abstract": abstract,
        "isbn": next((i["value"] for i in msg.get("isbn-type") or [] if i.get("type") == "print" and i.get("value")),   # not that of the e-book
                     (msg.get("ISBN") or [""])[0]).rsplit("/", 1)[-1] if kind in BOOK_TYPES else "",
        "edition": re.sub(r"^1$", "", str(msg.get("edition-number") or "")) if kind in BOOK_TYPES else "",   # a first edition is not named
        "institution": clean_ws(_institution(msg)) if item_kind({"type": kind, "published": True}) in ("thesis", "other") else "",
        "editors": [_person(a) for a in msg.get("editor") or [] if a.get("family")] if kind == "book-chapter" and msg.get("author") else [],
        "isbns": [i.rsplit("/", 1)[-1] for i in msg.get("ISBN") or []],
        "url": ((msg.get("resource") or {}).get("primary") or {}).get("URL", ""),
    }


def _institution(msg):
    """Who issued a thesis, a report or a preprint; Crossref has one or a list of them."""
    where = msg.get("institution") or [{}]
    return (where[0] if isinstance(where, list) else where).get("name") or ""


def scripts_to_tex(title):
    """Write a title's ``<sub>`` and ``<sup>`` as LaTeX.

    Parameters
    ----------
    title : str
        Title from Crossref, e.g. ``La<sub>2</sub>CuO<sub>4</sub>``.

    Returns
    -------
    str
        E.g. ``La$_2$CuO$_4$``. A title whose MathML could not be read is left alone.
    """
    title = re.sub(r"\{(sup|sub) ([^{}]*)\}", r"<\1>\2</\1>", real_tags(title))   # OSTI's "{sup 3}He"
    if "<mml:" in title or "<math" in title:
        return title

    def within(m):
        """A sub- or superscript inside another one."""
        inside = strip_tags(m[2])
        return ("_" if m[1].lower() == "sub" else "^") + (inside if len(inside) == 1 else "{" + inside + "}")

    def tex(m):
        inside, last = m.group(3), ""
        while inside != last:
            inside, last = re.sub(r"<(sub|sup)>((?:(?!<su[bp]>).)*?)</\1>", within, inside, flags=re.I | re.S), inside
        inside = strip_tags(inside)
        if not inside:
            return m.group(1) + m.group(4)
        body = inside if len(inside) == 1 else "{" + inside + "}"
        kind, before, after = m.group(2).lower(), m.group(1), m.group(4)
        # white space with a line break only comes from the publisher's file; but a number
        # raised before a letter is an isotope, a word of its own ("liquid 3He")
        isotope = kind == "sup" and inside.isdigit() and title[m.end():m.end() + 1].isalpha()
        before = " " if "\n" in before and isotope else "" if "\n" in before else before
        if "\n" in after:  # as above; but a word after the formula is a word of its own ("CuO4 and")
            after = " " if re.match(r"[a-z]{2,}", title[m.end():]) else ""
        return f"{before}${'_' if kind == 'sub' else '^'}{body}$" + after

    whole = r"(\s*)<(sub|sup)>((?:(?:(?!</?su[bp]>).)|<su[bp]>(?:(?:(?!</?su[bp]>).)|<su[bp]>(?:(?!</?su[bp]>).)*</su[bp]>)*</su[bp]>)*)</\2>(\s*)"
    title = re.sub(whole, tex, title, flags=re.I | re.S)
    return re.sub(r"(?<!\$)(\$[_^](?:\w|\{[^{}$]*\}))\$\$(?=[_^])", r"\1", title)   # both beside one letter: one formula, "x$^2_i$"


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
    except (ValueError, KeyError):   # not "it has no such paper"
        raise NetworkError("api.crossref.org: its answer could not be read") from None


def doi_exists(doi):
    """Whether a DOI is registered anywhere (asks doi.org).

    Parameters
    ----------
    doi : str
        The DOI.

    Returns
    -------
    bool
        True also if doi.org does not answer: nothing is known then.
    """
    try:
        return http_get(f"{DOI_API}/{urllib.parse.quote(doi, safe='/:;()')}", host_gap=0.3, patient=False) is not None
    except NetworkError:
        return True


def datacite_work(doi):
    """Fetch a DOI that is not Crossref's: a data set, software or thesis (Zenodo, universities).

    Parameters
    ----------
    doi : str
        The DOI.

    Returns
    -------
    dict or None
        Normalised record, or None if DataCite does not know the DOI.
    """
    body = http_get(f"{DATACITE_API}/{urllib.parse.quote(doi, safe='/:;()')}", host_gap=0.3)
    try:
        data = _without_none(json.loads(body)["data"]["attributes"]) if body else None
        title = strip_tags(data["titles"][0]["title"]) if data else ""
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    if not title:
        return None
    types, publisher = data.get("types") or {}, data.get("publisher") or ""
    publisher = publisher.get("name", "") if isinstance(publisher, dict) else publisher
    general, own = types.get("resourceTypeGeneral") or "", (types.get("resourceType") or "").lower()
    thesis = general == "Dissertation" or "thesis" in own or "dissertation" in own
    kind = "dissertation" if thesis else {
        "Dataset": "dataset", "Software": "software", "ComputationalNotebook": "software", "Collection": "dataset", "Book": "book",
        "BookChapter": "book-chapter", "JournalArticle": "journal-article", "Preprint": "preprint", "ConferenceProceeding": "book",
        "ConferencePaper": "proceedings-article"}.get(general, "document")
    # the author's university, else who keeps the thesis (which says nothing if that is Zenodo)
    where = next((w for a in data.get("creators") or [] for w in a.get("affiliation") or []), "")
    school = clean_ws((where.get("name") or "") if isinstance(where, dict) else str(where))
    school = school or ("" if publisher.lower() in ("zenodo", "figshare") else publisher)
    people = []
    for a in data.get("creators") or []:
        if a.get("familyName"):
            people.append({"given": clean_ws(a.get("givenName") or ""), "family": clean_ws(a["familyName"])})
        elif a.get("name"):
            people.append({"given": "", "family": clean_ws(a["name"])} if a.get("nameType") == "Organizational" else split_name(a["name"]))
    book = data.get("container") or {} if kind in ARTICLE_TYPES or kind == "book-chapter" else {}
    where = clean_ws(book.get("title") or "")
    # "LIPIcs, Volume 79, CCC 2017" has the name of the meeting beside it
    for item in data.get("relatedItems") or []:
        names = {t.get("titleType") or "": clean_ws(t.get("title") or "") for t in item.get("titles") or []}
        if item.get("relationType") == "IsPublishedIn" and kind == "proceedings-article" and names.get("") == where and names.get("Subtitle"):
            where = names["Subtitle"]
    first, last = (str(book.get(k) or "") for k in ("firstPage", "lastPage"))
    return {"doi": data.get("doi") or doi, "title": title, "title_has_math": False, "authors": people, "editors_only": False,
            "journal": where, "journal_abbr": "", "publisher": publisher, "volume": str(book.get("volume") or ""),
            "issue": str(book.get("issue") or ""), "pages": "-".join(dict.fromkeys(filter(None, (first, last)))),
            "year": int(data.get("publicationYear") or 0), "type": kind,
            "abstract": next((strip_tags(d.get("description") or "") for d in data.get("descriptions") or []
                              if d.get("descriptionType") == "Abstract"), ""),
            "url": data.get("url") or "", "version": str(data.get("version") or "") if kind in ("dataset", "software") else "",
            "institution": school if thesis else "",
            "degree": "" if not thesis else "master" if "master" in own else "bachelor" if "bachelor" in own else "phd"}


def crossref_search(target, min_year=0, types=ARTICLE_TYPES, reference="", near=None):
    """Find the published version of a paper (or a book) by title and authors.

    Parameters
    ----------
    target : dict
        Record with ``title`` and (optionally) ``authors``.
    min_year : int
        Ignore hits published before this year.
    types : set of str
        Crossref record types to accept.
    reference : str
        A journal reference whose volume and page the hit must have.
    near : list, optional
        Hits that may be the paper under another title are added here, if there is no best one.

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
        raise NetworkError("api.crossref.org: its answer could not be read") from None
    best, best_score = None, 0.0
    for item in items:
        hit = from_crossref(item)
        if hit["type"] not in types or (min_year and hit["year"] < min_year):
            continue
        if reference and not (hit["volume"] and hit["pages"] and _in_reference(hit, reference)):
            continue
        if re.match(r"(erratum|publisher|reply|comment on|corrigendum|cheminform abstract)", hit["title"], re.I):
            continue
        if family and fold_for_search(family) not in fold_for_search(first_family(hit)) and not (
                same_people(hit, target) and similarity(hit["title"], title) >= 0.97):   # PoS: the speaker first
            continue
        score = is_match(hit, target)
        printed = target.get("journal_ref") and hit["volume"] and hit["pages"] and _in_reference(hit, target["journal_ref"])
        if printed and same_people(hit, target):   # the title was changed for the journal
            score = max(score, MATCH_THRESHOLD)
        if score > best_score:
            best, best_score = hit, score
        elif near is not None and hit["volume"] and same_authors(hit, target) and len(hit["authors"]) > 2 and _one_title_in_the_other(hit["title"], title):
            near.append(hit)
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
        ``arxiv``, ``doi``, ``doi_trusted``, ``arxiv_trusted`` (True if absent), ``doi_unsure`` (it may only be the one arXiv names) and optionally ``titles`` (title guesses).
    info : dict
        Output of :func:`read_pdf` (used to check DOIs found in free text), or ``{}``.

    Returns
    -------
    dict or None
        Merged metadata, or None if the paper could not be identified. ``partial`` is True
        when one of the two services could not be reached: what the other one knows is
        used, and the next scan asks again.

    Raises
    ------
    NetworkError
        If the service that is needed cannot be reached.
    """
    ax, cr, missed = None, None, None  # missed: the error of the service that did not answer
    if ids.get("arxiv"):
        try:
            ax = arxiv_lookup(ids["arxiv"])
        except NetworkError as err:
            if not ids.get("doi") or State.offline:
                raise
            missed = err
        if ax and supplement_title(ax["title"]):   # its DOI and journal are those of the paper it belongs to
            ax = None if ids.get("doi") else {**ax, "doi": "", "journal_ref": ""}
            ids = {**ids, "arxiv": ax["arxiv"] if ax else ""}
        if ax and not ids.get("arxiv_trusted", True) and not (
                title_in_text(ax["title"], info.get("text", "")) or similarity(ax["title"], info.get("title") or "") >= 0.8):
            ax, ids = None, {**ids, "arxiv": ""}   # the number of a paper it cites
    try:
        cr = _find_published(ids, info, ax)
    except NetworkError as err:
        if ax is None:
            raise
        say(f"    ! {ax['title'][:70]}: {plain_reason(err)}, so only what arXiv knows is used for now")
        missed = err
    if cr and not ax and not missed and cr["type"] in ARTICLE_TYPES:
        try:
            ax = arxiv_search(cr)
        except NetworkError as err:
            say(f"    ! {cr['title'][:70]}: {plain_reason(err)}, so its arXiv version is looked for at the next scan")
            missed = err
        if ax and ax["doi"] and not ids.get("doi") and ax["doi"].lower() != cr["doi"].lower():
            # found by its title only, under which the authors also have a talk: arXiv says which one it is
            try:
                cr = _find_published(ids, info, ax) or cr
            except NetworkError as err:
                missed = err
    if not ax and not cr:
        if missed:
            raise missed
        return None
    meta = _merged(ids, info, ax, cr, bool(missed))
    sent = [s for s in (cr and cr.get("raw"), ax and {"titles": [ax["title"]], "names": [f"{a['given']} {a['family']}" for a in ax["authors"]]}) if s]
    if cr and not cr.get("raw"):   # not from Crossref: nothing to compare its names with
        sent = []
    meta["altered"] = altered(meta, sent)
    maybe = ax and ax.get("maybe")
    if maybe and not cr:
        meta["altered"].append(f"cited as a preprint, but the same authors have “{maybe['title']}” in {maybe['journal']} {maybe['volume']} "
                               f"({maybe['year']}), doi:{maybe['doi']}")
    return _with_whole_names(_with_book_people(_with_lost_letters(meta, ax), cr), ax)


def _with_lost_letters(meta, ax=None):
    """The title and the names of a paper in which Crossref has lost letters, from arXiv or else INSPIRE."""
    from .citations import inspire_titles   # it needs this module
    if ax:
        typed = re.sub(r"(?<=\w)\^(\w|\{[^{}$]*\})", r"$^\1$", ax["title"]) if "$" not in ax["title"] else ax["title"]   # "R^4"
        meta["title"] = with_lost_letters(meta["title"], [typed])
    names = [f"{a['family']}, {a['given']}" for a in meta["authors"]]
    if State.offline or not meta["doi"] or not any(LOST_LETTER.search(t) for t in [meta["title"], *names]):
        return meta
    try:
        titles, people = inspire_titles(meta)
    except NetworkError:
        return meta
    meta["title"] = with_lost_letters(meta["title"], titles)
    for a, name in zip(meta["authors"], names):
        a["family"], _, a["given"] = (x.strip() for x in with_lost_letters(name, people).partition(","))
    return meta


def _with_book_people(meta, cr):
    """Ask for the people of a book by its ISBN where Crossref names none: the editors of a chapter's book, or the authors."""
    from .finding import people_of_book   # it needs this module
    chapter = meta["type"] == "book-chapter"
    if State.offline or not (cr and cr.get("isbns")) or not (chapter and not meta.get("editors") or meta["type"] in BOOK_TYPES and not meta["authors"]):
        return meta
    try:
        people, editors = people_of_book(cr["isbns"][0])
    except NetworkError as err:
        say(f"    ! {(meta.get('title') or '')[:70]}: {plain_reason(err)}, so the people of the book are as registered")
        return meta
    own = {fold_for_search(a.get("family", "")) for a in meta["authors"]}
    if chapter and (editors or not own & {fold_for_search(a["family"]) for a in people}):   # else a chapter of a book by the same authors
        meta["editors"] = people
    elif not chapter and people:
        meta["authors"], meta["editors_only"] = people, editors
    return meta


def _with_whole_names(meta, ax):
    """Ask INSPIRE where neither Crossref nor arXiv can tell: whether a word belongs to the surname ("Manuel
    Pavon Valderrama"), and who of the people listed in proceedings that arXiv does not have wrote the paper."""
    from .citations import inspire_authors   # it needs this module
    if ax:
        meta["authors"] = whole_surnames(meta["authors"], ax["authors"])
    editors = meta["type"] == "proceedings-article" and not ax and len(meta["authors"]) > 1
    if State.offline or not (meta["doi"] or meta["arxiv"]) or not (editors or any(map(is_doubtful, meta["authors"]))):
        return meta
    try:
        others = inspire_authors(meta)
    except NetworkError as err:
        say(f"    ! {(meta.get('title') or '')[:70]}: {plain_reason(err)}, so its authors' names are as registered")
        return meta
    if others and editors:
        meta["authors"] = merge_authors(meta["authors"], others)
    meta["authors"] = whole_surnames(meta["authors"], others)
    return meta


def plain_reason(err):
    """Which service does not answer, in a few words."""
    host = getattr(err, "host", "") or str(err).partition(":")[0]
    if re.search(r" (is busy|could not be reached)\b", host):
        return re.split(r"\. (?=[A-Z])", host)[0]   # it says so itself
    return (f"{service_name(host)} is busy" if isinstance(err, ServiceBusyError) and err.reached
            else f"{service_name(host)} could not be reached")


REPRINT_YEARS = 5   # after its last version on arXiv: a paper found by its title only is then a reprint


def _find_published(ids, info, ax):
    """Crossref's record of a paper, given arXiv's (``ax``, or None); None if it has none."""
    cr = None
    candidates = []
    if ax and ax["doi"]:
        candidates.append((ax["doi"], True))
    if ids.get("doi"):   # yours first: arXiv may name a reprint
        candidates.insert(0 if ids.get("doi_trusted", True) else 1, (ids["doi"], ids.get("doi_trusted", True)))
    for doi, trusted in candidates:
        work = crossref_work(doi)
        if not work and trusted and not ax:
            work = datacite_work(doi)
        if not work:
            continue
        if not trusted:  # DOI read from page text: make sure it is this paper's
            reference = ax["title"] if ax else info.get("title", "")
            ok = (similarity(work["title"], reference) >= 0.8 if reference else False) \
                or title_in_text(work["title"], info.get("text", ""))
            if not ok:
                continue
        cr = work
        notice = NOTICE_RE.match(work["title"]) and not (ax and NOTICE_RE.match(ax["title"]))
        if ax and (doi != ids.get("doi") or ids.get("doi_unsure")) and (notice or not _in_reference(work, ax["journal_ref"])):
            first = _by_inspire(ax, ax["journal_ref"], doi) or crossref_search(ax, ax["year"] - 1, reference=ax["journal_ref"])
            if first:
                say(f"    ~ {ax['title'][:70]}: arXiv names the DOI of {'an erratum' if notice else 'another printing'}; cited as {first['journal']} "
                    f"{first['volume']}, {first['pages']} ({first['year']})")
                cr = first
        break
    if ax and not cr and not supplement_title(ax["title"]):
        near = []
        cr = crossref_search(ax, ax["year"] - 1, near=near) or _by_inspire(ax)
        if near and not cr:   # not taken by itself: the same people may also have written two papers
            ax["maybe"] = near[0]
        if cr and cr["year"] - max(ax["year"], ax.get("revised") or 0) > REPRINT_YEARS:
            say(f"    ~ {ax['title'][:70]}: printed again in {cr['journal']} ({cr['year']}), long after it was written: cited as the preprint of {ax['year']}")
            cr = None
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
    return cr


NOTICE_RE = re.compile(r"(erratum|errata|corrigendum|publisher.s note|author correction|addendum)\b", re.I)   # about another paper


def _by_inspire(ax, reference="", but=""):
    """Crossref's record of the journal's version of an arXiv paper, by the DOI that INSPIRE has for its number.

    Parameters
    ----------
    ax : dict
        arXiv's record.
    reference : str
        A journal reference that volume and page must be in, if it has some.
    but : str
        A DOI that is not meant.

    Returns
    -------
    dict or None
        The record; None if INSPIRE has none or does not answer.
    """
    from .citations import inspire_records   # it needs this module
    try:
        dois = inspire_records([{"arxiv": ax["arxiv"]}], patient=False)[0].get("dois", [])
    except NetworkError as err:
        say(f"    ! {ax['title'][:70]}: {plain_reason(err)}, so it was not asked for the journal's version")
        return None
    for doi in dois:
        work = crossref_work(doi) if doi.lower() != but.lower() else None
        if work and work["type"] in ARTICLE_TYPES and not NOTICE_RE.match(work["title"]) and _in_reference(work, reference) and (
                is_match(work, ax) or same_authors(work, ax) or fold_for_search(first_family(work)) == fold_for_search(first_family(ax))):
            return work
    return None


def _in_reference(work, reference):
    """Whether volume and first page of a record are in arXiv's journal reference ("Adv.Theor.Math.Phys.2:231-252,1998")."""
    numbers = {n.lstrip("0") for n in re.findall(r"\d+", reference)}
    named = [re.sub(r"\D", "", str(part).partition("-")[0]).lstrip("0") for part in (work["volume"], work["pages"])]
    return not reference or not all(named) or named[1] in numbers and (named[0] in numbers or str(work["year"]) in numbers)


def _known_doi(ids, ax):
    """The DOI to keep while Crossref cannot confirm it: arXiv's, or one that is surely this paper's."""
    return ax["doi"] or (ids.get("doi", "") if ids.get("doi_trusted", True) else "")


def _merged(ids, info, ax, cr, partial):
    """One set of metadata from arXiv's and Crossref's (see :func:`fetch_metadata`)."""
    capitals = lambda title: title.isupper() or in_capitals(title)  # noqa: E731
    use_cr_title = cr and cr["title"] and not re.search("<mml:|<math", cr["title"])
    if use_cr_title and ax and capitals(cr["title"]) and not capitals(ax["title"]):   # printed in capitals by the journal
        cr = {**cr, "title": recased(cr["title"], ax["title"]) or cr["title"]}
    if use_cr_title and ax and (other_script(cr["title"]) or cr["title_has_math"] and "$" in ax["title"] and same_letters(cr["title"], ax["title"])):
        use_cr_title = False
    meta = {
        "title": better_title(cr["title"], ax["title"] if ax else "") if use_cr_title else (ax or cr)["title"],
        "authors": (cr if cr and cr["authors"] else ax or cr)["authors"],
        "editors_only": bool(cr and cr.get("editors_only")),
        "year": (cr or ax)["year"],   # a chapter registered without one: not that of its preprint
        **{k: cr[k] if cr else "" for k in ("journal", "journal_abbr", "publisher", "volume", "issue", "pages")},
        "doi": cr["doi"] if cr else _known_doi(ids, ax) if partial else "",
        "type": cr["type"] if cr else "preprint",
        "arxiv": ax["arxiv"] if ax else ids.get("arxiv", "") if partial else "",
        "arxiv_category": ax["arxiv_category"] if ax else "",
        "arxiv_latest": ax.get("arxiv_version", 0) if ax else 0,
        "journal_ref": ax["journal_ref"] if ax else "",
        "abstract": (ax["abstract"] if ax and ax["abstract"] else (cr or {}).get("abstract", "")),
        "published": bool(cr),
        "partial": partial,
        **{k: cr[k] for k in EXTRA_FIELDS if cr and cr.get(k)},
    }
    meta = clean_meta(meta, cr["authors"] if cr else None, ax["authors"] if ax else None,
                      text=info.get("text", ""), url=cr.get("url", "") if cr else "",
                      known_dois=(ids.get("doi", ""), ax["doi"] if ax else "", info.get("doi", "")))
    if ax and len(meta["authors"]) > MANY_AUTHORS and not any(is_group(a["family"]) for a in meta["authors"]):
        # the journal lists the members of a collaboration, arXiv has its name
        meta["authors"] += [{"given": "", "family": re.sub(r"^the ", "", a["family"], flags=re.I)} for a in ax["authors"] if is_group(a["family"])]
    return meta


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
            if reader.is_encrypted and not reader.decrypt(""):
                if active:
                    raise UnsafePDF(f"{what} needs a password, so it cannot be checked.")
                return   # your own file: the reader asks for the password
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
            if active or not can_open(data):   # pdfium reads some encrypted files that pypdf cannot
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
