"""Whether the sources of a paper's details agree, asked when it is added or its details change."""
from __future__ import annotations

import re

from ..citations import BATCH, inspire_records, semantic_fields
from ..cleanup import merge_authors
from ..crosscheck import disagreements
from ..finding import printed_year
from ..messages import unreached
from ..people import all_editors, complete_people
from ..settings import BOOK_TYPES, NetworkError, State, notice, progress, say, today
from ..text import bare_doi, clean_ws, first_family, is_group
from ..updates import days_since
from .attachments import own_files

CHECKS = "6|"   # another one when more is compared: every entry is then checked again

EARLIER = 2   # years: what was printed so long before the preprint may be another paper
VENUE_DAYS = 90   # a preprint is looked up again after so long


def _appeared(found):
    """Where Semantic Scholar has a paper: the journal or conference, or a DOI that is not arXiv's; "" if nowhere."""
    found = found or {}
    journal, venue = (clean_ws(str((found.get(k) or {}).get("name") or "")) for k in ("journal", "publicationVenue"))
    place = next((p for p in (venue, clean_ws(str(found.get("venue") or "")), journal) if p and not p.lower().startswith("arxiv")), "")
    doi = bare_doi(str((found.get("externalIds") or {}).get("DOI") or "")).rstrip(".")
    return ", ".join(filter(None, [place, "" if doi.lower().startswith("10.48550/") or not doi else f"doi:{doi}"]))


def _entry_there(found):
    """What Semantic Scholar tells of the published paper, for the form: ``kind``, ``journal`` (or the
    conference), ``volume``, ``pages``, ``year`` and ``doi``."""
    found = found or {}
    journal, venue = ({k: clean_ws(str(v or "")) for k, v in (found.get(name) or {}).items() if isinstance(v, (str, int))}
                      for name in ("journal", "publicationVenue"))
    if journal.get("name", "").lower().startswith("arxiv"):
        journal = {}   # its "volume" and pages are arXiv's
    kinds = [venue.get("type", "").lower(), *(str(t).lower() for t in found.get("publicationTypes") or [])]
    doi = bare_doi(str((found.get("externalIds") or {}).get("DOI") or "")).rstrip(".")
    return {"kind": "conference" if "conference" in kinds else "article", "journal": _appeared({**found, "externalIds": {}}),
            "volume": journal.get("volume", ""), "pages": re.sub(r"\s*-+\s*", "-", journal.get("pages", "")), "year": found.get("year") or "",
            "doi": "" if doi.lower().startswith("10.48550/") else doi}


def _about(rec):
    """What a check was made for: another one is due when this changes."""
    return CHECKS + "|".join(str(v or "") for v in (*(rec.get(k) for k in ("doi", "arxiv", "volume", "pages", "year")), len(rec.get("authors") or []),
                                           next((f["sha1"][:8] for f in rec.get("files") or []), "")))


