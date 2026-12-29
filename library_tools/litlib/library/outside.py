"""Changes made outside the app that it does not decide by itself.

Adding, moving, renaming, deleting and annotating PDFs, and editing notes, are followed (see
:mod:`scanning`, :mod:`edits` and :mod:`notes`). What could mean two things is asked on the page
instead; until the answer, the app does not rename, merge or write over the files concerned:

* a PDF whose content is now another paper's, an older version or damaged (``doubt`` in its
  file entry);
* a notes file that is gone (``note_seen`` in the record says that there was one);
* a second notes file of one paper (OneDrive's conflict copy, or a copy made by hand).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from functools import lru_cache
from pathlib import Path

from ..files import free_path
from ..pdfs import count_annotations, find_ids, pdf_comments, read_pdf, usable_title
from ..settings import DB_NAME, PAPERS_DIR, say, today
from ..text import clean_ws, first_family, fold_for_search, pieces, title_in_text
from .attaching import _squashed
from .backups import compared
from .notes import decode_note, header_lines, join_notes, note_body

LEAST_TEXT = 200   # letters needed to compare two texts
PAST_VERSIONS = 50   # earlier contents remembered for each file


def shared_text(a, b):
    """How much of two opening texts is the same.

    Parameters
    ----------
    a, b : str
        Opening texts of two PDFs.

    Returns
    -------
    float or None
        Share of the shorter text's 8-letter pieces found in the other one (0 to 1); None if
        one of them has too little text to tell (e.g. a scan of a printed paper).
    """
    a, b = _squashed(a), _squashed(b)
    if min(len(a), len(b)) < LEAST_TEXT:
        return None
    sa, sb = pieces(a), pieces(b)
    return len(sa & sb) / min(len(sa), len(sb))


def _headline(info):
    """What a PDF calls itself: its own title, or its first line with some words in it."""
    lines = [clean_ws(line) for line in (info.get("text") or "").splitlines()]
    first = next((line for line in lines if len(re.findall(r"[^\W\d_]{3,}", line)) >= 3), "")
    return (usable_title(info.get("title")) or first)[:140]


def _mark(body):
    """Short fingerprint of a note's text."""
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:12]


@lru_cache(maxsize=8)
def _papers_in(path, changed, size):
    """See :meth:`OutsideMixin._about_database`; read once per change
    (the size too: Windows gives two quick changes the same time)."""
    papers = sum(r.get("state") != "missing" for r in json.loads(path.read_text(encoding="utf-8")).get("papers") or [])   # as the page counts them
    return f"{papers} paper{'s' * (papers != 1)}, saved {time.strftime('%d %b %Y, %H:%M', time.localtime(changed / 1e9))}"


