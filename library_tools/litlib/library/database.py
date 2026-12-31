"""library.json: loading, saving and backups."""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import re
import time

from ..files import free_path, one_spelling, save_text
from ..messages import plain_error
from ..records import normalise_record, ordered, spell_names
from ..settings import BACKUP_EVERY, BIB_NAME, CACHE_DIR, DB_NAME, HTML_NAME, KEEP_BACKUPS, KEEP_DAILY, KEEP_MONTHLY, notice, say
from .elsewhere import next_save

BACKUP_FILE = re.compile(r"library_(\d{8}-\d{6})(?:_\d+)?\.json")


def newest_backup(folder):
    """The name of the newest backup in a folder that can be read; "" if there is none."""
    for path in sorted(folder.glob("library_*.json"), reverse=True):
        try:
            if BACKUP_FILE.fullmatch(path.name) and DatabaseMixin._read_db(path.read_text(encoding="utf-8-sig"))["papers"]:
                return path.name
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return ""


def too_old(names):
    """The backups that need not be kept.

    Parameters
    ----------
    names : list of str
        File names of all backups.

    Returns
    -------
    list of str
        All but the newest ``KEEP_BACKUPS``, the last one of each of the newest ``KEEP_DAILY`` days that
        have one, and the last one of each of the newest ``KEEP_MONTHLY`` months. Other files are not named.
    """
    names = sorted((n for n in names if BACKUP_FILE.fullmatch(n)), reverse=True)
    keep = set(names[:KEEP_BACKUPS])
    for digits, many in ((8, KEEP_DAILY), (6, KEEP_MONTHLY)):   # library_20261228-... and library_202612...
        last = {}
        for name in names:
            last.setdefault(name[len("library_"):][:digits], name)
        keep |= set(list(last.values())[:many])
    return [n for n in names if n not in keep]


def backup_date(name):
    """When a backup was made, for people ("2026-12-27 22:55")."""
    return f"{_dt.datetime.strptime(BACKUP_FILE.fullmatch(name)[1], '%Y%m%d-%H%M%S'):%Y-%m-%d %H:%M}"


