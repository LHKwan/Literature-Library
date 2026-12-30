"""Scanning the papers folder: finding, identifying and renaming PDFs."""
from __future__ import annotations

import hashlib
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

from ..cleanup import CLEANUP_VERSION, REFETCH_VERSION, clean_meta
from ..files import free_path, save_text, shown_path, usual_name
from ..finding import identify_more
from ..firststart import outside_pdfs
from ..messages import plain_error
from ..metadata import fetch_metadata, is_match, plain_reason, same_authors
from ..pdfs import UNREADABLE, file_sha1, find_ids, page_texts, make_thumbnail, read_pdf, usable_title
from ..supplements import looks_like_supplement
from ..records import (
    apply_meta,
    file_stem,
    has_pdf,
    make_key,
    merge_into,
    new_record,
    volume_pending,
)
from ..settings import (
    CACHE_DIR,
    PAPERS_DIR,
    PENDING_RECHECK_DAYS,
    RECHECK_DAYS,
    NetworkError,
    RefusedError,
    ServiceBusyError,
    State,
    pdfium,
    progress,
    pypdf,
    notice, say,
    today,
)
from ..suspicions import text_trouble
from ..text import auto_summary, clean_projects, clean_ws, first_family, name_token, squash
from ..updates import days_since
from .attachments import KINDS, file_kind, is_attachment, note_condition, order_files
from .copies import copy_suffix, renamed
from .notes import join_notes


def _work(rec):
    """What a paper without a number is known by: its title, year and first author."""
    return "|".join((squash(rec.get("title", "")), str(rec.get("year") or ""), squash(first_family(rec))))


def _at(f, loc):
    """The entry of a PDF at the place where it was found."""
    f = dict(f)
    renamed(f, loc["name"])
    return {**f, **loc}


def _own_name(f, given=()):
    """Note whether a PDF has a name you gave it yourself: the app had named it
    (``app_name``) and the file now has another name, which is not one that the app gave
    to another PDF (``given``: two files were swapped, or one saved over the other)."""
    if f.get("app_name") and f["name"] != f["app_name"]:
        if f["name"].lower() in given and f["name"].lower() != f["app_name"].lower():   # capitals can be yours too
            f.pop("own_name", None)
        else:
            f["own_name"] = True
    elif f.get("app_name"):
        f.pop("own_name", None)
    return f


TROUBLE = {   # what a PDF's text lacks (see suspicions.text_trouble)
    "none": "it has no text (a scan?), so it cannot be searched, quoted or checked against its entry",
    "signs": "its text is signs instead of letters, so it cannot be searched, quoted or checked against its entry",
    "letters": "a letter is missing all through its text, so a search or a quote can go wrong"}


