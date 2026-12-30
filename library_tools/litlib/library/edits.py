"""Edits from the app: fields, several papers, trash, saved annotations."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
from pathlib import Path

from ..files import free_path, put_in_place, same_file, shown_path
from ..metadata import check_pdf
from ..pdfs import file_sha1, ids_from_text, read_pdf
from ..records import apply_meta
from ..settings import ARXIV_ID_RE, ARXIV_URL_RE, LIBRARY_TITLE, STATUSES, ConflictError, notice, say, today
from ..text import bare_doi, clean_projects, clean_tags, clean_ws
from .attachments import is_attachment, note_condition
from .copies import renamed


def _starts_with(data, original):
    """Whether a PDF begins with an earlier version (``size`` and ``sha1``): the reader only adds to the end."""
    return bool(original) and len(data) >= original["size"] and \
        hashlib.sha1(data[:original["size"]]).hexdigest() == original["sha1"]


class EditMixin:
    """Part of :class:`Library`: edits from the app: fields, several papers, trash, saved annotations."""

    # --- edits from the app ----------------------------------------------------------
    def update(self, rid, fields):
        """Edit a record's own fields.

        Parameters
        ----------
        rid : str
            Record id.
        fields : dict
            Any of ``tags``, ``projects``, ``notes``, ``reading_status``, ``starred``,
            ``summary``, ``doi``, ``arxiv``, ``locked``.

        Returns
        -------
        dict
            ``needs_id`` (a DOI or arXiv ID was added, so the paper must be looked up)
            and ``notes_version`` (version of the note file after saving notes).
        """
        with self.lock:
            rec = self.find(rid)
            old_ids = (rec.get("doi", ""), rec.get("arxiv", ""))
            if ("doi" in fields or "arxiv" in fields) and any(old_ids) and not any(
                    clean_ws(str(fields.get(k, old))) for k, old in zip(("doi", "arxiv"), old_ids)):
                # Both boxes empty: that would silently turn a cited paper into a bare @misc.
                raise ValueError("Type a DOI or an arXiv ID first: with both boxes empty "
                                 "nothing was changed.")
            out = {"needs_id": False}
            for field, value in fields.items():
                if field == "notes_version":
                    continue
                if field in ("tags", "projects"):
                    rec[field] = clean_tags(value) if field == "tags" else self.check_projects(value)
                elif field == "notes":
                    out["notes_version"] = self.write_note(rec, value, fields.get("notes_version"))
                elif field == "reading_status":
                    if value not in STATUSES and value not in ("", None):
                        raise ValueError(f"unknown reading status {value!r}")
                    rec["reading_status"] = value or ""
                elif field in ("starred", "locked"):
                    rec[field] = bool(value)
                elif field == "summary":
                    text = clean_ws(str(value))
                    rec["summary"] = text
                    rec["summary_source"] = "manual" if text else "auto"
                elif field in ("doi", "arxiv"):
                    rec[field] = self._bare_id(field, value)
                else:
                    raise ValueError(f"cannot edit {field}")
            new_ids = (rec.get("doi", ""), rec.get("arxiv", ""))
            if new_ids != old_ids:
                # An identifier left unchanged belonged to the old match: drop it.
                if new_ids[0] != old_ids[0] and new_ids[1] == old_ids[1]:
                    rec["arxiv"] = ""
                elif new_ids[1] != old_ids[1] and new_ids[0] == old_ids[0]:
                    rec["doi"] = ""
                if rec.get("doi") or rec.get("arxiv"):
                    rec["state"] = "unidentified"  # look it up again
                    if rec.get("key"):  # its key may name the wrong paper: check it then
                        rec.setdefault("rekey", {"doi": old_ids[0], "arxiv": old_ids[1]})
            self._finalise()
            self.save()
            out["needs_id"] = rec.get("state") == "unidentified" and bool(rec.get("doi") or rec.get("arxiv"))
            return out

    @staticmethod
    def _bare_id(field, value):
        """A typed DOI or arXiv number without its web address or "doi:"."""
        value = clean_ws(str(value or ""))
        if field == "doi":
            return (value.lower().startswith("http") and ids_from_text(value)["doi"]) or bare_doi(value)
        m = ARXIV_URL_RE.search(value) or ARXIV_ID_RE.match(value)
        return m.group(1) if m else value

    def set_title(self, title):
        """Name the library (the page's heading and the browser tab's title).

        Parameters
        ----------
        title : str
            The new name; "" goes back to the name of the library's folder.

        Returns
        -------
        str
            The name now shown.
        """
        title = clean_ws(str(title or ""))[:80]
        with self.lock:
            if title:
                self.db["title"] = title
            else:
                self.db.pop("title", None)
            self.save()
        return self.title()

    def set_color(self, kind, name, color):
        """Give a project, topic or reading status its own colour (or the default back).

        Parameters
        ----------
        kind : str
            "project", "topic" or "status".
        name : str
            The project's or topic's name, or the status ("next", "read"...).
        color : str
            "#rrggbb", or "" for the default look.

        Returns
        -------
        dict
            Every colour set, by ``"kind:name"``.

        Raises
        ------
        ValueError
            For an unknown kind or status, an empty name or a colour that is not "#rrggbb".
        """
        name = clean_ws(str(name or ""))[:120]
        color = str(color or "").strip().lower()
        if kind not in ("project", "topic", "status") or not name:
            raise ValueError("unknown tag")
        if kind == "status" and name not in STATUSES:
            raise ValueError("unknown reading status")
        if color and not re.fullmatch(r"#[0-9a-f]{6}", color):
            raise ValueError("a colour must look like #2b5f8e")
        with self.lock:
            colors = self.db.setdefault("colors", {})
            if color:
                colors[f"{kind}:{name}"] = color
            else:
                colors.pop(f"{kind}:{name}", None)
            if not colors:
                self.db.pop("colors", None)
            self.save()
            return dict(self.db.get("colors") or {})

    def title(self):
        """The library's name: the one given in the app, else from its folder's name."""
        return self.db.get("title") or LIBRARY_TITLE or (self.root.name.strip("_ .") or "Literature")

    def update_many(self, ids, changes):
        """Apply the same change to several records at once (one save).

        Parameters
        ----------
        ids : list of str
            Record ids.
        changes : dict
            Any of ``add_tags`` and ``remove_tags`` (lists of topics; removing compares
            without case), ``reading_status`` ("" for none), ``starred`` (bool) and
            ``inbox`` (bool: false takes papers out of the *New* tab, true puts back
            those without a topic).

        Returns
        -------
        dict
            ``changed``: number of records that changed.

        Raises
        ------
        ValueError
            For an unknown change, a bad value, no ids or an unknown id (nothing is
            changed then).
        """
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise ValueError("no papers given")
        if not isinstance(changes, dict) or not changes:
            raise ValueError("no change given")
        unknown = set(changes) - {"add_tags", "remove_tags", "reading_status", "starred", "inbox"}
        if unknown:
            raise ValueError(f"cannot change {', '.join(sorted(unknown))} for several papers")
        status = changes.get("reading_status")
        if "reading_status" in changes and status not in STATUSES and status not in ("", None):
            raise ValueError(f"unknown reading status {status!r}")
        for field in ("starred", "inbox"):
            if field in changes and not isinstance(changes[field], bool):
                raise ValueError(f"{field} must be true or false")
        for field in ("add_tags", "remove_tags"):
            value = changes.get(field)
            if value is not None and not (isinstance(value, list)
                                          and all(isinstance(t, str) for t in value)):
                raise ValueError(f"{field} must be a list of topics")
        add = clean_tags(changes.get("add_tags") or [])
        remove = {t.lower() for t in clean_tags(changes.get("remove_tags") or [])}
        with self.lock:
            by_id = {r.get("id"): r for r in self.records}
            # all found, or nothing done (find also accepts keys and words the error)
            recs = [by_id.get(rid) or self.find(rid) for rid in dict.fromkeys(ids)]
            changed = 0
            for rec in recs:
                before = (list(rec.get("tags", [])), rec.get("reading_status", ""),
                          bool(rec.get("starred")), bool(rec.get("inbox")))
                tags = [t for t in rec.get("tags", []) if t.lower() not in remove]
                rec["tags"] = clean_tags(tags + add)
                if "reading_status" in changes:
                    rec["reading_status"] = status or ""
                if "starred" in changes:
                    rec["starred"] = bool(changes["starred"])
                if changes.get("inbox") is True and not rec["tags"]:
                    rec["inbox"] = True
                elif changes.get("inbox") is False or rec["tags"]:
                    rec.pop("inbox", None)  # a paper given a topic has been looked at
                after = (rec["tags"], rec.get("reading_status", ""), bool(rec.get("starred")),
                         bool(rec.get("inbox")))
                changed += before != after
            if changed:
                self.save()
            return {"changed": changed}

    def trash_file(self, rid, sha1, folder, name=""):
        """Move one PDF of a record into the trash folder.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the file.
        folder : str
            Its folder under ``papers/``.
        name : str, optional
            Its file name, which tells identical copies apart.
        """
        with self.lock:
            rec = self.find(rid)
            same = [f for f in rec["files"] if f["sha1"] == sha1 and f["folder"] == folder]
            f = next((f for f in same if f["name"] == name), None) or next(iter(same), None)
            if f is None:
                raise ValueError("That PDF is no longer there. Reload the page.")
            stays = self.stays_without(rec)
            self.trash_dir.mkdir(parents=True, exist_ok=True)
            target = free_path(self.trash_dir, f"{sha1[:12]}_{f['name']}")
            shutil.move(str(self.pdf_path(f)), str(target))
            self._list_in_trash(target, rec, f)
            say(f"  moved {f['name']} to the trash")
            if stays:
                rec["link_only"] = True
                say(f"  {rec.get('key') or rec['title'][:60]} stays in the library without a PDF")
            self.quick_sync()
            self.save()

    @staticmethod
    def stays_without(rec):
        """Whether a paper stays in the list when its last PDF goes to the trash: it was there before it had one, or
        the PDF is only an attachment.

        Parameters
        ----------
        rec : dict
            Library record.

        Returns
        -------
        bool
            False also while it has more than one PDF.
        """
        return len(rec.get("files") or []) == 1 and rec.get("state") == "ok" and bool(rec.get("was_link") or is_attachment(rec["files"][0]))

    def _list_in_trash(self, path, rec, f, **more):
        """Add a file now in the trash folder to the list of the Removed tab.

        Parameters
        ----------
        path : Path
            The file in the trash folder.
        rec, f : dict
            Its paper, and its entry there.
        **more
            Other fields, such as ``note``, or another ``sha1`` than the one of the entry.
        """
        self.db["trash"].append({"file": path.name, "name": f["name"], "folder": f["folder"], "sha1": f["sha1"],
                                 "record": rec["id"], "title": rec["title"], "key": rec.get("key", ""),
                                 "date": today(), **more})

    def restore_trash(self, name):
        """Put a trashed PDF back where it was.

        Parameters
        ----------
        name : str
            File name inside the trash folder.

        Returns
        -------
        str
            The PDF's name now: another one if its old name is taken.
        """
        with self.lock:
            t = next((t for t in self.db["trash"] if t["file"] == name), None)
            if t is None or not (self.trash_dir / name).exists():
                raise ValueError("That file is no longer in the trash. Reload the page.")
            folder = self.papers / t["folder"]
            folder.mkdir(parents=True, exist_ok=True)
            target = free_path(folder, t["name"])
            shutil.move(str(self.trash_dir / name), str(target))
            self.db["trash"].remove(t)
            say(f"  restored {target.name}")
            self.quick_sync()
            self.save()
            return target.name

    def purge_trash(self, *names):
        """Delete trashed PDFs for good.

        Parameters
        ----------
        *names : str
            File names inside the trash folder: only these, never whatever else is there.
        """
        with self.lock:
            found = [t for t in self.db["trash"] if t["file"] in names]
            if not found:
                raise ValueError("That file is no longer in the trash. Reload the page.")
            try:
                for t in found:
                    path = self.trash_dir / t["file"]
                    if path.exists():
                        path.unlink()
                    self.db["trash"].remove(t)
            finally:  # one that is open elsewhere stops it: the others are gone all the same
                self.save()

    def forget(self, rid):
        """Delete a removed paper's entry (and any of its PDFs in the trash) for good.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            if rec["files"]:
                raise ValueError("This paper still has a PDF in the papers folder; move it to "
                                 "the trash first.")
            hashes = {f["sha1"] for f in rec.get("removed_files", [])}
            others = {r["id"] for r in self.records if r is not rec}   # two papers may have had the same PDF
            for t in [t for t in self.db["trash"] if t["record"] == rid or t["sha1"] in hashes and t["record"] not in others]:
                path = self.trash_dir / t["file"]
                if path.exists():
                    path.unlink()
                self.db["trash"].remove(t)
            note = self.note_path(rec)
            if note.exists():
                self.trash_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(note), str(free_path(self.trash_dir, f"notes_{note.name}", ".md")))
            self._retire_key(rec.get("key"), rec)
            self.records.remove(rec)
            say(f"  forgot {rec.get('key') or rec['title'][:60]}")
            self.save()

    def keep_as_link(self, rid):
        """Keep a removed paper's entry without a PDF.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            self._keep_entry(self.find(rid))
            self.save()

    def _keep_entry(self, rec):
        """Take an entry out of *Removed*, as a paper without a PDF (not saved yet)."""
        # its folder was its project: keep that as a tag, now that no PDF says so
        folders = [f.get("folder", "") for f in rec.get("removed_files", [])] + \
            [t.get("folder", "") for t in self.db["trash"] if t.get("record") == rec["id"]]
        rec["projects"] = clean_projects(rec.get("projects", []) + [
            f.split("/")[0] for f in folders if f])
        rec["link_only"] = True
        rec["state"] = "ok" if rec.get("key") else "unidentified"
        rec.pop("removed_on", None)

    def _wanted(self, rec, meta=None):
        """An entry that was here already is added again: it leaves *Removed*, and a preprint
        gets the details of its published version (not saved yet).

        Parameters
        ----------
        rec : dict
            The entry.
        meta : dict, optional
            The paper's metadata as just looked up.
        """
        if rec.get("state") == "missing":
            self._keep_entry(rec)
            notice(f"{rec.get('key') or 'This paper'} was in Removed: it is back in the library, with its notes and topics.")
        if meta and meta.get("published") and not (rec.get("published") or rec.get("locked") or meta.get("partial")):
            apply_meta(rec, meta)
            notice(f"{rec.get('key')} was in the library as a preprint: it now has the details of its published version.")

    def keep_both(self, rid):
        """Accept a record's current PDFs as intended duplicates.

        Parameters
        ----------
        rid : str
            Record id.
        """
        with self.lock:
            rec = self.find(rid)
            rec["keep_both"] = sorted(f"{f['sha1']}:{f['folder']}" for f in rec["files"])
            self.save()

    @staticmethod
    def _check_writable(path):
        """Refuse to change a PDF that is marked read-only (replacing it would drop the mark)."""
        if path.exists() and not path.stat().st_mode & stat.S_IWUSR:
            raise ValueError(f"{path.name} is read-only, so the app leaves it as it is. To save changes "
                             "in it, allow writing in the file's properties first.")

    def _write_pdf(self, path, data):
        """Replace a PDF's content safely (temporary file, then rename; retries while locked)."""
        unchanged = same_file(path)
        self._check_writable(path)
        tmp = path.with_name(path.name + ".part")
        tmp.write_bytes(data)
        if path.exists():
            shutil.copymode(path, tmp)
        try:
            put_in_place(tmp, path, unchanged)
        except PermissionError:
            raise ValueError("Could not save: the PDF is open in another program, "
                             "or this computer does not allow changing it.")

    def _file_changed(self, rec, f, folder, old_sha1):
        """Record a PDF's new content after the app changed it."""
        path = self.papers / folder / f["name"]
        st = path.stat()
        new_sha1 = file_sha1(path)
        self._remember_version(f, old_sha1)
        if rec.get("keep_both"):  # the choice "keep both" still holds for this file
            kept = list(rec["keep_both"])
            if f"{old_sha1}:{folder}" in kept:   # once: an identical copy stays as it was
                kept[kept.index(f"{old_sha1}:{folder}")] = f"{new_sha1}:{folder}"
            rec["keep_both"] = sorted(kept)
        f.update({"sha1": new_sha1, "size": st.st_size, "mtime": int(st.st_mtime)})
        return new_sha1

    @staticmethod
    def _find_file(rec, sha1, folder):
        """The file entry of ``rec`` with this content hash in this folder (ValueError if none)."""
        f = next((f for f in rec["files"] if f["sha1"] == sha1 and f["folder"] == folder), None)
        if f is None:
            raise ValueError("This PDF has changed since it was opened. Close the reader "
                             "and open the paper again.")
        return f

    def _relocate(self, f):
        """Find a file renamed or moved outside the app, by its size and content hash.

        Parameters
        ----------
        f : dict
            Its file entry; ``folder`` and ``name`` are updated when it is found.

        Returns
        -------
        Path
            Where it is now.

        Raises
        ------
        ValueError
            If it is no longer anywhere in ``papers/``.
        """
        for dirpath, dirnames, filenames in os.walk(self.papers):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                path = Path(dirpath) / name
                if not name.lower().endswith(".pdf"):
                    continue
                try:
                    if f.get("size") and path.stat().st_size != f["size"]:
                        continue
                    if file_sha1(path) != f["sha1"]:
                        continue
                except OSError:
                    continue
                rel = path.parent.relative_to(self.papers).as_posix()
                say(f"  {f['name']} was moved or renamed: now {shown_path('' if rel == '.' else rel, name)}")
                f["folder"] = "" if rel == "." else rel
                renamed(f, name)
                return path
        raise ValueError("The PDF was moved, renamed or deleted outside the app and is no longer "
                         "in the papers folder. Your highlights are still on the page: put the "
                         "file back (or press Rescan folder) and save again.")

    def moved_pdf(self, rel):
        """Where a PDF is now that was renamed or moved outside the app since the last scan.

        Parameters
        ----------
        rel : str
            Its address as the page knows it, ``papers/<folder>/<name>``.

        Returns
        -------
        str
            ``<folder>/<name>`` in the papers folder; "" if it is nowhere.
        """
        folder, _, name = str(rel).partition("/")[2].rpartition("/")
        with self.lock:
            f = next((g for r in self.records for g in [self._same_place(r, folder, name)] if g), None)
            if f is None or self.pdf_path(f).is_file():
                return ""
            sha1 = f["sha1"]
            try:
                self._relocate(dict(f))
            except ValueError:   # edited too? only files the library does not know are looked at
                here = {(g["folder"], g["name"]) for r in self.records for g in r["files"]}
                texts = {}
                if not any(self._continues(f, self.pdf_path(u), texts) for u in self._walk()
                           if (u["folder"], u["name"]) not in here):
                    return ""
            self.quick_sync()
            self.save()
            now = next((g for r in self.records for g in r["files"] if sha1 in (g["sha1"], *g.get("past", []))
                        and self.pdf_path(g).is_file()), None)
            return f"{now['folder']}/{now['name']}".lstrip("/") if now else ""

    @staticmethod
    def _same_place(rec, folder, name):
        """The file entry of ``rec`` with this folder and name, whatever its content; None if none."""
        return next((f for f in rec["files"] if name and f["folder"] == folder
                     and f["name"].lower() == name.lower()), None)

    def _known_elsewhere(self, data, f, edited=False):
        """Whether bytes are those of another PDF of the library.

        Parameters
        ----------
        data : bytes
            The PDF.
        f : dict
            Entry of the file the bytes are said to be a version of.
        edited : bool
            Also when they are another PDF with something added at its end (as the reader saves).

        Returns
        -------
        bool
            True if another entry has this content.
        """
        others = {g["sha1"]: g.get("size") or 0 for r in self.records for g in r["files"] if g["sha1"] != f["sha1"]}
        if not edited:
            return hashlib.sha1(data).hexdigest() in others
        digest, done = hashlib.sha1(), 0
        for sha1, size in sorted(others.items(), key=lambda item: item[1]):   # in one pass over the bytes
            if not size or size > len(data):
                continue
            digest.update(data[done:size])
            done = size
            if digest.hexdigest() == sha1:
                return True
        return False

    def _take_outside(self, rec, f):
        """Record a PDF that another program (or OneDrive) changed since the app last saw it.

        Parameters
        ----------
        rec : dict
            Library record.
        f : dict
            Its file entry, updated in place.

        Returns
        -------
        bool
            True if the content was new. False also while the file is missing or only
            partly written: it is then looked at again later.
        """
        path = self.pdf_path(f)
        try:
            st = path.stat()
            if st.st_size == f.get("size") and int(st.st_mtime) == f.get("mtime"):
                return False
            data = path.read_bytes()
            if hashlib.sha1(data).hexdigest() == f["sha1"]:
                f["mtime"] = int(st.st_mtime)
                return False
            check_pdf(data, active=False)
        except (OSError, ValueError):
            return False
        if self._known_elsewhere(data, f):   # not edited: files changed names (two were swapped)
            self.quick_sync()
            self.save()
            return True
        before = dict(f)
        self._file_changed(rec, f, f["folder"], f["sha1"])
        self._reread(rec, f)
        self._question_pdf(rec, f, before)
        say(f"  ~ {f['name']} was changed by another program: the app now uses the new version")
        self._caches()
        self.save()
        return True

    def pdf_state(self, rid, sha1, folder, name=""):
        """The present version of a PDF open in the reader, also if it changed outside the app.

        Parameters
        ----------
        rid : str
            Record id.
        sha1, folder, name : str
            The version the reader shows, its folder and file name.

        Returns
        -------
        dict
            ``sha1``, ``folder`` and ``name`` of the version now in the folder, and
            ``doubt`` if the page asks about it: why.
        """
        with self.lock:
            rec = self.find(rid)
            f = next((g for g in rec["files"] if g["sha1"] == sha1 and g["folder"] == folder), None) \
                or self._same_place(rec, folder, name) or next((g for g in rec["files"] if sha1 in g.get("past", [])), None) \
                or self._find_file(rec, sha1, folder)
            if self._take_outside(rec, f):
                f = next((g for g in rec["files"] if g["sha1"] == sha1), None) \
                    or self._same_place(rec, f["folder"], f["name"]) or f
            return {k: f[k] for k in ("sha1", "folder", "name")} | ({"doubt": f["doubt"]["why"]} if f.get("doubt") else {})

    def _save_beside(self, rec, f, data):
        """Keep the reader's version as a second PDF, as the file itself changed meanwhile.

        Parameters
        ----------
        rec : dict
            Library record.
        f : dict
            Entry of the file changed outside the app. It is left as it is.
        data : bytes
            The PDF with the reader's highlights.

        Returns
        -------
        dict
            Entry of the new file.
        """
        original = f.get("original")
        self._take_outside(rec, f)
        stem = re.sub(r" \(your highlights( \d+)?\)$", "", Path(f["name"]).stem)
        folder, n = self.papers / f["folder"], 1
        while True:
            name = f"{stem} (your highlights{f' {n}' if n > 1 else ''}).pdf"
            if not (folder / name).exists():
                break
            n += 1
        copy = {k: v for k, v in f.items() if k not in ("app_name", "own_name", "original", "damaged", "password", "doubt")}
        copy.update(name=name, own_name=True)
        # "Remove my annotations" goes back to the other program's version if the reader showed that one
        there = {"size": f["size"], "sha1": f["sha1"]}
        original = there if _starts_with(data, there) else original
        if _starts_with(data, original):
            copy["original"] = original
        self._write_pdf(folder / name, data)
        note_condition(copy, read_pdf(folder / name))
        self._file_changed(rec, copy, f["folder"], "")
        rec["files"].insert(rec["files"].index(f) + 1, copy)
        say(f"  {f['name']} was changed by another program while it was open: your highlights are in {name}")
        self._caches()
        self.save()
        return copy

    def save_pdf(self, rid, sha1, folder, data, name=""):
        """Replace a PDF with an edited version (e.g. with highlights added in the reader).

        The reader saves by appending the changes to the end of the file, so the original
        stays inside it: its size and hash are recorded and :meth:`undo_edits` restores it
        exactly, with no extra copy. Only if a save rewrites the file (rare) does the
        previous version go to the trash, once per file per day.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the version being replaced.
        folder : str
            Its folder under ``papers/``.
        data : bytes
            The new PDF.
        name : str, optional
            Its file name, to find it if its content is no longer ``sha1``.

        Returns
        -------
        str
            Content hash of the new version. If another program changed the file since the
            reader opened it, that version stays as it is and this one becomes a second
            PDF beside it (:meth:`_save_beside`).
        """
        check_pdf(data, "The edited PDF", active=False)
        with self.lock:
            rec = self.find(rid)
            # the same file, also if a rescan meanwhile found it in another folder
            f = next((g for g in rec["files"] if g["sha1"] == sha1 and g["folder"] == folder), None) \
                or next((g for g in rec["files"] if g["sha1"] == sha1), None) \
                or self._same_place(rec, folder, name) \
                or self._find_file(rec, sha1, folder)   # none: says the PDF has changed
            path = self.pdf_path(f)
            if not path.is_file():  # renamed or moved outside the app while it was open
                path = self._relocate(f)
            self._check_writable(path)   # before anything is kept in the trash or recorded
            if file_sha1(path) != sha1:   # never write over what another program saved
                if self._known_elsewhere(data, f, edited=True):
                    raise ValueError(f"{f['name']} now holds another paper's PDF (files were renamed outside the app), "
                                     "so nothing was saved. Close the reader and open the paper again.")
                return self._save_beside(rec, f, data)["sha1"]
            if not data.startswith(path.read_bytes()) and self._known_elsewhere(data, f, edited=True):
                raise ValueError("The page showed another paper's PDF (files were renamed outside the app), "
                                 "so nothing was saved. Close the reader and open the paper again.")
            folder = f["folder"]

            original = f.get("original")
            if not _starts_with(data, original):  # first edit
                current = {"size": path.stat().st_size, "sha1": file_sha1(path)}
                original = current if _starts_with(data, current) else None
            if original is None:  # the save rewrote the file: keep the old version in the trash
                self.trash_dir.mkdir(parents=True, exist_ok=True)
                backup = self.trash_dir / f"{sha1[:12]}_{f['name']}"
                done = any(
                    (self.trash_dir / t["file"]).exists() and (
                        t.get("sha1") == sha1 or (
                            t.get("record") == rec["id"] and t.get("date") == today()
                            and t.get("note") == "version before your edits"
                            and t.get("folder") == folder and t.get("name") == f["name"]))
                    for t in self.db["trash"])
                if not done:
                    shutil.copy2(str(path), str(backup))
                    self._list_in_trash(backup, rec, f, sha1=sha1, note="version before your edits")
                    rec.setdefault("removed_files", []).append({**f, "removed_on": today()})
                f.pop("original", None)
            else:
                f["original"] = original
            try:
                self._write_pdf(path, data)
            except ConflictError:   # another program saved it at this moment: both versions stay
                return self.save_pdf(rid, sha1, folder, data, name)
            new_sha1 = self._file_changed(rec, f, folder, sha1)
            say(f"  saved your edits to {f['name']}"
                + ("" if original else " (previous version in the trash)"))
            self._caches()
            self.save()
            return new_sha1

    def undo_edits(self, rid, sha1, folder):
        """Remove every annotation saved in the reader: restore the PDF's original bytes.

        Parameters
        ----------
        rid : str
            Record id.
        sha1 : str
            Content hash of the edited version.
        folder : str
            Its folder under ``papers/``.

        Returns
        -------
        str
            Content hash of the restored original.
        """
        with self.lock:
            rec = self.find(rid)
            f = self._find_file(rec, sha1, folder)
            original = f.get("original")
            if not original:
                raise ValueError("This PDF has no annotations saved by the app.")
            path = self.papers / folder / f["name"]
            data = path.read_bytes()
            if hashlib.sha1(data).hexdigest() != sha1:
                raise ValueError("This PDF was changed by another program, so its annotations are not only "
                                 "yours: the app leaves it as it is. Press Rescan folder to see the new version.")
            if not _starts_with(data, original):
                f.pop("original", None)
                self.save()
                raise ValueError("The original can no longer be recovered from this file (another "
                                 "program has rewritten it). The version history of OneDrive, Google Drive "
                                 "or Dropbox may still have it.")
            self._write_pdf(path, data[:original["size"]])
            f.pop("original", None)
            new_sha1 = self._file_changed(rec, f, folder, sha1)
            say(f"  removed your annotations from {f['name']}")
            self._caches()
            self.save()
            return new_sha1
