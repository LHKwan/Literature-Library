"""Errata, retractions and other notices about papers.

Crossref lists them in the record of the paper (``updated-by``), with the retractions that
Retraction Watch collects. The American Physical Society does not register its errata that way, but
their titles name the paper: "Erratum: Weyl superconductors [Phys. Rev. B 86, 054504 (2012)]",
or, before about 1993, repeat its title. Those up to :data:`APS_FILE`'s date come with the program
(made by ``scripts/aps_errata.py``); newer ones are asked for.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import urllib.parse

from .metadata import http_get
from .pdfs import pretty_doi
from .settings import APS_JOURNALS, CROSSREF_API, PROGRAM_DIR, NetworkError
from .text import TAG_RE, clean_ws, latex_to_plain, squash, strip_tags

APS_PREFIX = "10.1103/"
APS_FILE = PROGRAM_DIR / "data" / "aps-errata.tsv"
BATCH = 12          # DOIs per request to Crossref, which refuses longer questions (HTTP 403 from about 15)
TYPES = {           # Crossref's names -> ours; others (a new edition or version) are no news
    "retraction": "retraction", "withdrawal": "retraction", "removal": "retraction",
    "partial_retraction": "partial", "expression_of_concern": "concern",
    "correction": "correction", "erratum": "erratum", "corrigendum": "erratum",
    "clarification": "correction", "addendum": "addendum"}
_WEIGHT = ("addendum", "correction", "erratum", "concern", "partial", "retraction")
_JOURNALS = {       # as squeezed by _journal -> as in the DOI
    "physicalreview": "physrev", "reviewsofmodernphysics": "revmodphys", "letters": "lett",
    "specialtopicsacceleratorsandbeams": "stab", "staccelbeams": "stab",
    "specialtopicsphysicseducationresearch": "stper", "stphyseducres": "stper",
    "acceleratorsandbeams": "accelbeams", "physicseducationresearch": "physeducres"}
_REF = re.compile(r"([A-Za-z][A-Za-z.\s]*?),?\s?(\d+)(?:\s?[,:]\s?|\s(?=[A-Z]))([A-Z]*\d+(?:[ t]\d{3})?)"
                  r"(?:-\d+)?\s?(?:\(\w+\))?\s*\(?\d{4}\)")
# some titles have the journal's code, its ISSN and the paper's DOI run into the reference
_CODES = re.compile(r"[A-Z]{5}[A-Z0-9]\d{4}-\d{3}[\dX]")
_OWN_DOI = re.compile(r"10\.1103/([A-Za-z]+\.\d+\.[A-Z]?\d+)")
_DOI = re.compile(r"10\.\d{4,9}/[^\s,]+")   # a comma would end the filter


def _journal(name):
    """A journal's name as in its DOIs: "Phys. Rev. B", "Physical Review B" -> "physrevb"."""
    name = re.sub(r"[^a-z]", "", name.lower())
    for long, short in _JOURNALS.items():
        name = name.replace(long, short)
    return re.sub(r"^(physrev)(appl|mater|res)$", lambda m: m[1] + {
        "appl": "applied", "mater": "materials", "res": "research"}[m[2]], name)


def aps_doi(text):
    """The DOI of a paper of the American Physical Society that a reference names.

    Parameters
    ----------
    text : str
        E.g. ``"Wang et al., Phys. Rev. Lett. 89, 050601 (2002)"``.

    Returns
    -------
    str
        ``"10.1103/PhysRevLett.89.050601"``; "" for another journal, or without volume, page and year.
    """
    for m in _REF.finditer(text):
        name = re.sub(r"^.*?(?=Phys|Rev|PR|RMP)", "", m[1], count=1).strip(" .")
        code = re.search(r"(?:physrev(?:lett|[a-ex]|research|applied|materials|fluids)?|revmodphys)$", _journal(APS_JOURNALS.get(name, name)))
        if code:
            return pretty_doi(f"{APS_PREFIX}{code[0]}.{m[2]}.{m[3]}")
    return ""


def _squeezed(title):
    """A title's letters and digits only."""
    return squash(latex_to_plain(strip_tags(title or "")))


def aps_targets(doi, title):
    """What an erratum of the American Physical Society is about.

    Parameters
    ----------
    doi, title : str
        Of the erratum, as in Crossref.

    Returns
    -------
    list of str
        ``"physrevb.86.054504"`` for each paper named in the title, or else
        ``"physrevb:titleofthepaper"``; empty if the title says neither.
    """
    text = clean_ws(TAG_RE.sub(" ", _CODES.sub("", title or "")).replace("\u2009", " ").replace("\xa0", " "))
    named = [m.lower() for m in _OWN_DOI.findall(text)]
    if "[" in text and not named:
        for name, volume, page in _REF.findall(text[text.rfind("["):]):
            journal = _journal(name)
            if re.match(r"physrev|revmodphys|prx", journal):
                named.append(f"{journal}.{volume}.{re.sub('[ t]', '', page).lower()}")
    rest = re.match(r"\s*(?:publisher.s note:\s*)?erratum\s*:\s*(.+)", text, re.I)
    journal = doi.lower().removeprefix(APS_PREFIX).split(".")[0]
    if not named and rest and len(_squeezed(rest[1])) >= 12 and "[" not in text:
        return [f"{journal}:{_squeezed(rest[1])}"]
    return list(dict.fromkeys(named))


