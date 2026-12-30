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

from .metadata import http_get, issue_year
from .settings import CROSSREF_API, INSPIRE_API, SEMANTIC_API, NetworkError
from .text import bare_doi, clean_ws, is_group, latex_to_plain, squash, strip_tags
from .updates import BATCH as AT_ONCE
from .updates import asks_too_much

BATCH = 25            # papers per request
NEAREST = 5           # papers kept as the closest ones of each paper
SHARED_AT_LEAST = 2   # references in common, to count as close
CITED_AT_LEAST = 3    # papers of the library that cite a paper, to suggest it
LONG_TITLE = 25       # letters; two papers of one year hardly share a longer one
SHORT_TITLE = 12      # letters; a shorter title ("Anyons") says too little
_ARXIV_DOI = re.compile(r"10\.48550/arxiv\.(.+)", re.I)
_SEMANTIC_FIELDS = "externalIds," + ",".join("references." + f for f in (
    "externalIds", "title", "year", "venue", "citationCount", "authors"))


def _reference(doi="", arxiv="", title="", author="", year="", venue="", volume="", page="", cites=0):
    """A reference without its empty fields, its numbers in one form."""
    doi = bare_doi(doi).lower().rstrip(".,;")   # the end of the sentence it stood in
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


def semantic_fields(papers, fields, patient=True):
    """Some fields of each paper from Semantic Scholar; None for those it does not know."""
    ids = ["ARXIV:" + p["arxiv"] if p.get("arxiv") else "DOI:" + p["doi"] for p in papers]
    try:
        body = http_get(f"{SEMANTIC_API}?fields={fields}", host_gap=1.0, patient=patient, data={"ids": ids})
    except NetworkError as err:
        if "HTTP 400" not in str(err):   # what it answers when it knows none of them
            raise
        body = None
    found = _read(body)
    return found if isinstance(found, list) and len(found) == len(papers) else [None] * len(papers)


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
    lists = []
    for paper in semantic_fields(papers, _SEMANTIC_FIELDS):
        refs = []
        for r in (paper or {}).get("references") or []:
            ids = r.get("externalIds") or {}
            authors = r.get("authors") or [{}]
            refs.append(_reference(ids.get("DOI"), ids.get("ArXiv"), r.get("title"), _family(authors[0].get("name")),
                                   r.get("year"), r.get("venue"), cites=r.get("citationCount")))
        lists.append(refs)
    return lists


def crossref_fields(dois, fields, patient=True):
    """Some fields of many papers from Crossref, ``{doi in lower case: work}``."""
    dois = [d for d in dois if re.fullmatch(r"10\.\d{4,9}/[^\s,]+", d)]   # a comma would end the filter
    if not dois:
        return {}
    if len(dois) > AT_ONCE:
        return {**crossref_fields(dois[:AT_ONCE], fields, patient), **crossref_fields(dois[AT_ONCE:], fields, patient)}
    try:
        body = http_get(CROSSREF_API + "?" + urllib.parse.urlencode({
            "filter": ",".join("doi:" + d for d in dois), "select": "DOI," + fields, "rows": len(dois)}),
                        host_gap=1.0, patient=patient)
    except NetworkError as err:
        if not asks_too_much(err, dois):
            raise
        if len(dois) == 1:   # Crossref does not take this one
            return {}
        half = len(dois) // 2
        return {**crossref_fields(dois[:half], fields, patient), **crossref_fields(dois[half:], fields, patient)}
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
    works = crossref_fields([p["doi"] for p in papers if p.get("doi")], "reference")
    return [[_reference(r.get("DOI"), "", r.get("article-title") or r.get("volume-title"), _family(r.get("author")),
                        r.get("year"), r.get("journal-title"), r.get("volume"), r.get("first-page"))
             for r in (works.get(p.get("doi")) or {}).get("reference") or []] for p in papers]


def _inspire(papers, fields, patient=True):
    """What INSPIRE has on some papers: one dict per record, in no fixed order."""
    query = " or ".join(f"arxiv:{p['arxiv']}" if p.get("arxiv") else f'doi:"{p["doi"]}"' for p in papers)
    body = http_get(INSPIRE_API + "?" + urllib.parse.urlencode({"q": query, "size": 2 * len(papers), "fields": fields}),
                    host_gap=0.5, patient=patient)
    return [hit.get("metadata") or {} for hit in ((_read(body) or {}).get("hits") or {}).get("hits") or []]


