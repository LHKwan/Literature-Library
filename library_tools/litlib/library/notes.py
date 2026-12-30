"""Notes: one Markdown file per paper."""
from __future__ import annotations

import codecs
import contextlib
import json
import re
import stat
import time

from ..files import same_file, save_text
from ..records import names_text
from ..settings import MANY_AUTHORS, NOTES_DIR, ConflictError, say


def decode_note(data):
    """The text of a note file, whatever program saved it.

    Parameters
    ----------
    data : bytes
        Its content: UTF-8 as a rule; Notepad's "Unicode" (UTF-16) and older Windows files
        ("ANSI") are read too. The app saves UTF-8.

    Returns
    -------
    str
        The text.
    """
    if data[:2] in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE):
        return data.decode("utf-16", errors="replace")
    if data and data[1::2].count(0) > len(data) // 4:
        return data.decode("utf-16-le", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            return data.decode("cp1252")
        except UnicodeDecodeError:
            return data.decode("latin-1")


def _version(st):
    """Version tag of a note file, from its time and size."""
    return f"{int(st.st_mtime * 1000)}-{st.st_size}"


_HEADER_RE = re.compile(r"---[ \t]*\n((?:(?:[A-Za-z_][\w-]*:(?:[ \t].*)?|[ \t]+\S.*|- .*|#.*|[ \t]*)\n)+?)---[ \t]*(?:\n|$)")


def note_body(text):
    """A note's text without its header (lines such as ``year: 2003`` between two lines ``---``)."""
    m = _HEADER_RE.match(text)
    return (text[m.end():] if m else text).strip("\n")


def header_lines(text):
    """The lines of a note's header that the app did not write: ``tags: [anyons]`` of another program."""
    m = _HEADER_RE.match(text)
    out, ours = [], False
    for line in m[1].splitlines() if m else ():
        if re.match(r"[A-Za-z_]", line):
            ours = line.partition(":")[0] in ("paper", "title", "authors", "year")
        if not ours and line.strip():
            out.append(line)
    return out


def join_notes(*texts):
    """Notes put together, one after the other."""
    return "\n\n".join(t for t in texts if t)


def note_name(key):
    """Name of the notes file of a key: the key, with "-" for what Windows does not allow in names (``Perez-2020fqn.md``)."""
    return re.sub(r'[<>:"/\\|?*]', "-", key) + ".md"


class NotesMixin:
    """Part of :class:`Library`: notes: one Markdown file per paper."""

    # --- notes (one Markdown file per paper) -------------------------------------------
    def note_path(self, rec):
        """File holding a paper's notes: ``notes/<key>.md`` (see :func:`note_name`).

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        Path
            The file (which may not exist yet).
        """
        return self.notes_dir / note_name(rec.get("key") or "_unidentified-" + rec["id"])

    @staticmethod
    def _front_matter(rec, more=()):
        """Header written at the top of a note file (for reading it outside the app), with the lines
        that were added to it in another program."""
        authors = rec.get("authors", [])
        full = names_text(authors, limit=20 if len(authors) > MANY_AUTHORS else 0)   # the members of a collaboration would fill pages
        return ("---\n"
                f"paper: {rec.get('key') or rec['id']}\n"
                f"title: {json.dumps(rec.get('title', ''), ensure_ascii=False)}\n"
                f"authors: {json.dumps(full, ensure_ascii=False)}\n"
                f"year: {rec.get('year') or ''}\n"
                + "".join(line + "\n" for line in more) +
                "---\n\n")

    def read_note(self, rec):
        """A paper's notes and the version of its file.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        tuple of (str, str)
            The notes (without the header) and a version tag ("" if there is no file).
        """
        path = self.note_path(rec)
        try:
            st = path.stat()
        except OSError:
            return "", ""
        version = _version(st)
        cached = self._note_cache.get(path)
        if cached and cached[0] == version:
            return cached[1], version
        try:
            try:
                data = path.read_bytes()
            except PermissionError:   # Windows, while an editor or OneDrive replaces the file
                time.sleep(0.05)
                data = path.read_bytes()
            text = decode_note(data).replace("\r\n", "\n")
        except OSError:   # e.g. OneDrive has not downloaded it: write_note leaves it alone
            self._note_cache.pop(path, None)
            return "", version
        body = note_body(text)
        self._note_cache[path] = (version, body, header_lines(text))
        return body, version

    def _unread(self, rec):
        """Whether a paper has notes that cannot be read now (see :meth:`read_note`)."""
        return bool(self.read_note(rec)[1]) and self.note_path(rec) not in self._note_cache

    def _read_only(self, rec):
        """Whether a paper's notes file is marked read-only."""
        path = self.note_path(rec)
        return path.exists() and not path.stat().st_mode & stat.S_IWUSR

    def write_note(self, rec, body, base=None, also=()):
        """Save a paper's notes (an empty text deletes the file, unless its header has lines of yours).

        Parameters
        ----------
        rec : dict
            Library record.
        body : str
            The notes.
        base : str, optional
            Version the editor started from; if the file has changed since (e.g. it
            was edited in VS Code), nothing is written.
        also : iterable of str
            Lines for the header, from another notes file that joins this one.

        Returns
        -------
        str
            The new version tag.

        Raises
        ------
        ConflictError
            If the file changed after ``base``.
        """
        with self.lock:
            path = self.note_path(rec)
            unchanged = same_file(path)
            current = self.read_note(rec)[1]
            if base is not None and current != base:
                raise ConflictError("These notes were changed in another program since you "
                                    "opened them. Reload them first (your text is kept in "
                                    "the editor).")
            if path.exists() and path not in self._note_cache:   # never write over what cannot be read
                raise ValueError(f"The note file {path.name} cannot be read now (open in another program, or not "
                                 "downloaded by OneDrive yet?), so nothing was saved. Try again in a moment.")
            windows = False
            if path.exists():
                if self._read_only(rec):   # replacing it would drop the mark
                    raise ValueError(f"notes/{path.name} is read-only, so the app leaves it as it is. To save changes, "
                                     "remove the read-only mark (Windows: right-click, Properties).")
                windows = b"\r\n" in path.read_bytes()
            body = str(body).replace("\r\n", "\n").strip("\n")
            more = list(dict.fromkeys([*(self._note_cache[path][2] if path.exists() else ()), *also]))
            if not body.strip() and not more:
                if path.exists():
                    path.unlink()
                    rec.pop("note_seen", None)
                return ""
            version = _version(save_text(path, self._front_matter(rec, more) + (body + "\n" if body else ""), unchanged=unchanged,
                                         newline="\r\n" if windows else "\n"))
            self._old_notes.discard(path)
            self._see_note(rec)
            return version   # not that of the file now: another program may have saved it meanwhile

    def ensure_note_file(self, rec):
        """Create a paper's note file (header only) if it does not exist; return its path."""
        path = self.note_path(rec)
        if not path.exists():
            save_text(path, self._front_matter(rec))
        return path

    def _migrate_notes(self):
        """Move notes kept in library.json by earlier versions into note files, and give those of a key
        with a colon the name that Windows allows (earlier versions wrote ``Perez:2020fqn.md``)."""
        moved = False
        for rec in self.records:
            old, new = self.notes_dir / f"{rec.get('key') or ''}.md", self.note_path(rec)
            if rec.get("key") and old.name != new.name and "/" not in rec["key"] and old.exists() and not new.exists():
                new.write_bytes(old.read_bytes())   # on Windows it is no file of its own, and cannot be renamed
                with contextlib.suppress(OSError):
                    old.unlink()
                if rec.get("note_seen"):
                    self._see_note(rec)
        for rec in self.records:
            text = rec.pop("notes", None)
            if text:
                moved = True
                if not self.note_path(rec).exists():
                    save_text(self.note_path(rec), self._front_matter(rec) + text.strip() + "\n")
        if moved:
            say(f"  moved notes into {NOTES_DIR}/")

    def _notes_follow(self, before, keep=()):
        """Give notes the file names of the present keys, after going back to a backup.

        Parameters
        ----------
        before : dict
            ``{record id: (note file, notes)}`` from just before.
        keep : set of Path
            Files that have another paper's notes again.
        """
        more = {path: header_lines(decode_note(path.read_bytes()).replace("\r\n", "\n")) for path, _ in before.values()}
        moved = [(rec, *before[rec["id"]]) for rec in self.records
                 if rec["id"] in before and before[rec["id"]][0] != self.note_path(rec)]
        old = {path for _, path, _ in moved}
        for rec, was, body in moved:
            path = self.note_path(rec)
            mine = self.read_note(rec)[0] if path.exists() and path not in old else ""
            self.write_note(rec, join_notes(mine, "" if body in mine else body), also=more[was])
        left = old - {self.note_path(rec) for rec, _, _ in moved} - set(keep)
        for path in left & {self.note_path(rec) for rec in self.records}:
            path.unlink(missing_ok=True)   # its key is now that of a paper without notes: not to be read as those
        self._old_notes |= left

    def _merge_notes(self, keep, other):
        """Append the notes of ``other`` to those of ``keep`` and remove its file."""
        if other.get("noted"):
            keep["noted"] = self._join_noted(other["noted"], keep.get("noted") or [])
        path = self.note_path(other)
        body, _ = self.read_note(other)
        if self._unread(other) or self._unread(keep) or body and self._read_only(keep):
            return   # the file stays, and the page asks whose notes it has
        if body:
            mine, _ = self.read_note(keep)
            if body not in mine:
                self.write_note(keep, join_notes(mine, body), also=self._note_cache[path][2])
        if path.exists() and path != self.note_path(keep):
            path.unlink()
