"""Finding a paper, book, thesis or data set without a number: by title and author, or by ISBN.

Crossref (articles, books, chapters), arXiv, INSPIRE (high-energy physics, with theses and old
preprints), Open Library (books) and DataCite (data sets and theses with a DOI). None needs
an account.
"""
from __future__ import annotations

import json
import re
import urllib.parse

from .metadata import (arxiv_entries, crossref_work, from_crossref, http_get, plain_reason)
from .names import tidy_name
from .pdfs import opening_pages
from .settings import BOOK_TYPES, CROSSREF_API, INSPIRE_API, NetworkError, ServiceBusyError, say
from .updates import aps_doi
from .text import clean_ws, first_family, fold_for_search, latex_to_plain, similarity, split_name, squash, strip_tags, title_in_text

OPEN_LIBRARY_API = "https://openlibrary.org/api/books"
OPEN_LIBRARY_SEARCH = "https://openlibrary.org/search.json"
_ISBN = re.compile(r"(?<![\d-])(?:97[89][- ]?)?(?:\d[- ]?){9}[\dXx](?![\d-])")
_INSPIRE_TYPES = {"article": "journal-article", "book": "book", "proceedings": "book", "book chapter": "book-chapter",
                  "conference paper": "proceedings-article", "thesis": "dissertation"}
_INSPIRE_FIELDS = ("titles,authors.full_name,authors.inspire_roles,collaborations,publication_info,dois,arxiv_eprints,"
                   "document_type,imprints,isbns,thesis_info,earliest_date")


def _isbn_fits(code):
    """Whether the last digit of an ISBN (without hyphens) fits the others."""
    if len(code) == 13 and code.isdigit():
        return sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(code)) % 10 == 0
    return len(code) == 10 and code[:9].isdigit() and \
        sum((10 if c == "X" else int(c)) * (10 - i) for i, c in enumerate(code)) % 11 == 0


def mistyped_isbn(text):
    """Whether a text is nothing but an ISBN, with a wrong digit in it.

    Parameters
    ----------
    text : str
        What was typed.

    Returns
    -------
    bool
        False for a right ISBN and for any other text.
    """
    m = _ISBN.fullmatch(re.sub(r"^isbn[:\s]*", "", clean_ws(text), flags=re.I))
    return bool(m) and not _isbn_fits(re.sub(r"[- ]", "", m[0]).upper())


def isbn_of(text, marked=False):
    """The ISBN in a text, checked by its last digit.

    Parameters
    ----------
    text : str
        What was typed, or pages of a book.
    marked : bool
        Only a number after the word ISBN.

    Returns
    -------
    str
        13 (or, in older books, 10) characters without hyphens; "" if there is none.
    """
    for m in _ISBN.finditer(text or ""):
        if marked and "isbn" not in text[max(0, m.start() - 40):m.start()].lower():
            continue
        code = re.sub(r"[- ]", "", m[0]).upper()
        if _isbn_fits(code):
            return code
    return ""


def isbn13(code):
    """An ISBN of 10 characters as one of 13 (Crossref keeps those)."""
    if len(code) != 10:
        return code
    start = "978" + code[:9]
    return start + str(-sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(start)) % 10)


def _json(url, params, patient=False):
    body = http_get(url + "?" + urllib.parse.urlencode(params), host_gap=0.5, patient=patient)
    try:
        return json.loads(body) if body else {}
    except ValueError:
        return {}


def _crossref(params):
    items = (_json(CROSSREF_API, params, patient=True).get("message") or {}).get("items") or []
    return [{**from_crossref(i), "published": True} for i in items if i.get("title")]


def _one_each(people):
    """Authors without those named twice: Open Library lists "Christopher Pethick" and "C. J. Pethick"."""
    def same(a, b):
        one, other = (re.findall(r"[a-z]+", fold_for_search(p.get("given", ""))) for p in (a, b))
        return fold_for_search(a.get("family", "")) == fold_for_search(b.get("family", "")) and one and other and \
            all(x.startswith(y) or y.startswith(x) for x, y in zip(one, other)) and \
            any(len(x) == 1 for x in one + other)
    out = []
    for person in people:
        twin = next((i for i, p in enumerate(out) if same(p, person)), None)
        if twin is None:
            out.append(person)
        elif len(person["given"].split()) > len(out[twin]["given"].split()):
            out[twin] = person   # with more initials
    return out


