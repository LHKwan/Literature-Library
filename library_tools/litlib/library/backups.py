"""Going back to an earlier copy of library.json from the app."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json

from ..files import save_text
from ..settings import NOTES_DIR, notice, say
from ..text import similarity
from .database import BACKUP_FILE
from .notes import decode_note, header_lines, join_notes

_YOURS = ("key", "title", "authors", "year", "journal", "volume", "pages", "doi", "arxiv", "tags", "projects", "reading_status",
          "starred", "summary")   # what is compared, of a backup and the present state
_FIELDS = {**dict.fromkeys(_YOURS, "details"), "key": "key", "tags": "topics", "projects": "projects", "reading_status": "reading status",
           "starred": "star", "summary": "summary"}   # in the words of the page


def compared(then, here):
    """How another state of the library differs from the present one.

    Parameters
    ----------
    then, here : dict
        Records by id.

    Returns
    -------
    dict
        ``gone`` (papers only in the other state), ``newer`` (only here), ``changed`` (with other details, topics or status):
        how many; ``names``, with a few keys of each; and ``fields``, what differs in those changed, in words.
    """
    number = lambda r: (r.get("doi") or r.get("arxiv") or "").lower()  # noqa: E731
    known = {number(r): i for i, r in here.items() if number(r)}   # added on two computers, a paper has two ids
    then = {i if i in here or known.get(number(r), i) in then else known[number(r)]: r for i, r in then.items()}
    other = {"gone": [then[i] for i in then if i not in here], "newer": [here[i] for i in here if i not in then],
             "changed": [here[i] for i in here if i in then and any((then[i].get(k) or "") != (here[i].get(k) or "") for k in _YOURS)]}
    fields = {word for i in here if i in then for k, word in _FIELDS.items() if (then[i].get(k) or "") != (here[i].get(k) or "")}
    return {**{k: len(v) for k, v in other.items()}, "fields": sorted(fields),
            "names": {k: [r.get("key") or r.get("title", "")[:40] for r in v[:4]] for k, v in other.items()}}


def text_hash(text):
    """SHA-1 of a text, without the space around it."""
    return hashlib.sha1(text.strip().encode("utf-8", "replace")).hexdigest()


class BackupMixin:
    """Part of :class:`Library`: the list of backups, and restoring one."""

    def backups(self):
        """The backups of library.json, newest first.

        Returns
        -------
        list of dict
            ``name``, ``date`` (ISO, local time), ``papers`` (how many it holds; None if
            the file cannot be read) and, compared with now, ``gone`` (papers it has that are not in the
            library now), ``newer`` (the other way round) and ``changed`` (those with other details or topics), with ``names`` of some;
            ``same`` if it is library.json as it is now, ``left`` if it is the state before someone went back.
        """
        here = {r["id"]: r for r in self.shown()}
        now = self.db_path.read_bytes() if self.db_path.exists() else b""
        out = []
        for path in sorted(self.backup_dir.glob("library_*.json"), reverse=True):
            m = BACKUP_FILE.fullmatch(path.name)
            if not m:
                continue
            try:
                then = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["papers"] if r.get("state") != "missing"}
                papers = {"papers": len(then), **compared(then, here)}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                papers = {"papers": None}
            papers["same"], papers["left"] = path.read_bytes() == now, path.name in (self.db.get("left") or [])
            date = _dt.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
            out.append({"name": path.name, "date": date.isoformat(), **papers})
        return out

    def restore_backup(self, name):
        """Go back to a backup of library.json; the present one is backed up first.

        PDFs and notes are files of their own and are not touched. Papers added since the backup
        whose PDF is here stay as they are, with key, details and topics. What the app knows about the PDFs' names
        (which ones you chose yourself) is kept from the present state, so no later scan
        takes them for names to replace; so is where your annotations start in a PDF, so
        that they can still be removed.

        Parameters
        ----------
        name : str
            File name of the backup (see :meth:`backups`).

        Raises
        ------
        ValueError
            If there is no such backup or it is damaged (nothing is changed then).
        """
        path = self.backup_dir / str(name)
        if not BACKUP_FILE.fullmatch(str(name)) or not path.is_file():
            raise ValueError("That backup is no longer there.")
        with self.lock:
            try:
                db = self._read_db(path.read_text(encoding="utf-8"))
            except (ValueError, AttributeError, TypeError) as err:
                raise ValueError(f"That backup is damaged ({err}): nothing was changed. "
                                 "Choose another one.") from None
            if self.db_path.exists():
                left = self._backup(self.db_path.read_text(encoding="utf-8"), force=True)
                db["left"] = [*(self.db.get("left") or []), left][-20:]   # the states left by going back, to find them again
            self.quick_sync()   # names given outside the app since the last scan
            names = {(f["sha1"], f["folder"], f["name"]): f for r in self.records for f in r["files"]}
            notes = {r["id"]: (self.note_path(r), self.read_note(r)[0]) for r in self.records
                     if self.note_path(r).exists()}
            ids = {r["id"] for r in self.records}
            noted = {r["id"]: r["noted"] for r in self.records if r.get("noted")}
            files = {r["id"]: r["files"] for r in self.records if r["files"]}
            # A PDF that only went to another entry because of an earlier going back returns to its own.
            holds = {(r["id"], f["sha1"]) for r in db["papers"] for f in r["files"]}
            lent = {sha1: way for sha1, way in (self.db.get("lent") or {}).items() if (way[0], sha1) in holds}
            files = {rid: kept for rid, own in files.items()
                     if (kept := [f for f in own if lent.get(f["sha1"], ["", ""])[1] != rid])}
            trash, names_by_content = self.db["trash"], {
                f["sha1"]: {k: f[k] for k in ("app_name", "own_name", "original") if k in f}
                for r in self.records for f in r["files"]}
            # the PDFs were not touched: each stays with the entry that has it now (it may have been
            # annotated or renamed since), if that entry was there already
            emptied_before = {r["id"] for r in db["papers"] if not r["files"]}
            taken = {(f["sha1"], f["folder"], f["name"]) for r in db["papers"] for f in files.get(r["id"], [])}
            for rec in db["papers"]:
                if rec["id"] in files and rec.get("state") == "missing":
                    rec["state"] = self.find(rec["id"])["state"]
                rec["files"] = files.get(rec["id"]) or [
                    f for f in rec["files"] if (f["sha1"], f["folder"], f["name"]) not in taken]
            own = {f["sha1"] for r in self.records if r["id"] not in {p["id"] for p in db["papers"]} for f in r["files"]}
            for rec in db["papers"]:   # you have said since then that the PDF in question is of another paper
                rec["files"] = [f for f in rec["files"] if not (f.get("doubt") and f["sha1"] in own)]
            # attached to a paper since then: no entry of its own that has lost its PDF
            here = {r["id"] for r in self.records}
            db["papers"] = [r for r in db["papers"] if r["id"] in here or r["files"] or r.get("state") != "unidentified"
                            or r["tags"] or r["projects"] or r.get("link_only") or r["id"] in emptied_before]
            added, joined, left = self._added_since(db)
            db["lent"] = {f["sha1"]: [rid, twin["id"]] for rid, twin in joined.items() for f in files.get(rid, [])}
            for rid, twin in joined.items():
                twin["files"] += [f for f in files.get(rid, []) if f["sha1"] not in {g["sha1"] for g in twin["files"]}]
                if twin["files"] and twin.get("state") == "missing":
                    twin["state"] = self.find(rid)["state"]
            db["papers"] += added
            notes, apart = self._own_notes(notes, {r["id"] for r in db["papers"]})
            self.db = db
            listed = {t["file"] for t in db["trash"]}   # what is in the trash now can still be restored
            db["trash"] += [t for t in trash if t["file"] not in listed and (self.trash_dir / t["file"]).exists()]
            db["known_names"] = {sha1: names for sha1, names in names_by_content.items() if names}
            for rec in self.records:
                rec.pop("note_seen", None)   # seen anew: notes deleted since are not missed
                if rec["id"] in noted:   # the notes stay as they are, so what was copied into them too
                    rec["noted"] = self._join_noted(rec.get("noted") or [], noted[rec["id"]])
            others = {p: self._note_text(p) for r in self.records if (p := self.note_path(r)) != notes.get(r["id"], ("",))[0] and p.exists()}
            self._notes_follow(notes, {path for path in apart.values() if path})
            for rec in self.records:
                if rec["id"] in apart and self.note_path(rec) == notes[rec["id"]][0]:
                    self.write_note(rec, notes[rec["id"]][1])
            for rid, rec in joined.items():   # their files stay too, for going forward again
                body, mine = notes.get(rid, ("", ""))[1], self.read_note(rec)[0]
                if body and body not in mine:
                    self.write_note(rec, join_notes(mine, body))
            self.db["notes_joined"] = {}
            for rec in self.records:
                own_text, now = notes.get(rec["id"], ("", ""))[1], self.read_note(rec)[0]
                if rec["id"] in ids and now.strip() != own_text.strip():
                    self.db["notes_joined"][rec["id"]] = {
                        "own": own_text, "both": text_hash(now), "other": others.get(self.note_path(rec)),
                        "papers": [rid for rid, twin in joined.items() if twin is rec]}
            if left:
                notice(f"Not in the library of then, and without a PDF, so no longer in the list: {', '.join(left[:8])}"
                       f"{f' and {len(left) - 8} more' if len(left) > 8 else ''}. The newest backup has them, and their notes stay in {NOTES_DIR}/.")
            self._fulltext = None
            say(f"  ~ went back to the backup {name}")
            self.quick_sync()
            for rec, f in ((r, f) for r in self.records for f in r["files"]):
                f["named_for"] = [rec.get("key", ""), f["name"]]   # no PDF is renamed because the key of then was another one
                now = names.get((f["sha1"], f["folder"], f["name"]))
                for field in ("app_name", "own_name", "original") if now else ():
                    f.pop(field, None)
                    if field in now:
                        f[field] = now[field]
            binned = {t.get("record") for t in self.db["trash"]}
            waiting = [r.get("key") or r["title"][:60] for r in self.records if r.get("state") == "missing" and r["id"] in binned]
            if waiting:
                notice(f"The PDFs of {', '.join(waiting[:5])}{f' and {len(waiting) - 5} more' if len(waiting) > 5 else ''} are in the trash: "
                       "the Removed tab puts them back.")
            self.save()
            # if library.json gets lost, the newest backup is what you went back to, not what you left
            self._backup(self.db_path.read_text(encoding="utf-8"), force=True)

    @staticmethod
    def _note_text(path):
        """A whole notes file as text, with its header."""
        return decode_note(path.read_bytes()).replace("\r\n", "\n")

    def _own_notes(self, notes, ids):
        """Take notes apart that an earlier going back has joined, if nobody has changed them since.

        An entry of a backup finds under its key of then what is now another paper's notes, or
        gets those of a paper that is not in the backup. Going forward again undoes that.

        Parameters
        ----------
        notes : dict
            ``{record id: (note file, notes)}`` of now.
        ids : set of str
            The papers of the backup.

        Returns
        -------
        notes : dict
            The same, with only their own notes for the papers taken apart.
        apart : dict
            ``{record id: note file that has the other paper's text again, or None}``.
        """
        notes, apart = dict(notes), {}
        for rid, was in (self.db.get("notes_joined") or {}).items():
            path, body = notes.get(rid, (None, ""))
            if path is None or rid not in ids or text_hash(body) != was["both"] or not set(was["papers"]) <= ids \
                    or header_lines(self._note_text(path)):
                continue
            notes[rid], apart[rid] = (path, was["own"]), None
            if was["other"] is not None:
                save_text(path, was["other"])
                apart[rid] = path
        return notes, apart

    @staticmethod
    def _only_the_key(rec, twin):
        """Whether two entries are different papers that had the same key at different times."""
        same = any(rec.get(k) and rec[k].lower() == (twin.get(k) or "").lower() for k in ("doi", "arxiv"))
        same = same or {f["sha1"] for f in rec["files"]} & {f["sha1"] for f in twin["files"]}
        return not same and rec.get("state") == twin.get("state") == "ok" and similarity(rec["title"], twin["title"]) < 0.6

    def _added_since(self, db):
        """The papers of now that a backup does not have.

        Returns
        -------
        added : list of dict
            Those that stay: their PDF is here, and the backup has it under no other entry.
        joined : dict
            ``{id: entry of then}`` for those that the backup has under another entry.
        left : list of str
            The keys of the others, which have no PDF.
        """
        there = {r["id"] for r in db["papers"]}
        then = {}   # by content of a PDF, number and key
        for r in db["papers"]:
            for mark in [*(f["sha1"] for f in r["files"]), *((k, r[k].lower()) for k in ("doi", "arxiv", "key") if r.get(k))]:
                then.setdefault(mark, r)
        added, joined, left = [], {}, []
        for rec in self.records:
            if rec["id"] in there or rec.get("state") == "missing":
                continue
            twin = next((then[m] for m in [*(f["sha1"] for f in rec["files"]), *((k, (rec.get(k) or "").lower()) for k in ("doi", "arxiv", "key"))]
                         if m in then), None)
            if twin is not None and self._only_the_key(rec, twin):
                if rec["files"]:
                    notice(f"{rec['key']} was the key of another paper then, so “{rec['title'][:60]}” gets a new one.")
                    rec["key"] = ""
                    rec.pop("own_key", None)
                twin = None
            if twin is not None:   # its PDF goes back to the entry of then
                joined[rec["id"]] = twin
            elif rec["files"]:
                added.append(rec)
            else:
                left.append(rec.get("key") or rec["title"][:60])
        return added, joined, left
