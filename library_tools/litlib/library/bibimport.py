"""Importing a ``.bib`` file of Zotero, Mendeley or another program, with its PDFs and notes."""
from __future__ import annotations

import hashlib
import ntpath
import posixpath
import re
from collections import Counter
from pathlib import Path

from ..bibfile import describe, inherit, read_bib
from ..cleanup import CLEANUP_VERSION, better_title, merge_authors, surname_key
from ..crosscheck import same_volume
from ..itemtypes import EXTRA_FIELDS, STORED, item_kind
from ..messages import plain_error
from ..names import better_spelled
from ..metadata import NOTICE_RE, doi_exists, fetch_metadata
from ..records import apply_meta, authors_text, file_stem, has_pdf, make_key, new_record, venue_text
from ..settings import MANY_AUTHORS, NetworkError, RefusedError, ServiceBusyError, State, notice, progress, say, today
from ..supplements import looks_like_supplement, supplement_name
from ..text import clean_projects, clean_tags, first_family, fold_for_search, is_group, is_others, norm_title, one_english, similarity, strip_tags, title_in_text, without_suffix
from .attachments import own_files
from .notes import join_notes
from .projects import check_folder_name

SAVE_EVERY = 10   # papers looked up between two savings of library.json


def _absolute(path):
    """Whether a path starts at a disk or at ``/``, on whatever system it was written."""
    return bool(re.match(r"[A-Za-z]:[\\/]|[\\/]", path))


def _same(meta):
    """What two descriptions of one paper have in common: DOI, arXiv number, or title and first author."""
    out = [("doi", meta["doi"].lower())] if meta.get("doi") else []
    out += [("arxiv", meta["arxiv"])] if meta.get("arxiv") else []
    title = norm_title(meta.get("title", ""))
    return out + ([("title", title, first_family(meta).lower())] if len(title) > 8 else [])


def _fuller(new, old):
    """What the file says where the journal's record says only the beginning of it: a title that goes on
    ("..., I, II"), or the last page too."""
    out = {}
    title, before = norm_title(new.get("title", "")), norm_title(old.get("title", ""))
    if before != title and before.startswith(title + " "):
        out["title"] = old["title"]
    first, pages = str(new.get("pages") or ""), str(old.get("pages") or "")
    if re.fullmatch(r"\w+", first) and re.match(rf"{re.escape(first)}\s*[-\u2010-\u2014]", pages):
        out["pages"] = pages
    return out


def _in_file_order(new, old):
    """The registered names in the order of the file, if both name the same people."""
    names = [[fold_for_search(without_suffix(a.get("family", ""))).split(" ")[-1] for a in people] for people in (new, old)]
    if names[0] == names[1] or sorted(names[0]) != sorted(names[1]) or len(set(names[0])) < len(names[0]):
        return new
    return [new[names[0].index(name)] for name in names[1]]


def _unfound(asked):
    """What to tell about a DOI or arXiv number that led nowhere."""
    if asked["doi"]:
        return f"DOI {asked['doi']} ({'no service describes it' if doi_exists(asked['doi']) else 'no such DOI exists'})"
    return f"arXiv number {asked['arxiv']} (arXiv has no such paper)"


def _another_work(rec, meta):
    """Whether a DOI's record is not of what the file describes, but of another printing or of the whole book."""
    dois = [str(r.get("doi") or "").lower() for r in (rec, meta)]
    kinds = {item_kind(r) for r in (rec, meta)}
    return bool(rec.get("published") and meta.get("published") and (all(dois) and dois[0] != dois[1] or kinds == {"book", "chapter"}))