def _without_edition(title):
    """A book's title and its edition, which library catalogues may keep in it ("... - 10. ed."), without the name of its series in brackets."""
    title = re.sub(r"\s*[(\[][^()\[\]]*\b(?:Series|Library|Monographs?|Texts|Textbooks?|Classics|Lecture Notes|Studies)\b[^()\[\]]*[)\]]$", "", title) or title
    m = re.search(r"\s*(?:[-\u2013,;:/]\s*|\s[(\[]\s*)(\d+(?:st|nd|rd|th|\.)?|first|second|third|(?:four|fif|six|seven|eigh|nin|ten|eleven|twelf)th)\s*(?:(?:rev(?:ised|\.)?|expanded|enlarged)\s*)?"
                  r"(?:ed\.?|edn\.?|edition|aufl(?:age|\.)?)\s*[)\]]?$", title, re.I)
    return (title[:m.start()], m[1].rstrip(".")) if m and m.start() else (title, "")


def _persons(names, publisher):
    """The authors without the publisher, which a catalogue may list among them in capitals ("CAMBRIDGE INDIA")."""
    house = set(re.findall(r"[a-z]{4,}", fold_for_search(publisher)))
    others = [n for n in names if not (n.isupper() and house & set(re.findall(r"[a-z]{4,}", fold_for_search(n))))]
    return others or names


def _edition_authors(code):
    """The authors that Open Library has for this very edition; [] if it does not say. Those of the
    book as a whole may lack one, or name the editor of the series."""
    try:
        found = _json(OPEN_LIBRARY_API, {"bibkeys": f"ISBN:{code}", "format": "json", "jscmd": "details"})
        names = [clean_ws(a["name"]) for a in found[f"ISBN:{code}"]["details"].get("authors") or [] if a.get("name")]
        return names if len(set(names)) == len(names) else []   # one person twice: another one is meant
    except (NetworkError, LookupError, TypeError, AttributeError):
        return []


def _books_by_title(text):
    """Books whose title and author fit, from Open Library: many have no DOI, so Crossref does not know them."""
    found = _json(OPEN_LIBRARY_SEARCH, {"q": re.sub(r'[^\w\s.\'-]', " ", latex_to_plain(text)), "limit": 5,
                                        "fields": "title,subtitle,author_name,first_publish_year,edition_count,publisher"})
    out = []
    for book in (found.get("docs") or [] if isinstance(found, dict) else []):
        title, edition = _without_edition(": ".join(clean_ws(book[k]) for k in ("title", "subtitle") if book.get(k)))
        houses, year = book.get("publisher") or [], book.get("first_publish_year") or 0
        if not title or not book.get("author_name"):
            continue
        out.append({"title": title, "authors": _one_each([split_name(clean_ws(n)) for n in _persons(book["author_name"], houses[0] if houses else "")]), "type": "book",
                    "edition": edition, "publisher": clean_ws(houses[0]) if len(houses) == 1 else "", "year": year, "doi": "", "arxiv": "", "published": True,
                    "altered": ["everything here is from Open Library, which anyone can edit; "
                                + (f"{year} is the year of its first edition, and the publisher and edition of yours are to be added" if len(houses) != 1 else "the edition is to be added")]})
    return out


def _as_a_whole(code):
    """The year in which a book first appeared, and the authors of all its editions, from Open Library's search;
    0 and [] if it does not say."""
    try:
        book = _json(OPEN_LIBRARY_SEARCH, {"q": f"isbn:{code}", "fields": "first_publish_year,author_name"})["docs"][0]
    except (NetworkError, LookupError, TypeError):
        return 0, []
    return int(book.get("first_publish_year") or 0), [clean_ws(n) for n in book.get("author_name") or []]


