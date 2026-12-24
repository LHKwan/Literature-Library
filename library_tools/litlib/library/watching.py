"""The arXiv watch: new papers for your keywords and authors, looked for once a day."""
from __future__ import annotations

import datetime as _dt
import json

from ..files import save_text
from ..records import authors_text
from ..settings import State, progress, say, today
from ..updates import days_since
from ..watch import categories, lines, new_papers

FIRST_DAYS = 14      # how far back the first search goes
LATE_DAYS = 7        # papers can appear on arXiv some days after they were submitted
FURTHEST_DAYS = 60   # not further back than this, after a long break
KEEP_DISMISSED = 90  # days after which a dismissed paper is forgotten


class WatchMixin:
    """Part of :class:`Library`: the arXiv watch, off until it is set up in Settings.

    What to look for is in ``library.json`` (``arxiv_watch``); what was found and dismissed is in
    ``cache/arxiv-watch.json``.
    """

    def _watched(self):
        """The file with the papers found: ``{"asked", "for", "more", "papers": {arXiv number: entry}}``;
        a dismissed entry has the date in ``dismissed``."""
        if self._watch is None:
            try:
                self._watch = json.loads(self.watch_path.read_text(encoding="utf-8"))
                if not all(isinstance(e, dict) and "submitted" in e for e in self._watch["papers"].values()):
                    raise ValueError
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                self._watch = {"asked": "", "for": None, "more": False, "papers": {}}
        return self._watch

    def _save_watched(self):
        """Write the file with the papers found."""
        save_text(self.watch_path, json.dumps(self._watch, ensure_ascii=False))

    def watch_wish(self):
        """What to look for: ``on``, ``categories``, ``words`` and ``authors``."""
        return {"on": False, "categories": [], "words": [], "authors": [], **(self.db.get("arxiv_watch") or {})}

    def set_watch(self, on, fields):
        """Turn the arXiv watch on or off, and choose what it looks for.

        Parameters
        ----------
        on : bool
            Off keeps what was typed for another time.
        fields : dict
            ``categories``, ``words`` and ``authors`` as typed.

        Returns
        -------
        dict
            The new :meth:`watch`.

        Raises
        ------
        ValueError
            If something cannot be searched for, or it is turned on without a keyword or author.
        """
        typed = {k: str(fields.get(k) or "") for k in ("categories", "words", "authors")}
        wish = {"on": bool(on), "categories": categories(typed["categories"]),
                "words": lines(typed["words"], "keywords"), "authors": lines(typed["authors"], "authors")}
        if on and not (wish["words"] or wish["authors"]):
            raise ValueError("Type at least one keyword or author to look for.")
        with self.lock:
            self.db["arxiv_watch"] = wish
            self.save()
            return self.watch()

    def look_for_new_papers(self):
        """Ask arXiv for new papers (a long task).

        Returns
        -------
        int
            Number of papers not shown before.

        Raises
        ------
        NetworkError
            If arXiv cannot be reached.
        """
        State.offline = State.offline_requested
        with self.lock:
            wish = {k: v for k, v in self.watch_wish().items() if k != "on"}
            old, now = self._watched(), _dt.date.today()
            waiting = [e["submitted"] for e in old["papers"].values() if not e.get("dismissed")]
            if old["for"] == wish:
                since = _dt.date.fromisoformat(old["asked"]) - _dt.timedelta(days=LATE_DAYS)
            else:   # something else to look for: papers not dealt with are looked for again
                since = min([now - _dt.timedelta(days=FIRST_DAYS), *map(_dt.date.fromisoformat, waiting)])
            since = max(since, now - _dt.timedelta(days=FURTHEST_DAYS))
        progress(0, 0, "")
        found, more = new_papers(wish, since, now + _dt.timedelta(days=1))
        with self.lock:
            old = self._watched()
            papers = {k: e for k, e in old["papers"].items()
                      if (days_since(e["dismissed"]) < KEEP_DISMISSED if e.get("dismissed") else old["for"] == wish)}
            fresh = [e for e in found if e["arxiv"] not in old["papers"]]
            for e in found:
                if e["arxiv"] not in papers:
                    short, full = authors_text(e)
                    papers[e["arxiv"]] = {"title": e["title"], "authors": short, "authors_full": full, "abstract": e["abstract"],
                                          "category": e["arxiv_category"], "submitted": e["submitted"], "why": e["why"]}
            self._watch = {"asked": today(), "for": wish, "more": more, "papers": papers}
            self._save_watched()
            here = self._arxiv_here()
            new = sum(e["arxiv"].lower() not in here for e in fresh)
            say(f"  {new} new paper(s) on arXiv")
            return new

    def _arxiv_here(self):
        """arXiv numbers of the library's papers, in lower case."""
        return {r["arxiv"].lower() for r in self.records if r.get("arxiv")}

    def dismiss(self, numbers, back=False):
        """Take papers off the list of new ones, or put them back.

        Parameters
        ----------
        numbers : list of str
            arXiv numbers.
        back : bool
            Put them back.

        Returns
        -------
        dict
            The new :meth:`watch`.
        """
        with self.lock:
            papers = self._watched()["papers"]
            for number in numbers:
                if number in papers:
                    papers[number]["dismissed"] = "" if back else today()
            self._save_watched()
            return self.watch()

    def watch(self):
        """What the page shows of the arXiv watch.

        Returns
        -------
        dict
            :meth:`watch_wish` with, if it is on, ``due`` (arXiv was not asked today for this),
            ``offline``, ``asked`` (date), ``more`` (it found too many), ``new`` and ``dismissed`` (papers).
        """
        wish = self.watch_wish()
        if not wish["on"]:
            return {**wish, "suggested": self._usual_categories()}
        kept, here = self._watched(), self._arxiv_here()
        rows = [{"arxiv": number, **e} for number, e in kept["papers"].items() if number.lower() not in here]
        rows.sort(key=lambda e: (e["submitted"], e["arxiv"]), reverse=True)
        same = kept["for"] == {k: v for k, v in wish.items() if k != "on"}
        return {**wish, "due": not State.offline_requested and (not same or kept["asked"] != today()),
                "offline": State.offline_requested, "asked": kept["asked"],
                "more": kept["more"], "new": [e for e in rows if not e.get("dismissed")] if same else [],
                "dismissed": [e for e in rows if e.get("dismissed")]}

    def _usual_categories(self):
        """The arXiv categories of most of the library's papers, to start with."""
        count = {}
        for rec in self.records:
            if rec.get("arxiv_category"):
                count[rec["arxiv_category"]] = count.get(rec["arxiv_category"], 0) + 1
        return [c for c, n in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:3] if n >= 2 or len(count) < 3]
