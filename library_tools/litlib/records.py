"""Library records: fields, citation keys, file names and BibTeX."""
from __future__ import annotations

import re
import secrets

from .cleanup import CLEANUP_VERSION, keep_better_names
from .files import one_spelling
from .itemtypes import EXTRA_FIELDS, NOT_ARTICLES, about, item_kind
from .settings import BOOK_TYPES, today
from .text import clean_projects, clean_tags, clean_ws, first_family, is_group, is_others, name_token, short_title, similarity

META_FIELDS = ("title", "authors", "editors_only", "year", "journal", "journal_abbr",
               "publisher", "volume", "issue", "pages", "doi", "type", "arxiv",
               "arxiv_category", "arxiv_latest", "journal_ref", "abstract", "published")
FIELD_ORDER = ("id", "key", "state", "title", "authors", "year", "journal", "journal_abbr",
               "publisher", *EXTRA_FIELDS, "volume", "issue", "pages", "doi", "arxiv", "arxiv_category",
               "arxiv_latest", "journal_ref", "url", "type", "published", "projects", "tags",
               "reading_status", "starred", "summary", "summary_source", "notes", "abstract",
               "link_only", "was_link", "locked", "not_paper", "own_key", "meta_v", "partial", "imported", "added", "inbox", "checked",
               "versions_checked", "notices", "notices_for", "notices_on", "doubts", "file_says", "agreed", "sources_for", "doubts_told", "removed_on", "keep_both", "files", "removed_files")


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
        spell_names(f)
    if rec["projects"]:
        rec["projects"] = [one_spelling(p) for p in rec["projects"]]


def spell_names(entry):
    """Bring the names of files in an entry to the usual spelling (see :func:`~litlib.files.usual_name`), in place."""
    for field in ("folder", "name", "file", "app_name"):
        if isinstance(entry.get(field), str):
            entry[field] = one_spelling(entry[field])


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
    """Standard file-name stem ``FamilyYear_Short_Title``; a key typed by hand takes the
    place of ``FamilyYear`` (one that came with a ``.bib`` file does not).

    Parameters
    ----------
    record : dict
        Identified record.

    Returns
    -------
    str
        The stem.
    """
    start = f"{name_token(first_family(record))}{record.get('year') or ''}"
    if record.get("own_key") is True and record.get("key"):
        start = re.sub(r"[^A-Za-z0-9_\-]+", "-", record["key"]).strip("-")
    return f"{start}_{short_title(record.get('title', ''))}"


def journal_name(record, full=False):
    """The journal's name in the style chosen in Settings.

    Parameters
    ----------
    record : dict
        Library record.
    full : bool
        Full names ("Physical Review B") instead of abbreviations ("Phys. Rev. B").

    Returns
    -------
    str
        The name (the full one when no abbreviation is known).
    """
    if full:
        return record.get("journal") or record.get("journal_abbr", "")
    return record.get("journal_abbr") or record.get("journal", "")


def venue_text(record, full_journal=False):
    """Short citation shown in the Journal column.

    Parameters
    ----------
    record : dict
        Library record.
    full_journal : bool
        Full journal name instead of its abbreviation.

    Returns
    -------
    str
        E.g. ``Phys. Rev. X 5, 011022``, ``Springer (book)`` or ``arXiv:2603.29196``.
    """
    if item_kind(record) in NOT_ARTICLES:
        return about(record)
    if record.get("published") and item_kind(record) == "book":
        return f"{record.get('publisher') or 'Book'} (book)"
    if record.get("published"):
        text = journal_name(record, full_journal)
        if record.get("volume"):
            text += f" {record['volume']}"
        if record.get("pages"):
            text += (", " if text else "pp. ") + str(record["pages"])
        return text.strip()
    if record.get("arxiv"):
        cat = f" [{record['arxiv_category']}]" if record.get("arxiv_category") else ""
        return f"arXiv:{record['arxiv']}{cat}"
    return ""