class OutsideMixin:
    """Part of :class:`Library`: questions about changes made outside the app."""

    changes = None        # what the last scan found changed outside the app, by kind
    _notes_gone = frozenset()

    # --- PDFs ------------------------------------------------------------------------
    @staticmethod
    def _remember_version(f, sha1):
        """Keep the hashes of a file's earlier contents, to know an older version when it comes back."""
        if sha1:
            f["past"] = [s for s in f.get("past", []) if s != sha1][-(PAST_VERSIONS - 1):] + [sha1]

    def _question_pdf(self, rec, f, old, known=False, like=None):
        """Note in a changed file's entry whether its new content is in doubt.

        Parameters
        ----------
        rec : dict
            Its paper.
        f : dict
            Its entry, already with the new ``sha1`` and ``size``.
        old : dict
            Its entry before the change.
        known : bool
            Whether the paper has another PDF with this content: then only lost highlights count.
        like : dict, optional
            The paper of the library whose PDF has this content.
        """
        was = (old.get("doubt") or {}).get("was") or \
            {k: v for k, v in old.items() if k not in ("doubt", "removed_on")}
        f.pop("doubt", None)
        if f["sha1"] == was["sha1"]:
            return   # the right file is back
        path = self.pdf_path(f)
        original = old.get("original")
        try:
            with open(path, "rb") as fh:
                head = hashlib.sha1(fh.read(original["size"])).hexdigest() if original else ""
        except OSError:
            return
        info = read_pdf(path)
        doubt = None
        if info.get("damaged"):
            if not was.get("damaged"):
                f["damaged"] = info["damaged"]
                doubt = {"why": "damaged"}
        elif info["password"]:   # nothing can be told of it
            f["password"] = True
        else:
            lost = self._marks_lost(path, f, was, f["sha1"] in old.get("past", []) or bool(
                # seen before; or shorter, while the app only adds to the end of the file
                original and f["size"] < (old.get("size") or 0) and head == original["sha1"]))
            if not known and not self._fits(rec, info, self._cached_text(was)):
                like = like or next((r for r in self.records if r is not rec and self._names(r, info)), None)
                doubt = {"why": "other", "now": _headline(info), **({"like": like["id"]} if like else {}), **({"lost": True} if lost else {})}
            elif lost:
                doubt = {"why": "older"}
        if doubt:
            f["doubt"] = {**doubt, "was": was}
            say(f"    ! {f['name']}: " + {
                "damaged": "the new file is damaged",
                "older": "an older version, without the latest highlights",
                "other": "this looks like another paper"}[doubt["why"]] + ". The page asks what to do.")

    @staticmethod
    def _names(rec, info):
        """Whether a PDF's first pages carry a paper's title or number."""
        text = info.get("text") or ""
        ids = find_ids("", info)
        doi, arxiv = (rec.get("doi") or "").lower(), rec.get("arxiv") or ""
        if arxiv and ids.get("arxiv") and ids.get("arxiv_trusted", True) and ids["arxiv"] != arxiv:
            return False   # it has the number of another paper, whatever words their titles share
        title = rec.get("title", "")
        named = title_in_text(title, text)
        if named and len(_squashed(title)) < 30:   # "Quantum simulation" is also a phrase
            named = fold_for_search(first_family(rec)) in fold_for_search(text[:4000])
        return named or bool(
            (doi and (ids.get("doi") or "").lower() == doi) or (arxiv and ids.get("arxiv") == arxiv and ids.get("arxiv_trusted", True)))

    def _fits(self, rec, info, before):
        """Whether a changed PDF is still the same paper (also if nothing can be told)."""
        text = info.get("text") or ""
        if len(_squashed(text)) < LEAST_TEXT or self._names(rec, info):
            return True
        shared = shared_text(before, text)
        if shared is None:   # the old one had no text: only the title could tell
            return rec.get("state") == "unidentified"
        return shared >= 0.3

    def answer_pdf(self, rid, folder, name, answer):
        """Do what the person decided about a PDF in doubt.

        Parameters
        ----------
        rid : str
            Record id of the paper it is filed under.
        folder, name : str
            The file.
        answer : str
            "keep": it belongs to this paper. "other": it is another paper; it gets an entry of
            its own (or joins the paper it looks like), and this paper's PDF counts as gone. "new":
            the same, but it is not the paper it looks like either.

        Returns
        -------
        dict
            ``key`` and ``title`` of the paper the file is with now.
        """
        if answer not in ("keep", "other", "new"):
            raise ValueError("unknown answer")
        with self.lock:
            rec = self.find(rid)
            f = next((g for g in rec["files"] if g["folder"] == folder and g["name"] == name and g.get("doubt")), None)
            if f is None:
                raise ValueError("That file has changed meanwhile. Press Rescan folder to see how it is now.")
            doubt = f.pop("doubt")
            if answer != "keep":
                rec["files"].remove(f)
                rec.setdefault("removed_files", []).append({**doubt["was"], "removed_on": today()})
                like = next((r for r in self.records if r["id"] == doubt.get("like") and answer == "other"), None)
                if like is not None:
                    ids = find_ids("", read_pdf(self.papers / folder / name))
                    like["files"].append({**{k: f[k] for k in ("folder", "name", "sha1", "size", "mtime")},
                                          "version": ids.get("version", "unknown"), "original_name": name})
            else:
                self._rename(False)
                self._caches()
                self.save()
        if answer != "keep":
            self.scan()   # finds the file anew: identified, named and listed like any other
        with self.lock:
            now = next((r for r in self.records if any(g["sha1"] == f["sha1"] for g in r["files"])), rec)
            if now.get("state") == "unidentified" and now["title"] == Path(name).stem and doubt.get("now"):
                now["title"] = doubt["now"]   # its file name is the other paper's
                self.save()
            return {"key": now.get("key", ""), "title": now.get("title", "")}

    # --- notes -----------------------------------------------------------------------
    def _see_note(self, rec):
        """Remember that a paper has a notes file, to notice when it is gone."""
        path = self.note_path(rec)
        body, version = self.read_note(rec)
        if version and body:
            rec["note_seen"] = {"file": path.name, "mark": _mark(body)}
        elif version and path in self._note_cache:   # emptied: nothing to miss
            rec.pop("note_seen", None)

    def _marks_lost(self, path, f, was, earlier):
        """Whether highlights or comments were lost when a PDF was replaced.

        Parameters
        ----------
        path : Path
            The file now in the folder.
        f, was : dict
            Its entry, and the entry before the change.
        earlier : bool
            Whether the new file is known to be an earlier version of it.

        Returns
        -------
        bool
            True if an earlier version has fewer marks than there were, or as many with other
            words. Another file has to lose all of them, or two or more: a single one was more
            likely deleted in another program.
        """
        if was.get("marks_of") != was.get("sha1"):   # not counted yet
            return earlier
        before, now = was.get("marks", 0), count_annotations(path)
        if now != before:
            return now < before and (earlier or now == 0 or before - now > 1)
        try:
            words = (self.comment_dir / f"{was['sha1']}.txt").read_text(encoding="utf-8")
        except OSError:
            return earlier and before > 0
        return earlier and words != pdf_comments(path)

    def _spare_notes(self):
        """Notes files that are not the notes of any paper.

        Returns
        -------
        list of tuple
            ``(name, the paper its header names, fingerprint of its text)``, newest first.
        """
        if not self.notes_dir.is_dir():
            return []
        own = {self.note_path(r).name.lower() for r in self.records} | {p.name.lower() for p in self._old_notes}
        out = []
        for path in self.notes_dir.glob("*.md"):
            if path.name.lower() in own:
                continue
            try:
                stamp = path.stat().st_mtime
                text = decode_note(path.read_bytes()).replace("\r\n", "\n")
            except OSError:
                continue
            m = re.match(r"---\npaper: (.+)\n", text)
            if note_body(text).strip():
                out.append((stamp, path.name, m.group(1).strip() if m else "", _mark(note_body(text))))
        return [t[1:] for t in sorted(out, reverse=True)]

    def _note_questions(self):
        """Papers whose notes file is gone, and second notes files of a paper."""
        def missing():
            return {r["id"] for r in self.records if (r.get("note_seen") or {}).get("file") == self.note_path(r).name
                    and not self.note_path(r).exists()}
        gone = missing()
        if gone - self._notes_gone:   # an editor replaces a file by deleting it first: look again
            time.sleep(0.3)
            gone = missing()
        self._notes_gone = gone
        left, out, used = self.db.get("notes_left") or [], [], set()
        spare = self._spare_notes()
        for rec in self.records:
            if rec["id"] in gone:
                names = (rec.get("key") or rec["id"], rec["id"])
                found = next((n for n, paper, mark in spare if n not in used
                              and (paper in names or mark == rec["note_seen"]["mark"])), "")
                used.add(found)
                out.append((rec, "gone", found))
        def named(name):
            """The key that a file without the app's header starts with ("Kitaev2003 (conflicted copy).md")."""
            fits = [r["key"] for r in self.records if r.get("key") and re.match(re.escape(r["key"]) + r"[^A-Za-z0-9]", name[:-3] + " ", re.I)]
            return max(fits, key=len, default="")
        for name, paper, _ in spare:
            paper = paper or named(name)
            rec = next((r for r in self.records if paper and paper in (r.get("key"), r["id"])), None)
            if rec is not None and name not in used and name not in left:
                out.append((rec, "second", name))
        return out

    def answer_note(self, rid, name, answer):
        """Do what the person decided about a notes file.

        Parameters
        ----------
        rid : str
            Record id.
        name : str
            The notes file found ("" if none).
        answer : str
            "join": it holds this paper's notes; it gets its old name back, or its text is added
            to the notes there are now (the file then goes to the trash folder).
            "leave": leave the file alone and do not ask about it again. "gone": the notes were
            deleted on purpose.
        """
        with self.lock:
            rec = self.find(rid)
            if answer == "gone":
                rec.pop("note_seen", None)
            elif answer in ("join", "leave"):
                if name not in [n for n, _, _ in self._spare_notes()]:
                    raise ValueError(f"{name} is no longer in the notes folder.")
                if answer == "leave":
                    self.db.setdefault("notes_left", []).append(name)
                    if not self.note_path(rec).exists():
                        rec.pop("note_seen", None)
                else:
                    self._join_note(rec, self.notes_dir / name)
            else:
                raise ValueError("unknown answer")
            self.save()

    def _join_note(self, rec, path):
        """Make a notes file the paper's own, or add its text to the paper's notes."""
        target = self.note_path(rec)
        if not target.exists():
            path.rename(target)
            self._see_note(rec)
            return
        mine, version = self.read_note(rec)
        text = decode_note(path.read_bytes()).replace("\r\n", "\n")
        body = note_body(text)
        if body not in mine:
            if "```" not in body:   # what both have is not written twice
                known = {p.strip() for p in re.split(r"\n\s*\n", mine)}
                left = [p for p in re.split(r"\n\s*\n", body) if p.strip() not in known]
                if "$$" not in body and "\\begin" not in body:   # nor single lines of a paragraph that was changed
                    lines = {s.strip() for s in mine.split("\n")}
                    left = ["\n".join(s for s in p.split("\n") if s.strip() not in lines) for p in left]
                body = "\n\n".join(p for p in left if p.strip())
            self.write_note(rec, join_notes(mine, body), version, also=header_lines(text))
        self.trash_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(free_path(self.trash_dir, f"notes_{path.name}", ".md")))

    # --- for the page ----------------------------------------------------------------
    def questions(self):
        """What the page asks about changes made outside the app.

        Returns
        -------
        list of dict
            ``kind`` ("pdf", "note" or "database"), ``why``, ``id``, ``paper`` (its key or
            title), ``file`` and what else the question needs.
        """
        name = lambda r: r.get("key") or r.get("title", "")[:80]  # noqa: E731
        out = []
        for rec in self.records:
            for f in rec["files"]:
                d = f.get("doubt")
                if d:
                    like = next((r for r in self.records if r["id"] == d.get("like")), None)
                    out.append({"kind": "pdf", "why": d["why"], "id": rec["id"], "paper": name(rec),
                                "title": rec.get("title", ""), "folder": f["folder"], "name": f["name"],
                                "file": "/".join(filter(None, (PAPERS_DIR, f["folder"], f["name"]))),
                                "now": d.get("now", ""), "lost": bool(d.get("lost")), "like": name(like) if like else ""})
        for rec, why, found in self._note_questions():
            out.append({"kind": "note", "why": why, "id": rec["id"], "paper": name(rec), "title": rec.get("title", ""),
                        "file": f"{self.notes_dir.name}/{self.note_path(rec).name}", "found": found})
        for path in sorted(self.tools.glob("library*.json")):
            if path.name != DB_NAME and path.is_file():
                out.append({"kind": "database", "why": "conflict", "id": "", "paper": "", "title": "",
                            "file": f"{self.tools.name}/{path.name}", "now": self._about_database(self.db_path),
                            "other": self._about_database(path) + self._against(path)})
        return out

    def _against(self, path):
        """In a few words, what another library.json has that this one has not, and the other way round."""
        try:
            then = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["papers"]}
        except (OSError, ValueError, KeyError, TypeError):
            return ""
        d = compared(then, {r["id"]: r for r in self.records})
        names = lambda k: ", ".join(d["names"][k]) + ("..." if d[k] > len(d["names"][k]) else "")  # noqa: E731
        return "".join(f"; {words}: {names(k)}" for k, words in (("gone", "only there"), ("newer", "not there"),
                                                                 ("changed", "with other details, topics or status there")) if d[k])

    @staticmethod
    def _about_database(path):
        """How many papers a library.json has and when it was written, to tell two copies apart."""
        try:
            st = path.stat()
            return _papers_in(path, st.st_mtime_ns, st.st_size)
        except (OSError, ValueError, AttributeError):
            return "cannot be read"

    def _count_changes(self, before):
        """What changed outside the app since the last scan.

        Parameters
        ----------
        before : dict
            ``{record id: [(sha1, folder, name)]}`` from before the scan.

        Returns
        -------
        dict
            Number of PDFs ``new``, ``moved`` (or renamed), ``changed``, ``gone`` and ``back``.
        """
        n = dict.fromkeys(("new", "moved", "changed", "gone", "back"), 0)
        for rec in self.records:
            old, now = before.get(rec["id"]), {(f["sha1"], f["folder"], f["name"]) for f in rec["files"]}
            if old is None:
                n["new"] += len(now)
                continue
            old, had = set(old), len(old)
            left, came = old - now, now - old
            past = {f["sha1"]: f.get("past", []) for f in rec["files"]}
            # changed in place; moved; moved and changed at once
            for same in (lambda a, b: a[1:] == b[1:], lambda a, b: a[0] == b[0], lambda a, b, past=past: a[0] in past[b[0]]):
                for a in sorted(left):
                    b = next((b for b in sorted(came) if same(a, b)), None)
                    if b:
                        n["changed" if a[1:] == b[1:] else "moved"] += 1
                        left.discard(a)
                        came.discard(b)
            n["gone"] += len(left)
            n["new" if had else "back"] += len(came)
        return {k: v for k, v in n.items() if v}

    def seen_changes(self):
        """The page has shown the last scan's changes: do not show them again."""
        self.changes = None
