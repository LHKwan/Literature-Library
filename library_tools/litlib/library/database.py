"""library.json: loading, saving and backups."""
from __future__ import annotations

import datetime as _dt
import json
import time

from ..records import normalise_record, ordered, save_text
from ..settings import BACKUP_EVERY, BIB_NAME, DB_NAME, HTML_NAME, KEEP_BACKUPS, say


class DatabaseMixin:
    """Part of :class:`Library`: library.json: loading, saving and backups."""

    # --- database --------------------------------------------------------------------
    def _load(self):
        """Read library.json (an empty library if it does not exist)."""
        text = self.db_path.read_text(encoding="utf-8-sig") if self.db_path.exists() else "{}"
        try:
            db = self._read_db(text)
        except ValueError as err:
            raise SystemExit(
                f"\n{self.db_path} is damaged ({err}).\nNothing was changed. Fix the file "
                f"(e.g. a missing comma after a hand edit), or replace it with the newest "
                f"copy in {self.backup_dir}, then start again. (A copy is made at most once an "
                f"hour, so the last changes may be missing in it; PDFs and notes are not affected.)")
        conflicts = [p.name for p in self.tools.glob("library*.json")
                     if p.name != DB_NAME and p.is_file()]
        if conflicts:
            say(f"  ! Found {', '.join(conflicts)} next to {DB_NAME}: probably a OneDrive "
                "conflict copy (the library was used on two computers at once). Compare "
                f"it with {DB_NAME}, keep the right one and delete the other.")
        return db

    @staticmethod
    def _read_db(text):
        """The database in the text of a library.json (ValueError if it is damaged)."""
        db = json.loads(text)
        if not isinstance(db, dict) or not isinstance(db.get("papers", []), list):
            raise ValueError("unexpected structure")
        db.setdefault("papers", [])
        db.setdefault("trash", [])
        for rec in db["papers"]:
            normalise_record(rec)
        if "scanned" not in db:
            # Has a scan ever found PDFs nobody knew? Written from the first save on, so
            # a library.json without it predates the New tab: it has been scanned.
            db["scanned"] = bool(db["papers"])
        return db

    @property
    def records(self):
        """List of all records."""
        return self.db["papers"]

    def find(self, rid):
        """Record with a given ``id`` (or key)."""
        for rec in self.records:
            if rec.get("id") == rid or (rec.get("key") and rec.get("key") == rid):
                return rec
        raise ValueError(f"No paper {rid!r} in the library (reload the page).")

    def check_there(self):
        """Refuse to write when the library folder is gone: that would start a second one there.

        Raises
        ------
        ValueError
            If the folder was moved, renamed or deleted since the app was started.
        """
        if not self.root.is_dir():
            raise ValueError(f"The library folder {self.root} is no longer there (moved or renamed?), so "
                             "nothing was saved. Close the app and open the library at its new place.")

    def save(self, outputs=True):
        """Write library.json (keeping backups) and, by default, the page and .bib.

        Parameters
        ----------
        outputs : bool
            Also rewrite library.html and library.bib.
        """
        with self.lock:
            self.check_there()
            for rec in self.records:  # a paper given a topic has been looked at
                if rec.get("inbox") and rec.get("tags"):
                    del rec["inbox"]
            # Reorder in place: code elsewhere may hold references to these records.
            self.records.sort(key=lambda r: (r.get("added", ""), r.get("key") or r.get("title", "")))
            text = json.dumps({**self.db, "papers": [ordered(r) for r in self.records]},
                              indent=2, ensure_ascii=False) + "\n"
            old = self.db_path.read_text(encoding="utf-8") if self.db_path.exists() else None
            if text != old:
                if old:
                    self._backup(old)
                save_text(self.db_path, text)
            while self._old_notes:
                self._old_notes.pop().unlink(missing_ok=True)
            if outputs:
                save_text(self.root / HTML_NAME, self.page("static"))
                entries = [self.bibtex(r) for r in sorted(self.shown(), key=lambda r: r.get("key", ""))
                           if r.get("state") == "ok" and r.get("key")]
                save_text(self.root / BIB_NAME, "\n\n".join(entries) + "\n")

    def _backup(self, old_text, force=False):
        """Keep a dated copy of the previous library.json (at most one per hour, or ``force``)."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        backups = sorted(self.backup_dir.glob("library_*.json"))
        if not force and backups and time.time() - backups[-1].stat().st_mtime < BACKUP_EVERY:
            return
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        path, n = self.backup_dir / f"library_{stamp}.json", 2
        while path.exists():  # two restores in one second
            path, n = self.backup_dir / f"library_{stamp}_{n}.json", n + 1
        save_text(path, old_text)
        backups = sorted(self.backup_dir.glob("library_*.json"))
        for old in backups[:-KEEP_BACKUPS]:
            try:
                old.unlink()
            except OSError:
                pass

    def shown(self):
        """Records shown in the library (not removed)."""
        return [r for r in self.records if r.get("state") != "missing"]
