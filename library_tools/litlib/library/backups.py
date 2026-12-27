"""Going back to an earlier copy of library.json from the app."""
from __future__ import annotations

import datetime as _dt
import json

from ..settings import NOTES_DIR, notice, say
from .database import BACKUP_FILE
from .notes import join_notes

_YOURS = ("key", "title", "authors", "year", "journal", "volume", "pages", "doi", "arxiv", "tags", "projects", "reading_status",
          "starred", "summary")   # what is compared, of a backup and the present state


class BackupMixin:
    """Part of :class:`Library`: the list of backups, and restoring one."""

    def backups(self):
        """The backups of library.json, newest first.

        Returns
        -------
        list of dict
            ``name``, ``date`` (ISO, local time), ``papers`` (how many it holds; None if
            the file cannot be read) and, compared with now, ``gone`` (papers it has that are not in the
            library now), ``newer`` (the other way round) and ``changed`` (those with other details or topics).
        """
        here = {r["id"]: r for r in self.shown()}
        out = []
        for path in sorted(self.backup_dir.glob("library_*.json"), reverse=True):
            m = BACKUP_FILE.fullmatch(path.name)
            if not m:
                continue
            try:
                then = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["papers"] if r.get("state") != "missing"}
                papers = {"papers": len(then), "gone": len(then.keys() - here.keys()), "newer": len(here.keys() - then.keys()),
                          "changed": sum(any((then[i].get(k) or "") != (here[i].get(k) or "") for k in _YOURS) for i in then.keys() & here.keys())}
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                papers = {"papers": None}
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
                self._backup(self.db_path.read_text(encoding="utf-8"), force=True)
            self.quick_sync()   # names given outside the app since the last scan
            names = {(f["sha1"], f["folder"], f["name"]): f for r in self.records for f in r["files"]}
            notes = {r["id"]: (self.note_path(r), self.read_note(r)[0]) for r in self.records
                     if self.note_path(r).exists()}
            noted = {r["id"]: r["noted"] for r in self.records if r.get("noted")}
            files = {r["id"]: r["files"] for r in self.records if r["files"]}
            trash, names_by_content = self.db["trash"], {
                f["sha1"]: {k: f[k] for k in ("app_name", "own_name", "original") if k in f}
                for r in self.records for f in r["files"]}
            # the PDFs were not touched: each stays with the entry that has it now (it may have been
            # annotated or renamed since), if that entry was there already
            taken = {(f["sha1"], f["folder"], f["name"]) for r in db["papers"] for f in files.get(r["id"], [])}
            for rec in db["papers"]:
                if rec["id"] in files and rec.get("state") == "missing":
                    rec["state"] = self.find(rec["id"])["state"]
                rec["files"] = files.get(rec["id"]) or [
                    f for f in rec["files"] if (f["sha1"], f["folder"], f["name"]) not in taken]
            own = {f["sha1"] for r in self.records if r["id"] not in {p["id"] for p in db["papers"]} for f in r["files"]}
            for rec in db["papers"]:   # you have said since then that the PDF in question is of another paper
                rec["files"] = [f for f in rec["files"] if not (f.get("doubt") and f["sha1"] in own)]
            added, joined, left = self._added_since(db)
            db["papers"] += added
            self.db = db
            listed = {t["file"] for t in db["trash"]}   # what is in the trash now can still be restored
            db["trash"] += [t for t in trash if t["file"] not in listed and (self.trash_dir / t["file"]).exists()]
            db["known_names"] = {sha1: names for sha1, names in names_by_content.items() if names}
            for rec in self.records:
                rec.pop("note_seen", None)   # seen anew: notes deleted since are not missed
                if rec["id"] in noted:   # the notes stay as they are, so what was copied into them too
                    rec["noted"] = self._join_noted(rec.get("noted") or [], noted[rec["id"]])
            self._notes_follow(notes)
            for rid, rec in joined.items():   # their files stay too, for going forward again
                body, mine = notes.get(rid, ("", ""))[1], self.read_note(rec)[0]
                if body and body not in mine:
                    self.write_note(rec, join_notes(mine, body))
            if left:
                notice(f"Not in the library of then, and without a PDF, so no longer in the list: {', '.join(left[:8])}"
                       f"{f' and {len(left) - 8} more' if len(left) > 8 else ''}. The newest backup has them, and their notes stay in {NOTES_DIR}/.")
            self._fulltext = None
            say(f"  ~ went back to the backup {name}")
            self.quick_sync()
            for rec, f in ((r, f) for r in self.records for f in r["files"]):
                f["named_for"] = rec.get("key", "")   # no PDF is renamed because the key of then was another one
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
            if twin is not None:   # its PDF goes back to the entry of then
                joined[rec["id"]] = twin
            elif rec["files"]:
                added.append(rec)
            else:
                left.append(rec.get("key") or rec["title"][:60])
        return added, joined, left