def names_text(authors, limit=0):
    """Authors with their given names, in one line.

    Parameters
    ----------
    authors : list of dict
        ``{"given": ..., "family": ...}`` each.
    limit : int
        Number of names before "et al." (0: all there are).

    Returns
    -------
    str
        E.g. ``Alexei Kitaev, John Preskill``.
    """
    names = [clean_ws(f"{a.get('given', '')} {a.get('family', '')}") for a in authors if not is_others(a)]
    shown = names[:limit] if limit else names
    return ", ".join(shown) + (" et al." if len(authors) > len(shown) else "")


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
    families = [a.get("family", "") for a in authors if not is_others(a)]
    short = ", ".join(families[:limit]) + (" et al." if len(authors) > min(limit, len(families)) else "")
    full = names_text(authors)
    groups = [re.sub(r"^the | collaborations?$", "", f.strip("{}"), flags=re.I) for f in families if is_group(f)]
    if groups and len(families) > limit + len(groups) and not is_group(families[0]):   # its members would say nothing
        short = f"{families[0]} et al. ({', '.join(groups)})"
    if record.get("editors_only") and short:
        short += " (eds.)"
    return short, full


def _short_list(record, meta):
    """Whether the record's "First Author and others" stands for the authors in ``meta``: the same
    paper, whose list (often of a large collaboration) you keep short."""
    mine, theirs = record.get("authors") or [], meta.get("authors") or []
    return (record.get("state") == "ok" and len(mine) > 1 and is_others(mine[-1]) and len(theirs) >= len(mine)
            and any(record.get(k) and record[k].lower() == (meta.get(k) or "").lower() for k in ("doi", "arxiv")))


def apply_meta(record, meta):
    """Copy fetched metadata into a record and mark it identified. A list of authors that ends
    with "and others" stays as it is.

    Parameters
    ----------
    record : dict
        Record to update in place.
    meta : dict
        Output of :func:`fetch_metadata`.
    """
    if _short_list(record, meta):
        meta = {**meta, "authors": record["authors"]}
    if record.get("state") == "ok" and any(record.get(k) and record[k].lower() == (meta.get(k) or "").lower() for k in ("doi", "arxiv")):
        meta = {**meta, "authors": keep_better_names(meta.get("authors") or [], record.get("authors") or []), "year": meta.get("year") or record.get("year")}
        for field in ("title", "journal", "journal_abbr", "publisher"):   # letters that Crossref has lost
            if "\ufffd" in (meta.get(field) or "") and record.get(field) and "\ufffd" not in record[field]:
                meta[field] = record[field]
    for field in META_FIELDS:
        record[field] = meta.get(field, record.get(field))
    for field in EXTRA_FIELDS:   # of a book, a thesis...: kept only where there is one
        record.pop(field, None)
        if meta.get(field):
            record[field] = meta[field]
    if meta.get("altered"):   # see litlib/selfcheck.py
        record["altered"] = meta["altered"]
    else:
        record.pop("altered", None)
    if meta.get("partial"):  # arXiv or Crossref did not answer: the next scan asks again
        record["partial"] = True
    else:
        record.pop("partial", None)
    record["state"] = "ok"
    record["meta_v"] = CLEANUP_VERSION


def differences(rec, meta):
    """What would change in an entry if the details of ``meta`` replaced its own.

    Parameters
    ----------
    rec, meta : dict
        The entry, and what a service has.

    Returns
    -------
    list of dict
        ``field`` (as the form calls it), ``mine`` and ``found``, as text; only where the two differ.
    """
    def text(r, field):
        if field == "authors":
            return "; ".join(", ".join(filter(None, (a.get("family", ""), a.get("given", "")))) for a in r.get("authors") or [])
        return str(r.get(field) or "")
    shown = {"title": "Title", "authors": "Authors", "year": "Year", "journal": "Journal", "volume": "Volume", "issue": "Issue",
             "pages": "Pages", "publisher": "Publisher", **{f: f.capitalize() for f in EXTRA_FIELDS}}
    return [{"field": label, "mine": text(rec, f), "found": text(meta, f)} for f, label in shown.items() if text(rec, f) != text(meta, f)]