def printed_year(code):
    """The year in which the edition with an ISBN was printed, from Open Library.

    Crossref often has the year in which the e-book went online instead.

    Parameters
    ----------
    code : str
        The ISBN, with or without hyphens.

    Returns
    -------
    int
        0 if it is not known there.
    """
    code = re.sub(r"[^\dXx]", "", code)
    found = _json(OPEN_LIBRARY_API, {"bibkeys": f"ISBN:{code}", "format": "json", "jscmd": "data"}) if code else {}
    book = found.get(f"ISBN:{code}") if isinstance(found, dict) else None
    year = re.search(r"\b(1[5-9]|20)\d\d\b", str((book or {}).get("publish_date") or ""))
    return int(year[0]) if year else 0


def people_of_book(code):
    """The authors or editors of a book, from INSPIRE, whose records of physics books are made by hand, or else Crossref.

    Parameters
    ----------
    code : str
        An ISBN of it.

    Returns
    -------
    tuple of (list of dict, bool)
        The people, and whether they are its editors; none if neither has the book.
    """
    missed = None
    for ask in (lambda: _inspire(f"isbns.value:{isbn13(code)}", 3), lambda: _crossref({"filter": f"isbn:{isbn13(code)}", "rows": 20})):
        try:
            book = next((b for b in ask() if b["type"] in BOOK_TYPES and b["authors"]), None)
        except NetworkError as err:
            missed = missed or err
            continue
        if book:
            return [tidy_name(a) for a in book["authors"]], bool(book.get("editors_only"))
    if missed:
        raise missed
    return [], False


def book_by_isbn(code):
    """A book by its ISBN, from Crossref, or else INSPIRE, or else Open Library.

    Parameters
    ----------
    code : str
        Output of :func:`isbn_of`.

    Returns
    -------
    list of dict
        At most one normalised record.
    """
    asked = {"filter": f"isbn:{isbn13(code)}", "rows": 20}
    missed = None
    try:
        hits = _crossref(asked)
        books = [h for h in hits if h["type"] in BOOK_TYPES]
        if not books:   # some are indexed only through their chapters, whose DOIs extend the book's
            stems = {h["doi"].rsplit(".", 1)[0] for h in hits if "." in h["doi"].split("/", 1)[-1]}
            work = crossref_work(stems.pop()) if len(stems) == 1 else None
            books = [{**work, "published": True}] if work and work["type"] in BOOK_TYPES else []
        if books:
            if not books[0]["authors"]:
                books[0]["authors"], books[0]["editors_only"] = people_of_book(code)
            return [{**books[0], "isbn": code}]
    except NetworkError as err:
        missed = err
    try:   # its records of physics books are made by hand
        known = [b for b in _inspire(f"isbns.value:{isbn13(code)}", 3) if b["type"] == "book" and b["authors"]]
        if known:
            book = max(known, key=lambda b: (bool(b["publisher"]), len(b["authors"])))
            title, edition = _without_edition(book["title"])
            return [{**book, "title": title, **({"edition": edition} if edition else {}), "isbn": code}]
    except NetworkError:
        pass   # Open Library is asked instead
    data = _json(OPEN_LIBRARY_API, {"bibkeys": f"ISBN:{code}", "format": "json", "jscmd": "data"}, patient=True)
    book = data.get(f"ISBN:{code}") if isinstance(data, dict) else None
    if not book:
        if missed:
            raise missed
        return []
    year = re.search(r"\b(1[5-9]|20)\d\d\b", str(book.get("publish_date") or ""))
    title = ": ".join(clean_ws(book[k]) for k in ("title", "subtitle") if book.get(k))
    title, edition = _without_edition(title)
    publisher = clean_ws(((book.get("publishers") or [{}])[0]).get("name", ""))
    first, everyone = _as_a_whole(code)
    people = _edition_authors(code) or everyone or [clean_ws(a["name"]) for a in book.get("authors") or [] if a.get("name")]
    authors = _one_each([split_name(n) for n in _persons(people, publisher)])
    more = [p for p in _one_each([*authors, *(split_name(n) for n in _persons(everyone, publisher))])
            if not any(fold_for_search(p["family"]) == fold_for_search(a["family"]) for a in authors)]
    check = f"title, authors and year, which are from Open Library: anyone can edit it{f', and it has {first} as the first year of this book' if first and year and first != int(year[0]) else ''}"
    if not everyone:
        check += "; whether it has more authors could not be looked up"
    if more:
        check += f"; for other editions it also names {', '.join(clean_ws(p['given'] + ' ' + p['family']) for p in more)}"
    return [{"title": title, "authors": authors,
             "publisher": publisher, "type": "book", **({"edition": edition} if edition else {}),
             "year": int(year[0]) if year else 0, "isbn": code, "doi": "", "arxiv": "", "published": True, "altered": [check]}]


