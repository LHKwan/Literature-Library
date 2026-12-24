"""Reference lists of papers, and which references are the same paper.

Semantic Scholar gives the list of many papers at once, but some publishers hide theirs there
and it is often busy; Crossref has the lists that publishers deposit, and INSPIRE those of
high-energy and related physics, asked when neither of the others has one. Lists can be cut short,
so of two the one that names more papers by number is used.

A reference is a dict with those of ``doi``, ``arxiv``, ``title``, ``author`` (family name of the
first), ``year``, ``venue``, ``volume``, ``page`` and ``cites`` (citations worldwide) that are known.
"""
from __future__ import annotations

import json
import math
import re
import urllib.parse
from collections import Counter, defaultdict
from functools import lru_cache

from .metadata import http_get
from .settings import CROSSREF_API, INSPIRE_API, SEMANTIC_API, NetworkError
from .text import bare_doi, clean_ws, latex_to_plain, squash, strip_tags

BATCH = 25            # papers per request
NEAREST = 5           # papers kept as the closest ones of each paper
SHARED_AT_LEAST = 2   # references in common, to count as close
CITED_AT_LEAST = 3    # papers of the library that cite a paper, to suggest it
SHORT_TITLE = 12      # letters; a shorter title ("Anyons") says too little
_ARXIV_DOI = re.compile(r"10\.48550/arxiv\.(.+)", re.I)
_SEMANTIC_FIELDS = "externalIds," + ",".join("references." + f for f in (
    "externalIds", "title", "year", "venue", "citationCount", "authors"))


def _reference(doi="", arxiv="", title="", author="", year="", venue="", volume="", page="", cites=0):
    """A reference without its empty fields, its numbers in one form."""
    doi = bare_doi(doi).lower()
    own = _ARXIV_DOI.fullmatch(doi)
    if own:
        doi, arxiv = "", arxiv or own[1]
    arxiv = re.sub(r"^arxiv:|v\d+$", "", clean_ws(str(arxiv or "")), flags=re.I).lower()
    ref = {"doi": doi, "arxiv": arxiv, "title": clean_ws(strip_tags(str(title or "")).replace("\u00b6", " ")), "author": clean_ws(str(author or "")),
           "year": str(year or "")[:4], "venue": clean_ws(str(venue or "")), "volume": str(volume or ""),
           "page": re.split(r"[-\u2013]", str(page or ""))[0].strip(), "cites": cites or 0}
    return {k: v for k, v in ref.items() if v}


def _family(name):
    """The last word of a name such as "A. Yu. Kitaev"; the part before a comma if it has one."""
    name = clean_ws(re.sub(r"\bet\.? al\b\.?", "", name or "", flags=re.I)).strip(" ,;")
    return name.split(",")[0] if "," in name else name.split(" ")[-1]


def _read(body):
    """The dict or list in a service's answer (None for no answer)."""
    try:
        return json.loads(body) if body else None
    except ValueError:
        raise NetworkError("the answer could not be read") from None


def semantic_references(papers):
    """Reference lists from Semantic Scholar.

    Parameters
    ----------
    papers : list of dict
        At most :data:`BATCH`, each with ``doi`` or ``arxiv``.

    Returns
    -------
    list of list of dict
        The references of each paper, empty where it has none.

    Raises
    ------
    NetworkError
        If it cannot be reached or stays busy.
    """
    ids = ["ARXIV:" + p["arxiv"] if p.get("arxiv") else "DOI:" + p["doi"] for p in papers]
    try:
        body = http_get(f"{SEMANTIC_API}?fields={_SEMANTIC_FIELDS}", host_gap=1.0, data={"ids": ids})
    except NetworkError as err:
        if "HTTP 400" not in str(err):   # what it answers when it knows none of them
            raise
        body = None
    found = _read(body)
    if not isinstance(found, list) or len(found) != len(papers):
        return [[] for _ in papers]
    lists = []
    for paper in found:
        refs = []
        for r in (paper or {}).get("references") or []:
            ids = r.get("externalIds") or {}
            authors = r.get("authors") or [{}]
            refs.append(_reference(ids.get("DOI"), ids.get("ArXiv"), r.get("title"), _family(authors[0].get("name")),
                                   r.get("year"), r.get("venue"), cites=r.get("citationCount")))
        lists.append(refs)
    return lists