def _changed(rec, meta):
    """What the entry of the file (``rec``) says otherwise than the look-up, for a reader to compare:
    ``["year 1999 (your .bib file: 1998)"]``."""
    out = []
    printed = rec.get("published") and meta.get("published") or (rec.get("doi") or "").lower() == (meta.get("doi") or "-").lower()
    for what in ("year", "volume", "pages") if printed else ():   # the year of a preprint is another one
        old, new = (re.split(r"[-\u2010-\u2014]", str(r.get(what) or ""))[0].strip().lstrip("0").lower() for r in (rec, meta))
        issue = what == "volume" and old == str(rec.get("year") or "-") and str(rec.get("issue") or "").lstrip("0") == new   # JHEP as volume 2013, number 5
        if old and new and old != new and not issue and not (what == "volume" and same_volume(meta, old)):
            out.append(f"{what} {meta[what]} (your .bib file: {rec[what]})")
    if printed and not _same_journal(rec, meta):
        out.append(f"journal {meta.get('journal_abbr') or meta['journal']} (your .bib file: {rec.get('journal_abbr') or rec['journal']})")
    if rec.get("published") and not meta.get("published") and rec.get("journal"):
        out.append(f"cited as a preprint (your .bib file: {rec.get('journal_abbr') or rec['journal']}, {rec.get('year') or 'no year'})")
    out = _other_authors(rec, meta) + out
    if rec.get("title") not in (None, "", rec.get("doi"), rec.get("arxiv")) and _other_words(rec["title"], meta["title"]):
        out.insert(0, f"title (your .bib file: “{rec['title'][:80]}”)")
    one, two = (surname_key(first_family(r)) for r in (rec, meta))
    if one and two and not any(is_group(first_family(r)) for r in (rec, meta)) and not (one.endswith(two) or two.endswith(one)):   # "van der Waals" and "Waals" are one
        out.insert(0, f"first author {first_family(meta)} (your .bib file: {first_family(rec)})")
    return out


def _initials(short, long):
    """Whether letters stand for the words of a journal's name in turn: "apjl" for "astrophysical journal (letters)"."""
    letters = "".join(short)

    def fits(rest, words):
        if not words:
            return not rest or rest == "l" and len(letters) > 3   # some leave out that it is the Letters
        if not rest:
            return words == ["letters"] or words == ["lett"]
        if rest[0] != words[0][0]:
            return False
        at, ends = 1, [1]   # each word gives its first letter, and maybe some that follow in it
        for k in range(1, len(rest)):
            at = words[0].find(rest[k], at) + 1
            if not at:
                break
            ends.append(k + 1)
        return any(fits(rest[k:], words[1:]) for k in ends)
    return 1 < len(letters) <= 6 and fits(letters, list(long))


def _same_journal(rec, meta):
    """Whether two entries name one journal, in full, abbreviated word by word or by its initials (true if one names none)."""
    names = [[r[k] for k in ("journal", "journal_abbr") if r.get(k)] for r in (rec, meta)]
    small = {"of", "the", "and", "for", "in", "on", "und", "der", "de", "la", "et", "ser", "series", "lond", "london"}

    def words(name):
        name = re.sub(r"\(.*?\)", " ", fold_for_search(name).replace("'", ""))
        return [w for w in re.findall(r"[a-z]+", name) if w not in small]

    def like(a, b):
        one, two = words(a), words(b)
        meeting = {"proceedings", "conference", "symposium", "workshop"}
        if one[:1] == two[:1] == ["proceedings"] or meeting & set(one) and meeting & set(two):   # each source leaves out or adds something: the city, the days, "STOC '97"
            short, long = sorted((set(one) - {"proceedings"}, set(two) - {"proceedings"}), key=len)
            return len(short & long) >= 0.8 * len(short)
        if len(one) != len(two) and one and two and 1 in (len(one), len(two)):   # "PRL", "JHEP"
            short, long = sorted((one, two), key=len)
            if short[0] == "".join(long)[:len(short[0])] and (short[0] != long[0] or max(map(len, long[1:])) == 1):   # not "Nature" for "Nature Physics"
                return True
        if any(len(ws) == 1 or max(map(len, ws), default=0) == 1 for ws in (one, two)) and _initials(*sorted((one, two), key=lambda ws: len("".join(ws)))):
            return True   # "PRL", "ApJL", "A&A"
        series = [{w for w in ws[1:] if len(w) == 1 and w != "j"} for ws in (one, two)]
        if all(series) and series[0] != series[1]:
            return False
        one, two = ([w for i, w in enumerate(ws) if i == 0 or len(w) > 1] for ws in (one, two))   # the series "B" may be in the volume
        # what follows after the same series is its longer name: "J. Phys. B: At. Mol. Opt. Phys."
        return (len(one) == len(two) or all(series)) and all(x.startswith(y[:3]) or y.startswith(x[:3]) or x[0] == y[0] and min(len(x), len(y)) < 3 for x, y in zip(one, two))

    return not all(names) or any(like(a, b) for a in names[0] for b in names[1])