def volume_pending(rec):
    """Whether a published journal article still lacks its volume or pages.

    Journals (e.g. APS) register a paper's DOI when it is published online, often before
    it is in an issue; Crossref then has no volume or article number yet. A paper of an
    earlier year that has its article number is complete: some series have no volumes.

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
                and not (rec.get("pages") and (rec.get("volume") or (int(rec.get("year") or 0) < int(today()[:4]) - 1 and not _for_now(rec)))))


def _for_now(rec):
    """Whether the "pages" are the number under which the paper went online, before it was in a volume ("stz1960"
    of 10.1093/mnras/stz1960): letters and digits, as at the end of its DOI."""
    pages = str(rec.get("pages") or "").lower()
    return bool(re.fullmatch(r"[a-z]+\d+", pages) and re.split(r"[/.]", (rec.get("doi") or "").lower())[-1] == pages)


def same_number(rec, meta):
    """Whether two descriptions share a DOI or an arXiv number."""
    return any(rec.get(k) and rec[k].lower() == (meta.get(k) or "").lower() for k in ("doi", "arxiv"))


def same_paper(rec, meta):
    """Whether a record and fetched metadata describe the same paper: by DOI or arXiv ID, or by title,
    year, volume (or else the book or proceedings) and first page if one of them has no DOI.

    Parameters
    ----------
    rec : dict
        Library record.
    meta : dict
        Fetched metadata.

    Returns
    -------
    bool
        True if they do.
    """
    doi, ax = (meta.get("doi") or "").lower(), meta.get("arxiv") or ""
    if (doi and (rec.get("doi") or "").lower() == doi) or (ax and rec.get("arxiv") == ax):
        return True
    codes = [re.sub(r"[^0-9X]", "", str(r.get("isbn") or "").upper()) if r.get("type") in BOOK_TYPES else "" for r in (rec, meta)]
    if codes[0] and codes[0] == codes[1] and name_token(first_family(rec)) == name_token(first_family(meta)):   # one title with and without its subtitle
        return True
    if doi and rec.get("doi") or not (rec.get("title") and meta.get("title")):
        return False

    def place(r):   # typed by hand, without a number: where it is printed says it
        return [str(r.get("year") or ""), re.split(r"[-\u2013]", str(r.get("pages") or ""))[0].strip()]
    volumes, venues = [str(r.get("volume") or "") for r in (rec, meta)], [r.get("journal") or "" for r in (rec, meta)]
    together = volumes[0] == volumes[1] if all(volumes) else all(venues) and similarity(*venues) >= 0.8   # the chapters of a book have no volume
    if not all(volumes) and together:   # a chapter typed without its pages, or registered without its year
        pairs = [(a, b) for a, b in zip(place(rec), place(meta)) if a.strip("0") and b.strip("0")]
        if len(pairs) == 1 and pairs[0][0] == pairs[0][1]:
            return similarity(rec["title"], meta["title"]) >= 0.97 and (
                not (rec.get("authors") and meta.get("authors")) or name_token(first_family(rec)) == name_token(first_family(meta)))
    return all(place(rec)) and place(rec) == place(meta) and together and similarity(rec["title"], meta["title"]) >= 0.8


def typed_twin(rec, new):
    """Whether an entry without any number, as typed by hand, may be a paper that is added: the same title, first author and about the same year."""
    return (rec.get("state") == "ok" and not rec.get("doi") and not rec.get("arxiv") and bool(rec.get("title"))
            and similarity(rec["title"], new.get("title") or "") >= 0.97 and name_token(first_family(rec)) == name_token(first_family(new))
            and abs(int(rec.get("year") or 0) - int(new.get("year") or 0)) <= 1)


def other_printing(rec, reference):
    """Whether a reference names another volume and year than an entry has: another edition of a review, say.

    Parameters
    ----------
    rec : dict
        The entry.
    reference : str
        The reference as another paper prints it, e.g. ``Living Rev. Relativity 19, 1 (2016)``.
    """
    numbers = {n.lstrip("0") for n in re.findall(r"\d+", reference)}
    volume = re.sub(r"\D", "", str(rec.get("volume") or "")).lstrip("0")
    years = {int(y) for y in re.findall(r"(?<![\d.])(?:19|20)\d\d(?![\d.])", re.sub(r"\d+[-\u2013]\d+", " ", reference))}
    return bool(volume and rec.get("year") and years) and volume not in numbers and min(abs(y - int(rec["year"])) for y in years) > 1


def has_pdf(rec):
    """Mark an entry as having a PDF (again), after one was added to it."""
    if rec.get("link_only"):
        rec["was_link"] = True   # if its PDF goes, the paper stays (EditMixin.stays_without)
    rec["link_only"] = False
    if rec.get("state") == "missing":
        rec["state"] = "ok"
        rec.pop("removed_on", None)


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
    keep["projects"] = clean_projects(keep["projects"] + other["projects"])
    keep["tags"] = clean_tags(keep["tags"] + other["tags"])
    if other.get("summary_source", "auto") != "auto" and keep.get("summary_source", "auto") == "auto":
        keep["summary"], keep["summary_source"] = other["summary"], other["summary_source"]
    keep["starred"] = bool(keep.get("starred") or other.get("starred"))
    keep["reading_status"] = keep.get("reading_status") or other.get("reading_status", "")
    if keep["files"]:
        has_pdf(keep)