class ScanMixin:
    """Part of :class:`Library`: scanning the papers folder: finding, identifying and renaming PDFs."""

    ask_rename = None   # set by the command line: asks in the terminal at a first scan
    _fresh = False
    _outside = None

    def outside(self):
        """Sub-folders beside ``papers/`` that hold PDFs, which are not in the library.

        Returns
        -------
        list of tuple
            ``(folder, number of PDFs)``; none for the library around the program itself
            (the repository holds example PDFs).
        """
        if self._outside is None:
            own = (self.tools / "build_library.py").exists()
            self._outside = [] if own else outside_pdfs(self.root)
        return self._outside

    # --- scanning --------------------------------------------------------------------
    def folders(self):
        """Sub-folders of ``papers/`` (posix paths, relative), sorted."""
        out = []
        if self.papers.is_dir():
            for dirpath, dirnames, _ in os.walk(self.papers):
                dirnames[:] = sorted(usual_name(dirpath, d) for d in dirnames if not d.startswith("."))
                rel = Path(dirpath).relative_to(self.papers).as_posix()
                if rel != ".":
                    out.append(rel)
        return sorted(out, key=str.lower)

    def _gather_strays(self, dry_run):
        """Move PDFs dropped straight into the library folder into ``papers/``."""
        strays = sorted(p for p in self.root.iterdir()
                        if p.is_file() and p.suffix.lower() == ".pdf")
        if not dry_run:
            self.papers.mkdir(exist_ok=True)
        for path in strays:
            target = free_path(self.papers, path.name, path.suffix)
            say(f"  moving {path.name} into {PAPERS_DIR}/")
            if not dry_run:
                try:
                    path.rename(target)
                except OSError as err:
                    say(f"    ! could not move {path.name} (open elsewhere?): {err}")

    def _walk(self):
        """All PDFs under ``papers/``, hashing only new or changed files.

        Unchanged files (same size and modification time as last time) are not read, so
        OneDrive "online-only" files stay online-only. A known file (or folder) that is there but
        cannot be read now (locked by another program, no permission) counts as unchanged, not as gone.

        Returns
        -------
        list of dict
            ``folder``, ``name``, ``sha1``, ``size``, ``mtime`` per file.
        """
        out, unread = [], []
        for folder in () if self.dry else (self.notes_dir, self.trash_dir):   # found by their names
            for path in folder.glob("*") if folder.is_dir() else ():
                usual_name(folder, path.name, rename=True)
        if not self.papers.is_dir():
            return out
        index = {(f["folder"], f["name"]): f for r in self.records for f in r["files"]}

        def as_before(f):
            return {**{k: f.get(k) for k in ("folder", "name", "sha1")}, "size": f.get("size", 0), "mtime": f.get("mtime", 0)}

        def closed(err):
            rel = Path(err.filename).relative_to(self.papers).as_posix()
            say(f"  ! could not read {PAPERS_DIR}/{rel}: {err.strerror}")
            out.extend(as_before(f) for (folder, _), f in index.items()
                       if isinstance(err, PermissionError) and f"{folder}/".startswith(f"{rel}/"))

        for dirpath, dirnames, filenames in os.walk(self.papers, onerror=closed):
            dirnames[:] = sorted(usual_name(dirpath, d, rename=not self.dry) for d in dirnames if not d.startswith("."))
            rel = Path(dirpath).relative_to(self.papers).as_posix()
            folder = "" if rel == "." else rel
            for name in sorted(filenames):
                if not name.lower().endswith(".pdf") or name.startswith("._"):   # what macOS leaves on other disks
                    continue
                name = usual_name(dirpath, name, rename=not self.dry)
                try:
                    st = (Path(dirpath) / name).stat()
                except OSError:
                    continue
                loc = {"folder": folder, "name": name, "sha1": "", "size": st.st_size, "mtime": int(st.st_mtime)}
                known = index.get((folder, name))
                if known and known.get("size") == loc["size"] and known.get("mtime") == loc["mtime"]:
                    loc["sha1"] = known.get("sha1", "")
                out.append(loc)
                if not loc["sha1"]:
                    unread.append(loc)
        for n, loc in enumerate(unread, 1):
            folder, name = loc["folder"], loc["name"]
            path, known = self.pdf_path(loc), index.get((folder, name))
            progress(n, len(unread), "reading PDFs")
            try:
                loc["sha1"] = file_sha1(path)
            except OSError as err:
                say(f"  ! could not read {folder}/{name}: {err}")
                if known and known.get("sha1") and path.exists():
                    loc.update(as_before(known))
                elif isinstance(err, PermissionError):   # moved or renamed as well: known by its size and time
                    twins = [f for f in index.values() if f.get("sha1") and (f.get("size"), f.get("mtime")) == (loc["size"], loc["mtime"])
                             and not os.path.lexists(self.pdf_path(f))]
                    if len({f["sha1"] for f in twins}) == 1:
                        loc["sha1"] = twins[0]["sha1"]
        out = [loc for loc in out if loc["sha1"]]
        return out

    def _match(self, found):
        """Attach found PDFs to records by content; return the PDFs nobody knows.

        Parameters
        ----------
        found : list of dict
            Output of :meth:`_walk`.

        Returns
        -------
        list of list of dict
            Locations of each new file content (identical copies grouped together).
        """
        by_sha = {}
        for loc in found:
            by_sha.setdefault(loc["sha1"], []).append(loc)
        given = {f["app_name"].lower() for r in self.records for f in r["files"] + r.get("removed_files", []) if f.get("app_name")}
        places = [(f["sha1"], f["folder"].split("/")[0]) for r in self.records for f in r["files"]]
        taken, finished = self._replaced_by_known(by_sha)
        shares = self._shares(by_sha)
        pending = []
        for rec in self.records:
            entries = {}
            for e in rec["files"] + rec.get("removed_files", []):
                entries.setdefault(e["sha1"], e)
            before = {f["sha1"] for f in rec["files"]}  # contents that were here at the last scan
            files, gone = [], []
            for sha1, e in entries.items():
                locs = shares.get((rec["id"], sha1), [])
                by_sha.pop(sha1, None)
                if locs:
                    base = {k: v for k, v in e.items() if k != "removed_on"}
                    asked = {(f["folder"], f["name"]): f.get("doubt") for f in rec["files"] if f["sha1"] == sha1}
                    for loc in locs:   # a question is about one file, not about its identical copies
                        doubt = e.get("doubt") if not asked or len(asked) == len(locs) == 1 else asked.get((loc["folder"], loc["name"]))
                        f = _own_name(_at({**base, "doubt": doubt}, loc), given)
                        if rec.get("state") == "unidentified" and not f.get("app_name") and len(locs) == 1 and loc["name"] != e["name"]:
                            f["own_name"] = True   # you named it before the app could
                        if not doubt:
                            del f["doubt"]
                        files.append(f)
                else:
                    gone.append((e, e["sha1"] in before))
            pending.append((rec, files, gone))
        # A file whose content changed where it was (edited in another program) is the
        # same file: it keeps its paper, even if the new content cannot be identified.
        unknown = {(loc["folder"], loc["name"].lower()): loc for locs in by_sha.values() for loc in locs}
        unknown.update({(loc["folder"], loc["name"].lower()): loc for loc, _ in taken.values()})
        texts = {}
        for rec, files, gone in pending:
            removed = []
            for e, was_there in gone:
                loc = unknown.pop((e["folder"], e["name"].lower()), None) if was_there else None
                if loc is None and was_there:   # moved or renamed, and edited, since the last scan
                    at = next((k for k, u in unknown.items() if self._continues(e, self.pdf_path(u), texts)), None)
                    loc = unknown.pop(at, None)
                if loc is not None:
                    if loc in by_sha.get(loc["sha1"], ()):
                        by_sha[loc["sha1"]].remove(loc)
                        if not by_sha[loc["sha1"]]:
                            del by_sha[loc["sha1"]]
                    changed = _own_name(_at({k: v for k, v in e.items() if k != "removed_on"}, loc), given)
                    self._remember_version(changed, e["sha1"])
                    self._reread(rec, changed)
                    self._question_pdf(rec, changed, e, like=taken.get((loc["folder"], loc["name"].lower()), (None, None))[1])
                    files.append(changed)
                    say(f"  ~ {shown_path(e['folder'], e['name'])} has changed (edited in another program?)")
                    continue
                place = (e["folder"], e["name"].lower())
                copy = next((f for f in files if (f["folder"], f["name"].lower()) == place), None) if was_there else None
                if copy is not None:   # a copy of another PDF of this paper took its place
                    say(f"  ~ {shown_path(e['folder'], e['name'])} was replaced by a copy of another PDF of this paper")
                    self._question_pdf(rec, copy, e, known=True)
                    e = {**e, "removed_on": today()}
                elif was_there:
                    say(f"  - {shown_path(e['folder'], e['name'])} is no longer in {PAPERS_DIR}/")
                    e = {**e, "removed_on": today()}
                removed.append(e)
            rec["files"] = order_files(files)
            if removed:
                rec["removed_files"] = removed
            else:
                rec.pop("removed_files", None)
            if files:
                if rec.get("state") == "missing":
                    rec["state"] = "ok" if rec.get("key") else "unidentified"
                    rec.pop("removed_on", None)
                    say(f"  + {files[0]['name']} is back ({rec.get('key') or rec['title'][:50]})")
                if rec.get("link_only"):
                    rec["was_link"] = True
                rec["link_only"] = False
            elif not rec.get("link_only") and rec.get("state") != "missing":
                rec["state"] = "missing"
                rec["removed_on"] = today()
        for rec in [r for r in self.records if r["id"] in finished and r.get("state") == "missing"]:
            self.records.remove(rec)   # nothing but a PDF that was still being copied
        self._follow_folders(places, found)
        return list(by_sha.values())

    def _follow_folders(self, places, found):
        """Give a project whose folder was renamed outside the app its new name in the entries that have it as a
        tag, and in its colour.

        Parameters
        ----------
        places : list of tuple
            ``(sha1, project folder)`` of every PDF at the last scan.
        found : list of dict
            Output of :meth:`_walk`.
        """
        now, held = {}, {}
        for loc in found:
            now.setdefault(loc["sha1"], set()).add(loc["folder"].split("/")[0])
        for sha1, folder in places:
            held.setdefault(folder, []).append(sha1)
        for old, contents in held.items():
            if not old or (self.papers / old).is_dir():
                continue
            new = set.intersection(*(now.get(s, set()) for s in contents)) - set(held)
            if len(new) != 1 or not (new := new.pop()):
                continue   # its PDFs were taken apart, or put with others
            for rec in self.records:
                if old in rec.get("projects", []):
                    rec["projects"] = clean_projects(new if p == old else p for p in rec["projects"])
            colors = self.db.get("colors") or {}
            if f"project:{old}" in colors:
                colors[f"project:{new}"] = colors.pop(f"project:{old}")
            say(f"  project {old} is now called {new}")
        folders = {loc["folder"].split("/")[0] for loc in found if loc["folder"]}
        tags = {p for rec in self.records for p in rec.get("projects", [])} - folders
        for new in sorted(folders):   # a folder made for a project that was only a name: "islands" for "Islands"
            for old in [t for t in tags if t.casefold() == new.casefold()]:
                for rec in self.records:
                    if old in rec.get("projects", []):
                        rec["projects"] = clean_projects(new if p == old else p for p in rec["projects"])
                colors = self.db.get("colors") or {}
                if f"project:{old}" in colors:
                    colors.setdefault(f"project:{new}", colors.pop(f"project:{old}"))
                say(f"  project {old} is written {new} now, like its folder")

    def _replaced_by_known(self, by_sha):
        """Files that now hold a copy of another paper's PDF, saved over their own. They stay with
        their paper until you say what they are; their locations are taken out of ``by_sha``.

        Parameters
        ----------
        by_sha : dict
            Locations of the files found, by content.

        Returns
        -------
        taken : dict
            ``{place: (location, the other paper's record)}``.
        finished : set of str
            Ids of entries that were only a half-copied PDF, which is complete now: a copy of one here.
        """
        owners = {}
        for rec in self.records:
            for f in rec["files"]:
                owners.setdefault(f["sha1"], rec)
        taken, finished = {}, set()
        for rec in self.records:
            for f in rec["files"]:
                if f["sha1"] in by_sha:
                    continue
                place = (f["folder"], f["name"].lower())
                sha1, loc = next(((s, x) for s, locs in by_sha.items() for x in locs if (x["folder"], x["name"].lower()) == place), ("", None))
                other = owners.get(sha1)
                if other is None or other is rec or len(by_sha[sha1]) < 2:   # its only copy: that PDF was moved here
                    continue
                if not f.get("damaged"):
                    by_sha[sha1].remove(loc)
                    taken[place] = (loc, other)
                elif rec.get("state") == "unidentified" and len(rec["files"]) == 1 and not (
                        rec.get("tags") or rec.get("projects") or rec.get("starred") or self.read_note(rec)[0]):
                    finished.add(rec["id"])
        return taken, finished

    def _shares(self, by_sha):
        """Which locations belong to which entry. Two papers may have the same PDF, if you said so.

        Parameters
        ----------
        by_sha : dict
            Locations of the files found, by content.

        Returns
        -------
        dict
            ``{(record id, sha1): locations}``.
        """
        holders, waiting = {}, {}
        for rec in self.records:
            for f in rec["files"]:
                holders.setdefault(f["sha1"], {}).setdefault(rec["id"], set()).add((f["folder"], f["name"].lower()))
            for f in rec.get("removed_files", []):
                waiting.setdefault(f["sha1"], {}).setdefault(rec["id"], set())
        out = {}
        for sha1, locs in by_sha.items():
            who = holders.get(sha1) or waiting.get(sha1)
            if not who:
                continue
            left = list(locs)
            for rid, places in who.items():
                out[rid, sha1] = [x for x in left if (x["folder"], x["name"].lower()) in places]
                left = [x for x in left if x not in out[rid, sha1]]
            for rid in who:   # one that was moved goes to who misses it
                if left and not out[rid, sha1]:
                    out[rid, sha1].append(left.pop(0))
            out[next(iter(who)), sha1] += left
        return out

    def _continues(self, e, path, texts):
        """Whether a PDF is a known one with something added: highlights, by another program.

        Parameters
        ----------
        e : dict
            The entry of the known file.
        path : Path
            The other file.
        texts : dict
            Opening texts read so far, by path; filled in here.

        Returns
        -------
        bool
            True if it starts with all the bytes of the known one, or has the same opening text.
        """
        try:
            if e.get("size") and path.stat().st_size > e["size"]:
                with open(path, "rb") as fh:
                    if hashlib.sha1(fh.read(e["size"])).hexdigest() == e["sha1"]:
                        return True
            before = self._cached_text(e)
            if len(before) < 300:
                return False
            if path not in texts:
                texts[path] = " ".join((read_pdf(path).get("text") or "").split())
            before = " ".join(before.split())
            return texts[path][:len(before)] == before[:len(texts[path])] and len(texts[path]) >= 300
        except OSError:
            return False

    def _reread(self, rec, f):
        """Update what is known about a file whose content changed outside the app.

        A damaged PDF, or one with a password, loses its label when a good one replaces it, and
        an unidentified paper gets the identifiers of the new PDF, to be looked up in the same scan.
        """
        f.pop("arxiv_v", None)  # read again from the new text
        f.pop("original", None)  # "Remove my annotations" would take away the other program's too
        if not (f.get("damaged") or f.get("password")):
            return
        info = read_pdf(self.pdf_path(f))
        if note_condition(f, info):
            return
        ids = find_ids(f["name"], info)
        f["version"] = ids["version"]
        if rec.get("state") == "unidentified" and not (rec.get("doi") or rec.get("arxiv")):
            rec["arxiv"] = ids["arxiv"] if ids.get("arxiv_trusted", True) else ""
            rec["doi"] = ids["doi"] if ids.get("doi_trusted") else ""

    def _identify(self, groups):
        """Identify new PDFs and file them under new or existing records.

        Parameters
        ----------
        groups : list of list of dict
            Output of :meth:`_match`.
        """
        later = []  # supplements whose paper may be among the PDFs still to come
        for n, locs in enumerate(groups, 1):
            loc = locs[0]
            path = self.pdf_path(loc)
            progress(n, len(groups), "identifying new PDFs")
            say("  + " + (f"({n} of {len(groups)}) " if len(groups) > 1 else "") + shown_path(loc["folder"], loc["name"]))
            info = read_pdf(path)
            ids = find_ids(loc["name"], info)
            meta = self._try_fetch(ids, info, loc["name"], path)
            # Supplementary material (see litlib.supplements for how it is recognised)
            # goes with its paper: found by the DOI it carries, or by the paper's title.
            si = looks_like_supplement(info["text"], loc["name"], info["title"])
            self._keep_head(locs[0]["sha1"], info["text"])
            before = (self.db.get("known_names") or {}).get(locs[0]["sha1"], {})   # from before going back to a backup
            entries = [{**before, **l, "version": ids["version"], "original_name": l["name"],
                        **({"arxiv_v": ids.get("arxiv_v", 0)} if ids["version"] == "arxiv" else {}),
                        **({"role": "si"} if si else {})} for l in locs]
            for e in entries:
                note_condition(e, info)
            twin = None
            if si:
                # Its paper's title as its heading first: a DOI found further down is
                # more likely one of its references than its paper's.
                twin = self._paper_for_supplement(info["text"])
                if not self._own_doi(ids, info):
                    # nor a record of the paper it cites, now or when retried later
                    meta, ids = None, {**ids, "doi": ""}
            if twin is None and meta:
                twin = self._known(meta)
            if twin is None and si and not meta:
                later.append((loc, info, ids, meta, entries))
                continue
            self._file_new(twin, loc, info, ids, meta, entries)
        for loc, info, ids, meta, entries in later:
            self._file_new(self._paper_for_supplement(info["text"]), loc, info, ids, meta, entries)

    @staticmethod
    def _own_doi(ids, info):
        """Whether a supplement's identifier is its paper's: from the PDF's metadata or
        name, an arXiv stamp, or a DOI among its opening lines (Science prints its
        paper's DOI there), not one from its reference list."""
        doi = (ids.get("doi") or "").lower()
        return bool(ids.get("doi_trusted") or (ids.get("arxiv") and ids.get("arxiv_trusted", True))
                    or (doi and doi in (info.get("text") or "")[:1500].lower()))

    def _file_new(self, twin, loc, info, ids, meta, entries):
        """File a new PDF's entries under ``twin``, or under a new record if it is None."""
        if info.get("damaged"):
            say(f"    ! {loc['name']} is damaged: {info['damaged']}. Download it again and put it in "
                "place of this one.")
        elif info["password"]:
            say(f"    ! {loc['name']} needs a password: the reader asks for it, but nothing can be read from it here.")
        if twin is not None:
            kind = file_kind(entries[0])
            if kind != "main":  # the paper may have this supplement already (downloaded twice)
                same = self._similar_file(twin, info["text"], kind, entries[0]["sha1"])
                if same is not None:
                    for e in entries:
                        e["similar_to"] = same["sha1"]
                    say(f"    ! {loc['name']} looks like {same['name']}, already with this paper")
            twin["files"] = order_files(twin["files"] + entries)
            has_pdf(twin)
            what = "supplementary material of" if entries[0].get("role") == "si" else "belongs to"
            say(f"    {loc['name']}: {what} {twin.get('key') or twin['title'][:60]}")
            return
        # The first scan that finds PDFs finds a whole library, not "new papers"
        # to look at (also when that scan failed half-way and runs again).
        named, called = usable_title(info["title"]), Path(loc["name"]).stem
        rec = new_record(title=called if len(named.split()) < 2 <= len(called.split()) else named or called,   # "scan" says less than the file's name
                         arxiv=ids["arxiv"], doi=ids["doi"], files=entries,
                         inbox=bool(self.db.get("scanned")))
        if meta:
            apply_meta(rec, meta)
            say(f"    {first_family(rec)} {rec['year']}: {rec['title'][:70]}"
                + ("" if rec["published"] else "  [preprint]"))
        else:   # not asked yet: at the next scan they are checked against the text again
            if ids.get("again"):
                rec["again"] = True
            rec["guessed"] = [ids[k] for k in ("doi", "arxiv") if ids[k] and not ids.get(k + "_trusted", True)]
            if not rec["guessed"]:
                del rec["guessed"]
        if not meta and not info["damaged"]:
            say(f"    ! {loc['name']} is not looked up: the app works offline. The next Rescan folder with a connection does it" if State.offline_requested and (ids["doi"] or ids["arxiv"]) else
                f"    ! {loc['name']} is not identified: add its DOI or arXiv number in its Details")
        self.records.append(rec)

    @contextmanager
    def unlocked(self):
        """Let the page read and change the library while a service is asked, which can take
        minutes. What was read before must be checked again afterwards."""
        try:
            self.lock.release()
        except RuntimeError:  # not locked by this thread: nothing to hand over
            yield
            return
        try:
            yield
        finally:
            self.lock.acquire()

    def _try_fetch(self, ids, info, label, path=None):
        """:func:`fetch_metadata` that switches to offline mode if the network is down; for a new
        PDF (``path``), also :func:`identify_more`. Numbers only read in the text that were
        looked up in vain are taken out of ``ids``: they are those of cited papers."""
        if State.offline:
            ids["again"] = path is not None
            return None
        try:
            with self.unlocked():
                meta = fetch_metadata(ids, info)
                if meta is None and path is not None and not ids.get("arxiv") and not looks_like_supplement(
                        info["text"], label, info["title"]):
                    meta = self._try_more(path, info, ids)
                if meta is None:
                    for kind in ("doi", "arxiv"):
                        if ids.get(kind) and not ids.get(kind + "_trusted", True):
                            ids[kind] = ""
                return meta
        except (ServiceBusyError, RefusedError) as err:
            # the network works: only this paper waits, the scan goes on
            say(f"    ! {err}. {label} " + ("stays unidentified for now" if path is not None else "stays as it is for now")
                + "; press Rescan folder later to try again.")
            return None
        except NetworkError as err:
            ids["again"] = path is not None
            say(f"    ! {plain_error(err)} The scan goes on without the internet; {label} is "
                "looked up at the next Rescan folder.")
            State.offline = True
            return None

    @staticmethod
    def _try_more(path, info, ids):
        """:func:`identify_more`, cleaned; None also while its services do not answer: ``again`` in ``ids`` then."""
        try:
            meta = identify_more(path, info, ids)
        except NetworkError as err:
            ids["again"] = True
            say(f"    ! {path.name}: {plain_reason(err)}, so it is looked for by its title later")
            return None
        if meta and (meta.get("doi") or meta.get("arxiv")):
            return fetch_metadata({"doi": meta.get("doi", ""), "arxiv": meta.get("arxiv", ""), "doi_trusted": True}, info) or clean_meta(meta)
        return clean_meta(meta) if meta else None

    def _retry(self, refresh):
        """Identify records given an ID by hand, check old preprints for a published
        version, check published papers still missing their volume or pages (journals
        often register a paper before it is in an issue), and with ``refresh`` re-fetch
        all metadata."""
        self._repair_details()
        todo = []
        for rec in list(self.records):
            if any(f.get("doubt") for f in rec["files"]):
                continue   # asked about on the page first
            if rec.get("imported"):
                continue   # from a .bib file: _look_up_imported does it
            retry = rec.get("state") == "unidentified" and (rec.get("doi") or rec.get("arxiv") or (rec.get("again") and rec["files"]))
            again = refresh and rec.get("state") == "ok" and not rec.get("locked")
            # identified before the metadata repairs of litlib/cleanup.py: fetch once more
            tidy = (rec.get("state") == "ok" and not rec.get("locked") and (rec.get("doi") or rec.get("arxiv"))
                    and (rec.get("meta_v") or 1) < REFETCH_VERSION)
            again = again or tidy or (rec.get("partial") and rec.get("state") == "ok" and not rec.get("locked"))
            age = days_since(rec.get("checked") or rec.get("added"))
            stale = (rec.get("state") == "ok" and not rec.get("published") and not rec.get("locked")
                     and rec.get("arxiv") and age >= RECHECK_DAYS)
            pending = (rec.get("state") == "ok" and volume_pending(rec) and not rec.get("locked")
                       and age >= PENDING_RECHECK_DAYS)
            if retry or again or stale or pending:
                todo.append((rec, retry, again, tidy, stale, pending))
        for n, (rec, retry, again, tidy, stale, pending) in enumerate(todo, 1):
            if State.offline:
                return
            if rec not in self.records:  # merged into another entry meanwhile
                continue
            progress(n, len(todo), "checking papers online")
            if stale and not (retry or again):
                say(f"  checking whether {rec.get('key')} has been published ...")
            elif pending and not (retry or again):
                say(f"  checking whether {rec.get('key')} has its volume and pages yet ...")
            stale = stale or pending
            guessed = rec.get("guessed") or []   # read in the text while offline, not typed
            ids = {"arxiv": rec.get("arxiv", ""), "doi": rec.get("doi", ""),
                   "doi_trusted": rec.get("doi") not in guessed, "arxiv_trusted": rec.get("arxiv") not in guessed,
                   "doi_unsure": bool(rec.get("partial"))}   # half looked up: the DOI may be arXiv's, of another printing
            asked = (ids["arxiv"], ids["doi"])
            info, path = {"text": self._own_text(rec)}, None  # names with accents
            if rec.pop("again", None) and not (ids["arxiv"] or ids["doi"]):   # no service could look for its title
                path = self.pdf_path(rec["files"][0])
                info = read_pdf(path)
                ids = find_ids(rec["files"][0]["name"], info)
            meta = self._try_fetch(ids, info, rec.get("key") or rec.get("title", ""), path)
            if not meta and path and ids.get("again"):
                rec["again"] = True
            if rec not in self.records or (rec.get("locked") and not retry) or \
                    asked != (rec.get("arxiv", ""), rec.get("doi", "")):
                continue  # changed by hand while the services were asked
            if meta and meta.get("partial") and rec.get("state") == "ok":
                continue  # what the library has is no worse; asked again at the next scan
            if not meta:
                rec["arxiv"], rec["doi"] = ids["arxiv"], ids["doi"]   # without those of cited papers
                if stale and not State.offline:
                    rec["checked"] = today()
                if tidy and not State.offline:
                    rec["meta_v"] = CLEANUP_VERSION  # tried once: not again at every scan
                continue
            twin = self._known(meta, but=rec)
            if twin is not None and retry:
                self._absorb(twin, rec)
                continue
            was_published, was_pending = rec.get("published"), volume_pending(rec)
            was_newer = self.version_info(rec)["newer"]
            self._keep_arxiv(rec, meta)
            apply_meta(rec, meta)
            rec.pop("guessed", None)
            rec["checked"] = today()
            note = "  (identified)" if retry else \
                "  (published version found)" if rec["published"] and not was_published else \
                "  (volume and pages added)" if was_pending and not volume_pending(rec) else \
                f"  (arXiv has v{rec['arxiv_latest']})" if self.version_info(rec)["newer"] and not was_newer else ""
            if (retry or again or note) and not (tidy and not (retry or refresh or note)):
                say(f"  ~ updated {rec.get('key') or rec['title'][:60]}{note}")

    def _absorb(self, twin, rec):
        """Merge a record into the one of the same paper; its own key stays reserved."""
        self._merge_notes(twin, rec)
        merge_into(twin, rec)
        self._retire_key(rec.get("key"), rec.get("rekey") or rec, None if rec.get("rekey") else twin)
        self.records.remove(rec)
        if twin.get("state") == "missing" and rec.get("state") != "missing":   # it waited in Removed
            self._keep_entry(twin)
        say(f"  ~ merged into {twin.get('key') or twin['title'][:60]} (same paper)")

    @staticmethod
    def _keep_arxiv(rec, meta):
        """Keep a preprint's arXiv number when its DOI was typed and no search links the two.

        Titles often change on publication; the same authors within two years, or the same
        title, say that the DOI is the preprint's and not another paper's.
        """
        arxiv = (rec.get("rekey") or {}).get("arxiv")
        if arxiv and not meta.get("arxiv") and not rec.get("arxiv") and rec.get("title") and (
                is_match({"title": rec["title"], "authors": rec.get("authors", [])},
                         {"title": meta["title"], "authors": meta["authors"]})
                or (same_authors(rec, meta) and abs((rec.get("year") or 0) - (meta.get("year") or 0)) <= 2)):
            meta.update({"arxiv": arxiv, "arxiv_category": rec.get("arxiv_category", ""),
                         "arxiv_latest": rec.get("arxiv_latest", 0)})
            if not meta.get("abstract"):
                meta["abstract"] = rec.get("abstract", "")

    def _retire_key(self, key, ids, now=None):
        """Keep a key that no longer belongs to any entry from being given to another paper.

        Parameters
        ----------
        key : str
            The key (may be cited in your papers).
        ids : dict
            ``doi`` and ``arxiv`` of the paper it stood for (re-adding that paper gives
            the key back).
        now : dict, optional
            The entry that the key stood for, or was merged into: links in notes lead to it.
        """
        if key:
            self.db.setdefault("retired_keys", {})[key] = {
                "doi": (ids.get("doi") or "").lower(), "arxiv": ids.get("arxiv") or "",
                # typed by hand, without a number, and deleted: known by its title when typed again
                **({"work": _work(ids)} if ids.get("title") and not (now or ids.get("doi") or ids.get("arxiv")) else {}),
                **({"id": now["id"]} if now else {})}

    @staticmethod
    def _stood_for(retired, rec):
        """Whether a retired key (its entry in ``retired_keys``) stood for this paper."""
        doi, arxiv = (rec.get("doi") or "").lower(), rec.get("arxiv") or ""
        return bool(retired.get("id") == rec["id"] or (doi and retired.get("doi") == doi) or (arxiv and retired.get("arxiv") == arxiv)
                    or (retired.get("work") and retired["work"] == _work(rec)))

    def _move_note(self, rec, old_key):
        """Move a paper's notes from the file of ``old_key`` to the file of its key.

        The old file is deleted by the next :meth:`save`: until library.json has the new key,
        it is the one that would be read if the app were stopped.
        """
        old = {"id": rec["id"], "key": old_key}
        old_path, new_path = self.note_path(old), self.note_path(rec)
        if old_path == new_path:
            return
        if not old_path.exists():
            if (rec.get("note_seen") or {}).get("file") == old_path.name:
                rec["note_seen"]["file"] = new_path.name   # still missed, under the new key
            return
        body = self.read_note(old)[0]
        if self._unread(old) or self._read_only(rec):   # it stays, and the page asks about it
            if rec.get("note_seen"):
                rec["note_seen"]["file"] = new_path.name
            return
        mine = self.read_note(rec)[0] if new_path.exists() and new_path not in self._old_notes else ""
        self._old_notes.discard(new_path)
        if body and body not in mine:
            self.write_note(rec, join_notes(mine, body), also=self._note_cache[old_path][2])
        self._old_notes.add(old_path)
        rec.pop("note_seen", None)
        self._see_note(rec)

    def _finalise(self):
        """Assign keys, placeholder summaries and states.

        A key is never given to a different paper: keys of deleted or re-identified
        entries stay reserved (re-adding the same paper gives its key back), and so do
        names of existing notes files.
        """
        retired = self.db.setdefault("retired_keys", {})
        if self.notes_dir.is_dir():   # notes written before the paper had a key, and left behind
            waiting = {p.stem for p in self.notes_dir.glob("_unidentified-*.md")}
            for rec in self.records:
                if rec.get("key") and f"_unidentified-{rec['id']}" in waiting:
                    self._move_note(rec, "")
        taken = {r["key"].lower() for r in self.records if r.get("key")}
        taken |= {k.lower() for k in retired}
        if self.notes_dir.is_dir():
            taken |= {p.stem.lower() for p in self.notes_dir.glob("*.md")}
        for rec in self.records:
            if rec.get("state") == "ok" and rec.get("rekey"):
                old = rec.pop("rekey")
                base = name_token(first_family(rec)) + str(rec.get("year") or "")
                key = rec.get("key") or ""
                if not rec.get("own_key") and key.lower() != base.lower() and not (
                        key[:-1].lower() == base.lower() and key[-1:] in "bcdefghijklmnopqrstuvwxyz"):
                    self._retire_key(key, old)  # it named another paper: keep it reserved
                    rec["key"] = ""
                    rec["_old_key"] = key
            if rec.get("state") == "ok" and not rec.get("key"):
                old_key = rec.pop("_old_key", "")
                back = next((k for k, v in retired.items()
                             if self._stood_for(v, rec)), None)
                if back is not None:
                    del retired[back]
                    rec["key"] = back
                    taken.add(back.lower())
                else:
                    rec["key"] = make_key(rec, taken)
                self._move_note(rec, old_key)
            if rec.get("state") == "ok" and rec.get("summary_source", "auto") == "auto":
                rec["summary"] = auto_summary(rec.get("abstract", ""))
                rec["summary_source"] = "auto"
            if not rec["files"] and rec.get("link_only") and rec.get("state") == "missing":
                rec["state"] = "ok" if rec.get("key") else "unidentified"

    def _caches(self):
        """Make missing first-page images and search text (once per PDF)."""
        for name in ("thumbs", "previews"):  # lower-resolution previews of earlier versions
            old = self.tools / CACHE_DIR / name
            if old.is_dir():
                shutil.rmtree(old, ignore_errors=True)
        todo = {}
        for rec in self.records:
            for f in rec["files"]:
                need_text = (pypdf is not None or pdfium is not None) and \
                    not (self.text_dir / f"{f['sha1']}.txt").exists()
                need_thumb = pdfium is not None and not (self.thumb_dir / f"{f['sha1']}.png").exists() \
                    and not (self.thumb_dir / f"{f['sha1']}.none").exists()
                need_comments = self._comments_unread(f)
                if need_text or need_thumb or need_comments:
                    todo.setdefault(f["sha1"], (f, need_text, need_thumb, need_comments))
        if not todo:
            self._judge_texts()
            self._file_versions()  # PDFs from before versions were read
            return
        say(f"  preparing previews and search text for {len(todo)} file(s)")
        read = {}
        for n, (sha1, (f, need_text, need_thumb, need_comments)) in enumerate(todo.items(), 1):
            progress(n, len(todo), "preparing previews and search text")
            path = self.pdf_path(f)
            if need_text:
                pages = page_texts(path)
                save_text(self.text_dir / f"{sha1}.txt", clean_ws(" ".join(pages)))
                read[sha1] = pages
            if need_thumb and not make_thumbnail(path, self.thumb_dir / f"{sha1}.png"):
                save_text(self.thumb_dir / f"{sha1}.none", "")  # do not retry every run
            if need_comments:
                self._read_comments(f)
        self._judge_texts(read)
        for f in (f for r in self.records for f in r["files"] if f["sha1"] in todo):   # identical copies
            f.update({k: todo[f["sha1"]][0][k] for k in ("marks", "marks_of") if k in todo[f["sha1"]][0]})
        self._fulltext = None
        self._file_versions()

    def _judge_texts(self, read=None):
        """Note which PDFs have no text that can be relied on (``text_trouble``), once per PDF.

        Parameters
        ----------
        read : dict, optional
            SHA-1 -> text of each page, for the PDFs read just now; of others the text kept is used.
        """
        for rec in self.records:
            for f in rec["files"]:
                if f.get("text_of") == f["sha1"]:
                    continue
                try:
                    pages = (read or {}).get(f["sha1"]) or [(self.text_dir / f"{f['sha1']}.txt").read_text(encoding="utf-8")]
                except OSError:
                    continue
                f["text_of"], f["text_trouble"] = f["sha1"], "" if f.get("damaged") or f.get("password") else text_trouble(pages)
                if f["text_trouble"]:
                    say(f"    ! {f['name']}: {TROUBLE[f['text_trouble']]}")
                else:
                    del f["text_trouble"]

    def _rename(self, dry_run):
        """Rename every PDF of an identified paper to its standard name.

        Settings → File names can keep the names you give PDFs yourself (the default) or
        stop renaming. A new library asks once, at its first scan, in the terminal.
        """
        policy = self.db.get("renaming", "keep_mine")
        if policy == "off":
            return
        plan, used = [], {}

        def take(folder, name):
            used.setdefault(folder, set()).add(name.lower())

        def kept(f, rec):  # a name you gave this PDF yourself, a file the page asks about, or a name from before going back to a backup
            return f.get("doubt") or (policy == "keep_mine" and (f.get("own_name") or f.get("named_for") == [rec.get("key"), f["name"]]))

        for rec in self.records:
            for f in rec["files"]:
                if rec.get("state") != "ok" or kept(f, rec):
                    take(f["folder"], f["name"])
        for rec in self.records:
            if rec.get("state") != "ok" or not rec["files"]:
                continue
            stem = file_stem(rec)
            # best copy first (see litlib/library/copies.py); attachments keep their numbers
            copies = {}
            for f in rec["files"]:
                if not is_attachment(f):
                    copies.setdefault(f["folder"], []).append(f)
            count = {}
            for f in order_files(rec["files"]):
                kind = file_kind(f)
                if kept(f, rec):   # the others are named as its copies
                    if kind == "main" and not f.get("doubt"):
                        count[f["folder"]] = count.get(f["folder"], 0) + 1
                    continue
                if kind != "main":  # Key_Short_Title_SI.pdf, then _SI2; _Correction, _Notes, ...
                    i = count.get((f["folder"], kind), 0)
                    count[(f["folder"], kind)] = i + 1
                    suffix = KINDS[kind] + ("" if i == 0 else str(i + 1))
                else:
                    i = count.get(f["folder"], 0)
                    count[f["folder"]] = i + 1
                    here = copies[f["folder"]]
                    suffix = "" if i == 0 else copy_suffix(f, here[0], here, i + 1)
                name, n = f"{stem}{suffix}.pdf", 2
                while name.lower() in used.get(f["folder"], set()):
                    name, n = f"{stem}{suffix}_{n}.pdf", n + 1
                take(f["folder"], name)
                if name != f["name"]:
                    plan.append((f, name))
                elif not dry_run:
                    f["app_name"] = name
        if not plan:
            return
        if self._fresh and "renaming" not in self.db and self.ask_rename and not dry_run:
            answer = self.ask_rename([f"{shown_path(f['folder'], f['name'])}  ->  {shown_path(f['folder'], name)}"
                                      + ("  (damaged)" if f.get("damaged") else "")
                                      for f, name in plan])
            self.db["renaming"] = "off" if answer is False else "keep_mine"
            if answer is False:
                say("  File names are kept as they are (Settings → File names changes this).")
                return
        say(f"\nRenaming {len(plan)} file(s):")
        # Two steps, so that names can be swapped (a -> b while b -> a): first every file to
        # a temporary name, then to its new name. Each temporary name is unique, even for
        # byte-identical copies, and nothing is ever renamed onto an existing file.
        staged = []
        for i, (f, name) in enumerate(plan):
            say(f"  ~ {shown_path(f['folder'], f['name'])} was renamed to {name}" if not dry_run else
                f"    {shown_path(f['folder'], f['name'])}  ->  {shown_path(f['folder'], name)}")
            if dry_run:
                continue
            folder = self.papers / f["folder"]
            tmp = folder / f".renaming_{os.getpid()}_{i}_{f['sha1'][:8]}.pdf"
            try:
                if tmp.exists():
                    raise FileExistsError(f"{tmp.name} is in the way")
                (folder / f["name"]).rename(tmp)
                staged.append((f, name, tmp))
            except OSError as err:
                say(f"    ! could not rename {f['name']} (open elsewhere?): {err}")
        for f, name, tmp in staged:
            target = free_path(tmp.parent, name)
            try:
                tmp.rename(target)
            except OSError as err:
                # give the file its old name back (or the temporary one stays, visible to the next scan)
                say(f"    ! could not rename {f['name']} to {target.name}: {err}")
                back = tmp.parent / f["name"]
                if not back.exists():
                    try:
                        tmp.rename(back)
                    except OSError:
                        f["name"] = tmp.name
                else:
                    f["name"] = tmp.name
                continue
            renamed(f, target.name)
            f["app_name"] = target.name
            f.pop("own_name", None)
            f["mtime"] = int(target.stat().st_mtime)

    def scan(self, refresh=False, rename=True, dry_run=False, summarize=False):
        """Bring the database in line with the folder.

        Parameters
        ----------
        refresh : bool
            Re-fetch metadata of every unlocked paper.
        rename : bool
            Rename PDFs to the standard names.
        dry_run : bool
            Report only; change nothing on disk.
        summarize : bool
            Replace placeholder summaries using the Anthropic API.
        """
        with self.lock:
            State.offline = State.offline_requested
            self._fresh = not self.records  # a new library: its first scan asks before renaming
            self.dry = dry_run
            if self.conflicts and not dry_run:
                notice(self.conflicts)
                self.conflicts = ""
            if self.rescued:
                notice(self.rescued)
                self.rescued = "" if not dry_run else self.rescued
            self._gather_strays(dry_run)
            self._outside = None
            for name, n in self.outside():
                say(f"  Note: {n} PDF(s) in {name}/ are outside {PAPERS_DIR}/, so not in the library; "
                    f"move them into {PAPERS_DIR}/ to add them.")
            before = {r["id"]: [(f["sha1"], f["folder"], f["name"]) for f in r["files"]] for r in self.records}
            new = self._match(self._walk())
            self._identify(new)
            self.changes = None if self._fresh else self._count_changes(before)
            if new and not dry_run:
                self.db["scanned"] = True  # from now on, PDFs found are new papers
            for rec in self.records:   # perhaps this version can read it, or it only needs a password
                for f in rec["files"]:
                    if f.get("damaged") == UNREADABLE:
                        self._reread(rec, f)
            self._retry(refresh)
            self._look_up_imported()
            self._finalise()
            if summarize and not dry_run:
                self.summarize("placeholders")
            self._find_supplements()
            self._order_copies()
            if rename:
                self._rename(dry_run)
            if not dry_run:
                for rec in self.records:
                    self._see_note(rec)
                self._caches()
                self._check_versions()
                self._check_new()
                self.save()
            self._fulltext = None
            if self.serving:
                self.warm_up()

    def quick_sync(self):
        """Re-read the folder without identifying new PDFs or renaming (fast)."""
        with self.lock:
            new = self._match(self._walk())
            if new:
                say(f"  {len(new)} new PDF(s) found: press Rescan to add them")
            self._finalise()
            self._order_copies()