def _crossref(dois, fields):
    """Some fields of many papers from Crossref, ``{doi in lower case: work}``."""
    dois = [d for d in dois if re.fullmatch(r"10\.\d{4,9}/[^\s,]+", d)]   # a comma would end the filter
    if not dois:
        return {}
    try:
        body = http_get(CROSSREF_API + "?" + urllib.parse.urlencode({
            "filter": ",".join("doi:" + d for d in dois), "select": "DOI," + fields, "rows": len(dois)}), host_gap=1.0)
    except NetworkError as err:
        if "HTTP 400" not in str(err):
            raise
        if len(dois) == 1:   # Crossref does not take this one
            return {}
        half = len(dois) // 2
        return {**_crossref(dois[:half], fields), **_crossref(dois[half:], fields)}
    return {w.get("DOI", "").lower(): w for w in ((_read(body) or {}).get("message") or {}).get("items") or []}


def crossref_references(papers):
    """The reference lists that publishers gave to Crossref.

    Parameters
    ----------
    papers : list of dict
        At most :data:`BATCH`.

    Returns
    -------
    list of list of dict
        The references of each paper, empty where it has none (or no DOI).
    """
    works = _crossref([p["doi"] for p in papers if p.get("doi")], "reference")
    return [[_reference(r.get("DOI"), "", r.get("article-title") or r.get("volume-title"), _family(r.get("author")),
                        r.get("year"), r.get("journal-title"), r.get("volume"), r.get("first-page"))
             for r in (works.get(p.get("doi")) or {}).get("reference") or []] for p in papers]


def inspire_references(papers):
    """Reference lists from INSPIRE.

    Parameters
    ----------
    papers : list of dict
        At most :data:`BATCH`, each with ``doi`` or ``arxiv``.

    Returns
    -------
    list of list of dict
        The references of each paper, empty where it has none.
    """
    query = " or ".join(f"arxiv:{p['arxiv']}" if p.get("arxiv") else f'doi:"{p["doi"]}"' for p in papers)
    body = http_get(INSPIRE_API + "?" + urllib.parse.urlencode(
        {"q": query, "size": 2 * len(papers), "fields": "references.reference,dois.value,arxiv_eprints.value"}), host_gap=0.5)
    found = {}
    for hit in ((_read(body) or {}).get("hits") or {}).get("hits") or []:
        meta, refs = hit.get("metadata") or {}, []
        for r in (r.get("reference") or {} for r in meta.get("references") or []):
            where = r.get("publication_info") or {}
            refs.append(_reference((r.get("dois") or [""])[0], r.get("arxiv_eprint"), (r.get("title") or {}).get("title"),
                                   _family((r.get("authors") or [{}])[0].get("full_name")), where.get("year"),
                                   re.sub(r"\.(?=[A-Z])", ". ", where.get("journal_title") or ""), where.get("journal_volume"),
                                   where.get("artid") or where.get("page_start")))
        for number in (meta.get("dois") or []) + (meta.get("arxiv_eprints") or []):
            found[str(number.get("value")).lower()] = refs
    return [found.get((p.get("arxiv") or "").lower()) or found.get((p.get("doi") or "").lower()) or [] for p in papers]


def describe(dois):
    """Titles of papers that the reference lists name only by journal and page.

    Parameters
    ----------
    dois : list of str
        At most :data:`BATCH`, in lower case.

    Returns
    -------
    dict
        ``{doi: {"title", "author", "year"}}`` for those that Crossref knows.
    """
    found = {}
    for doi, work in _crossref(dois, "title,author,issued").items():
        year = ((work.get("issued") or {}).get("date-parts") or [[""]])[0][:1]
        found[doi] = _reference(title=(work.get("title") or [""])[0], author=(work.get("author") or [{}])[0].get("family"),
                                year=year[0] if year else "")
    return found


# --- which references are the same paper --------------------------------------------------

@lru_cache(maxsize=200_000)
def _letters(text):
    """:func:`squash` of a text that may have LaTeX; the same ones come again and again."""
    return squash(latex_to_plain(text))