def numbers_of_inspire(text, ids):
    """The DOI and the arXiv number of a paper given by the address of its page on INSPIRE.

    Parameters
    ----------
    text : str
        What was typed, e.g. ``https://inspirehep.net/literature/1122534``.
    ids : dict
        Output of :func:`~litlib.pdfs.ids_from_text`.

    Returns
    -------
    dict
        ``ids``, with ``doi`` and ``arxiv`` filled in if the page has them.
    """
    page = re.search(r"\binspirehep\.net/(?:api/)?(?:literature|record)/(\d+)", text or "", re.I)
    if not page or ids.get("doi") or ids.get("arxiv"):
        return ids
    found = (_read(http_get(f"{INSPIRE_API}/{page[1]}?fields=dois,arxiv_eprints.value", host_gap=0.5)) or {}).get("metadata") or {}
    first = lambda field: next((str(n["value"]) for n in found.get(field) or [] if n.get("value")), "")   # noqa: E731
    return {**ids, "doi": first("dois"), "arxiv": first("arxiv_eprints")}


def _numbers(meta):
    """DOIs and arXiv numbers of an INSPIRE record, in lower case."""
    return [str(n.get("value")).lower() for n in (meta.get("dois") or []) + (meta.get("arxiv_eprints") or [])]


def _by_number(found, paper):
    """What ``found`` has for the arXiv number or the DOI of a paper."""
    return found.get((paper.get("arxiv") or "").lower()) or found.get((paper.get("doi") or "").lower())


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
    found = {}
    for meta in _inspire(papers, "references.reference,dois.value,arxiv_eprints.value"):
        refs = []
        for r in (r.get("reference") or {} for r in meta.get("references") or []):
            where = r.get("publication_info") or {}
            refs.append(_reference((r.get("dois") or [""])[0], r.get("arxiv_eprint"), (r.get("title") or {}).get("title"),
                                   _family((r.get("authors") or [{}])[0].get("full_name")), where.get("year"),
                                   re.sub(r"\.(?=[A-Z])", ". ", where.get("journal_title") or ""), where.get("journal_volume"),
                                   where.get("artid") or where.get("page_start")))
        found.update(dict.fromkeys(_numbers(meta), refs))
    return [_by_number(found, p) or [] for p in papers]


def inspire_authors(paper):
    """The authors of a paper as INSPIRE has them, with surnames of several words whole.

    Parameters
    ----------
    paper : dict
        With ``doi`` or ``arxiv``.

    Returns
    -------
    list of dict
        ``{"given", "family"}`` per author; empty if INSPIRE does not have the paper.
    """
    for meta in _inspire([paper], "authors.full_name,dois.value,arxiv_eprints.value", patient=False):
        if _by_number(dict.fromkeys(_numbers(meta), True), paper):
            names = [str(a.get("full_name") or "").partition(",") for a in meta.get("authors") or []]
            return [{"given": given.strip(), "family": family.strip()} for family, _, given in names]
    return []


def inspire_records(papers, patient=True):
    """What INSPIRE says about the papers themselves, to compare with their entries.

    Parameters
    ----------
    papers : list of dict
        At most :data:`BATCH`, each with ``doi`` or ``arxiv``.
    patient : bool
        See :func:`~litlib.metadata.http_get`.

    Returns
    -------
    list of dict
        Per paper ``prints`` (``journal``, ``volume``, ``page``, ``number``, ``year`` of each printing; errata and
        translations left out, the original before reprints), ``dois`` (in the same order), ``about`` (DOIs of notices about
        the paper), ``notices`` (kind and DOI of those that are errata or addenda), ``authors``, ``editors`` (those of them who are), ``groups`` (collaborations), ``titles``, ``arxiv`` (its number there) and ``imprint`` (first year of a book); empty if INSPIRE does not have it.
    """
    notice = ("erratum", "addendum", "corrigendum", "editorial note", "publisher note")
    kinds = {"erratum": "erratum", "corrigendum": "erratum", "addendum": "addendum"}

    def original_first(items):
        kept = [i for i in items or [] if i.get("material") in (None, "publication", "reprint", "version")]
        return sorted(kept, key=lambda i: i.get("material") == "reprint")

    found = {}
    for meta in _inspire(papers, "publication_info,authors.full_name,authors.inspire_roles,collaborations,dois,arxiv_eprints.value,titles.title,imprints.date", patient):
        people = meta.get("authors") or []
        named = lambda some: [{"given": given.strip(), "family": family.strip()}  # noqa: E731
                              for family, _, given in (str(a.get("full_name") or "").partition(",") for a in some)]
        record = {"prints": [{"journal": p.get("journal_title") or "", "volume": str(p.get("journal_volume") or ""), "page": str(p.get("page_start") or ""),
                              "number": str(p.get("artid") or ""), "year": p.get("year") or 0} for p in original_first(meta.get("publication_info"))],
                  "dois": list(dict.fromkeys(str(d.get("value") or "") for d in original_first(meta.get("dois")))),
                  "arxiv": str((meta.get("arxiv_eprints") or [{}])[0].get("value") or ""),
                  "about": [str(d.get("value") or "").lower() for d in meta.get("dois") or [] if d.get("material") in notice],
                  "notices": [(kinds[d["material"]], str(d.get("value") or "").lower()) for d in meta.get("dois") or [] if d.get("material") in kinds],
                  "authors": named(people), "editors": named(a for a in people if "editor" in (a.get("inspire_roles") or [])),
                  "groups": [c["value"] if is_group(c["value"]) else c["value"] + " Collaboration" for c in meta.get("collaborations") or [] if c.get("value")],
                  "titles": [t.get("title") or "" for t in meta.get("titles") or []],
                  "imprint": min([str(y)[:4] for y in (*(i.get("date") for i in meta.get("imprints") or []),
                                                       *(p.get("year") for p in meta.get("publication_info") or [])) if y], default="")}
        found.update(dict.fromkeys(_numbers(meta), record))
    return [_by_number(found, p) or {} for p in papers]


