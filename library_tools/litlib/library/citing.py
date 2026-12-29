"""What the papers cite: their reference lists, and how the library hangs together."""
from __future__ import annotations

import json
import re

from ..citations import (BATCH, crossref_descriptions, crossref_references, inspire_descriptions, inspire_references, names_of, network,
                         semantic_descriptions, semantic_references)
from ..files import patiently, save_text
from ..messages import unreached
from ..settings import RECHECK_DAYS, NetworkError, State, notice, progress, say, today
from ..text import first_family
from ..updates import days_since

TITLES = "titles"   # beside the lists: title, author, year and abstract of the papers to suggest
_JOURNAL_DOI = re.compile(r"10\.\d{4,9}/[a-z.\-]+")   # 10.1146/conmatphys: a paper's has a number
NAMED_AT_ONCE = 20 * BATCH   # papers looked up in one task, the most cited first; the others the next time


def _worth(refs):
    """How good a reference list is: how many papers it names by number, then its length."""
    return sum("doi" in r or "arxiv" in r for r in refs), len(refs)


def _united(lists):
    """The best of a paper's reference lists, with what only another one names by a number of its own.

    No service has every reference. What is added is marked ``more``: it may be a paper that the best list
    names otherwise, so it draws lines on the map but is not counted among the papers to suggest.
    """
    lists = sorted(lists, key=_worth, reverse=True)
    best = list(lists[0])
    for refs in lists[1:]:
        known = {n for r in best for n in (r.get("doi"), r.get("arxiv")) if n}
        best += [{**r, "more": True} for r in refs
                 if (r.get("doi") or r.get("arxiv")) and not known & {r.get("doi"), r.get("arxiv")}]
    return best


def _number(entry):
    """What a paper to suggest is looked up by: its DOI, else its arXiv number, else ""."""
    return entry.get("doi") or entry.get("arxiv") or ""


def _due(kept, complete):
    """Whether to ask (again) for something fetched: at once if never asked, the next day if a service
    did not answer (``"sure"`` is false), and after ``RECHECK_DAYS`` if it is not ``complete``."""
    if kept is None:
        return True
    wait = 1 if not kept.get("sure") else None if complete else RECHECK_DAYS
    return wait is not None and days_since(kept.get("asked")) >= wait