def aps_names(rec):
    """How an erratum could name a paper of the American Physical Society (see :func:`aps_targets`).

    Parameters
    ----------
    rec : dict
        Library record.

    Returns
    -------
    list of str
        Empty for papers of other publishers.
    """
    doi = (rec.get("doi") or "").lower()
    if not doi.startswith(APS_PREFIX):
        return []
    m = re.fullmatch(r"([a-z]+)\.(\d+)\.(\w+)", doi[len(APS_PREFIX):])   # not since 2025
    journal = m[1] if m else _journal(rec.get("journal") or rec.get("journal_abbr") or "")
    names = [f"{journal}.{m[2]}.{m[3]}"] if m else []
    page = re.split(r"[-\u2013]", str(rec.get("pages") or ""))[0].strip().lower()
    if not m and rec.get("volume") and page:
        names.append(f"{journal}.{rec['volume']}.{page}")
    title = _squeezed(rec.get("title"))
    return names + ([f"{journal}:{title}"] if len(title) >= 12 else [])


def _date(item):
    """ISO date of a Crossref date field ("" if it has none)."""
    parts = [p for p in ((item or {}).get("date-parts") or [[]])[0] if p]
    return "-".join(f"{p:02d}" for p in parts)


def _ask(params):
    """One polite request to Crossref: its ``message`` (raises NetworkError if unreadable)."""
    body = http_get(CROSSREF_API + "?" + urllib.parse.urlencode(params), host_gap=1.0, patient=False)
    try:
        message = json.loads(body)["message"]
        if not isinstance(message["items"], list):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        raise NetworkError("Crossref gave no readable answer") from None
    return message


def asks_too_much(err, dois):
    """Whether half of a question about many DOIs may do what the whole did not: Crossref does not know one of them
    (HTTP 400), or refuses the length of the question (403). One DOI alone that is refused means that all are."""
    return "HTTP 400" in str(err) or "HTTP 403" in str(err) and len(dois) > 1


def crossref_notices(dois):
    """Notices about papers, as Crossref has them.

    Parameters
    ----------
    dois : list of str
        At most :data:`BATCH`.

    Returns
    -------
    dict
        ``{doi in lower case: [{"type", "doi", "date"}, ...]}``, oldest first, for those that
        Crossref knows. ``type`` is one of the values of :data:`TYPES`, or "online" for a paper
        corrected in place.

    Raises
    ------
    NetworkError
        If Crossref cannot be reached.
    """
    dois = [d for d in dois if _DOI.fullmatch(d)]
    if not dois:
        return {}
    try:
        items = _ask({"filter": ",".join("doi:" + d for d in dois), "select": "DOI,updated-by",
                      "rows": len(dois)})["items"]
    except NetworkError as err:
        if not asks_too_much(err, dois):
            raise
        if len(dois) == 1:   # Crossref does not take this one
            return {}
        half = len(dois) // 2
        return {**crossref_notices(dois[:half]), **crossref_notices(dois[half:])}
    found = {}
    for item in items:
        doi, notices = item.get("DOI", "").lower(), {}
        for up in item.get("updated-by") or []:
            kind, where = TYPES.get(up.get("type")), (up.get("DOI") or "").lower()
            if not kind or not where:
                continue
            if where == doi:   # no notice of its own; a retraction can also be marked like this
                kind = "online" if kind in ("correction", "erratum") else kind
            old = notices.get(where)
            # Retraction Watch and the publisher may name one notice differently: the graver counts
            if old and (kind == "online" or old["type"] != "online" and _WEIGHT.index(old["type"]) >= _WEIGHT.index(kind)):
                continue
            notices[where] = {"type": kind, "doi": where, "date": _date(up.get("updated"))}
        found[doi] = sorted(notices.values(), key=lambda n: n["date"])
    return found


def aps_rows(items):
    """Errata of the American Physical Society from Crossref's records.

    Parameters
    ----------
    items : list of dict
        With ``DOI``, ``title`` and ``published``.

    Returns
    -------
    list of (str, str, str)
        What it is about (see :func:`aps_targets`), DOI of the erratum, date.
    """
    rows = []
    for item in items:
        doi = item.get("DOI", "").lower()
        rows += [(target, doi, _date(item.get("published")))
                 for target in aps_targets(doi, (item.get("title") or [""])[0])]
    return rows


def aps_newer(since):
    """Errata of the American Physical Society registered since a day.

    Parameters
    ----------
    since : str
        ISO date.

    Returns
    -------
    list of (str, str, str)
        See :func:`aps_rows`.
    """
    message = _ask({"query.title": "erratum", "filter": f"prefix:{APS_PREFIX[:-1]},from-created-date:{since}",
                    "select": "DOI,title,published", "rows": 1000})
    return aps_rows(message["items"])


def aps_shipped():
    """The errata that come with the program, and the day of that list.

    Returns
    -------
    tuple of (list of (str, str, str), str)
        See :func:`aps_rows`; ``([], "1990-01-01")`` if the file is missing.
    """
    try:
        lines = APS_FILE.read_text(encoding="utf-8").splitlines()
    except OSError:
        return [], "1990-01-01"
    until = re.search(r"\d{4}-\d\d-\d\d", lines[0])
    return [tuple(line.split("\t")) for line in lines if line.count("\t") == 2 and not line.startswith("#")], \
        until[0] if until else "1990-01-01"


def days_since(date):
    """Days since an ISO date (many if it is missing or malformed)."""
    try:
        return (_dt.date.today() - _dt.date.fromisoformat(date or "")).days
    except ValueError:
        return 10_000
