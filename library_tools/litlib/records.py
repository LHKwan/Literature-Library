"""Library records: fields, citation keys, file names and BibTeX."""
from __future__ import annotations

import os
import re
import secrets
import time

from .cleanup import CLEANUP_VERSION, NO_VOLUME_DOI_PREFIXES, doi_starts
from .settings import BOOK_TYPES, today
from .text import clean_projects, clean_tags, clean_ws, first_family, name_token, short_title

META_FIELDS = ("title", "authors", "editors_only", "year", "journal", "journal_abbr",
               "publisher", "volume", "issue", "pages", "doi", "type", "arxiv",
               "arxiv_category", "arxiv_latest", "journal_ref", "abstract", "published")
FIELD_ORDER = ("id", "key", "state", "title", "authors", "year", "journal", "journal_abbr",
               "publisher", "volume", "issue", "pages", "doi", "arxiv", "arxiv_category",
               "arxiv_latest", "journal_ref", "url", "type", "published", "projects", "tags",
               "reading_status", "starred", "summary", "summary_source", "notes", "abstract",
               "link_only", "locked", "not_paper", "meta_v", "added", "inbox", "checked",
               "versions_checked", "removed_on", "keep_both", "files", "removed_files")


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


def bibtex(record, full_journal=False):
    """BibTeX entry with the essential fields only.

    Published papers give ``@article`` (author, title, journal, volume, pages, year,
    doi), books ``@book``, preprints arXiv's own ``@misc`` form with ``eprint``.

    Parameters
    ----------
    record : dict
        Identified record.
    full_journal : bool
        Write full journal names instead of abbreviations.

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
    elif record.get("published") and (record.get("doi") or record.get("journal")):
        kind = {"proceedings-article": "inproceedings",
                "book-chapter": "incollection"}.get(kind_of, "article")
        venue = journal_name(record, full_journal)
        fields.append(("journal" if kind == "article" else "booktitle", _bib_text(venue)))
        pages = record.get("pages", "")
        if re.fullmatch(r"\w+-\w+", pages):
            pages = pages.replace("-", "--")
        fields += [("volume", record.get("volume", "")), ("pages", pages),
                   ("year", str(record.get("year") or "")), ("doi", record.get("doi", ""))]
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
    if record.get("published") and record.get("type") in BOOK_TYPES:
        return f"{record.get('publisher') or 'Book'} (book)"
    if record.get("published"):
        text = journal_name(record, full_journal)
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
    record["meta_v"] = CLEANUP_VERSION


def volume_pending(rec):
    """Whether a published journal article still lacks its volume or pages.

    Journals (e.g. APS) register a paper's DOI when it is published online, often before
    it is in an issue; Crossref then has no volume or article number yet. Series without
    volumes (SciPost Physics Lecture Notes, Codebases) never count.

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
                and not doi_starts(rec["doi"], NO_VOLUME_DOI_PREFIXES)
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
    keep["projects"] = clean_projects(keep["projects"] + other["projects"])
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
