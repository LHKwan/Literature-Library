"""Going back to an earlier copy of library.json from the app."""
from __future__ import annotations

import datetime as _dt
import json
import re

from ..settings import say

_NAME = re.compile(r"library_(\d{8}-\d{6})(?:_\d+)?\.json")


class BackupMixin:
    """Part of :class:`Library`: the list of backups, and restoring one."""

    def backups(self):
        """The backups of library.json, newest first.

        Returns
        -------
        list of dict
            ``name``, ``date`` (ISO, local time) and ``papers`` (how many it holds; None if
            the file cannot be read).
        """
        out = []
        for path in sorted(self.backup_dir.glob("library_*.json"), reverse=True):
            m = _NAME.fullmatch(path.name)
            if not m:
                continue
            try:
                papers = len([r for r in json.loads(path.read_text(encoding="utf-8"))["papers"]
                              if r.get("state") != "missing"])
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                papers = None
            date = _dt.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S")
            out.append({"name": path.name, "date": date.isoformat(), "papers": papers})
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
        if not _NAME.fullmatch(str(name)) or not path.is_file():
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
            db["papers"] += self._added_since(db)
            self.db = db
            listed = {t["file"] for t in db["trash"]}   # what is in the trash now can still be restored
            db["trash"] += [t for t in trash if t["file"] not in listed and (self.trash_dir / t["file"]).exists()]
            db["known_names"] = {sha1: names for sha1, names in names_by_content.items() if names}
            for rec in self.records:
                rec.pop("note_seen", None)   # seen anew: notes deleted since are not missed
                if rec["id"] in noted:   # the notes stay as they are, so what was copied into them too
                    rec["noted"] = self._join_noted(rec.get("noted") or [], noted[rec["id"]])
            self._notes_follow(notes)
            self._fulltext = None
            say(f"  ~ went back to the backup {name}")
            self.quick_sync()
            for f in (f for r in self.records for f in r["files"]):
                now = names.get((f["sha1"], f["folder"], f["name"]))
                for field in ("app_name", "own_name", "original") if now else ():
                    f.pop(field, None)
                    if field in now:
                        f[field] = now[field]
            self.save()

    def _added_since(self, db):
        """The papers of now whose PDF is here and that a backup does not have, under this or another entry."""
        there = {r["id"] for r in db["papers"]}
        numbers = {(k, r[k].lower()) for r in db["papers"] for k in ("doi", "arxiv") if r.get(k)}
        keys = {r["key"].lower() for r in db["papers"] if r.get("key")}
        here = {f["sha1"] for r in db["papers"] for f in r["files"]}
        out = []
        for rec in self.records:
            if rec["id"] in there or rec.get("state") == "missing" or not rec["files"] or (rec.get("key") or "").lower() in keys:
                continue
            if any((k, (rec.get(k) or "").lower()) in numbers for k in ("doi", "arxiv")) or any(f["sha1"] in here for f in rec["files"]):
                continue   # its PDF goes back to the entry of then
            out.append(rec)
        return out
