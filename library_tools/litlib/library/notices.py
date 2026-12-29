"""Errata, retractions and other notices about the papers of the library."""
from __future__ import annotations

import datetime as _dt
import json

from ..files import save_text
from ..messages import unreached
from ..settings import RECHECK_DAYS, NetworkError, State, notice, say, today
from ..updates import BATCH, aps_names, aps_newer, aps_shipped, crossref_notices, days_since

WORDS = {"retraction": "was retracted", "partial": "was retracted in part", "concern": "has an expression of concern",
         "erratum": "has an erratum", "correction": "has a correction", "addendum": "has an addendum",
         "online": "was corrected online"}


class NoticesMixin:
    """Part of :class:`Library`: notices about papers (``notices`` of a record).

    ``notices_for`` is the DOI they were looked up for (a paper's DOI can be corrected), and
    ``notices_on`` the day.
    """

    def _check_notices(self, only=None):
        """Look for notices about every paper with a DOI, each ``RECHECK_DAYS``.

        Parameters
        ----------
        only : list of dict, optional
            Just these papers (new ones).
        """
        papers = [r for r in (self.records if only is None else only) if r.get("state") == "ok" and r.get("doi")]
        before = {r["id"]: {n["doi"] for n in self.notices(r)} for r in papers}
        for rec in papers:
            if rec.get("notices_for") != rec["doi"].lower():
                for field in ("notices", "notices_on"):
                    rec.pop(field, None)
                rec["notices_for"] = rec["doi"].lower()
        due = [r for r in papers if days_since(r.get("notices_on")) >= RECHECK_DAYS]
        if due and not State.offline:
            say(f"  looking for errata and retractions of {len(due)} paper(s) ...")
            self._ask_notices(due)
        self._aps_errata([r for r in papers if r in self.records])
        for rec in papers:
            for n in self.notices(rec):
                if n["doi"] not in before[rec["id"]] and n["type"] != "online":
                    say(f"  ! {rec.get('key')} {WORDS[n['type']]}: https://doi.org/{n['doi']}")

    def _ask_notices(self, due):
        """Ask Crossref about papers, many per request; what it cannot answer now waits."""
        for start in range(0, len(due), BATCH):
            chunk = [(r, r["doi"].lower()) for r in due[start:start + BATCH]]
            try:
                with self.unlocked():
                    found = crossref_notices(sorted({doi for _, doi in chunk}))
            except NetworkError as err:
                say(f"  ! {unreached('Crossref', err)}; looking for errata again next time")
                new = sum(not r.get("notices_on") for r in due)
                if new:
                    notice(f"Crossref did not answer, so {new} paper{'s are' if new > 1 else ' is'} not checked for errata "
                           "and retractions yet. The app asks again by itself, or at once with Rescan folder.")
                return
            for rec, doi in chunk:
                if rec.get("notices_for") != (rec.get("doi") or "").lower() or rec["notices_for"] != doi:
                    continue   # changed by hand meanwhile
                rec["notices_on"] = today()
                if doi in found:
                    # an erratum known from its title stays, see _aps_errata
                    rec["notices"] = found[doi] + [n for n in rec.get("notices") or [] if n.get("by") in ("title", "inspire")
                                                   and n["doi"] not in {m["doi"] for m in found[doi]}]

    def _add_notices(self, rec, found):
        """Add the errata that INSPIRE knows and Crossref does not."""
        own = (rec.get("doi") or "").lower()
        if rec.get("notices_for") != own or own in (doi for _, doi in found):   # it is an erratum itself
            return
        for kind, doi in found:
            if doi and all(n["doi"] != doi for n in rec.get("notices") or []):
                rec.setdefault("notices", []).append({"type": kind, "doi": doi, "date": "", "by": "inspire"})
                say(f"  ! {rec.get('key')} {WORDS[kind]}: https://doi.org/{doi}")

    def _aps_errata(self, papers):
        """Errata of the American Physical Society, found by what their titles say."""
        names = {r["id"]: aps_names(r) for r in papers}
        if not any(names.values()):
            return
        about = {}
        for target, doi, date in self._aps_list():
            about.setdefault(target, []).append((doi, date))
        for rec in papers:
            own = rec["doi"].lower()
            for name in names[rec["id"]]:
                for doi, date in about.get(name, []):
                    # by its title only: the same journal can have printed two papers of one title
                    if ":" in name and date[:4] and rec.get("year") and not 0 <= int(date[:4]) - int(rec["year"]) <= 6:
                        continue
                    known = rec.setdefault("notices", [])
                    if doi != own and all(n["doi"] != doi for n in known):
                        known.append({"type": "erratum", "doi": doi, "date": date, "by": "title"})
                        known.sort(key=lambda n: n["date"])

    def _aps_list(self, ask=True):
        """The errata that come with the program and, asked for each ``RECHECK_DAYS``, newer ones
        (``ask`` False: only those here already)."""
        rows, until = aps_shipped()
        path = self.tools / "cache" / "aps-errata.json"
        try:
            newer = json.loads(path.read_text(encoding="utf-8"))
            extra, asked = [tuple(row) for row in newer["rows"]], str(newer["asked"])
            if any(len(row) != 3 for row in extra):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            extra, asked = [], ""
        if ask and days_since(max(asked, until)) >= RECHECK_DAYS and not State.offline:
            # some weeks more: Crossref may list a record late
            since = (_dt.date.fromisoformat(until) - _dt.timedelta(days=30)).isoformat()
            try:
                with self.unlocked():
                    extra = aps_newer(since)
                save_text(path, json.dumps({"asked": today(), "rows": extra}))
            except (NetworkError, OSError) as err:
                say(f"  ! newer errata could not be looked up ({err}); trying again next time")
        return rows + extra

    @staticmethod
    def notices(rec):
        """The notices about a paper, for the DOI it has now.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        list of dict
            ``type`` (a key of :data:`WORDS`), ``doi`` and ``date`` (ISO, maybe only the year or
            month), oldest first.
        """
        if rec.get("notices_for") != (rec.get("doi") or "").lower():
            return []
        return [{k: n.get(k, "") for k in ("type", "doi", "date")} for n in rec.get("notices") or [] if n.get("type") in WORDS]