def names_of(ref):
    """What a reference, or a paper of the library, can be recognised by.

    Parameters
    ----------
    ref : dict
        A reference.

    Returns
    -------
    list of str
        Its DOI, arXiv number, title with first author, and journal with volume and page; the
        surest first. Empty if it has none of them (it is then left out).
    """
    names = [kind + ref[kind].lower() for kind in ("doi", "arxiv") if ref.get(kind)]
    title = _letters(ref.get("title") or "")
    if len(title) >= SHORT_TITLE and ref.get("author"):
        names.append(f"title{title}|{_letters(_family(ref['author']))}")
    if ref.get("venue") and ref.get("volume") and ref.get("page"):
        names.append(f"at{_letters(ref['venue'])}|{ref['volume'].lower()}|{ref['page'].lower()}")
    return names


def _same(lists):
    """Join the names that some reference has together (union-find); returns the function that
    gives the one name standing for all of a paper's names."""
    parent = {}

    def top(name):
        while parent.setdefault(name, name) != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for names in lists:
        for other in names[1:]:
            parent[top(other)] = top(names[0])
    return top


def network(papers, lists):
    """How the papers of a library cite each other, and what they cite in common.

    Two papers with the sets of references :math:`A` and :math:`B` are as close as
    :math:`|A \\cap B| / \\sqrt{|A|\\,|B|}`, which is 1 for the same list and 0 for nothing in
    common, so that a review with 400 references is not close to everything.

    Parameters
    ----------
    papers : dict
        ``{id: names}``: the papers of the library, each with its :func:`names_of`.
    lists : dict
        ``{id: list of references}`` of those whose list is known.

    Returns
    -------
    dict
        ``cites``: ``{id: [ids]}``; ``near``: ``[[id, id, closeness, number shared], ...]``, the
        :data:`NEAREST` of each paper; ``outside``: papers not in the library that some of its
        papers cite, each a reference with ``by`` (ids), the most cited first.
    """
    named = {rid: [(ref, names_of(ref)) for ref in refs] for rid, refs in lists.items()}
    top = _same(names for refs in named.values() for _, names in refs if names)
    exact, own = {}, {}
    for rid, names in papers.items():
        for name in names:
            exact.setdefault(name, rid)
            own.setdefault(top(name), rid)
    cites, cited, outside = {}, {}, {}
    for rid, refs in named.items():
        cites[rid], cited[rid] = set(), set()
        for ref, names in refs:
            if not names:
                continue
            here = next((exact[n] for n in names if n in exact), None) or own.get(top(names[0]))
            if here:
                cited[rid].add(here)
                if here != rid:
                    cites[rid].add(here)
                continue
            group = top(names[0])
            cited[rid].add(group)
            entry = outside.setdefault(group, {"by": set(), "seen": []})
            entry["by"].add(rid)
            entry["seen"].append(ref)
    return {"cites": {rid: sorted(ids) for rid, ids in cites.items() if ids}, "near": _nearest(cited),
            "outside": sorted((_merged(e) for e in outside.values() if len(e["by"]) >= CITED_AT_LEAST),
                              key=lambda e: (-len(e["by"]), -e.get("cites", 0), e.get("title", "")))}


def _merged(entry):
    """One description of a paper from all references to it: for each field, what most say."""
    out = {"by": sorted(entry["by"])}
    for field in ("doi", "arxiv", "title", "author", "year", "venue", "volume", "page"):
        said = Counter(ref[field] for ref in entry["seen"] if ref.get(field))
        if said:
            out[field] = said.most_common(1)[0][0]
    out["cites"] = max(ref.get("cites", 0) for ref in entry["seen"])
    return out


def _nearest(cited):
    """The closest papers of each paper, by the references they share (see :func:`network`)."""
    by, shared = defaultdict(list), Counter()
    for rid, things in cited.items():
        for thing in things:
            by[thing].append(rid)
    for ids in by.values():
        ids.sort()
        shared.update((a, b) for i, a in enumerate(ids) for b in ids[i + 1:])
    close = defaultdict(list)
    for (a, b), n in shared.items():
        if n >= SHARED_AT_LEAST:
            pair = [a, b, round(n / math.sqrt(len(cited[a]) * len(cited[b])), 3), n]
            close[a].append(pair)
            close[b].append(pair)
    kept = {tuple(p) for pairs in close.values() for p in sorted(pairs, key=lambda p: (-p[2], p))[:NEAREST]}
    return [list(p) for p in sorted(kept)]