def inspire_titles(paper):
    """The titles and the authors' full names ("Mueller, K. A.") that INSPIRE has for a paper.

    Parameters
    ----------
    paper : dict
        With ``doi`` or ``arxiv``.

    Returns
    -------
    tuple of (list of str, list of str)
        Titles and names; empty if INSPIRE does not have it.
    """
    for meta in _inspire([{"doi": paper.get("doi")} if paper.get("doi") else paper], "titles.title,authors.full_name", patient=False):
        return [t.get("title") or "" for t in meta.get("titles") or []], [a.get("full_name") or "" for a in meta.get("authors") or []]
    return [], []


def _described(title, author, year, abstract):
    """Fields of a paper to suggest; the abstract without tags and without the word "Abstract"."""
    about = _reference(title=title, author=author, year=year)
    abstract = re.sub(r"^\s*Abstract\s*", "", clean_ws(strip_tags(abstract or "")))
    return {**about, "abstract": abstract} if abstract else about


def inspire_descriptions(papers):
    """Title, first author, year and abstract of papers, from INSPIRE.

    Parameters
    ----------
    papers : list of dict
        At most :data:`BATCH`, each with ``doi`` or ``arxiv`` in lower case.

    Returns
    -------
    list of dict
        Those of ``title``, ``author``, ``year`` and ``abstract`` that are known of each.
    """
    found = {}
    fields = "titles.title,abstracts,authors.full_name,publication_info.year,dois.value,arxiv_eprints.value"
    for meta in _inspire(papers, fields, patient=False):
        texts = sorted(meta.get("abstracts") or [], key=lambda a: a.get("source") != "arXiv")   # the authors' own LaTeX
        about = _described((meta.get("titles") or [{}])[0].get("title"), _family((meta.get("authors") or [{}])[0].get("full_name")),
                           next((i["year"] for i in meta.get("publication_info") or [] if i.get("year")), ""),
                           texts[0].get("value") if texts else "")
        found.update(dict.fromkeys(_numbers(meta), about))
    return [_by_number(found, p) or {} for p in papers]


def semantic_descriptions(papers):
    """The same from Semantic Scholar (see :func:`inspire_descriptions`)."""
    return [_described(p.get("title"), _family((p.get("authors") or [{}])[0].get("name")), p.get("year"), p.get("abstract")) if p else {}
            for p in semantic_fields(papers, "title,abstract,year,authors", patient=False)]


def crossref_descriptions(papers):
    """The same from Crossref (see :func:`inspire_descriptions`)."""
    works, out = crossref_fields([p["doi"] for p in papers if p.get("doi")], "title,author,issued,published-print,published-online,journal-issue,issue,abstract", patient=False), []
    for work in (works.get(p.get("doi")) or {} for p in papers):
        out.append(_described((work.get("title") or [""])[0], (work.get("author") or [{}])[0].get("family"),
                              issue_year(work) or "", work.get("abstract")))
    return out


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
        Its DOI, arXiv number, title with first author or year, and journal with volume and page; the
        surest first. Empty if it has none of them (it is then left out).
    """
    names = [kind + ref[kind].lower() for kind in ("doi", "arxiv") if ref.get(kind)]
    title = _letters(ref.get("title") or "")
    if len(title) >= SHORT_TITLE and ref.get("author"):
        names.append(f"title{title}|{_letters(_family(ref['author']))}")
    if len(title) >= LONG_TITLE and ref.get("year"):   # a reprint in a book can have other names
        names.append(f"year{title}|{ref['year']}")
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
            if ref.get("more"):   # maybe the same paper as another reference of this list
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
