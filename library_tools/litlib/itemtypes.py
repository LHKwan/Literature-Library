"""Kinds of entries (article, book, thesis, talk, ...): their fields, how the list names them and
their BibTeX.

A record's ``type`` is Crossref's word where it has one ("journal-article", "dissertation"), and
one of our own for what it does not know ("lecture-notes", "talk").
"""
from __future__ import annotations

import re

from .settings import BOOK_TYPES

STORED = {"article": "journal-article", "book": "book", "chapter": "book-chapter",
          "conference": "proceedings-article", "thesis": "dissertation", "lecture": "lecture-notes",
          "talk": "talk", "dataset": "dataset", "software": "software", "preprint": "preprint", "other": "document"}
_KIND = {**{t: "book" for t in BOOK_TYPES}, **{v: k for k, v in STORED.items()},
         **dict.fromkeys(("book-section", "book-part", "book-track", "reference-entry"), "chapter"),
         **dict.fromkeys(("proceedings", "book-set", "book-series"), "book"),
         # Crossref's other kinds: a preprint of bioRxiv, a report, a standard...
         **dict.fromkeys(("posted-content", "report", "report-component", "report-series", "standard", "peer-review",
                          "component", "journal", "journal-volume", "journal-issue", "grant", "database", "other"), "other")}
_CALLED = {"posted-content": "Preprint", "report": "Report", "report-component": "Report", "standard": "Standard", "peer-review": "Peer review"}
# fields only some kinds have, kept only when they are filled in
EXTRA_FIELDS = ("editors", "edition", "isbn", "institution", "degree", "event", "version", "howpublished", "note")
DEGREES = {"phd": "PhD thesis", "master": "Master's thesis", "bachelor": "Bachelor's thesis",
           "habilitation": "Habilitation thesis", "other": "Thesis"}
NOT_ARTICLES = {"thesis", "lecture", "talk", "dataset", "software", "other"}


def item_kind(rec):
    """What an entry is.

    Parameters
    ----------
    rec : dict
        Library record.

    Returns
    -------
    str
        A key of :data:`STORED`.
    """
    kind = _KIND.get(rec.get("type") or "")
    if kind == "preprint" or (rec.get("arxiv") and not rec.get("published")):
        return "article" if rec.get("published") else "preprint"
    if kind:
        return kind
    return "article" if rec.get("published") else "other"


def about(rec):
    """What an entry that is no article or book is, and where it is from.

    Parameters
    ----------
    rec : dict
        Library record.

    Returns
    -------
    str
        E.g. ``"PhD thesis, ETH Zurich"``, ``"Talk, APS March Meeting, Denver"``; "" for others.
    """
    kind = item_kind(rec)
    if kind == "thesis":
        parts = [DEGREES.get(rec.get("degree") or "other", DEGREES["other"]), rec.get("institution")]
    elif kind == "lecture":
        parts = ["Lecture notes", rec.get("institution")]
    elif kind == "talk":
        parts = ["Talk", rec.get("event"), rec.get("institution")]
    elif kind in ("dataset", "software"):
        parts = [kind.capitalize(), rec.get("publisher"), rec.get("version") and "version " + re.sub(r"^v(?=\d)", "", rec["version"])]
    elif kind == "other":   # "Technical report CERN-95-01, CERN"
        parts = [rec.get("howpublished") or _CALLED.get(rec.get("type")), rec.get("institution") or rec.get("publisher")]
    else:
        return ""
    return ", ".join(p for p in parts if p)


def bib_kind(rec):
    """BibTeX entry type and the fields that say what it is, for :data:`NOT_ARTICLES`.

    Parameters
    ----------
    rec : dict
        Library record.

    Returns
    -------
    tuple of (str, list of (str, str))
        E.g. ``("phdthesis", [("school", "ETH Zurich")])``.
    """
    kind = item_kind(rec)
    if kind == "thesis":
        degree = rec.get("degree") or "phd"
        fields = [("school", rec.get("institution", ""))]
        if degree not in ("phd", "master"):   # BibTeX has only these two
            fields.append(("type", DEGREES.get(degree, DEGREES["other"])))
        return "phdthesis" if degree in ("phd", "habilitation") else "mastersthesis", fields
    return "misc", [("howpublished", about(rec))]