class CheckMixin:
    """Part of :class:`Library`: the checks of new papers.

    ``doubts`` of a record are what INSPIRE, arXiv's journal reference and the PDF say otherwise (see
    :mod:`litlib.crosscheck`), found for ``sources_for``; ``file_says`` is what an imported ``.bib`` file
    said otherwise; ``agreed`` those that you have looked at.
    """

    def _check_new(self, only=None):
        """All checks after papers were added or looked up: errata, sources that disagree, what is missing.

        Parameters
        ----------
        only : list of dict, optional
            Just these papers.
        """
        self._check_notices(only)
        self._check_sources(only)
        self._check_venues(only)
        self._say_faults()
        self._say_waiting()

    def _check_sources(self, only=None):
        """Compare each entry whose details are new with its other sources."""
        todo = [r for r in (self.records if only is None else only) if r.get("state") == "ok" and (r.get("doi") or r.get("arxiv"))
                and not (r.get("locked") or r.get("imported") or r.get("partial")) and r.get("sources_for") != _about(r)]
        before = {r["id"]: self._disputed(r) for r in self.records if r.get("sources_for")}
        if State.offline:
            return
        if len(todo) > BATCH:
            say(f"  comparing the sources of {len(todo)} papers ...")
        for start in range(0, len(todo), BATCH):
            chunk = [(r, _about(r)) for r in todo[start:start + BATCH]]
            if len(todo) > BATCH:
                progress(start, len(todo), "comparing sources")
            try:
                with self.unlocked():
                    found = inspire_records([{k: (r.get(k) or "").lower() for k in ("doi", "arxiv")} for r, _ in chunk], patient=False)
            except NetworkError as err:
                say(f"  ! {unreached('INSPIRE', err)}; sources are compared next time")
                break
            for (rec, about), theirs in zip(chunk, found):
                if _about(rec) != about or rec.get("locked"):
                    continue   # changed meanwhile
                self._add_notices(rec, theirs.get("notices") or [])
                added = complete_people(rec, theirs)
                if added:
                    about = _about(rec)
                    say(f"  {rec.get('key')}: INSPIRE adds {added}")
                if rec.get("editors_only") and theirs:   # INSPIRE lists the authors of the chapters too
                    theirs = {**theirs, "authors": theirs["editors"], "writers": theirs["authors"]}
                if len(rec["authors"]) == 1 and theirs.get("authors") and not is_group(first_family(rec)):
                    rec["authors"] = merge_authors(rec["authors"], theirs["authors"], proceedings=False)   # only the first was registered
                    about = _about(rec)
                if rec.get("type") in BOOK_TYPES and rec.get("isbn") and not theirs.get("imprint"):
                    try:
                        with self.unlocked():
                            theirs = {**theirs, "printed": printed_year(rec["isbn"])}
                    except NetworkError as err:
                        say(f"  ! {unreached('Open Library', err)}; the year of {rec.get('key')} is compared next time")
                        continue
                    if _about(rec) != about:
                        continue
                rec["sources_for"] = about
                rec["doubts"] = disagreements(rec, theirs, self._own_text(rec), readable=not any(f.get("text_trouble") for f in own_files(rec)[:1]))
                if not rec["doubts"]:
                    del rec["doubts"]
        new = [r for r in self.records if self._disputed(r) and self._disputed(r) != before.get(r["id"]) and (only is None or r in only)
               and not r.get("doubts_told") == self._disputed(r)]
        for rec in new:
            rec["doubts_told"] = self._disputed(rec)
        if new:
            notice("Compare with the paper before you cite: "
                   + "; ".join(f"{r.get('key')} ({', '.join(self._disputed(r))})" for r in new[:5])
                   + (f"; and {len(new) - 5} more, marked “check details”" if len(new) > 5 else "") + ". Details → Correct details… changes the entry.")

    @staticmethod
    def _may_have_appeared(rec):
        return rec.get("state") == "ok" and rec.get("arxiv") and rec.get("type") == "preprint" and not (
            rec.get("published") or rec.get("locked") or rec.get("imported") or rec.get("partial"))

    def _venue_unasked(self, rec):
        """Whether it is not known yet if a preprint appeared somewhere, as Semantic Scholar did not answer."""
        return bool(self._may_have_appeared(rec) and not rec.get("venue_on"))

    def _check_venues(self, only=None):
        """Ask Semantic Scholar where a preprint appeared: many conferences register no DOI, so Crossref does not know their papers."""
        todo = [r for r in (self.records if only is None else only) if self._may_have_appeared(r)
                and (not r.get("venue_on") or days_since(r["venue_on"]) >= VENUE_DAYS or (r.get("venue_says") and not r.get("venue_entry")))]
        if State.offline or not todo:
            return
        new = []
        for start in range(0, len(todo), 100):
            chunk = [(r, r["arxiv"]) for r in todo[start:start + 100]]
            try:
                with self.unlocked():
                    found = semantic_fields([{"arxiv": number} for _, number in chunk], "year,venue,publicationVenue,publicationTypes,journal,externalIds", patient=False)
            except NetworkError as err:
                left = [r.get("key") or r["title"][:40] for r in todo[start:]]
                say(f"  ! Not looked for in conferences yet: {', '.join(left[:8])}{f' and {len(left) - 8} more preprints' if len(left) > 8 else ''} ({err}); "
                    "the app asks again by itself, or at once with Rescan folder")
                break
            for (rec, number), theirs in zip(chunk, found):
                if rec.get("arxiv") != number or rec.get("published"):
                    continue   # changed meanwhile
                rec["venue_on"], place = today(), _appeared(theirs)
                if any("INSPIRE" in d for d in rec.get("doubts") or []):
                    place = ""   # INSPIRE says already where it is printed
                elif place and theirs.get("year") and rec.get("year") and int(theirs["year"]) < int(rec["year"]) - EARLIER:
                    place += f", of {theirs['year']}: perhaps another paper of the same title"
                said = f"cited as a preprint (Semantic Scholar: {place})" if place else ""
                if said and said != rec.get("venue_says"):
                    new.append(f"{rec.get('key')} ({place})")
                rec["venue_says"], rec["venue_entry"] = said, _entry_there(theirs)
                if not said:
                    del rec["venue_says"], rec["venue_entry"]
        if new:
            notice("Cited as preprints, but they may have appeared elsewhere: " + "; ".join(new[:5]) + (f"; and {len(new) - 5} more, marked “check details”" if len(new) > 5 else "")
                   + ". Details has a button that fills in the entry.")

    def doubts(self, rec):
        """What the sources of an entry disagree about, and what looks wrong by itself, unless you corrected or accepted it.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        list of str
            See :func:`litlib.crosscheck.disagreements` and :meth:`~litlib.library.telling.TellingMixin.looks_wrong`.
        """
        return self._disputed(rec) + [w for w in self.looks_wrong(rec) if w not in (rec.get("agreed") or [])]

    def appeared(self, rec):
        """Where a paper cited as a preprint was published, for the form to correct it.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        dict or None
            See :func:`_entry_there`; None unless :meth:`doubts` says so too.
        """
        return rec.get("venue_entry") if rec.get("venue_says") in self._disputed(rec) else None

    @staticmethod
    def _disputed(rec):
        """The first part of :meth:`doubts`: what the sources disagree about."""
        if rec.get("state") != "ok":
            return []
        agreed = rec.get("agreed") or []   # what a file imported later says counts for an entry of your own too
        return [d for d in [*(rec.get("file_says") or []), *(rec.get("doubts") or [] if not rec.get("locked") else []),
                            *([rec["venue_says"]] if rec.get("venue_says") and not (rec.get("published") or rec.get("locked")) else [])] if d not in agreed]

    def accept_details(self, rid):
        """Take an entry as right although its sources disagree.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            rec["agreed"] = list(dict.fromkeys([*(rec.get("agreed") or []), *self.doubts(rec)]))
            self.save()