class CitingMixin:
    """Part of :class:`Library`: reference lists, one file per paper in ``cache/references``.

    A list is fetched once. It is asked for again only if there was none (after ``RECHECK_DAYS``) or
    if a service that may have a better one did not answer (``"sure"`` is false: the next day).
    """

    def _reference_files(self):
        """The reference lists kept here: ``{record id: {"doi", "arxiv", "asked", "refs"}}``."""
        if self._references is None:
            self._references = {}
            for path in self.reference_dir.glob("*.json"):
                try:
                    kept = json.loads(path.read_text(encoding="utf-8"))
                    if path.stem == TITLES or isinstance(kept["refs"], list):
                        self._references[path.stem] = kept
                except (OSError, ValueError, KeyError, TypeError):
                    continue   # half synchronised or damaged: fetched again
        return self._references

    def _references_of(self, rec):
        """What is kept of a paper's references; None if nothing, or if it was another paper."""
        kept = self._reference_files().get(rec["id"])
        if kept and any(kept.get(k) and kept[k] == (rec.get(k) or "").lower() for k in ("doi", "arxiv")):
            return kept
        return None

    def reference_state(self):
        """What to know about the reference lists that are not certain.

        Returns
        -------
        dict
            Record id -> ``unasked`` (not fetched yet), ``partial`` (a service that may have a better
            list did not answer) or ``none`` (there is no list).
        """
        out = {}
        for rec in self.records:
            if rec.get("state") == "ok":
                kept = self._references_of(rec)
                if kept is None:
                    out[rec["id"]] = "unasked" if rec.get("doi") or rec.get("arxiv") else "none"
                elif not kept["refs"]:
                    out[rec["id"]] = "none"
                elif not kept.get("sure"):
                    out[rec["id"]] = "partial"
        return out

    def _without_references(self):
        """Papers whose reference list is to be asked for."""
        out = []
        for rec in self.records:
            if rec.get("state") == "ok" and (rec.get("doi") or rec.get("arxiv")):
                kept = self._references_of(rec)
                if _due(kept, kept and kept["refs"] and kept.get("united")):   # one list alone, as it was before, can lack some
                    out.append(rec)
        return out

    def fetch_references(self):
        """Fetch the reference lists that are missing (a long task).

        Returns
        -------
        int
            Number of papers whose list was found.

        Raises
        ------
        NetworkError
            If no service could be reached.
        """
        with self.lock:
            here = {r["id"] for r in self.records}
            for rid in [r for r in self._reference_files() if r not in here and r != TITLES]:
                patiently((self.reference_dir / f"{rid}.json").unlink, True)
                del self._references[rid]
            todo = [(r["id"], {k: (r.get(k) or "").lower() for k in ("doi", "arxiv")}) for r in self._without_references()]
            found, waiting, down = 0, 0, set()
            for start in range(0, len(todo), BATCH):
                chunk = todo[start:start + BATCH]
                progress(start + 1, len(todo), "papers")
                with self.unlocked():
                    lists = self._ask_references([paper for _, paper in chunk], down, lambda name, n=start + 1: progress(n, len(todo), f"papers, asking {name}"))
                for (rid, paper), refs in zip(chunk, lists):
                    if refs is None:
                        waiting += 1
                        continue
                    old = self._reference_files().get(rid) or {}
                    if any(paper[k] and paper[k] == old.get(k) for k in paper):   # never a worse list than before
                        refs = _united([refs, old["refs"]])
                    found += bool(refs)
                    self._keep_references(rid, {**paper, "asked": today(), "sure": not down, "united": True, "refs": refs})
                if len(down) == 3:
                    break
            if down and not found and waiting:
                raise NetworkError("the services with reference lists could not be reached; try again later")
            progress(0, 0, "")
            left = len(self._without_references())
            say(f"  reference lists of {found} paper(s) found")
            if waiting:
                notice(f"{' and '.join(sorted(down))} did not answer, so {left} paper{'s' if left > 1 else ''} "
                       "will be asked for again when you next open the map.")
            self._name_outsiders(down)
            self.save()
            return found

    @staticmethod
    def _ask_references(papers, down, asking=lambda name: None):
        """The reference list of each of a few papers, from all services (see :func:`_united`).

        Parameters
        ----------
        papers : list of dict
            ``doi`` and ``arxiv``, in lower case or empty.
        down : set of str
            Services that do not answer, left out; those that fail here are added.
        asking : callable
            Gets the name of each service before it is asked.

        Returns
        -------
        list
            One list of references per paper, or None if none was found and a service was down.
        """
        lists = [[] for _ in papers]
        for name, get in (("Semantic Scholar", semantic_references), ("Crossref", crossref_references),
                          ("INSPIRE", inspire_references)):
            if name in down:
                continue
            asking(name)
            try:
                for of_paper, refs in zip(lists, get(papers)):
                    of_paper.append([r for r in refs if r])
            except NetworkError as err:
                say(f"  ! {unreached(name, err)}")
                down.add(name)
        return [_united(of_paper or [[]]) or (None if down else []) for of_paper in lists]

    def _keep_references(self, stem, content):
        """Save one file of ``cache/references``."""
        self._reference_files()[stem] = content
        self._network = (None, None)
        save_text(self.reference_dir / f"{stem}.json", json.dumps(content, ensure_ascii=False))

    def _without_title(self):
        """Papers to suggest whose title and abstract are still to be looked up."""
        titles = self._reference_files().get(TITLES) or {}
        return [e for e in self.citations()["outside"]
                if _number(e) and _due(titles.get(_number(e)), (titles.get(_number(e)) or {}).get("abstract"))]

    def _name_outsiders(self, down):
        """Look up title, author, year and abstract of the papers to suggest: some lists give only
        journal and page. INSPIRE has most of physics; the others are asked for what it lacks.

        Parameters
        ----------
        down : set of str
            Services that do not answer, left out.
        """
        todo = self._without_title()[:NAMED_AT_ONCE]
        about, printed = [{} for _ in todo], set()   # printed: those with the year of the journal; Semantic Scholar's is often arXiv's
        for name, get in (("INSPIRE", inspire_descriptions), ("Semantic Scholar", semantic_descriptions),
                          ("Crossref", crossref_descriptions)):
            asked = [i for i, known in enumerate(about) if not (known.get("title") and known.get("abstract"))
                     or name == "Crossref" and todo[i].get("doi") and i not in printed]
            for start in range(0, len(asked), BATCH):
                if name in down:
                    break
                chunk = asked[start:start + BATCH]
                progress(start + 1, len(asked), "titles")
                try:
                    with self.unlocked():
                        answers = get([todo[i] for i in chunk])
                    for i, more in zip(chunk, answers):
                        about[i] = {**more, **about[i], **({"year": more["year"]} if name == "Crossref" and more.get("year") and i not in printed else {})}
                        if name == "INSPIRE" and more.get("year"):
                            printed.add(i)
                except NetworkError as err:
                    say(f"  ! {unreached(name, err)}")
                    down.add(name)
            self._keep_titles(todo, about, sure=False)   # if the app is closed now, the others are asked tomorrow
        self._keep_titles(todo, about, sure=not down)
        progress(0, 0, "")

    def _keep_titles(self, entries, about, sure):
        """Save what was found of papers to suggest; nothing known before is lost."""
        if entries:
            titles = dict(self._reference_files().get(TITLES) or {})
            for entry, known in zip(entries, about):
                titles[_number(entry)] = {**titles.get(_number(entry), {}), **known, "asked": today(), "sure": sure}
            self._keep_references(TITLES, titles)

    def citations(self):
        """How the papers cite each other (see :func:`..citations.network`), made anew only when
        papers or lists changed.

        Returns
        -------
        dict
            ``cites``, ``near`` and ``outside``.
        """
        names = {}
        for rec in self.records:
            if rec.get("state") != "ok":
                continue
            ref = {"doi": rec.get("doi"), "arxiv": rec.get("arxiv"), "title": rec.get("title"), "author": first_family(rec), "year": str(rec.get("year") or ""),
                   "volume": rec.get("volume"), "page": (rec.get("pages") or "").split("-")[0].split("\u2013")[0]}
            names[rec["id"]] = [n for journal in dict.fromkeys((rec.get("journal_abbr"), rec.get("journal")))
                                for n in names_of({**ref, "venue": journal})]
        if self._network[0] != names:
            kept = {r["id"]: self._references_of(r) for r in self.records if r["id"] in names}
            out = network(names, {rid: k["refs"] for rid, k in kept.items() if k})
            titles = self._reference_files().get(TITLES) or {}
            # some lists name a journal by its own DOI: nothing to add to a library
            out["outside"] = [e for e in out["outside"] if not _JOURNAL_DOI.fullmatch(e.get("doi") or "")]
            out["outside"] = [{**e, **{k: v for k, v in titles.get(_number(e), {}).items() if k not in ("asked", "sure")}}
                              for e in out["outside"]]
            self._network = (names, out)
        return self._network[1]

    def map(self):
        """What the Map tab draws.

        Returns
        -------
        dict
            ``near`` and ``outside`` of :meth:`citations`, ``due`` (number of papers whose list is
            still to be fetched), ``untitled`` (number of papers to suggest still to be looked up),
            ``offline``, and the ids of papers ``unlisted``, ``unasked`` and ``partial`` (see
            :meth:`reference_state`).
        """
        out = self.citations()
        state = self.reference_state()
        return {"near": out["near"], "outside": out["outside"], "due": len(self._without_references()),
                "untitled": len(self._without_title()), "offline": State.offline,
                **{name: [rid for rid, s in state.items() if s == of]
                   for name, of in (("unlisted", "none"), ("unasked", "unasked"), ("partial", "partial"))}}