class DatabaseMixin:
    """Part of :class:`Library`: library.json: loading, saving and backups."""

    _no_backup = False   # whether the last backup failed, which is told once
    damaged = ""   # name of a damaged library.json that the start has just put aside

    # --- database --------------------------------------------------------------------
    def _load(self):
        """Read library.json (an empty library if it does not exist)."""
        there, self._stamp = self.db_path.exists(), self._stamp_now()
        backup = "" if there else newest_backup(self.backup_dir)
        text = (self.db_path if there else self.backup_dir / backup).read_text(encoding="utf-8-sig") if there or backup else "{}"
        self._saved_text = text
        if backup:   # not started anew from the PDFs: keys, corrections and topics would be lost
            why = f"was damaged (it is kept as {self.damaged})" if self.damaged else "was missing (deleted, or not synced yet?)"
            self.rescued = (f"{DB_NAME} {why}, so the app went on from its newest backup, of "
                            f"{backup_date(backup)}. Changes made after it may be missing; PDFs and notes are not affected. "
                            "Settings → Backups of the library has the older ones.")
        try:
            db = self._read_db(text)
        except ValueError as err:
            raise SystemExit(
                f"\n{self.db_path} is damaged ({err}).\nNothing was changed. Fix the file "
                "(e.g. a missing comma after a hand edit) and start again" + (
                    f", or start the app in a terminal, which offers to go on from the newest good backup ({newest_backup(self.backup_dir)}). "
                    "(A copy is made at most once an hour, so the last changes may be missing in it; PDFs and notes are not affected.)"
                    if newest_backup(self.backup_dir) else f". There is no backup in {self.backup_dir} that can be read."))
        conflicts = [p.name for p in self.tools.glob("library*.json")
                     if p.name != DB_NAME and p.is_file()]
        if conflicts:
            self.conflicts = (f"Beside {DB_NAME} there is also {', '.join(conflicts)}: probably what OneDrive or Dropbox kept when the library was "
                              f"used on two computers at once. The app uses {DB_NAME}. If something of the other one is missing here, close the app and "
                              f"exchange their names in {self.tools.name}/; if not, delete the other one.")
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
        for t in db["trash"]:
            spell_names(t)
        if db.get("colors"):
            db["colors"] = {one_spelling(k): v for k, v in db["colors"].items()}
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

        Those two are only copies of what library.json has: if one cannot be written (locked, or
        read-only), the change is saved all the same, and the page says so (``unwritten``). If
        library.json itself cannot be written, the change stays in the app only, the page says that
        (``unsaved``), and :meth:`save_again` tries again.

        Parameters
        ----------
        outputs : bool
            Also rewrite library.html and library.bib.
        """
        if self.dry:   # "change nothing on disk"
            return
        with self.lock:
            self.check_there()
            for rec in self.records:  # a paper given a topic has been looked at
                if rec.get("inbox") and rec.get("tags"):
                    del rec["inbox"]
            # Reorder in place: code elsewhere may hold references to these records.
            self.records.sort(key=lambda r: (r.get("added", ""), r.get("key") or r.get("title", "")))
            text, saves = self._db_text(self._saves), self._saves
            try:
                stamp = self._stamp_now()
                old = self.db_path.read_text(encoding="utf-8") if stamp else None
                if text != old:
                    if old:
                        self._keep_other(old)
                        self._backup_or_say(old)
                    saves = next_save(saves, self._run, self._saved_text if self._saved_text != "{}" else "")
                    text = self._db_text(saves)
                    st = save_text(self.db_path, text, tries=1 if self.unsaved else 6)
                    stamp = st.st_mtime_ns, st.st_size
            except OSError as err:
                self.unsaved = plain_error(err)
                raise
            if self.unsaved:
                self.unsaved = ""
                notice(f"{DB_NAME} can be written again: the changes that were only in the app are saved.")
            self._saved_text, self._saves, self._stamp = text, saves, stamp
            while self._old_notes:
                self._old_notes.pop().unlink(missing_ok=True)
            if outputs:
                entries = [self.bibtex(r) for r in sorted(self.shown(), key=lambda r: r.get("key", ""))
                           if r.get("state") == "ok" and r.get("key")]
                self._write_copy(BIB_NAME, "\n\n".join(entries) + "\n")
                self._write_copy(HTML_NAME, self.page("static"))

    def _db_text(self, saves):
        """The text of library.json, with these ``saves`` (see :mod:`~litlib.library.elsewhere`)."""
        db = {k: v for k, v in self.db.items() if k != "saves"}
        return json.dumps({**db, "papers": [ordered(r) for r in self.records], **({"saves": saves} if saves else {})},
                          indent=2, ensure_ascii=False) + "\n"

    def save_again(self):
        """Try again to write a change that is not in library.json yet.

        Returns
        -------
        str
            Why it still cannot be written; "" if everything is saved.
        """
        if self.unsaved and self.lock.acquire(timeout=1):   # else a task works on it, and saves at its end
            try:
                self.save()
            except (OSError, ValueError):
                pass
            finally:
                self.lock.release()
        return self.unsaved

    def _backup_or_say(self, old_text):
        """A backup, if one is due. If none can be made, that is said, but the change is saved all the same."""
        try:
            self._backup(old_text)
            self._no_backup = False
        except OSError as err:
            if not self._no_backup:
                notice(f"No backup of the library could be made in {self.tools.name}/{self.backup_dir.name}/: {plain_error(err)}")
            self._no_backup = True

    def _keep_other(self, text):
        """Keep a library.json that another computer or program saved while a task was running (else the
        app goes on with it, see :meth:`follow`): beside the app's own, where the page asks about it."""
        known = getattr(self, "_saved_text", None)
        if known is None or text.lstrip("\ufeff") == known.lstrip("\ufeff"):
            return
        kept = self._put_aside(text, "library-from-elsewhere")
        notice(f"{DB_NAME} was changed outside the app while it was open (on another computer?). That version is kept as "
               f"{self.tools.name}/{kept}; the app goes on with its own. "
               f"If something of the other computer is missing here, close the app and exchange the names of the two files.")

    def _keep_foreign_bib(self, text):
        """Keep a library.bib that another program changed, before the app writes its own again."""
        path, mark = self.root / BIB_NAME, self.tools / CACHE_DIR / "library.bib.sha1"
        mine = lambda t: hashlib.sha1(t.replace("\r\n", "\n").strip().encode("utf-8")).hexdigest()  # noqa: E731
        there = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        if there.strip() and mark.exists() and mine(there) not in (mark.read_text().strip(), mine(text)):
            kept = free_path(self.root, f"library-changed-{_dt.date.today():%Y%m%d}.bib", ".bib")
            save_text(kept, there)
            notice(f"{BIB_NAME} was changed outside the app, which writes it anew at every change. The changed file is kept as {kept.name}; "
                   "make the changes in the app, under Details → Correct details….")
        mark.parent.mkdir(parents=True, exist_ok=True)
        save_text(mark, mine(text))

    def _write_copy(self, name, text):
        """Write library.bib or library.html; one that cannot be written is noted in ``unwritten``."""
        waiting = name in self.unwritten
        try:
            if name == BIB_NAME:
                self._keep_foreign_bib(text)
            save_text(self.root / name, text, tries=1 if waiting else 6)   # not again a wait at every change
        except OSError as err:
            if not waiting:
                self.unwritten.append(name)
                say(f"  ! {name} could not be written ({err}). Everything is saved in the app; it is written at the next change.")
        else:
            if waiting:
                self.unwritten.remove(name)

    def _backup(self, old_text, force=False):
        """Keep a dated copy of the previous library.json (at most one per hour, or ``force``); returns its name."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        backups = sorted(self.backup_dir.glob("library_*.json"))
        if not force and backups and time.time() - backups[-1].stat().st_mtime < BACKUP_EVERY:
            return
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        # numbered after two restores in one second
        path = free_path(self.backup_dir, f"library_{stamp}.json", ".json")
        save_text(path, old_text)
        for name in too_old([p.name for p in self.backup_dir.glob("library_*.json")]):
            try:
                (self.backup_dir / name).unlink()
            except OSError:
                pass
        return path.name

    def shown(self):
        """Records shown in the library (not removed)."""
        return [r for r in self.records if r.get("state") != "missing"]