def _other_authors(rec, meta):
    """How many authors two entries have, and names after the first one that only the file (``rec``) has."""
    ours, theirs = meta.get("authors") or [], rec.get("authors") or []
    if not ours or not theirs or len(ours) > MANY_AUTHORS or any(is_others(a) or is_group(a.get("family", "")) for a in [*ours, *theirs]):
        return []
    if len(ours) != len(theirs):
        return [f"{len(ours)} author{'s' * (len(ours) != 1)} (your .bib file: {len(theirs)})"]
    keys = [[surname_key(a.get("family", "")) for a in people] for people in (theirs, ours)]
    known = lambda k, among: any(k.endswith(o) or o.endswith(k) for o in among if o)  # noqa: E731
    mine, new = ([a for a, k in zip(people, own) if k and not known(k, other)] for people, own, other in ((theirs, *keys), (ours, *keys[::-1])))
    return [f"author {b['family']} (your .bib file: {a['family']})" for a, b in zip(mine, new) if a is not theirs[0]]


def _other_words(old, new):
    """Whether two titles differ in a word. Capitals, accents, hyphens, formulas, a missing
    subtitle, and British or American spelling do not count."""
    formula = re.compile(r"\$[^$]*\$|\\[A-Za-z]+|\S*[\d=^_{}\u0370-\u03ff\u2200-\u22ff]\S*")
    one, two = (re.findall(r"[a-z]+", one_english(fold_for_search(formula.sub(" ", strip_tags(t))))) for t in (old, new))
    if "".join(one).startswith("".join(two)) or "".join(two).startswith("".join(one)):
        return False
    mine, theirs = [w for w in one if w not in two], [w for w in two if w not in one]
    return "".join(mine) != "".join(theirs) and all(any(len(w) > 3 for w in words) for words in (mine, theirs))


def _agree(a, b):
    """Whether two descriptions with the same title and first author are one paper: another DOI,
    or years far apart, say no (an erratum, a second edition)."""
    different = a.get("doi") and b.get("doi") and a["doi"].lower() != b["doi"].lower()
    years = a.get("year") and b.get("year") and abs(a["year"] - b["year"]) > 2
    return not different and not years


class _Index:
    """Papers by what identifies them, for a file with thousands of them."""

    def __init__(self, papers=()):
        self.found = {}
        for paper in papers:
            self.add(paper, paper)

    def add(self, meta, paper):
        for key in _same(meta):
            self.found.setdefault(key, (meta, paper))

    def get(self, meta):
        for key in _same(meta):
            if key in self.found and (key[0] != "title" or _agree(meta, self.found[key][0])):
                return self.found[key][1]
        return None


def _project(name):
    """A group of Mendeley or JabRef as the name of a project (a folder); "" if it cannot be one."""
    try:
        return check_folder_name(re.sub(r'[\\/:*?"<>|,\s]+', " ", name).strip(" .")[:100])
    except ValueError:
        return ""