def from_inspire(item):
    """Normalise a record of INSPIRE.

    Parameters
    ----------
    item : dict
        Its ``metadata``.

    Returns
    -------
    dict
        Normalised record.
    """
    def first(name):
        return (item.get(name) or [{}])[0]
    printed = [i for i in item.get("publication_info") or [] if i.get("journal_title")]
    info = min(printed, key=lambda i: i.get("year") or 9999) if printed else first("publication_info")   # not a reprint
    thesis = item.get("thesis_info") or {}
    people = [a for a in item.get("authors") or [] if a.get("full_name")]
    writers = [a for a in people if "editor" not in (a.get("inspire_roles") or [])]
    editors = [a for a in people if a not in writers]
    if editors and "book" in (item.get("document_type") or []) and len(writers) > 3 + len(editors):
        people, writers = editors, []   # the authors of the chapters of an edited book
    pages = info.get("artid") or "-".join(str(info[k]) for k in ("page_start", "page_end") if info.get(k))
    kind = next((_INSPIRE_TYPES[t] for t in item.get("document_type") or [] if t in _INSPIRE_TYPES), "")
    journal = re.sub(r"\.(?=[A-Za-z])", ". ", info.get("journal_title") or "")
    arxiv = first("arxiv_eprints").get("value", "")
    if kind == "journal-article" and not journal:
        kind = "preprint" if arxiv else "document"
    year = str(info.get("year") or thesis.get("date") or first("imprints").get("date") or item.get("earliest_date") or "")[:4]
    out = {"title": strip_tags(first("titles").get("title", "")),
           "authors": [split_name(a["full_name"]) for a in writers or people]
           or [{"given": "", "family": c["value"] + " Collaboration"} for c in item.get("collaborations") or [] if c.get("value")],
           "editors_only": bool(people) and not writers,
           "year": int(year) if year.isdigit() else 0, "journal": journal, "journal_abbr": journal,
           "volume": str(info.get("journal_volume") or ""), "issue": str(info.get("journal_issue") or ""), "pages": pages,
           "publisher": first("imprints").get("publisher", ""), "isbn": first("isbns").get("value", ""),
           "doi": first("dois").get("value", ""), "arxiv": arxiv, "type": kind or "document", "published": kind != "preprint"}
    if kind == "dissertation":
        degree = str(thesis.get("degree_type") or "")   # "other" also for many a PhD thesis: not said
        out["degree"] = degree if degree in ("phd", "master", "bachelor", "habilitation") else ""
        out["institution"] = ((thesis.get("institutions") or [{}])[0]).get("name", "")
    return out


def _inspire(query, size=6):
    data = _json(INSPIRE_API, {"q": query, "size": size, "fields": _INSPIRE_FIELDS})
    hits = (data.get("hits") or {}).get("hits") or [] if isinstance(data, dict) else []
    return [h for h in (from_inspire(i.get("metadata") or {}) for i in hits) if h["title"]]


def _by_doi(doi):
    hit = crossref_work(doi) if doi else None
    return [{**hit, "published": True}] if hit else []


def _arxiv(words, text=""):
    if not words:
        return []
    found = arxiv_entries({"search_query": " AND ".join("all:" + w for w in words[:8]), "max_results": 6}, patient=False)
    phrase = " ".join(re.findall(r"\w+", latex_to_plain(text)))
    if len(found) == 6 and len(words) <= 6 and not any(similarity(e["title"], text) >= 0.95 for e in found):   # common words: "Dynamics of dark energy"
        found += arxiv_entries({"search_query": f'ti:"{phrase}"', "max_results": 6}, patient=False)
    return [{**e, "published": False, "type": "preprint"} for e in found]


