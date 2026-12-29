"""Repairs of details already in the library, without looking every paper up again."""
from __future__ import annotations

import re

from ..cleanup import (
    CLEANUP_VERSION,
    LOST_FORMULA_RE,
    REFETCH_VERSION,
    abbreviate,
    better_title,
    merge_authors,
    monthly_numbers,
    tidy_publisher,
    tidy_title,
)
from ..messages import unreached
from ..metadata import arxiv_entries
from ..names import is_doubtful, tidy_name
from ..pdfs import pretty_doi
from ..settings import NetworkError, State, notice, say
from ..text import split_whole
from .versions import BATCH


def _look_again(rec):
    """Whether an entry may have one of the faults that only a new look-up can correct: the name of
    a series in the book's title, words run together where a formula was, the year of a paper in
    a volume's first issues, spaces beside letters in italics ("SU( N )", "E. coli -based"), a chapter without
    the editors of its book, something missing (see :func:`faults`), and names that INSPIRE may know better."""
    return bool((rec.get("doi") or rec.get("arxiv")) and rec.get("published") and (
        re.search(r"\s[\u2014\u2013-]\s*[A-Z][A-Za-z]+\s*\([^()]+\)$", rec.get("journal") or "")
        or re.search(r"\$\$|[a-z]{3}[A-Z]|\d[a-z]{4}", rec.get("title") or "")
        or str(rec.get("issue") or "") in ("1", "2")
        or re.search(r"\(\s|\s\$[_^]", rec.get("title") or "") or faults(rec)
        or rec.get("type") == "book-chapter" and not rec.get("editors") or rec.get("type") == "proceedings-article" and not rec.get("arxiv")) or any(map(is_doubtful, rec.get("authors") or [])))


def repair_record(rec, ax_authors=(), ax_title=""):
    """Apply the repairs that need no new look-up to an entry of the library (in place).

    Parameters
    ----------
    rec : dict
        Identified record.
    ax_authors : list of dict
        arXiv's authors, if the paper is there.
    ax_title : str
        Its title there.

    Returns
    -------
    bool
        Whether anything changed.
    """
    authors = rec.get("authors") or []
    if len(authors) > 1 and not any(a.get("given") for a in authors):   # Crossref gave whole names only
        authors = [split_whole(a) for a in authors]
    authors = [tidy_name(a) for a in merge_authors(authors, ax_authors if rec.get("published") else [])]
    new = {"authors": authors, "title": tidy_title(better_title(rec.get("title", ""), ax_title)), "doi": pretty_doi(rec.get("doi") or "")}
    if rec.get("publisher"):
        new["publisher"] = tidy_publisher(rec["publisher"])
    if rec.get("published"):
        new["journal_abbr"] = abbreviate(rec.get("journal", ""), rec.get("journal_abbr", ""), rec.get("type", ""))
        new.update(monthly_numbers(new["doi"]))
    changed = any(rec.get(k) != v and (rec.get(k) or v) for k, v in new.items())
    rec.update(new)
    rec["meta_v"] = 1 if _look_again(rec) else CLEANUP_VERSION
    return changed


def faults(rec):
    """What an entry lacks to be cited: only you can add it, since no service has it.

    Parameters
    ----------
    rec : dict
        Identified record.

    Returns
    -------
    list of str
        In a few words each; empty if nothing is missing.
    """
    lost_formula = LOST_FORMULA_RE.search(rec.get("title") or "")   # "The -adic -functions"
    names = " ".join(f"{a.get('given', '')} {a.get('family', '')}" for a in rec.get("authors") or [])
    out = ["no authors"] if not names.strip() else []
    out += [] if rec.get("year") else ["no year"]
    lost = " and ".join(what for what, text in (("title", rec.get("title")), ("authors", names), ("journal", rec.get("journal")))
                        if "\ufffd" in (text or ""))
    out += ["a formula of its title is missing"] if lost_formula else []
    return out + ([f"a letter of its {lost} is lost (\ufffd)"] if lost else [])


class RepairMixin:
    """Part of :class:`Library`: newer repairs of :mod:`litlib.cleanup` for older entries."""

    def _say_faults(self):
        """Name, once, the entries that need a correction by hand before they are cited (see :meth:`~.telling.TellingMixin.looks_wrong`)."""
        found = []
        for rec in self.records:
            now = [w for w in self.looks_wrong(rec) if w not in (rec.get("agreed") or [])]
            if now and now != rec.get("faults_told"):
                found.append(f"{rec.get('key')} ({', '.join(now)})")
            if now:
                rec["faults_told"] = now
            else:
                rec.pop("faults_told", None)
        if found:
            notice("Check before you cite: " + ", ".join(found[:8]) + (f" and {len(found) - 8} more" if len(found) > 8 else "")
                   + ". The app cannot tell what is right: Details → Correct details… changes the entry, “It is right” keeps it.")

    def _say_waiting(self):
        """Name the entries that a service did not answer for: they may still be cited as a preprint."""
        waiting = [r.get("key") or r["title"][:40] for r in self.records if r.get("state") == "ok" and not r.get("locked")
                   and (r.get("partial") or r.get("imported"))]
        if waiting:
            notice(f"Not complete yet, since Crossref or arXiv did not answer: {', '.join(waiting[:8])}"
                   + (f" and {len(waiting) - 8} more" if len(waiting) > 8 else "") + ". The app asks again by itself, or at once with Rescan folder.")

    def _repair_details(self):
        """Repair names, journal abbreviations and DOIs once per entry, unless it is locked.

        arXiv's author lists (for middle initials) are asked for many papers at once.
        Offline, the entries wait for the next scan.
        """
        todo = [r for r in self.records if r.get("state") == "ok" and not r.get("locked")
                and REFETCH_VERSION <= (r.get("meta_v") or 1) < CLEANUP_VERSION]
        asked = [r for r in todo if r.get("arxiv") and r.get("published")]
        if State.offline and asked:
            return
        known = {}
        for start in range(0, len(asked), BATCH):
            chunk = asked[start:start + BATCH]
            try:
                asked_for = {"id_list": ",".join(r["arxiv"] for r in chunk), "max_results": len(chunk)}
                with self.unlocked():
                    known.update((e["arxiv"].lower(), (e["authors"], e.get("title", ""))) for e in arxiv_entries(asked_for))
            except NetworkError as err:
                say(f"  ! {unreached('arXiv', err)}; details are checked again next time")
                return
        for rec in (r for r in todo if not r.get("locked")):  # corrected by hand meanwhile
            if repair_record(rec, *known.get((rec.get("arxiv") or "").lower(), ())):
                say(f"  ~ corrected details of {rec.get('key')}")