class BibImportMixin:
    """Part of :class:`Library`: papers from a ``.bib`` file."""

    def _bib_papers(self, text):
        """The papers of a ``.bib`` file, each once.

        Returns
        -------
        tuple of (list of dict, list of str)
            Output of :func:`~litlib.bibfile.describe`, with ``rec`` (the library's entry or None),
            ``topics`` (keyword -> topic), ``projects``, ``times`` (how often the file has it)
            and ``other_keys`` (its keys there after the first);
            and the entries that cannot be read.
        """
        entries, unread = read_bib(text)
        inherit(entries)
        have = _Index(r for r in self.records if r.get("state") in ("ok", "missing"))
        papers, seen = [], _Index()
        for paper in map(describe, entries):
            meta = paper["meta"]
            if not meta["title"] and not meta["doi"] and not meta["arxiv"]:
                unread.append(f"{paper['key'] or 'An entry'}: no title, DOI or arXiv number")
                continue
            twin = seen.get(meta)
            if twin:
                twin["times"] += 1
                if paper["key"] and paper["key"] != twin["key"]:
                    twin["other_keys"].append(paper["key"])
                for name in ("doi", "arxiv"):
                    meta[name] = twin["meta"][name] = twin["meta"][name] or meta[name]
                for name in ("keywords", "own_keywords", "groups"):
                    twin[name] = list(dict.fromkeys(twin[name] + paper[name]))
                twin["files"] += [f for f in paper["files"] if f not in twin["files"]]
                if paper["notes"] not in twin["notes"]:
                    twin["notes"] = join_notes(twin["notes"], paper["notes"])
                seen.add(meta, twin)
                continue
            papers.append({**paper, "times": 1, "other_keys": []})
            seen.add(meta, papers[-1])
        for paper in papers:
            paper["rec"] = have.get(paper["meta"])
            paper["topics"] = {k: self._topic(k) or k for k in paper["keywords"]}
            paper["projects"] = list(filter(None, map(_project, paper["groups"])))
        return papers, unread

    @staticmethod
    def _on_disk(f):
        """The PDF of an attachment that the file gives a full path for, or None."""
        for path in f["paths"]:
            try:
                if _absolute(path) and Path(path).is_file():
                    return Path(path)
            except (OSError, ValueError):
                pass
        return None

    def bib_preview(self, text):
        """What importing a ``.bib`` file would add. Nothing is saved and no service is asked.

        Parameters
        ----------
        text : str
            The file.

        Returns
        -------
        dict
            ``items`` (one per paper, in the order of the file: ``title``, ``authors``, ``year``,
            ``venue``, ``key``, ``usual`` (the key it would get otherwise), ``name`` (its PDF's
            name if renamed), ``topics``, ``own`` (topics you
            gave it yourself), ``projects``, ``notes``, ``times``, ``existing`` and ``files``),
            and ``unread`` (what cannot be read).
        """
        papers, unread = self._bib_papers(text)
        items = []
        for p in papers:
            meta = {**p["meta"], "type": STORED[p["kind"]]}
            rec = p["rec"]
            items.append({
                "title": meta["title"] or meta["doi"] or meta["arxiv"], "authors": authors_text(meta)[0], "year": meta["year"] or "",
                "venue": venue_text(meta), "key": p["key"], "name": file_stem(meta), "usual": make_key(meta, set()),
                "topics": list(dict.fromkeys(p["topics"].values())), "own": [p["topics"][k] for k in p["own_keywords"]],
                "projects": p["projects"], "notes": bool(p["notes"]), "times": p["times"],
                "existing": rec and {"key": rec.get("key", ""), "pdf": self._has_own_pdf(rec)},
                "files": [{"paths": f["paths"], "here": bool(self._on_disk(f)), "full": _absolute(f["paths"][0])} for f in p["files"]]})
        return {"items": items, "unread": unread}

    def _has_own_pdf(self, rec):
        return any(self.pdf_path(f).is_file() for f in own_files(rec))

    def bib_import(self, text, choices):
        """Add the papers chosen in the preview, as the file describes them.

        A paper that the library has already keeps its data and only gets the topics, projects,
        notes and PDF that it lacks. The PDFs follow with :meth:`attach_imported`, and
        :meth:`complete_import` looks the new papers up.

        Parameters
        ----------
        text : str
            The file.
        choices : dict
            ``skip`` (places in the preview not to import), ``topics`` (those to take over),
            ``projects`` (for every paper), ``groups`` (whether groups become projects),
            ``own_keys`` (whether the citation keys of the file are kept) and ``known_keys`` (whether
            papers that the library has already get them too).

        Returns
        -------
        dict
            ``added``, ``known`` (counts); ``rekeyed`` (``[key in the file, key here]`` where they differ,
            if the file's were to be kept);
            ``differ``: what the file says otherwise about papers that were here already;
            ``files``: per PDF ``id`` and ``paper`` (whose it is), ``about``, ``name``, ``paths`` and ``here``
            (whether the app can copy it itself).
        """
        skip, topics = set(choices.get("skip") or []), set(choices.get("topics") or [])
        with self.lock:
            everywhere = self.check_projects(list(choices.get("projects") or []))
            papers, _ = self._bib_papers(text)
            if len(skip) < len(papers) and self.db_path.exists():   # so that the import can be undone
                self._backup(self.db_path.read_text(encoding="utf-8"), force=True)
            added, known, files, new, differ = 0, 0, [], [], []
            for n, p in enumerate(papers):
                if n in skip:
                    continue
                rec = p["rec"]
                if rec is None:
                    rec = p["rec"] = self._from_bib(p)
                    self.records.append(rec)
                    new.append(rec)
                    added += 1
                else:
                    known += 1
                    self._wanted(rec)
                    said = _changed({**p["meta"], "type": STORED[p["kind"]]}, rec)
                    was = [s for s in rec.get("file_says") or [] if " (your .bib file: " not in s]   # e.g. a number of another paper
                    rec["file_says"] = [s for s in dict.fromkeys([*was, *said]) if s not in rec.get("agreed", [])]
                    if rec["file_says"]:
                        differ.append((rec, rec["file_says"]))
                if choices.get("own_keys") and p["key"] and (rec in new or choices.get("known_keys")):
                    self._keep_key(rec, p["key"])
                rec["tags"] = clean_tags(rec["tags"] + [t for t in p["topics"].values() if t in topics])
                rec["projects"] = clean_projects(rec["projects"] + everywhere + (p["projects"] if choices.get("groups") else []))
            self._finalise()   # keys, which name the notes
            twice = {key for key, times in Counter(p["key"].lower() for p in papers).items() if times > 1}
            rekeyed = [[key, p["rec"].get("key", "") + (" (the file has this key twice)" if key.lower() in twice else "")] for n, p in enumerate(papers) if n not in skip and choices.get("own_keys")
                       for key in (p["key"], *p["other_keys"]) if key and key != p["rec"].get("key")]
            unsaved = []
            for n, p in enumerate(papers):
                if n in skip:
                    continue
                try:
                    self._add_bib_notes(p["rec"], p["notes"])
                except (OSError, ValueError) as err:
                    unsaved.append(f"{p['rec'].get('key')}: {plain_error(err)}")
                if not self._has_own_pdf(p["rec"]):
                    files += [{"id": p["rec"]["id"], "paper": p["rec"].get("key") or p["rec"]["title"][:60], "about": f["about"],
                               "name": ntpath.basename(posixpath.basename(f["paths"][0])), "paths": f["paths"],
                               "here": bool(self._on_disk(f))} for f in p["files"]]
            self.save()
        return {"added": added, "known": known, "rekeyed": rekeyed, "unsaved": unsaved, "files": files,
                "differ": [f"{rec.get('key')}: {'; '.join(said)}" for rec, said in differ]}

    @staticmethod
    def _from_bib(paper):
        """A new record with what the file says; ``imported`` until its DOI or arXiv number is looked up."""
        meta = paper["meta"]
        rec = new_record(state="ok", link_only=True, type=STORED[paper["kind"]], checked=today(), meta_v=CLEANUP_VERSION,
                         **{**meta, "title": meta["title"] or meta["doi"] or meta["arxiv"]})
        if meta["doi"] or meta["arxiv"]:
            rec["imported"] = True
        else:
            rec["locked"] = True   # like one typed by hand
        return rec

    def _keep_key(self, rec, key):
        """Give a record the key it has in the file; False if it cannot be used here."""
        old = rec.get("key", "")
        if key == old:
            return True
        try:
            self._check_key(rec, key)
        except ValueError:
            return False
        retired = self.db.setdefault("retired_keys", {})
        for k in [k for k in retired if k.lower() == key.lower()]:
            del retired[k]
        if old:
            self._retire_key(old, rec, rec)   # it may be cited, and links in notes still lead here
        rec["key"], rec["own_key"] = key, "imported"   # kept, but it does not name the PDF
        if old:
            self._move_note(rec, old)
        return True

    def _add_bib_notes(self, rec, notes):
        """Put the file's notes after those of the paper, once: also if you changed them since."""
        mark = hashlib.sha1(notes.encode("utf-8")).hexdigest()[:12]
        if not notes or mark in rec.get("bib_notes", []):
            return
        mine, version = self.read_note(rec)
        if notes not in mine:
            self.write_note(rec, join_notes(mine, notes), base=version)
        rec["bib_notes"] = rec.get("bib_notes", []) + [mark]

    def attach_imported(self, rid, name, about, data, keep_name=False):
        """Copy a PDF of the import to its paper (into the folder of its first project).

        Parameters
        ----------
        rid : str
            Record id.
        name : str
            Its file name.
        about : str
            What the other program calls it, e.g. "Supplementary material".
        data : bytes
            The PDF.
        keep_name : bool
            Keep its name instead of naming it after the paper.

        Raises
        ------
        ValueError
            As :meth:`~litlib.library.attaching.AttachingMixin.attach_pdf`.
        """
        rec = self.find(rid)
        sha1 = hashlib.sha1(data).hexdigest()
        folder = _project((rec.get("projects") or [""])[0])

        def kind(text):
            if supplement_name(name) or looks_like_supplement(text, name, about):
                return "si"
            return "other" if own_files(rec) and not title_in_text(rec["title"], text) else "main"
        with self.lock:
            other = next((r for r in self.records if r.get("state") == "unidentified" and len(r["files"]) == 1
                          and r["files"][0]["sha1"] == sha1), None)
            if other:   # the library had this PDF, and now knows what it is
                f = other["files"][0]
                out = self.attach_to(other["id"], sha1, f["folder"], rid, kind(self._cached_text(f)))
            else:
                out = self.attach_pdf(rid, kind, name, data, folder=folder, keep_name=keep_name)
            has_pdf(rec)
        return out

    def complete_import(self, files=(), keep_names=False):
        """Copy the PDFs that the app finds itself, then look the new papers up.

        Parameters
        ----------
        files : list of dict
            Those of :meth:`bib_import` with ``here``.
        keep_names : bool
            Keep the names of the PDFs.
        """
        failed = []
        for n, f in enumerate(files, 1):
            progress(n, len(files), "copying PDFs")
            path = self._on_disk(f)
            try:
                if path is None:
                    raise ValueError("it is not there any more")
                self.attach_imported(f["id"], path.name, f.get("about", ""), path.read_bytes(), keep_names)
            except (OSError, ValueError) as err:
                failed.append(f"{path.name if path else f['paths'][0]}: {plain_error(err)}")
                say(f"  ! {failed[-1]}")
        if failed:
            notice(f"{len(failed)} PDF(s) could not be copied. " + " ".join(failed[:5]) + (" ..." if len(failed) > 5 else ""))
        with self.lock:
            State.offline = State.offline_requested
            done = self._look_up_imported()
            self._finalise()
            self._rename(False)
            self._caches()
            self._order_copies()
            self._check_new([r for r in done if r in self.records])
            self.save()

    @staticmethod
    def _is_it(rec, meta):
        """Whether the paper found is the one of the file: a like title, or the same first author and
        about the same year (the file may leave out a subtitle)."""
        return rec["title"] in (rec.get("doi"), rec.get("arxiv")) or similarity(rec["title"], meta["title"]) >= 0.5 or (
            first_family(rec).lower() == first_family(meta).lower() and abs((rec.get("year") or 0) - (meta.get("year") or 0)) <= 2)

    def _look_up_imported(self):
        """Ask arXiv and Crossref about the papers that only a ``.bib`` file has described so far
        (with the lock held), and return those done. Those that no service answers for wait for the next rescan."""
        todo, done, joined, nowhere = [r for r in self.records if r.get("imported")], [], [], []
        for n, rec in enumerate(todo, 1):
            if State.offline:
                break
            if rec not in self.records:
                continue
            if rec.get("locked"):   # corrected by hand meanwhile
                rec.pop("imported")
                continue
            progress(n, len(todo), "looking the papers up")
            asked = {"doi": rec.get("doi", ""), "arxiv": rec.get("arxiv", ""), "doi_trusted": True}
            try:
                with self.unlocked():
                    meta = fetch_metadata(asked, {})
            except (ServiceBusyError, RefusedError) as err:
                say(f"    ! {plain_error(err)} {rec.get('key')} is looked up at the next Rescan folder.")
                continue
            except NetworkError as err:
                notice(f"{plain_error(err)} The papers are there as the file describes them; the next Rescan folder "
                       "looks them up.")
                State.offline = True
                break
            if rec not in self.records or rec.get("locked") or (asked["doi"], asked["arxiv"]) != (rec.get("doi", ""), rec.get("arxiv", "")):
                continue   # changed by hand meanwhile
            if meta and meta.get("partial") and rec.get("published") and not meta.get("published"):
                say(f"  {rec.get('key')} is looked up again at the next Rescan folder: its journal's record is still missing")
                continue
            rec.pop("imported", None)
            twin = self._known(meta, but=rec) if meta else None
            if not meta:
                with self.unlocked():
                    why = _unfound(asked)
                rec["file_says"] = [why]
                nowhere.append(f"{rec.get('key')} ({why})")
            elif not self._is_it(rec, meta):
                notice(f"{rec.get('key')} stays as in the file: its number there ({asked['doi'] or asked['arxiv']}) belongs to "
                       f"“{meta['title'][:80]}”.")
                rec["locked"] = True
                rec["file_says"] = [f"the number {asked['doi'] or asked['arxiv']}, which belongs to “{meta['title'][:80]}”"]
            elif twin is not None and rec.get("own_key") and _another_work(twin, meta):
                # another printing of a paper that is here: both can be cited, so the file's key stays
                apply_meta(rec, {**meta, "arxiv": "", "arxiv_category": "", "arxiv_latest": 0})
                rec["locked"] = True
                what = "a correction" if NOTICE_RE.search(meta["title"]) else "another printing"
                notice(f"{rec.get('key')} is {what} of {twin.get('key')}, which you have already. Both stay, so that the key of your file works.")
            elif twin is not None:
                old = rec.get("key") if rec.get("own_key") else ""
                self._absorb(twin, rec)
                if old:
                    joined.append(f"{old} is now {twin.get('key')}")
                continue
            else:
                if rec.get("published") and not meta.get("published") or _another_work(rec, meta):   # its own DOI is unknown there
                    meta = {**{k: rec.get(k) for k in meta}, **{k: meta[k] for k in ("arxiv", "arxiv_category", "arxiv_latest", "abstract")}}
                    meta["arxiv"] = meta["arxiv"] or rec.get("arxiv", "")
                if item_kind(meta) == "other" and item_kind(rec) != "other" and meta.get("published"):   # registered without its kind
                    meta["type"] = rec["type"]
                if {item_kind(meta), item_kind(rec)} == {"chapter", "conference"}:   # lectures printed as a book: publishers call it either
                    meta["type"] = rec["type"]
                meta["abstract"] = meta.get("abstract") or rec.get("abstract", "")
                for k in ("year", "journal", "journal_abbr", "volume", "issue", "pages", "publisher"):   # what only the file has
                    if meta.get("published") == rec.get("published"):
                        meta[k] = meta.get(k) or rec.get(k)
                for k in EXTRA_FIELDS:
                    if rec.get(k):
                        meta[k] = rec[k] if k == "isbn" else meta.get(k) or rec[k]   # that of the printing you have
                if len(meta["authors"]) == 1:   # some publishers register the first author only
                    meta["authors"] = merge_authors(meta["authors"], rec["authors"], proceedings=False)
                meta["authors"] = better_spelled(_in_file_order(meta["authors"], rec["authors"]), rec["authors"])
                meta.update(_fuller(meta, rec))
                if "\ufffd" not in meta["title"]:
                    meta["title"] = better_title(meta["title"], rec["title"])
                rec["file_says"] = _changed(rec, meta)
                apply_meta(rec, meta)
                say(f"  {rec.get('key')}: {rec['title'][:70]}")
            done.append(rec)
            if len(done) % SAVE_EVERY == 0:
                self.save()
        if nowhere:   # a typing mistake in the file, mostly
            notice("These papers stay as in the file, marked “check details”, because their numbers lead nowhere: " + "; ".join(nowhere) + ".")
        if joined:
            notice("The file had these papers twice, or the library had them already, under another key: " + ", ".join(joined) + ".")
        return [r for r in done if r in self.records]