APART = 3   # years between a preprint and its paper


def _words(text):
    return re.findall(r"[a-z0-9]{2,}", fold_for_search(latex_to_plain(text)))


def _fit(hit, words, text):
    """How well a hit fits what was typed: the share of its words found, and the title's likeness."""
    names = " ".join(f"{a.get('given', '')} {a.get('family', '')}" for a in hit.get("authors") or [])
    have = set(_words(f"{hit['title']} {names} {hit.get('year') or ''} {hit.get('journal', '')} {hit.get('journal_abbr', '')} {hit.get('volume', '')} {hit.get('pages', '')} {hit.get('publisher', '')}"))
    # of a book and its reviews, which often carry its title and even its authors: the book first
    likely = 0.1 * (hit.get("type") in BOOK_TYPES) - 0.1 * (not hit.get("authors"))
    return sum(w in have for w in words) / max(1, len(words)) + 0.5 * similarity(hit["title"], text) + likely


def find_papers(text, limit=8, missed=None):
    """Papers, books and theses that fit a title, some words with an author's name, or an ISBN.

    Parameters
    ----------
    text : str
        What was typed.
    limit : int
        Most hits to return.
    missed : list, optional
        Gets a few words for each service that did not answer ("Crossref is busy").

    Returns
    -------
    list of dict
        Normalised records, best first. Those with neither ``doi`` nor ``arxiv`` hold all that is
        known about them.

    Raises
    ------
    NetworkError
        If at most one service could be asked, and it found nothing.
    """
    code = isbn_of(text)
    if code and len(_words(text)) <= 6:
        return book_by_isbn(code)
    words = list(dict.fromkeys(w for w in _words(text) if w not in ("the", "of", "and", "in", "on", "for", "by", "an", "to", "with", "et", "al")))
    if not words:
        return []
    hits, errors, aps = [], [], aps_doi(text)
    services = (lambda: _crossref({"query.bibliographic": re.sub(r"\bet al\b\.?", "", latex_to_plain(text)), "rows": 10}),
                lambda: _arxiv(words, text), lambda: _inspire(" ".join(words)), lambda: _books_by_title(text))
    for ask in (*((lambda: _by_doi(aps),) if aps else ()), *services):
        try:
            hits += ask()
        except NetworkError as err:
            errors.append(err)
            say(f"  {plain_reason(err)}")
            if missed is not None:
                missed.append(plain_reason(err))
    if len(errors) >= len(services) - 1 and not hits:   # one that has nothing says little
        raise errors[0]
    wants_notice = re.search(r"\b(erratum|corrigendum|retraction)\b", text, re.I)
    ranked, seen, dated = [], set(), {}
    for hit in sorted(hits, key=lambda h: (-round(_fit(h, words, text), 2), h.get("year") or 9999)):   # the first of two with one title
        if not wants_notice and re.match(r"(erratum|corrigendum|publisher.s note|cheminform abstract)", hit["title"], re.I):
            continue
        name = squash(latex_to_plain(hit["title"]))
        same = {x for x in ((hit.get("doi") or "").lower(), hit.get("arxiv") or "") if x}
        known, year = name + "|" + fold_for_search(first_family(hit)), hit.get("year") or 0
        place = squash(hit.get("journal") or "") if hit.get("doi") and hit.get("type") not in ("posted-content", "preprint") else ""
        near = [there for y, there in dated.setdefault(known, []) if not year or not y or abs(year - y) <= APART]
        if near and (not place or place in near or not any(near)):   # a lecture printed in a journal and in proceedings is two publications
            same.add(known)   # the preprint of a paper already listed, say; many years later it is another publication
            seen.add(known)
        dated[known].append((year, place))
        if same & seen or _fit(hit, words, text) < 0.6:
            seen |= same
            continue
        seen |= same
        ranked.append(hit)
    return ranked[:limit]


