"""Another library.json than the app's own: brought by OneDrive from another computer, or edited by hand.

The app looks before each change and every few seconds while a page is open. It then goes on with the
version on the disk, as a new start would, and the page says what is different (``arrived``). Writing
its own version instead would make two open apps replace each other's for ever.

Whether that version was made from the app's own is told by ``saves`` in library.json: every version
names the runs of the app that it went through, each with the number of its last saving
(``"3fa9c1:12 b27d0e:3"``, the newest at the end). A version without the app's own last saving lacks
what was done here; the app's version is then kept beside it, and the page asks about the two.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import re
import time

from ..files import free_path, save_text
from ..itemtypes import EXTRA_FIELDS
from ..messages import plain_error
from ..settings import DB_NAME, notice, say

RUNS_KEPT = 200   # runs of the app named in "saves": the newest
LINES_KEPT = 5    # lines about versions from elsewhere shown until you press OK
UNREADABLE_FOR = 15   # seconds before a file that cannot be read is told: it may still be arriving
DETAILS = frozenset(("title", "authors", "year", "type", "journal", "journal_abbr", "volume", "issue", "pages", "publisher",
                     "doi", "arxiv", "url", "key", "not_paper", "locked", *EXTRA_FIELDS))   # what "Correct details" writes
WORDS = {**dict.fromkeys(DETAILS, "details"), "key": "key", "tags": "topics", "projects": "projects", "reading_status": "reading status",
         "starred": "star", "summary": "summary", "files": "PDF", "state": "PDF", "note_seen": "notes", "noted": "notes"}
OWN = frozenset(("papers", "saves", "scanned", "left", "lent", "known_names", "notes_joined", "notes_left", "retired_keys"))   # no settings


def last_save(saves, text):
    """The mark of a version of library.json: ``run:number`` of the saving that made it.

    Parameters
    ----------
    saves : str
        Its ``saves``; "" if it was written by an earlier version of the program.
    text : str
        The whole file, which then gives the mark.

    Returns
    -------
    str
    """
    return saves.split()[-1] if saves else hashlib.sha1(text.encode("utf-8")).hexdigest()[:12] + ":0"


def made_from(saves, mark):
    """Whether the version with these ``saves`` was made from the one with this mark (or is that one)."""
    run, _, number = mark.partition(":")
    return any(r == run and int(n) >= int(number) for r, n in re.findall(r"(\w+):(\d+)", saves))


def next_save(saves, run, text):
    """``saves`` for a version that this run of the app makes from an earlier one.

    Parameters
    ----------
    saves, text : str
        Of the earlier version ("" and "" for none).
    run : str
        This run of the app.

    Returns
    -------
    str
    """
    marks = saves.split() or ([last_save("", text)] if text else [])
    before = [int(m.partition(":")[2]) for m in marks if m.partition(":")[0] == run]   # another computer's may stand between
    marks = [m for m in marks if m.partition(":")[0] != run]
    return " ".join([*marks, f"{run}:{max(before, default=0) + 1}"][-RUNS_KEPT:])


def differences(old, new):
    """What differs between two versions of the database.

    Parameters
    ----------
    old, new : dict
        The databases.

    Returns
    -------
    dict
        ``papers`` (``{record id: fields that differ}``, of those in both), ``new`` and ``gone`` (records
        only in the one or the other), and ``settings`` (the other entries of the database that differ).
    """
    a, b = ({r["id"]: r for r in db["papers"]} for db in (old, new))
    papers = {i: {k for k in {*a[i], *b[i]} if (a[i].get(k) or "") != (b[i].get(k) or "")} for i in a if i in b}
    return {"papers": {i: fields for i, fields in papers.items() if fields},
            "new": [r for i, r in b.items() if i not in a], "gone": [r for i, r in a.items() if i not in b],
            "settings": {k for k in {*old, *new} - OWN if (old.get(k) or "") != (new.get(k) or "")}}


def _name(rec):
    return rec.get("key") or "“" + rec.get("title", "")[:40] + "”"


def _words(fields):
    """Fields in the words of the page, each once; those it does not show are left out."""
    return sorted({WORDS[f] for f in fields if f in WORDS})


def in_words(diff, db):
    """The differences for people; "" if there is none that the page shows.

    Parameters
    ----------
    diff : dict
        See :func:`differences`.
    db : dict
        The newer database.
    """
    some = lambda names: ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")  # noqa: E731
    changed = [f"{_name(r)} ({', '.join(words)})" for r in db["papers"] if (words := _words(diff["papers"].get(r["id"], ())))]
    return "; ".join(f"{what}: {some(names)}" for what, names in (
        ("changed", changed), ("new", [_name(r) for r in diff["new"]]), ("no longer there", [_name(r) for r in diff["gone"]]),
        ("also changed", [w for w, k in (("the trash", "trash"), ("papers that wait to be added", "waiting")) if k in diff["settings"]]
         + ["settings of the library"] * bool(diff["settings"] - {"trash", "waiting"}))) if names)


class ElsewhereMixin:
    """Part of :class:`Library`: going on with a library.json that was changed outside the app."""

    def _stamp_now(self):
        """Time and size of library.json; None if it is not there."""
        try:
            st = self.db_path.stat()
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def changed_elsewhere(self):
        """Whether library.json may be another one than the app's own (a quick look, without reading it)."""
        return not self.dry and not self.unsaved and self._stamp_now() not in (None, self._stamp)

    def follow(self):
        """Go on with library.json as it is on the disk, if it was changed outside the app.

        Not while a task runs: it goes on with the entries of before. Changes that are not written
        yet (``unsaved``) are not given up either; :meth:`save` then keeps both versions.

        Returns
        -------
        bool
            Whether the library is another one now.
        """
        with self.lock:
            if not self.changed_elsewhere():
                return False
            stamp = self._stamp_now()
            try:
                text = self.db_path.read_text(encoding="utf-8-sig")
                if text == self._saved_text.lstrip("\ufeff"):   # only its time is new
                    self._stamp = stamp
                    return False
                db = self._read_db(text)
            except (OSError, ValueError, KeyError, AttributeError, TypeError) as err:
                self._cannot_follow(stamp, err)
                return False
            mark = last_save(self._saves, self._saved_text)
            diff = differences(self.db, db)
            words, aside = in_words(diff, db), ""
            if not made_from(self._saves_of(db), mark):
                self._run = os.urandom(3).hex()   # what this run saves from now on is not made from what it saved before
                if words and self.records:   # else nothing you did here is missing there
                    try:
                        aside = self._put_aside(self._saved_text, "library-from-this-computer")
                    except OSError as err:   # nothing is given up that is not kept
                        self._cannot_follow(stamp, err)
                        return False
            self.db, self._saved_text, self._saves, self._stamp = db, text, self._saves_of(db), stamp
            self._fulltext = self._references = self._watch = None   # read again: these files come along
            self._network = (None, None)
            with self._telling:
                self._messages = None
            self._migrate_notes()
            self.arrivals.append(diff)
            line = f"{DB_NAME} was changed outside this app (on another computer?), and the app shows it as it is now." + (f" {words[0].upper()}{words[1:]}." if words else "")
            if aside:
                line += (f" That version lacks the last changes made here, so this computer's is kept as {self.tools.name}/{aside}. "
                         "The page shows how the two differ.")
                notice(line)
            else:
                say(f"  ~ {line}")
            if words:
                self.arrived = [*self.arrived, f"{_dt.datetime.now():%H:%M}: {line}"][-LINES_KEPT:]
            return True

    @staticmethod
    def _saves_of(db):
        """``saves`` of a database; "" if it has none that makes sense (an earlier version, or edited by hand)."""
        saves = db.get("saves")
        return saves if isinstance(saves, str) and re.fullmatch(r"\w+:\d+( \w+:\d+)*", saves) else ""

    def _cannot_follow(self, stamp, err):
        """Say once that a changed library.json cannot be taken over, if it stays so."""
        if self._unreadable[0] != stamp:
            self._unreadable = (stamp, time.monotonic())
        elif self._unreadable[1] is not None and time.monotonic() - self._unreadable[1] >= UNREADABLE_FOR:
            self._unreadable = (stamp, None)
            notice(f"{DB_NAME} was changed outside this app, but that version cannot be taken over ({plain_error(err)}). The app goes on "
                   "with its own; at your next change the other one is kept beside it.")

    def _put_aside(self, text, name):
        """Keep a version of library.json beside the one in use, where the page asks about it (see
        :meth:`questions`); returns its file name. One that is there already is not kept twice."""
        for path in self.tools.glob("library*.json"):
            try:
                if path.name != DB_NAME and path.read_text(encoding="utf-8-sig") == text.lstrip("\ufeff"):
                    return path.name
            except (OSError, ValueError):
                continue
        path = free_path(self.tools, f"{name}-{_dt.datetime.now():%Y%m%d-%H%M%S}.json", ".json")
        save_text(path, text)
        return path.name

    def seen(self):
        """Which version from elsewhere the page shows, for :meth:`clash`."""
        return f"{self._opened}:{len(self.arrivals)}"

    def seen_arrived(self, lines):
        """The first lines of ``arrived`` have been read: do not show them again."""
        self.arrived = self.arrived[max(0, int(lines)):]

    def clash(self, seen, ids, fields=None, settings=()):
        """Whether a change made on the page would replace one from elsewhere that the page did not show yet.

        Parameters
        ----------
        seen : str
            What the page showed (see :meth:`seen`). That of another run of the app says nothing.
        ids : iterable of str
            The papers to change.
        fields : iterable of str, optional
            Their fields to change; None for all that the page shows.
        settings : iterable of str
            The entries of the database to change.

        Returns
        -------
        str
            What was changed, for people; "" if nothing would be lost.
        """
        opened, _, number = str(seen or "").partition(":")
        if opened != self._opened or not number.isdecimal():
            return ""
        ids, fields, lost = set(ids), set(WORDS if fields is None else fields), {}
        for diff in self.arrivals[int(number):]:
            for rid in ids & diff["papers"].keys():
                lost.setdefault(rid, set()).update(fields & diff["papers"][rid])
            if set(settings) & diff["settings"]:
                return "this setting"
        return ", ".join(f"{_name(r)} ({', '.join(words)})" for r in self.records if (words := _words(lost.get(r["id"], ()))))