def named_in(line, limit=3):
    """The papers that a line of a list names by title, or as a reference with author, volume and year.

    Parameters
    ----------
    line : str
        The line.
    limit : int
        Most papers to return: several can have one title.

    Returns
    -------
    list of dict
        Normalised records, best first; [] if nothing fits surely.

    Raises
    ------
    NetworkError
        If a service did not answer, so that the paper meant may be missing.
    """
    missed, out = [], []
    said, numbers = fold_for_search(latex_to_plain(line)), set(re.findall(r"\d+", line))
    sure = False
    for hit in find_papers(line, missed=missed):
        author = fold_for_search(first_family(hit))
        by_author = bool(author) and re.search(rf"\b{re.escape(author)}\b", said)
        whole = similarity(hit["title"], line) >= 0.95   # not "...: a survey"
        within = title_in_text(hit["title"], line) and by_author
        page = re.search(r"\d+", str(hit.get("pages") or ""))
        cited = by_author and hit.get("volume") and {str(hit["volume"]), str(hit.get("year")), *([page[0]] if page else [])} <= numbers
        fits = whole or within or cited
        sure = sure or bool(cited) or (fits and (hit.get("arxiv") or hit.get("type") not in ("posted-content", "preprint")))   # often a copy
        if fits:
            out.append(hit)
    if not sure and any(not m.startswith("Open Library") for m in missed):   # the paper itself may be missing
        raise NetworkError(". ".join(missed))
    return out[:limit]


def identify_more(path, info, ids):
    """Another try for a PDF that its numbers and title did not identify: a book by the ISBN
    printed in it, or a paper that only INSPIRE knows.

    Parameters
    ----------
    path : Path
        The PDF.
    info : dict
        Output of :func:`~litlib.pdfs.read_pdf`.
    ids : dict
        Output of :func:`~litlib.pdfs.find_ids`.

    Returns
    -------
    dict or None
        The record found, only if the PDF's first pages name it.

    Raises
    ------
    NetworkError
        If a service cannot be asked.
    """
    text = info.get("text") or ""
    opening = opening_pages(path) if len(text) > 100 else ""
    code = isbn_of(opening, marked=True)
    if code:
        for book in book_by_isbn(code):
            if title_in_text(book["title"].split(":")[0], opening):
                return book
    guesses = [t for t in [info.get("title"), *(ids.get("titles") or [])] if t and len(t.split()) >= 3]
    for guess in guesses[:1]:
        for hit in _inspire('t "' + re.sub(r'["\\]', " ", latex_to_plain(guess)) + '"', size=3):
            if similarity(hit["title"], guess) >= 0.9 and fold_for_search(first_family(hit)) in fold_for_search(text[:4000]):
                return hit
    return _by_opening(text)


def _by_opening(text):
    """The paper whose title is whole lines at the top of a PDF without a number, with its first author
    below: only if there is exactly one ("Comment on ..." and "..., part II" are other papers)."""
    lines = [line.strip() for line in text[:1500].splitlines() if line.strip()][:16]
    said = fold_for_search(" ".join(lines))

    def opens(title):
        want = squash(title)
        for i in range(min(8, len(lines))):
            for n in range(1, 6):
                have = squash("".join(lines[i:i + n]))
                if len(have) >= len(want):
                    if have.startswith(want) and len(have) - len(want) <= 1:   # the mark of a footnote
                        return True
                    break
        return False

    found, missed = {}, []
    for line in lines[:6]:
        words = line.split()
        if len(words) < 3 or sum(w[:1].isalpha() for w in words) < 0.8 * len(words):   # a page number, the head of a journal
            continue
        for hit in find_papers(line, missed=missed):
            author = fold_for_search(first_family(hit))
            if len(squash(hit["title"])) >= 20 and opens(hit["title"]) and author and re.search(rf"\b{re.escape(author)}\b", said):
                found.setdefault((hit.get("doi") or hit.get("arxiv") or "").lower(), hit)
        break
    if not found and any(not m.startswith("Open Library") for m in missed):
        raise ServiceBusyError(missed[0])
    return next(iter(found.values())) if len(found) == 1 else None
